#!/usr/bin/env python3
"""Base maestra FAST: importación segura, normalización y conservación de fuentes."""
from __future__ import annotations

import argparse
import json
import re
import tempfile
import os
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlparse

ROOT = Path(__file__).resolve().parents[1]
DATABASE = ROOT / "catalogs" / "catalog.json"
SAFE_ID = re.compile(r"^[a-z0-9_-]+$")
SENSITIVE_QUERY_KEYS = {"token", "access_token", "auth", "authorization", "key", "api_key", "apikey", "session", "signature", "sig", "jwt", "expires"}
ALLOWED_AUTHORIZATION = {"public_official", "partner_authorized", "redistribution_permitted"}
SOURCE_STATUSES = {"candidate", "verified", "inactive"}


def now_utc() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def safe_https_url(value: object, *, hls: bool = False) -> str:
    if not isinstance(value, str) or not value.strip():
        return ""
    parsed = urlparse(value.strip())
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        return ""
    if hls and not parsed.path.lower().endswith(".m3u8"):
        return ""
    if any(key.lower() in SENSITIVE_QUERY_KEYS for key, _ in parse_qsl(parsed.query, keep_blank_values=True)):
        return ""
    return value.strip()


def normalize_channel(provider: str, source_url: str, source_type: str, raw: object) -> dict | None:
    if not isinstance(raw, dict):
        return None
    channel_id = raw.get("id")
    name = raw.get("name")
    if not isinstance(channel_id, str) or not channel_id.strip():
        return None
    if not isinstance(name, str) or not name.strip():
        return None
    countries = raw.get("countries", [])
    if not isinstance(countries, list):
        countries = []
    countries = sorted({c.upper() for c in countries if isinstance(c, str) and re.fullmatch(r"[A-Za-z]{2}", c)})
    languages = raw.get("languages", [])
    genres = raw.get("genres", [])
    if not isinstance(languages, list):
        languages = []
    if not isinstance(genres, list):
        genres = []
    playback = []
    seen_playback_urls = set()
    raw_sources = raw.get("playback_sources", [])
    if isinstance(raw_sources, list):
        for item in raw_sources:
            if not isinstance(item, dict):
                continue
            url = safe_https_url(item.get("url"), hls=True)
            provenance = safe_https_url(item.get("source_url")) or source_url
            authorization = item.get("authorization", "unknown")
            if not url or url in seen_playback_urls or not provenance or authorization not in {
                "unknown", "public_official", "partner_authorized", "redistribution_permitted"
            }:
                continue
            seen_playback_urls.add(url)
            playback.append({
                "url": url,
                "format": "hls",
                "status": item.get("status") if item.get("status") in {"candidate", "verified", "inactive"} else "candidate",
                "authorization": authorization,
                "source_url": provenance,
                "checked_at": item.get("checked_at") if isinstance(item.get("checked_at"), str) else None
            })
    logo = safe_https_url(raw.get("logo_url"))
    page = safe_https_url(raw.get("public_page_url"))
    return {
        "provider": provider,
        "provider_channel_id": channel_id.strip(),
        "name": name.strip(),
        "countries": countries,
        "languages": sorted({x.strip() for x in languages if isinstance(x, str) and x.strip()}),
        "genres": sorted({x.strip() for x in genres if isinstance(x, str) and x.strip()}),
        "logo_url": logo,
        "public_page_url": page,
        "playback_sources": playback,
        "source_type": source_type,
        "source_url": source_url,
        "first_seen": now_utc(),
        "last_seen": now_utc()
    }


def load_database(path: Path = DATABASE) -> dict:
    if not path.exists():
        return {"schema_version": 1, "updated_at": None, "records": []}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema_version") != 1 or not isinstance(data.get("records"), list):
        raise ValueError("Base FAST inválida: se esperaba schema_version=1 y records[]")
    return data


def merge_records(existing: dict, incoming: dict) -> dict:
    merged = dict(existing)
    merged["name"] = incoming["name"] or merged.get("name", "")
    for field in ("countries", "languages", "genres"):
        merged[field] = sorted(set(merged.get(field, [])) | set(incoming.get(field, [])))
    for field in ("logo_url", "public_page_url"):
        if incoming.get(field):
            merged[field] = incoming[field]
    sources = {item["url"]: item for item in merged.get("playback_sources", []) if isinstance(item, dict) and item.get("url")}
    for item in incoming.get("playback_sources", []):
        previous = sources.get(item["url"])
        if previous:
            # Never downgrade a verified source or an explicit authorization state.
            if previous.get("status") == "verified":
                item = {**previous, **{k: v for k, v in item.items() if v not in (None, "", "candidate", "unknown")}, "status": "verified"}
            elif previous.get("authorization") in {"public_official", "partner_authorized", "redistribution_permitted"} and item.get("authorization") == "unknown":
                item = {**item, "authorization": previous["authorization"]}
        sources[item["url"]] = item
    merged["playback_sources"] = list(sources.values())
    merged["source_type"] = incoming["source_type"]
    merged["source_url"] = incoming["source_url"]
    merged["last_seen"] = incoming["last_seen"]
    return merged


