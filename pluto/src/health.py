from __future__ import annotations

"""Real HLS playback probe for Pluto streams.

The probe is deliberately conservative: failures are recorded, not used to
delete previously published channels. A transient outage therefore cannot
erase the catalog.
"""

import json
import math
import os
import re
import time
import threading
from contextlib import nullcontext
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urljoin

import requests
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes


BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = Path(os.environ.get("PLUTO_OUTPUT_DIR", str(BASE_DIR / "output"))).resolve()
OUTPUT = OUTPUT_DIR / "health"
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
        # PART is playable media. MAP is only an initialization object and
        # PRELOAD-HINT is speculative; neither counts as a media segment.
        if line.startswith("#EXT-X-PART:"):
            uri = _uri_attribute(line)
            if uri:
                candidates.append(urljoin(base_url, uri))
            continue
        if line.startswith(("#EXT-X-PRELOAD-HINT:", "#EXT-X-MAP:")):
            continue
        if not line.startswith("#"):
            candidates.append(urljoin(base_url, line))
    return candidates


def _variant_uri_candidates(body: str, base_url: str) -> list[str]:
    """Return video variants ordered by bandwidth, retaining fallbacks."""
    variants = []
    lines = str(body or "").splitlines()
    for index, raw in enumerate(lines):
        line = raw.strip()
        if not line.startswith("#EXT-X-STREAM-INF:") or index + 1 >= len(lines):
            continue
        candidate = lines[index + 1].strip()
        if candidate and not candidate.startswith("#"):
            attrs = _parse_hls_attributes(line.split(":", 1)[1])
            try:
                bandwidth = int(attrs.get("AVERAGE-BANDWIDTH") or attrs.get("BANDWIDTH") or 0)
            except (TypeError, ValueError):
                bandwidth = 0
            variants.append((bandwidth, urljoin(base_url, candidate)))
    variants.sort(key=lambda item: item[0], reverse=True)
    return list(dict.fromkeys(url for _, url in variants))


def _playlist_segment_encryption(body: str, base_url: str) -> dict[str, dict]:
    """Map each media URI to the HLS encryption key and IV context in effect."""
    contexts: dict[str, dict] = {}
    sequence = 0
    current_key = None
    for raw in str(body or "").splitlines():
        line = raw.strip()
        if line.startswith("#EXT-X-MEDIA-SEQUENCE:"):
            try:
                sequence = max(0, int(line.split(":", 1)[1].strip()))
            except (TypeError, ValueError):
                raise ValueError("EXT-X-MEDIA-SEQUENCE inválido")
            continue
        if line.startswith("#EXT-X-KEY:"):
            attrs = _parse_hls_attributes(line.split(":", 1)[1])
            method = str(attrs.get("METHOD") or "").strip().upper()
            if method == "NONE":
                current_key = None
            else:
                current_key = {
                    "method": method,
                    "key_uri": urljoin(base_url, attrs.get("URI", "")) if attrs.get("URI") else "",
                    "iv": attrs.get("IV", ""),
                    "keyformat": attrs.get("KEYFORMAT", "identity"),
                }
                methods = tracks_methods = None
            continue
        if line.startswith("#EXT-X-PART:"):
            uri = _uri_attribute(line)
            if uri:
                contexts[urljoin(base_url, uri)] = {
                    **(current_key or {}),
                    "sequence": sequence,
                }
            continue
        if line and not line.startswith("#"):
            contexts[urljoin(base_url, line)] = {
                **(current_key or {}),
                "sequence": sequence,
            }
            sequence += 1
    return contexts


