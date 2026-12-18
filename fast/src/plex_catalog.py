#!/usr/bin/env python3
"""Importador de metadatos del catálogo FAST oficial de Plex.

Consume un archivo JSON exportado por Plex (el feed de partner requiere su API key).
No intenta resolver páginas de reproducción ni extraer sesiones/streams protegidos.
"""
from __future__ import annotations

import argparse
import json
import os
import tempfile
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "catalogs" / "plex" / "channels.json"


def https_url(value: object) -> str:
    if not isinstance(value, str):
        return ""
    parsed = urlparse(value)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        return ""
    return value


def localized_title(titles: object, country: str) -> str:
    if not isinstance(titles, list):
        return ""
    for item in titles:
        if isinstance(item, dict) and str(item.get("country", "")).upper() == country:
            title = item.get("title")
            if isinstance(title, str) and title.strip():
                return title.strip()
    for item in titles:
        if isinstance(item, dict):
            title = item.get("title")
            if isinstance(title, str) and title.strip():
                return title.strip()
    return ""


def normalize_catalog(document: object, country: str | None = None) -> list[dict]:
    """Convert Plex FAST catalog metadata, optionally scoped to one country."""
    country = country.upper() if country else None
    if country and (len(country) != 2 or not country.isalpha()):
        raise ValueError("El país debe ser un código ISO 3166-1 alfa-2, por ejemplo CL o US.")
    if not isinstance(document, dict) or not isinstance(document.get("channel"), list):
        raise ValueError("El documento no cumple el esquema FAST de Plex: falta channel[]")
    normalized = []
    seen = set()
    for channel in document["channel"]:
        if not isinstance(channel, dict):
            continue
        channel_id = channel.get("id")
        if not isinstance(channel_id, str) or not channel_id.strip() or channel_id in seen:
            continue
        countries = channel.get("countries", [])
        if not isinstance(countries, list):
            countries = []
        country_codes = sorted({code.upper() for code in countries if isinstance(code, str) and len(code) == 2})
        if country and country not in country_codes:
            continue
        genres = channel.get("genre", channel.get("genres", []))
        if not isinstance(genres, list):
            genres = []
        images = channel.get("images", [])
        logos = []
        if isinstance(images, list):
            for image in images:
                if isinstance(image, dict) and image.get("type") == "clearLogo":
                    logo = https_url(image.get("url"))
                    if logo:
                        logos.append(logo)
        page_url = https_url(channel.get("url"))
        seen.add(channel_id)
        normalized.append({
            "provider": "plex",
            "provider_channel_id": channel_id,
            "name": localized_title(channel.get("titles"), country or "US") or channel_id,
            "countries": country_codes,
            "genres": sorted({str(genre).strip() for genre in genres if isinstance(genre, str) and genre.strip()}),
            "logo": logos[0] if logos else "",
            "public_page_url": page_url,
            "playback_url": "",
            "playback_status": "not_exposed_by_catalog",
            "source_type": "official_partner_fast_catalog",
        })
    return normalized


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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="JSON FAST catalog export supplied by Plex")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--country", help="Filtrar por país ISO alfa-2 y usar su título localizado (ej.: CL, US, GB).")
    args = parser.parse_args()
    document = json.loads(args.input.read_text(encoding="utf-8"))
    country = args.country.upper() if args.country else None
    channels = normalize_catalog(document, country=country)
    if not channels:
        raise SystemExit("El catálogo no contiene canales válidos; no se modifica la salida.")
    payload = {"provider": "plex", "catalog_type": "metadata_only", "country": country or "ALL", "channel_count": len(channels), "channels": channels}
    atomic_write(args.output, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    print(f"Plex FAST: {len(channels)} canales indexados (metadatos; sin URL de reproducción exportable).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
