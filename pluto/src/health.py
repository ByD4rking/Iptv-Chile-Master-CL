from __future__ import annotations

"""Real HLS playback probe for Pluto streams.

The probe is deliberately conservative: failures are recorded, not used to
delete previously published channels. A transient outage therefore cannot
erase the catalog.
"""

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urljoin

import requests


OUTPUT = Path(__file__).resolve().parent.parent / "output" / "health"
HISTORY = OUTPUT / "streams.json"
TIMEOUT = (8, 15)
ATTEMPTS = 3
BACKOFF_BASE = 1.0
# Probe more than one media object so a channel that only serves the first
# segment correctly is not reported as fully healthy. This catches intermittent
# freezes/playlist stalls without requiring a long-running player session.
CONTINUITY_SAMPLES = 3
MAX_COOLDOWN_SECONDS = 6 * 60 * 60
FAILURE_COOLDOWN_THRESHOLD = 5
USER_AGENT = "Mozilla/5.0 Pluto-HLS-Health/2.0"


def _uri_attribute(line: str) -> str:
    match = re.search(r'URI="([^"]+)"', line)
    return match.group(1).strip() if match else ""


def _playlist_uri_candidates(body: str, base_url: str) -> list[str]:
    candidates = []
    for line in body.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith(("#EXT-X-PART:", "#EXT-X-PRELOAD-HINT:", "#EXT-X-MAP:")):
            uri = _uri_attribute(line)
            if uri:
                candidates.append(urljoin(base_url, uri))
            continue
        if not line.startswith("#"):
            candidates.append(urljoin(base_url, line))
    return candidates


def _segment_signature_ok(sample: bytes, content_type: str) -> bool:
    if not sample:
        return False
    if len(sample) > 1 and sample[0] == 0x47:
        return True
    if len(sample) >= 8 and sample[4:8] in {b"ftyp", b"styp", b"moof"}:
        return True
    if len(sample) >= 2 and sample[0] == 0xFF and (sample[1] & 0xF6) == 0xF0:
        return True
    media_type = (content_type or "").split(";", 1)[0].strip().lower()
    return media_type in {
        "video/mp2t", "video/mp4", "audio/aac", "audio/mp4",
        "application/mp4", "application/octet-stream",
    }


def _parse_hls_attributes(raw: str) -> dict[str, str]:
    """Parse HLS attributes without splitting commas inside quoted strings."""
    attributes = {}
    pattern = re.compile(r'([A-Z0-9-]+)=("[^"]*"|[^,]*)')
    for match in pattern.finditer(str(raw or "")):
        key = match.group(1).strip().upper()
        value = match.group(2).strip()
        if value.startswith('"') and value.endswith('"'):
            value = value[1:-1]
        attributes[key] = value
    return attributes


def _language_class(language: str, name: str = "") -> str:
    value = str(language or "").strip().replace("_", "-").lower()
    label = str(name or "").strip().lower()
    if value == "es-es":
        return "español de España"
    if value == "es-419" or (
        value.startswith("es-")
        and value.split("-", 1)[1] in {
            "mx", "ar", "cl", "co", "pe", "ec", "ve", "bo", "uy",
            "py", "cr", "pa", "gt", "hn", "sv", "ni", "do", "pr",
        }
    ):
        return "español latino"
    if value == "es" or "spanish" in label or "español" in label:
        return "español sin región especificada"
    if value.startswith("en"):
        return "inglés"
    if value.startswith("pt"):
        return "portugués"
    return "idioma no identificado"


def parse_master_tracks(body: str) -> dict:
    """Extract alternate audio, subtitle and in-band caption declarations from HLS."""
    tracks = {
        "audio_tracks": [],
        "subtitle_tracks": [],
        "closed_caption_tracks": [],
    }
    seen = set()
    for line in str(body or "").splitlines():
        line = line.strip()
        if not line.startswith("#EXT-X-MEDIA:"):
            continue
        attrs = _parse_hls_attributes(line.split(":", 1)[1])
        kind = attrs.get("TYPE", "").upper()
        if kind not in {"AUDIO", "SUBTITLES", "CLOSED-CAPTIONS"}:
            continue
        item = {
            "group_id": attrs.get("GROUP-ID", ""),
            "name": attrs.get("NAME", ""),
            "language": attrs.get("LANGUAGE", ""),
            "language_class": _language_class(
                attrs.get("LANGUAGE", ""),
                attrs.get("NAME", ""),
            ),
            "default": attrs.get("DEFAULT", "NO").upper() == "YES",
            "autoselect": attrs.get("AUTOSELECT", "NO").upper() == "YES",
            "forced": attrs.get("FORCED", "NO").upper() == "YES",
            "uri_declared": bool(attrs.get("URI")),
            "instream_id": attrs.get("INSTREAM-ID", ""),
        }
        key = (kind, item["group_id"], item["name"], item["language"], item["instream_id"])
        if key in seen:
            continue
        seen.add(key)
        target = {
            "AUDIO": "audio_tracks",
            "SUBTITLES": "subtitle_tracks",
            "CLOSED-CAPTIONS": "closed_caption_tracks",
        }[kind]
        tracks[target].append(item)
    return tracks