def _decrypt_hls_aes128_sample(
    session, context: dict, sample: bytes, headers: dict, key_cache: dict[str, bytes]
) -> bytes:
    """Decrypt an AES-128-CBC HLS media prefix before validating its media signature."""
    method = str(context.get("method") or "").upper()
    if method != "AES-128":
        raise ValueError(f"método HLS cifrado no compatible: {method or 'desconocido'}")
    if str(context.get("keyformat") or "identity").lower() != "identity":
        raise ValueError("formato de clave DRM no compatible")
    key_uri = str(context.get("key_uri") or "")
    if not key_uri.startswith(("http://", "https://")):
        raise ValueError("URI de clave AES-128 ausente o no permitida")
    key = key_cache.get(key_uri)
    if key is None:
        response = session.get(key_uri, headers=headers, timeout=TIMEOUT)
        response.raise_for_status()
        key = bytes(response.content)
        response.close()
        if len(key) != 16:
            raise ValueError("la clave AES-128 no contiene exactamente 16 bytes")
        key_cache[key_uri] = key

    iv_value = str(context.get("iv") or "").strip()
    if iv_value:
        if not iv_value.lower().startswith("0x"):
            raise ValueError("IV AES-128 con formato inválido")
        try:
            iv = bytes.fromhex(iv_value[2:])
        except ValueError as exc:
            raise ValueError("IV AES-128 con formato inválido") from exc
        if len(iv) != 16:
            raise ValueError("IV AES-128 debe contener 16 bytes")
    else:
        sequence = int(context.get("sequence", 0))
        if sequence < 0 or sequence >= 2 ** 128:
            raise ValueError("secuencia HLS fuera de rango para IV")
        iv = sequence.to_bytes(16, byteorder="big")

    usable = len(sample) - (len(sample) % 16)
    if usable < 16:
        raise ValueError("muestra cifrada demasiado corta para AES-128")
    decryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
    return decryptor.update(bytes(sample[:usable])) + decryptor.finalize()


def _collect_media_candidates(
    session,
    playlist_url: str,
    body: str,
    headers: dict,
    tracks: dict,
    depth: int = 0,
    visited: set | None = None,
    segment_encryption: dict[str, dict] | None = None,
) -> tuple[list[str], str]:
    """Resolve all usable master/variant playlists, with bounded recursion."""
    visited = visited if visited is not None else set()
    segment_encryption = segment_encryption if segment_encryption is not None else {}
    if depth > 4:
        return [], "profundidad HLS anidada excedida"
    if not _is_hls_manifest_text(body):
        return [], "respuesta anidada no es M3U8"

    _merge_track_metadata(tracks, parse_master_tracks(body))
    encryption_contexts = _playlist_segment_encryption(body, playlist_url)
    segment_encryption.update(encryption_contexts)
    encryption_methods = tracks.setdefault("encryption_methods", [])
    for context in encryption_contexts.values():
        method = str(context.get("method") or "NONE")
        if method not in encryption_methods:
            encryption_methods.append(method)
    variants = _variant_uri_candidates(body, playlist_url)
    collected = []
    errors = []
    for variant in variants[:6]:
        if variant in visited:
            continue
        visited.add(variant)
        try:
            response = session.get(variant, headers=headers, timeout=TIMEOUT)
            response.raise_for_status()
            child_body = response.text[:2_000_000]
            candidates, error = _collect_media_candidates(
                session, response.url or variant, child_body, headers,
                tracks, depth + 1, visited, segment_encryption,
            )
            collected.extend(candidates)
            if error:
                errors.append(error)
        except Exception as exc:
            errors.append(_safe_error(exc))
    if collected:
        return list(dict.fromkeys(collected)), ""

    # Some low-latency/live manifests expose the next rendition only through
    # RENDITION-REPORT. Follow it before deciding that a master has no media.
    for raw in str(body or "").splitlines():
        line = raw.strip()
        if not line.startswith("#EXT-X-RENDITION-REPORT:"):
            continue
        uri = _uri_attribute(line)
        if not uri:
            continue
        target = urljoin(playlist_url, uri)
        if target in visited:
            continue
        visited.add(target)
        try:
            response = session.get(target, headers=headers, timeout=TIMEOUT)
            response.raise_for_status()
            nested, error = _collect_media_candidates(
                session, response.url or target, response.text[:2_000_000],
                headers, tracks, depth + 1, visited, segment_encryption,
            )
            collected.extend(nested)
            if error:
                errors.append(error)
        except Exception as exc:
            errors.append(_safe_error(exc))
    if collected:
        return list(dict.fromkeys(collected)), ""

    # A master playlist's bare URI lines are variant playlists, not media
    # segments. Never send them through the segment validator when all variant
    # fetches fail or return an empty rendition.
    if variants:
        return [], (errors[0] if errors else "variantes HLS sin segmentos multimedia disponibles")

    candidates = _playlist_uri_candidates(body, playlist_url)
    if candidates:
        return list(dict.fromkeys(candidates)), ""
    return [], (errors[0] if errors else "playlist sin segmentos disponibles")


