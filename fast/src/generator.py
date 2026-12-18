#!/usr/bin/env python3
"""Generador FAST aislado: consume catálogos JSON verificados y emite M3U."""
from __future__ import annotations

import argparse
import json
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "sources"
OUTPUT = ROOT / "output"
PROVIDERS_FILE = ROOT / "config" / "providers.json"
SAFE_ID = re.compile(r"^[a-z0-9_-]+$")


def load_providers() -> list[dict]:
    data = json.loads(PROVIDERS_FILE.read_text(encoding="utf-8"))
    providers = data.get("providers", [])
    if not isinstance(providers, list):
        raise ValueError("providers debe ser una lista")
    return [p for p in providers if p.get("enabled") is True]


def valid_https(value: str) -> bool:
    parsed = urlparse(value or "")
    return parsed.scheme == "https" and bool(parsed.netloc)


def valid_hls_url(value: str) -> bool:
    if not valid_https(value):
        return False
    return ".m3u8" in urlparse(value).path.lower()


def clean_attr(value: str) -> str:
    return str(value or "").replace('"', "'").replace("\\r", " ").replace("\\n", " ").strip()


def load_catalog(provider_id: str) -> list[dict]:
    if not SAFE_ID.fullmatch(provider_id):
        raise ValueError(f"ID de proveedor no válido: {provider_id}")
    path = SOURCES / provider_id / "channels.json"
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"{path}: el catálogo debe ser un arreglo JSON")
    valid = []
    seen = set()
    for item in data:
        if not isinstance(item, dict):
            continue
        name = clean_attr(item.get("name"))
        url = str(item.get("url") or "").strip()
        if not name or not valid_hls_url(url):
            continue
        logo = str(item.get("logo") or "").strip()
        if logo and not valid_https(logo):
            logo = ""
        key = url.split("#", 1)[0]
        if key in seen:
            continue
        seen.add(key)
        valid.append({
            "name": name,
            "url": url,
            "logo": logo,
            "group_title": clean_attr(item.get("group_title") or "FAST"),
            "language": clean_attr(item.get("language") or ""),
            "region": clean_attr(item.get("region") or ""),
            "tvg_id": clean_attr(item.get("tvg_id") or "")
        })
    return valid


def render_m3u(channels: list[dict]) -> str:
    lines = ["#EXTM3U"]
    for channel in channels:
        attrs = [f'tvg-name="{channel["name"]}"']
        if channel["tvg_id"]:
            attrs.append(f'tvg-id="{channel["tvg_id"]}"')
        if channel["logo"]:
            attrs.append(f'tvg-logo="{channel["logo"]}"')
        attrs.append(f'group-title="{channel["group_title"]}"')
        lines.append("#EXTINF:-1 " + " ".join(attrs) + "," + channel["name"])
        lines.append(channel["url"])
    return "\n".join(lines) + "\n"


def atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def run(check_only: bool = False) -> int:
    providers = load_providers()
    all_channels = []
    provider_results = []
    for provider in providers:
        provider_id = provider.get("id", "")
        channels = load_catalog(provider_id)
        provider_results.append((provider_id, channels))
        all_channels.extend(channels)

    if check_only:
        print(f"FAST: configuración y catálogos válidos; {len(providers)} proveedores habilitados, {len(all_channels)} canales válidos.")
        return 0

    # Fail closed: nunca sobrescribir salidas existentes con una lista vacía.
    if not all_channels:
        print("FAST: no hay canales válidos; se conservan intactas las listas existentes.")
        return 0

    for provider_id, channels in provider_results:
        if channels:
            atomic_write(OUTPUT / f"{provider_id}.m3u", render_m3u(channels))
    atomic_write(OUTPUT / "fast_all.m3u", render_m3u(all_channels))
    print(f"FAST: publicadas {len(all_channels)} entradas válidas.")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="validar sin escribir listas")
    args = parser.parse_args()
    raise SystemExit(run(check_only=args.check))