def import_document(document: object, path: Path = DATABASE) -> int:
    if not isinstance(document, dict):
        raise ValueError("El documento de importación debe ser un objeto JSON")
    provider = document.get("provider")
    if not isinstance(provider, str) or not SAFE_ID.fullmatch(provider):
        raise ValueError("provider debe ser un ID seguro en minúsculas")
    source_url = safe_https_url(document.get("source_url"))
    source_type = document.get("source_type")
    channels = document.get("channels")
    if not source_url or not isinstance(source_type, str) or not source_type.strip() or not isinstance(channels, list):
        raise ValueError("Se requieren source_url HTTPS, source_type y channels[]")
    db = load_database(path)
    index = {(r["provider"], r["provider_channel_id"]): i for i, r in enumerate(db["records"])}
    accepted = 0
    for raw in channels:
        record = normalize_channel(provider, source_url, source_type.strip(), raw)
        if record is None:
            continue
        key = (provider, record["provider_channel_id"])
        if key in index:
            i = index[key]
            db["records"][i] = merge_records(db["records"][i], record)
        else:
            index[key] = len(db["records"])
            db["records"].append(record)
        accepted += 1
    if accepted:
        db["records"].sort(key=lambda r: (r["provider"], r["name"].casefold(), r["provider_channel_id"]))
        db["updated_at"] = now_utc()
        atomic_write(path, json.dumps(db, ensure_ascii=False, indent=2) + "\n")
    return accepted


def atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def check_database(path: Path = DATABASE) -> tuple[int, list[str]]:
    db = load_database(path)
    errors = []
    seen = set()
    for i, record in enumerate(db["records"], start=1):
        key = (record.get("provider"), record.get("provider_channel_id"))
        if key in seen:
            errors.append(f"registro {i}: clave proveedor/id duplicada")
        seen.add(key)
        if not SAFE_ID.fullmatch(str(key[0] or "")):
            errors.append(f"registro {i}: proveedor inválido")
        if not record.get("name") or not isinstance(record.get("countries"), list):
            errors.append(f"registro {i}: metadatos obligatorios ausentes")
        playback_sources = record.get("playback_sources", [])
        if not isinstance(playback_sources, list):
            errors.append(f"registro {i}: playback_sources debe ser una lista")
            continue
        seen_urls = set()
        for source in playback_sources:
            if not isinstance(source, dict):
                errors.append(f"registro {i}: fuente playback inválida")
                continue
            url = source.get("url")
            if not safe_https_url(url, hls=True):
                errors.append(f"registro {i}: fuente HLS no segura")
            elif url in seen_urls:
                errors.append(f"registro {i}: URL HLS duplicada")
            seen_urls.add(url)
            if source.get("format") != "hls":
                errors.append(f"registro {i}: formato de playback debe ser hls")
            if source.get("status") not in SOURCE_STATUSES:
                errors.append(f"registro {i}: estado de playback inválido")
            authorization = source.get("authorization")
            if authorization not in ALLOWED_AUTHORIZATION | {"unknown"}:
                errors.append(f"registro {i}: autorización de playback inválida")
            if source.get("status") == "verified" and authorization not in ALLOWED_AUTHORIZATION:
                errors.append(f"registro {i}: fuente verified sin autorización documentada")
            if not safe_https_url(source.get("source_url")):
                errors.append(f"registro {i}: procedencia no válida")
    return len(db["records"]), errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    imp = sub.add_parser("import", help="importar un catálogo JSON documentado")
    imp.add_argument("input", type=Path)
    imp.add_argument("--database", type=Path, default=DATABASE)
    check = sub.add_parser("check", help="validar la base FAST")
    check.add_argument("--database", type=Path, default=DATABASE)
    args = parser.parse_args()
    if args.command == "import":
        count = import_document(json.loads(args.input.read_text(encoding="utf-8")), args.database)
        print(f"FAST: {count} registros importados/actualizados.")
        return 0 if count else 1
    count, errors = check_database(args.database)
    for error in errors:
        print("ERROR:", error)
    print(f"FAST: {count} registros; {len(errors)} errores.")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