def _has_hls_manifest_signature(sample: bytes) -> bool:
    """Return true only when the payload itself starts with the HLS signature.

    Content-Type is advisory: several CDN edges mislabel media segments or
    error documents as application/vnd.apple.mpegurl. Trusting MIME alone
    recursively parsed those non-playlist responses and created false HLS
    regressions.
    """
    prefix = bytes(sample or b"").lstrip(b"\xef\xbb\xbf\r\n\t ")
    return prefix.startswith(b"#EXTM3U")


def _is_hls_playlist(content_type: str, sample: bytes) -> bool:
    """Identify a nested HLS manifest from its bytes, never MIME alone."""
    return _has_hls_manifest_signature(sample)


def _is_hls_manifest_text(body: str) -> bool:
    """Recognize decoded playlist text, including a UTF-8 BOM."""
    return str(body or "").lstrip("\ufeff\r\n\t ").startswith("#EXTM3U")


def _read_initial_sample(response, *, minimum: int = 16):
    """Accumulate a small prefix across HTTP chunks before sniffing HLS/media bytes.

    Some CDN/proxy responses split the BOM or #EXTM3U signature across chunks.
    Treating the first short chunk as a complete sample caused false negatives.
    """
    iterator = iter(response.iter_content(8192))
    chunks = []
    size = 0
    while size < minimum:
        try:
            chunk = next(iterator)
        except StopIteration:
            break
        if not chunk:
            continue
        piece = bytes(chunk)
        chunks.append(piece)
        size += len(piece)
    return b"".join(chunks), iterator


def _read_bounded_stream(
    response, first_chunk: bytes, limit: int = 2_000_000, *, iterator=None
) -> bytes:
    """Read a manifest only after its first bytes identify it as HLS."""
    chunks = [bytes(first_chunk or b"")]
    size = len(chunks[0])
    source = iterator if iterator is not None else response.iter_content(65536)
    for chunk in source:
        if not chunk:
            continue
        remaining = limit - size
        if remaining <= 0:
            break
        piece = bytes(chunk[:remaining])
        chunks.append(piece)
        size += len(piece)
        if size >= limit:
            break
    return b"".join(chunks)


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

def _segment_signature_diagnostic(sample: bytes, content_type: str) -> str:
    """Describe an unrecognized payload without logging URLs, JWTs, or media data."""
    media_type = (content_type or "").split(";", 1)[0].strip() or "desconocido"
    prefix = bytes(sample or b"")[:24].hex() or "vacio"
    return (
        f"segmento no reconocible (Content-Type={media_type}; "
        f"prefijo_hex={prefix})"
    )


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
    """Merge parsed track declarations into a possibly partial metadata mapping.

    Callers may provide an empty/partial mapping (for example, when resolving
    nested playlists independently). Initialize each collection defensively and
    de-duplicate by stable HLS track identity while preserving discovery order.
    """
    for key in ("audio_tracks", "subtitle_tracks", "closed_caption_tracks"):
        destination = target.setdefault(key, [])
        if not isinstance(destination, list):
            raise TypeError(f"metadata HLS inválida: {key} debe ser una lista")
        known = {
            (item.get("group_id"), item.get("name"), item.get("language"), item.get("instream_id"))
            for item in destination
        }
        for item in source.get(key, []):
            identity = (
                item.get("group_id"), item.get("name"),
                item.get("language"), item.get("instream_id"),
            )
            if identity not in known:
                destination.append(item)
                known.add(identity)