def _merge_track_metadata(target: dict, source: dict) -> None:
    for key in ("audio_tracks", "subtitle_tracks", "closed_caption_tracks"):
        known = {
            (item.get("group_id"), item.get("name"), item.get("language"), item.get("instream_id"))
            for item in target[key]
        }
        for item in source.get(key, []):
            identity = (
                item.get("group_id"), item.get("name"),
                item.get("language"), item.get("instream_id"),
            )
            if identity not in known:
                target[key].append(item)
                known.add(identity)


def _probe_once(url: str) -> tuple[bool, str, float, dict]:
    started = time.monotonic()
    headers = {"User-Agent": USER_AGENT, "Accept": "*/*"}
    tracks = {
        "audio_tracks": [],
        "subtitle_tracks": [],
        "closed_caption_tracks": [],
    }
    with requests.Session() as session:
        response = session.get(url, headers=headers, timeout=TIMEOUT)
        response.raise_for_status()
        body = response.text[:2_000_000]
        if "#EXTM3U" not in body:
            return False, "respuesta no es M3U8", time.monotonic() - started, tracks
        if "#EXT-X-" not in body:
            return False, "M3U8 sin etiquetas HLS", time.monotonic() - started, tracks

        _merge_track_metadata(tracks, parse_master_tracks(body))
        variant = response.url
        vbody = body
        for _ in range(3):
            lines = vbody.splitlines()
            nested = []
            for i, line in enumerate(lines):
                if line.startswith("#EXT-X-STREAM-INF") and i + 1 < len(lines):
                    candidate = lines[i + 1].strip()
                    if candidate and not candidate.startswith("#"):
                        nested.append(urljoin(variant, candidate))
            if not nested:
                break
            variant = nested[0]
            vr = session.get(variant, headers=headers, timeout=TIMEOUT)
            vr.raise_for_status()
            vbody = vr.text[:2_000_000]
            _merge_track_metadata(tracks, parse_master_tracks(vbody))

        candidates = _playlist_uri_candidates(vbody, variant)
        if not candidates:
            return False, "playlist sin segmento", time.monotonic() - started, tracks

        samples = []
        seen = set()
        for segment in candidates:
            if segment in seen:
                continue
            seen.add(segment)
            if not segment.lower().startswith(("http://", "https://")):
                return False, "segmento con esquema no permitido", time.monotonic() - started, tracks

            sr = session.get(segment, headers=headers, timeout=TIMEOUT, stream=True)
            sr.raise_for_status()
            sample = next(sr.iter_content(8192), b"")
            content_type = sr.headers.get("Content-Type", "")
            sr.close()
            if not sample:
                return False, "segmento vacío", time.monotonic() - started, tracks
            if not _segment_signature_ok(sample, content_type):
                return (
                    False,
                    f"segmento no reconocible (Content-Type={content_type or 'desconocido'})",
                    time.monotonic() - started,
                    tracks,
                )
            samples.append((segment, content_type))
            if len(samples) >= CONTINUITY_SAMPLES:
                break

        if len(samples) < min(CONTINUITY_SAMPLES, len(candidates)):
            return False, "playlist sin suficientes muestras de continuidad", time.monotonic() - started, tracks
        return True, f"master+variant+{len(samples)} muestras HLS+media OK", time.monotonic() - started, tracks


def probe(url: str) -> dict:
    last = "sin intento"
    last_tracks = {
        "audio_tracks": [],
        "subtitle_tracks": [],
        "closed_caption_tracks": [],
    }
    for attempt in range(1, ATTEMPTS + 1):
        try:
            ok, message, latency, tracks = _probe_once(url)
            last_tracks = tracks
            if ok:
                return {
                    "ok": True,
                    "message": message,
                    "latency_ms": round(latency * 1000),
                    "attempts": attempt,
                    **tracks,
                }
            last = message
        except Exception as exc:
            last = _safe_error(exc)
        if attempt < ATTEMPTS:
            time.sleep(min(8.0, BACKOFF_BASE * (2 ** (attempt - 1))))
    return {
        "ok": False,
        "message": last,
        "latency_ms": None,
        "attempts": ATTEMPTS,
        **last_tracks,
    }

