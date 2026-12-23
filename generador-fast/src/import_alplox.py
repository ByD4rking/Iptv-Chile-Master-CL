#!/usr/bin/env python3
"""Importa candidatos HLS públicos de Alplox/json-teles a la base FAST.

La fuente se usa solo para descubrimiento. Cada HLS queda candidate/unknown y
nunca se publica en M3U hasta verificar acceso y autorización por separado.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import catalog_db  # noqa: E402

SOURCE_URL = "https://raw.githubusercontent.com/Alplox/json-teles/refs/heads/main/countries/cl.json"
SOURCE_PAGE = "https://github.com/Alplox/json-teles"
PROVIDER = "alplox_json_teles"
MAX_BYTES = 8 * 1024 * 1024
USER_AGENT = "IPTV-FAST-Discovery/1.0"


def fetch_payload() -> dict:
    request = urllib.request.Request(SOURCE_URL, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=30) as response:
        final = urlparse(response.geturl())
        if response.status != 200 or final.scheme != "https" or final.hostname != "raw.githubusercontent.com":
            raise ValueError("La descarga no terminó en el host HTTPS esperado")
        if not final.path.startswith("/Alplox/json-teles/"):
            raise ValueError("La redirección salió del repositorio esperado")
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("El catálogo supera el límite de tamaño permitido")
    payload = json.loads(raw.decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("El catálogo remoto no es un objeto JSON")
    return payload


def to_import_document(payload: object) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("El catálogo debe ser un objeto JSON")
    country = payload.get("country")
    channels = payload.get("channels")
    if not isinstance(country, str) or len(country) != 2 or not country.isalpha():
        raise ValueError("Código de país ausente o inválido")
    if not isinstance(channels, list):
        raise ValueError("El catálogo no contiene channels[]")

    mapped = []
    for raw in channels:
        if not isinstance(raw, dict):
            continue
        signals = raw.get("signals", [])
        playback = []
        if isinstance(signals, list):
            for signal in signals:
                if isinstance(signal, dict) and signal.get("type") == "m3u8":
                    playback.append({
                        "url": signal.get("url"),
                        "status": "candidate",
                        "authorization": "unknown",
                        "source_url": SOURCE_URL,
                    })
        category = raw.get("category")
        genres = [category] if isinstance(category, str) and category.strip() else []
        mapped.append({
            "id": raw.get("id"),
            "name": raw.get("name"),
            "countries": [country.upper()],
            "languages": [],
            "genres": genres,
            "logo_url": raw.get("logo"),
            "public_page_url": raw.get("website"),
            "playback_sources": playback,
        })
    return {
        "provider": PROVIDER,
        "source_url": SOURCE_URL,
        "source_type": "community_directory",
        "channels": mapped,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=catalog_db.DATABASE)
    parser.add_argument("--input", type=Path, help="JSON local para pruebas; omite la descarga remota")
    args = parser.parse_args()
    try:
        payload = json.loads(args.input.read_text(encoding="utf-8")) if args.input else fetch_payload()
        document = to_import_document(payload)
        count = catalog_db.import_document(document, args.database)
    except (OSError, UnicodeError, json.JSONDecodeError, urllib.error.URLError, TimeoutError, ValueError) as exc:
        print(f"FAST Alplox: importación detenida: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    candidates = sum(len(channel["playback_sources"]) for channel in document["channels"])
    print(f"FAST Alplox: {count} canales descubiertos; {candidates} URLs HLS candidatas. Ninguna se marca como autorizada o verificada.")
    return 0 if count else 1


if __name__ == "__main__":
    raise SystemExit(main())