def _probe_once(url: str, session=None) -> tuple[bool, str, float, dict]:
    started = time.monotonic()
    headers = {"User-Agent": USER_AGENT, "Accept": "*/*"}
    tracks = {
        "audio_tracks": [],
        "subtitle_tracks": [],
        "closed_caption_tracks": [],
        "encryption_methods": [],
    }
    segment_encryption: dict[str, dict] = {}
    key_cache: dict[str, bytes] = {}
    # Reuse one connection pool for the initial probe and its independent
    # confirmations. A caller-owned session stays open; standalone probes
    # still create and close their own session.
    session_context = requests.Session() if session is None else nullcontext(session)
    with session_context as session:
        response = session.get(url, headers=headers, timeout=TIMEOUT)
        response.raise_for_status()
        body = response.text[:2_000_000]
        if not _is_hls_manifest_text(body):
            return False, "respuesta no es M3U8", time.monotonic() - started, tracks
        if "#EXT-X-" not in body:
            return False, "M3U8 sin etiquetas HLS", time.monotonic() - started, tracks

        candidates, playlist_error = _collect_media_candidates(
            session, response.url or url, body, headers, tracks,
            segment_encryption=segment_encryption,
        )
        if not candidates:
            return False, playlist_error, time.monotonic() - started, tracks

        samples = []
        media_candidates = 0
        seen = set()
        pending = list(candidates)
        last_error = playlist_error or "ningún segmento multimedia válido"
        while pending and len(samples) < CONTINUITY_SAMPLES:
            segment = pending.pop(0)
            if segment in seen:
                continue
            seen.add(segment)
            if not segment.lower().startswith(("http://", "https://")):
                last_error = "segmento con esquema no permitido"
                continue
            # Count the requested media URI even when its HTTP request fails;
            # otherwise a 404/timeout silently lowers the required continuity
            # sample count and can make a partially broken stream pass.
            media_candidates += 1
            try:
                sr = session.get(segment, headers=headers, timeout=TIMEOUT, stream=True)
                sr.raise_for_status()
                content_type = sr.headers.get("Content-Type", "")
                sample, sample_iterator = _read_initial_sample(sr, minimum=8192)
                if _is_hls_playlist(content_type, sample):
                    media_candidates -= 1
                    # Some CDNs mislabel a nested M3U8 as video/octet-stream.
                    # Sniff its payload and recurse instead of rejecting it as
                    # an invalid media segment.
                    nested_bytes = _read_bounded_stream(sr, sample, iterator=sample_iterator)
                    nested_body = nested_bytes.decode(
                        getattr(sr, "encoding", None) or "utf-8",
                        errors="replace",
                    )
                    nested_url = sr.url or segment
                    sr.close()
                    nested, nested_error = _collect_media_candidates(
                        session, nested_url, nested_body, headers, tracks,
                        depth=1, visited={url, nested_url},
                        segment_encryption=segment_encryption,
                    )
                    pending.extend(item for item in nested if item not in seen)
                    if nested_error:
                        last_error = nested_error
                    continue
                sr.close()
                if not sample:
                    last_error = "segmento vacío"
                    continue
                encryption = segment_encryption.get(segment) or {}
                if encryption.get("method"):
                    try:
                        sample = _decrypt_hls_aes128_sample(
                            session, encryption, sample, headers, key_cache,
                        )
                    except Exception as exc:
                        last_error = f"segmento cifrado no verificable: {type(exc).__name__}"
                        continue
                if not _segment_signature_ok(sample, "" if encryption.get("method") else content_type):
                    last_error = _segment_signature_diagnostic(sample, content_type)
                    continue
                samples.append((segment, content_type))
            except Exception as exc:
                last_error = _safe_error(exc)
                continue

        required = min(CONTINUITY_SAMPLES, media_candidates)
        if not samples or len(samples) < required:
            return False, last_error, time.monotonic() - started, tracks
        return (
            True,
            f"master+variantes+{len(samples)} muestras HLS+media OK",
            time.monotonic() - started,
            tracks,
        )


