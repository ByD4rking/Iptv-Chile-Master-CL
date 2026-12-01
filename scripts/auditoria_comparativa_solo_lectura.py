#!/usr/bin/env python3
"""Auditoría comparativa M3U de solo lectura para logos y errores de fuentes.

No descarga streams, no modifica playlists y no realiza peticiones de red.
Solo lee los archivos indicados y escribe JSON en stdout o en --output.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

SENSITIVE_QUERY_KEYS = {"jwt", "token", "access_token", "auth", "authorization", "signature", "sig", "key", "api_key", "apikey", "password", "passwd", "secret", "session", "hdnea", "auth_key", "x-amz-signature", "x-amz-security-token"}


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFKD", value or "")
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", value.casefold()).strip()


def attribute(line: str, name: str) -> str:
    match = re.search(r"(?<![\w-])" + re.escape(name) + r'="([^"]*)"', line, re.I)
    return match.group(1).strip() if match else ""


def stable_stream_identity(url: str) -> str:
    """Identidad de stream estable: ignora tokens/JWT rotativos, conserva host/ruta."""
    try:
        parts = urlsplit((url or "").strip())
        if not parts.scheme or not parts.netloc:
            return ""
        # Pluto rota JWT y parámetros de sesión en cada ejecución; el ID del
        # canal ya está en la ruta y es la identidad estable del stream.
        if "pluto.tv" in parts.netloc.casefold():
            return urlunsplit((parts.scheme.casefold(), parts.netloc.casefold(),
                               parts.path, "", ""))
        query = [
            (key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True)
            if key.casefold() not in SENSITIVE_QUERY_KEYS
        ]
        return urlunsplit((parts.scheme.casefold(), parts.netloc.casefold(),
                           parts.path, urlencode(query), ""))
    except ValueError:
        return ""


def parse_playlist(path: Path) -> dict[str, dict]:
    if not path.is_file():
        raise FileNotFoundError(path)
    lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    if not any(line.strip().startswith("#EXTM3U") for line in lines[:5]):
        raise ValueError(f"{path}: no contiene cabecera #EXTM3U")

    parsed = []
    for index, raw in enumerate(lines):
        line = raw.strip()
        if not line.startswith("#EXTINF:"):
            continue
        stream_url = next(
            (candidate.strip() for candidate in lines[index + 1:]
             if candidate.strip() and not candidate.strip().startswith("#")),
            "",
        )
        name = line.rsplit(",", 1)[-1].strip() if "," in line else ""
        tvg_name = attribute(line, "tvg-name") or name
        tvg_id = attribute(line, "tvg-id")
        channel_id = attribute(line, "channelId")
        group = attribute(line, "group-title")
        group_key = normalize(group)
        if group_key == "informativos":
            group_key = "noticieros"

        base_identity = (
            "tvg-id:" + normalize(tvg_id) if tvg_id else
            "channel-id:" + normalize(channel_id) + "|name:" + normalize(tvg_name)
            if channel_id and normalize(channel_id) not in {"-1", "0"} else
            "name:" + normalize(tvg_name)
        )
        parsed.append({
            "line": index + 1, "name": name, "tvg_name": tvg_name,
            "group": group, "group_key": group_key,
            "base_identity": base_identity,
            "stream_identity": stable_stream_identity(stream_url),
            "tvg_logo": attribute(line, "tvg-logo"),
            "logo": attribute(line, "logo"),
        })

    base_counts = Counter(row["base_identity"] for row in parsed)
    occurrences: defaultdict[str, int] = defaultdict(int)
    records: dict[str, dict] = {}
    for row in parsed:
        identity = row["base_identity"]
        if base_counts[identity] > 1:
            identity += "|group:" + row["group_key"]
        # El orden puede cambiar. Emparejar por stream evita confundir logos
        # de señales homónimas o alternativas de proveedores distintos.
        if row["stream_identity"]:
            identity += "|stream:" + row["stream_identity"]
        occurrences[identity] += 1
        key = identity if occurrences[identity] == 1 else f"{identity}#{occurrences[identity]}"
        records[key] = {
            "identity": key, "base_identity": row["base_identity"],
            "name": row["name"], "tvg_name": row["tvg_name"],
            "group": row["group"], "tvg_logo": row["tvg_logo"],
            "logo": row["logo"], "line": row["line"],
        }
    return records

def compare_playlists(before: dict[str, dict], after: dict[str, dict]) -> dict:
    old_keys, new_keys = set(before), set(after)
    exact = old_keys & new_keys
    pairs = [(key, before[key], after[key]) for key in sorted(exact)]
    matched_old, matched_new = set(exact), set(exact)

    # Fallback conservador: si cambió tvg-id, empareja por nombre visible
    # solo cuando es único en ambos snapshots. La categoría puede cambiar
    # legítimamente y no forma parte de la identidad del canal.
    def fallback_key(record: dict) -> str:
        return normalize(record.get("tvg_name") or record.get("name", ""))

    old_fallback: defaultdict[str, list[str]] = defaultdict(list)
    new_fallback: defaultdict[str, list[str]] = defaultdict(list)
    for key in old_keys - matched_old:
        fallback = fallback_key(before[key])
        if fallback:
            old_fallback[fallback].append(key)
    for key in new_keys - matched_new:
        fallback = fallback_key(after[key])
        if fallback:
            new_fallback[fallback].append(key)

    for fallback in sorted(set(old_fallback) & set(new_fallback)):
        old_matches, new_matches = old_fallback[fallback], new_fallback[fallback]
        if len(old_matches) == 1 and len(new_matches) == 1:
            old_key, new_key = old_matches[0], new_matches[0]
            pairs.append((old_key, before[old_key], after[new_key]))
            matched_old.add(old_key)
            matched_new.add(new_key)

    # Si cambió la URL del stream pero la identidad base es única, comparar
    # igualmente los logos. En homónimos/variantes múltiples no adivinar.
    old_base: defaultdict[str, list[str]] = defaultdict(list)
    new_base: defaultdict[str, list[str]] = defaultdict(list)
    for key in old_keys - matched_old:
        old_base[before[key].get("base_identity", "")].append(key)
    for key in new_keys - matched_new:
        new_base[after[key].get("base_identity", "")].append(key)
    for base in sorted(set(old_base) & set(new_base)):
        old_matches, new_matches = old_base[base], new_base[base]
        if base and len(old_matches) == 1 and len(new_matches) == 1:
            old_key, new_key = old_matches[0], new_matches[0]
            pairs.append((old_key, before[old_key], after[new_key]))
            matched_old.add(old_key)
            matched_new.add(new_key)

    changed = []
    for identity, old, new in pairs:
        logo_changes = {}
        for field in ("tvg_logo", "logo"):
            old_value, new_value = old.get(field, ""), new.get(field, "")
            if old_value != new_value:
                logo_changes[field] = {"before": old_value, "after": new_value}
        if logo_changes:
            changed.append({
                "identity": identity,
                "name_before": old.get("name", ""),
                "name_after": new.get("name", ""),
                "group_before": old.get("group", ""),
                "group_after": new.get("group", ""),
                "logo_changes": logo_changes,
            })

    added = sorted(new_keys - matched_new)
    removed = sorted(old_keys - matched_old)
    return {
        "channels_before": len(before),
        "channels_after": len(after),
        "matched": len(pairs),
        "added": len(added),
        "removed": len(removed),
        "logo_changed_channels": len(changed),
        "logo_changes": changed,
        "added_identities": added,
        "removed_identities": removed,
    }


def extract_http_status(detail: str) -> int | None:
    """Extrae solo códigos HTTP explícitos, evitando números arbitrarios de URLs."""
    message = (detail or "").strip()
    patterns = (
        r"\bHTTP(?:\s+ERROR)?\s*[:#]?\s*([1-5]\d{2})\b",
        r"\bstatus(?:\s+code)?\s*[:=]?\s*([1-5]\d{2})\b",
        r"^([1-5]\d{2})\b",
    )
    for pattern in patterns:
        match = re.search(pattern, message, re.I)
        if match:
            return int(match.group(1))
    return None


def classify_error(
    detail: str,
    observations: int = 1,
    independent_observations: int = 1,
) -> str:
    message = (detail or "").casefold()
    status = extract_http_status(detail)
    if status in {401, 403} or "forbidden" in message or "unauthorized" in message:
        return "restriccion_acceso"
    if status in {404, 410}:
        return "permanente_confirmado" if independent_observations >= 2 else "permanente_candidato"
    if status == 429 or (status is not None and 500 <= status <= 599):
        return "transitorio"
    if re.search(r"timeout|timed out|ssl|tls|connection reset|temporar|dns|name resolution", message):
        return "transitorio"
    if any(token in message for token in ("#extm3u", "html", "content-type", "formato", "respuesta vacía", "respuesta vacia")):
        return "respuesta_invalida"
    return "sin_verificar"


def redact_sensitive_values(value: str) -> str:
    url_pattern = re.compile(r"https?://[^\s\"'<>]+", re.I)

    def redact_url(match: re.Match[str]) -> str:
        raw_url = match.group(0)
        try:
            parts = urlsplit(raw_url)
            query = [
                (key, "***" if key.casefold() in SENSITIVE_QUERY_KEYS else val)
                for key, val in parse_qsl(parts.query, keep_blank_values=True)
            ]
            return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))
        except ValueError:
            return "[URL omitida por formato inválido]"

    return url_pattern.sub(redact_url, value)


def redact_report_values(value):
    """Redacta URLs sensibles en todos los campos textuales del informe."""
    if isinstance(value, str):
        return redact_sensitive_values(value)
    if isinstance(value, list):
        return [redact_report_values(item) for item in value]
    if isinstance(value, dict):
        return {key: redact_report_values(item) for key, item in value.items()}
    return value


def redact_report_values(value):
    """Redacta URLs sensibles en todos los campos textuales del informe."""
    if isinstance(value, str):
        return redact_sensitive_values(value)
    if isinstance(value, list):
        return [redact_report_values(item) for item in value]
    if isinstance(value, dict):
        return {key: redact_report_values(item) for key, item in value.items()}
    return value



def protected_logo_changes(comparison: dict) -> list[dict]:
    """Devuelve cambios que reemplazan o eliminan un logo previamente existente."""
    protected = []
    for channel in comparison.get("logo_changes", []):
        for field, values in channel.get("logo_changes", {}).items():
            before = str(values.get("before", "")).strip()
            after = str(values.get("after", "")).strip()
            if before and before != after:
                protected.append({
                    "identity": channel.get("identity", ""),
                    "name": channel.get("name_before", ""),
                    "field": field,
                    "before": before,
                    "after": after,
                })
    return protected


def classify_source_report(report: dict) -> list[dict]:
    rows = []
    for item in report.get("errors", []):
        detail = str(item.get("error", item.get("detail", "")))
        observations = item.get("observations", item.get("attempts", 1))
        try:
            observations = max(1, int(observations))
        except (TypeError, ValueError):
            observations = 1

        # Reintentos de una misma ejecución no cuentan como evidencia independiente.
        independent = item.get("independent_observations")
        run_ids = item.get("observation_run_ids", [])
        if isinstance(run_ids, list):
            independent_count = len({str(value) for value in run_ids if value is not None})
        else:
            try:
                independent_count = max(1, int(independent or 1))
            except (TypeError, ValueError):
                independent_count = 1

        rows.append({
            "source": redact_sensitive_values(str(item.get("source", "desconocida"))),
            "classification": classify_error(detail, observations, independent_count),
            "observations": observations,
            "independent_observations": independent_count,
            "detail": redact_sensitive_values(detail),
        })
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", type=Path, required=True, help="Playlist anterior")
    parser.add_argument("--after", type=Path, required=True, help="Playlist posterior")
    parser.add_argument("--source-report", type=Path, help="JSON opcional de auditoría de fuentes")
    parser.add_argument("--output", type=Path, help="Ruta opcional del informe JSON")
    parser.add_argument(
        "--fail-on-existing-logo-change",
        action="store_true",
        help="Devuelve código 2 si un logo no vacío fue reemplazado o eliminado",
    )
    args = parser.parse_args()

    try:
        comparison = compare_playlists(parse_playlist(args.before), parse_playlist(args.after))
        source_errors = []
        if args.source_report:
            data = json.loads(args.source_report.read_text(encoding="utf-8-sig"))
            source_errors = classify_source_report(data)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))

    existing_logo_changes = protected_logo_changes(comparison)
    report = {
        "mode": "read_only",
        "playlist_comparison": comparison,
        "existing_logo_changes": existing_logo_changes,
        "source_errors": source_errors,
        "policy": [
            "No modifica playlists ni archivos de configuración.",
            "No realiza peticiones de red ni valida la reproducción de streams.",
            "Un 404/410 aislado es candidato; requiere al menos dos observaciones para confirmarse.",
            "No autoriza reemplazar logos ni retirar canales.",
        ],
    }
    report = redact_report_values(report)
    rendered = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    if args.fail_on_existing_logo_change and existing_logo_changes:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