def _safe_error(exc: Exception) -> str:
    response = getattr(exc, "response", None)
    status = getattr(response, "status_code", None)
    if status is not None:
        return f"HTTP {status}"
    return type(exc).__name__


def probe(url: str) -> dict:
    last = "sin intento"
    for attempt in range(1, ATTEMPTS + 1):
        try:
            ok, message, latency = _probe_once(url)
            if ok:
                return {"ok": True, "message": message, "latency_ms": round(latency * 1000), "attempts": attempt}
            last = message
        except Exception as exc:
            last = _safe_error(exc)
        if attempt < ATTEMPTS:
            time.sleep(min(8.0, BACKOFF_BASE * (2 ** (attempt - 1))))
    return {"ok": False, "message": last, "latency_ms": None, "attempts": ATTEMPTS}


def _health_score(record: dict, previous: dict) -> int:
    """Bounded 0-100 score; diagnostic only, never removes a channel."""
    stability = 100.0 if record.get("ok") else max(0.0, 100.0 - min(100.0, record.get("consecutive_failures", 0) * 20.0))
    latency = record.get("latency_ms")
    latency_score = 100.0 if latency is None and record.get("ok") else (
        0.0 if latency is None else
        100.0 if latency <= 250 else 85.0 if latency <= 500 else 70.0 if latency <= 1000 else 50.0 if latency <= 2000 else 25.0
    )
    continuity = 100.0 if record.get("ok") else 20.0
    recent = 100.0 if record.get("ok") else 0.0
    consistency = 100.0 if previous.get("ok") == record.get("ok") else 60.0
    score = stability * 0.35 + continuity * 0.25 + latency_score * 0.15 + recent * 0.15 + consistency * 0.10
    return max(0, min(100, round(score)))


def _cooldown_seconds(consecutive_failures: int) -> int:
    if consecutive_failures < FAILURE_COOLDOWN_THRESHOLD:
        return 0
    exponent = min(8, consecutive_failures - FAILURE_COOLDOWN_THRESHOLD)
    return min(MAX_COOLDOWN_SECONDS, int(60 * (2 ** exponent)))


def audit(channels: list[dict], workers: int = 12) -> dict:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    old = {}
    if HISTORY.exists():
        try:
            old = json.loads(HISTORY.read_text(encoding="utf-8"))
        except Exception:
            old = {}

    now = int(time.time())
    results = {}

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = {
            pool.submit(probe, str(ch.get("stream") or "")): (
                str(ch.get("health_key") or ch.get("id") or ch.get("name") or ""),
                str(ch.get("name") or ""),
                str(ch.get("category") or ""),
            )
            for ch in channels
            if ch.get("stream")
        }
        for future in as_completed(futures):
            key, channel_name, category = futures[future]
            result = future.result()
            previous = old.get(key, {})
            failures = 0 if result["ok"] else int(previous.get("consecutive_failures", 0)) + 1
            if result["ok"]:
                failures = 0
            cooldown = _cooldown_seconds(failures)
            previous_checked = int(previous.get("checked_at", 0) or 0)
            cooldown_until = now + cooldown if cooldown else 0
            scored = {**result, "consecutive_failures": failures}
            results[key] = {
                **result,
                "channel_name": channel_name,
                "category": category,
                "consecutive_failures": failures,
                "health_score": _health_score(scored, previous),
                "cooldown_seconds": cooldown,
                "cooldown_until": cooldown_until,
                "state": "COOLDOWN" if cooldown else ("HEALTHY" if result.get("ok") else "DEGRADED"),
                "previous_checked_at": previous_checked,
                "checked_at": now,
            }

    # Bound the persisted history so it cannot grow without limit. Keep only
    # the latest record per currently audited channel; consecutive failures are
    # carried forward from the previous run.
    tmp = HISTORY.with_suffix(".json.tmp")
    tmp.write_text(
        json.dumps(results, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    tmp.replace(HISTORY)
    ok = sum(1 for x in results.values() if x.get("ok"))
    failed = len(results) - ok
    return {"checked": len(results), "ok": ok, "failed": failed, "history": str(HISTORY)}


if __name__ == "__main__":
    print("health.py debe invocarse desde el generador con un catálogo.")