def probe(url: str, *, session=None) -> dict:
    last = "sin intento"
    last_tracks = {
        "audio_tracks": [],
        "subtitle_tracks": [],
        "closed_caption_tracks": [],
        "encryption_methods": [],
    }
    for attempt in range(1, ATTEMPTS + 1):
        try:
            ok, message, latency, tracks = _probe_once(url, session=session)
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



def publication_guard(summary: dict) -> dict:
    """Block a publication only when this run introduces material HLS regressions.

    Long-standing failures remain visible in the health report but do not freeze
    all future catalogue refreshes. New/regressed failures are bounded against
    the previous successful health snapshot.
    """
    checked = max(0, int(summary.get("checked", 0) or 0))
    regressions = max(0, int(summary.get("regressions", 0) or 0))
    new_failures = max(0, int(summary.get("new_failures", 0) or 0))
    regression_limit = max(8, math.ceil(checked * 0.005))
    new_failure_limit = max(3, math.ceil(checked * 0.002))
    reasons = []
    if regressions > regression_limit:
        reasons.append(
            f"{regressions} canales pasaron de saludables a fallidos "
            f"(límite {regression_limit})"
        )
    if new_failures > new_failure_limit:
        reasons.append(
            f"{new_failures} canales nuevos fallan HLS "
            f"(límite {new_failure_limit})"
        )
    return {
        "ok": not reasons,
        "regressions": regressions,
        "new_failures": new_failures,
        "regression_limit": regression_limit,
        "new_failure_limit": new_failure_limit,
        "reasons": reasons,
    }



def audit(
    channels: list[dict],
    workers: int = 12,
    *,
    preverified: dict[str, dict] | None = None,
) -> dict:
    """Audit each distinct stream URL once, then fan its result out to channels.

    Pluto often exposes the same stream URL in several regional catalogs.
    Probing it once per region multiplies network traffic and can trigger
    rate limits. Health history remains keyed per region/channel.
    """
    OUTPUT.mkdir(parents=True, exist_ok=True)
    old = {}
    if HISTORY.exists():
        try:
            old = json.loads(HISTORY.read_text(encoding="utf-8"))
        except Exception:
            old = {}

    now = int(time.time())
    results = {}
    regressions = 0
    recoveries = 0
    new_failures = 0

    # Every channel identity must be represented in the audit. Exact duplicate
    # URLs share one network probe because they are the same signed resource;
    # distinct URLs (including distinct JWT query strings) are probed separately.
    by_stream: dict[str, list[tuple[str, str, str]]] = {}
    seen_health_keys: set[str] = set()
    for index, ch in enumerate(channels, 1):
        stream_url = str(ch.get("stream") or "").strip()
        if not stream_url:
            raise RuntimeError(
                f"HLS audit incompleto: canal {index} ({ch.get('name') or ch.get('id') or 'sin identidad'}) "
                "no tiene URL; no se puede declarar la comprobación completa."
            )
        key = str(ch.get("health_key") or ch.get("id") or ch.get("name") or "").strip()
        if not key:
            raise RuntimeError(
                f"HLS audit incompleto: canal {index} no tiene health_key, ID ni nombre."
            )
        if key in seen_health_keys:
            raise RuntimeError(
                f"HLS audit incompleto: identidad duplicada {key}; se rechaza para no sobrescribir resultados."
            )
        seen_health_keys.add(key)
        by_stream.setdefault(stream_url, []).append((
            key, str(ch.get("name") or ""), str(ch.get("category") or "")
        ))

    total = len(by_stream)
    print(
        f"HLS HEALTH: {len(channels)} entradas, {total} URLs únicas; "
        f"{max(1, workers)} workers.",
        flush=True,    )
    # Reuse successful probes performed earlier in this same generator run
    # (for example, manually discovered candidates). The exact signed URL is
    # the cache key, so a token rotation automatically invalidates the entry.
    preverified = preverified or {}
    stream_results = {
        url: dict(preverified[url])
        for url in by_stream
        if url in preverified and preverified[url].get("ok") is True
    }
    pending_urls = [url for url in by_stream if url not in stream_results]
    # A session per worker (not per URL) lets requests reuse TCP/TLS pools
    # across different signed streams on the same CDN. Each Session is confined
    # to one executor thread; it is never shared concurrently between workers.
    worker_local = threading.local()
    worker_sessions = []
    worker_sessions_lock = threading.Lock()

    def get_worker_session():
        session = getattr(worker_local, "session", None)
        if session is None:
            session = requests.Session()
            # One worker performs requests sequentially. A modest pool avoids
            # needless socket churn without increasing upstream concurrency.
            adapter = requests.adapters.HTTPAdapter(
                pool_connections=16,
                pool_maxsize=4,
                pool_block=True,
            )
            session.mount("https://", adapter)
            session.mount("http://", adapter)
            worker_local.session = session
            with worker_sessions_lock:
                worker_sessions.append(session)
        return session

    def probe_with_confirmations(url: str) -> dict:
        # Keep the full verification policy, but run each URL's confirmation
        # inside its worker. The same worker-local pool is reused for later URLs.
        return _probe_with_session(url, get_worker_session())

    def _probe_with_session(url: str, session) -> dict:
        try:
            result = probe(url, session=session)
        except Exception as exc:
            result = {"ok": False, "message": f"Error de auditoría: {exc}", "attempts": 0}

        if result.get("ok"):
            return result

        try:
            confirmation = probe(url, session=session)
        except Exception as exc:
            confirmation = {"ok": False, "message": f"Error confirmatorio: {exc}", "attempts": 0}
        if confirmation.get("ok") is True:
            return {
                **confirmation,
                "message": "HLS recuperado en comprobación confirmatoria",
            }

        # Preserve the independent third pass; no retries or audit checks are
        # removed. This work remains bounded by the same per-request timeouts.
        try:
            final_confirmation = probe(url, session=session)
        except Exception as exc:
            final_confirmation = {
                "ok": False,
                "message": f"Error en confirmación final: {exc}",
                "attempts": 0,
            }
        if final_confirmation.get("ok") is True:
            return {
                **final_confirmation,
                "message": "HLS recuperado en tercera comprobación independiente",
            }
        return {
            **final_confirmation,
            "message": (
                "Fallaron la prueba inicial y dos confirmaciones: "
                f"{final_confirmation.get('message', 'error HLS')}"
            ),
        }

    # Each worker owns the complete probe + confirmation sequence for one URL.
    # This keeps all workers productive even when many URLs fail transiently.
    try:
        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            futures = {pool.submit(probe_with_confirmations, url): url for url in pending_urls}
            completed = len(stream_results)
            for future in as_completed(futures):
                url = futures[future]
                completed += 1
                if completed == 1 or completed % 50 == 0 or completed == total:
                    print(f"HLS HEALTH: progreso {completed}/{total} URLs únicas.", flush=True)
                try:
                    stream_results[url] = future.result()
                except Exception as exc:
                    stream_results[url] = {
                        "ok": False,
                        "message": f"Error de auditoría: {type(exc).__name__}",
                        "attempts": 0,
                    }
    finally:
        # The executor has joined all workers before sessions are closed.
        for session in worker_sessions:
            session.close()

    if len(stream_results) != total:
        raise RuntimeError(
            f"HLS audit incompleto: {len(stream_results)}/{total} URLs únicas recibieron resultado."
        )

    # Apply the shared network result independently to each channel's history.
    for stream_url, identities in by_stream.items():
        result = stream_results[stream_url]
        for key, channel_name, category in identities:
            previous = old.get(key, {})
            channel_result = dict(result)
            if not channel_result.get("ok"):
                if previous.get("ok") is True:
                    regressions += 1
                elif not previous:
                    # A missing baseline is not evidence that a failed stream is
                    # healthy. Count first-run/new identities as new failures so
                    # an empty or unreadable history cannot bypass publication_guard.
                    new_failures += 1
            elif previous.get("ok") is False:
                recoveries += 1

            failures = 0 if channel_result.get("ok") else int(previous.get("consecutive_failures", 0)) + 1
            cooldown = _cooldown_seconds(failures)
            previous_checked = int(previous.get("checked_at", 0) or 0)
            scored = {**channel_result, "consecutive_failures": failures}
            results[key] = {
                **channel_result,
                "channel_name": channel_name,
                "category": category,
                "consecutive_failures": failures,
                "health_score": _health_score(scored, previous),
                "cooldown_seconds": cooldown,
                "cooldown_until": now + cooldown if cooldown else 0,
                "state": "COOLDOWN" if cooldown else ("HEALTHY" if channel_result.get("ok") else "DEGRADED"),
                "previous_checked_at": previous_checked,
                "checked_at": now,
            }

    tmp = HISTORY.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(HISTORY)
    ok = sum(1 for item in results.values() if item.get("ok"))
    failed = len(results) - ok
    if len(results) != len(channels):
        raise RuntimeError(
            f"HLS audit incompleto: {len(results)}/{len(channels)} identidades quedaron registradas."
        )

    # Emit actionable diagnostics before the publication guard can abort the
    # job. The persisted history contains the same per-channel detail, but a
    # failed Actions step previously hid it because later report steps were
    # skipped. Never print signed stream URLs or JWTs.
    failed_records = [
        (key, item) for key, item in results.items() if item.get("ok") is not True
    ]
    regression_keys = {
        key for key, item in failed_records if old.get(key, {}).get("ok") is True
    }
    reason_counts = Counter(
        str(item.get("message") or "error sin detalle")
        for _, item in failed_records
    )
    if failed_records:
        print(
            f"HLS HEALTH: diagnóstico de {len(failed_records)} canales fallidos "
            f"({len(regression_keys)} regresiones). Motivos:",
            flush=True,
        )
        for reason, count in reason_counts.most_common():
            print(f"  - {count}x {reason}", flush=True)
        print("HLS HEALTH: detalle por canal (sin URLs firmadas):", flush=True)
        for key, item in sorted(failed_records):
            print(
                "  - "
                f"{key} | {item.get('channel_name') or 'sin nombre'} | "
                f"{item.get('category') or 'sin categoría'} | "
                f"{'REGRESIÓN' if key in regression_keys else 'FALLO'} | "
                f"{item.get('message') or 'error sin detalle'} | "
                f"intentos={item.get('attempts', 0)}",
                flush=True,
            )

    return {
        "checked": len(results),
        "channel_entries": len(channels),
        "unique_streams": total,
        "probed_urls": len(stream_results),
        "reused_preverified_urls": len([url for url in stream_results if url in preverified]),
        "verification_complete": len(results) == len(channels) and len(stream_results) == total,
        "ok": ok,
        "failed": failed,
        "regressions": regressions,
        "recoveries": recoveries,
        "new_failures": new_failures,
        "history": str(HISTORY),
    }


if __name__ == "__main__":
    print("health.py debe invocarse desde el generador con un catálogo.")