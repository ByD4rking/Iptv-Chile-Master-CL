#!/usr/bin/env python3
"""Export FAST catalog index M3U files; entries point to official info pages, not HLS feeds."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "catalogs" / "catalog.json"
OUT = ROOT / "output" / "catalogos"

ALIASES = {
    "samsung_tv_plus": "SAMSUNG",
    "samsung tv plus": "SAMSUNG",
    "plex": "PLEX",
}


def slug(value):
    value = re.sub(r"[^A-Za-z0-9_-]+", "_", str(value).strip()).strip("_")
    return value.upper() or "OTHER"


def clean(value):
    return re.sub(r'[\r\n"]+', " ", str(value or "")).strip()


def render(rows, label):
    lines = [
        "#EXTM3U",
        f"# FAST CATALOG INDEX — {label}",
        "# NOTA: los enlaces son páginas/fuentes oficiales, no feeds HLS garantizados.",
    ]
    ordered = sorted(rows, key=lambda x: clean(x.get("name")).casefold())
    seen = set()
    for row in ordered:
        url = row.get("public_page_url") or row.get("source_url")
        if not isinstance(url, str) or not url.startswith(("https://", "http://")):
            continue
        name = clean(row.get("name"))
        provider = clean(row.get("provider"))
        ident = clean(row.get("provider_channel_id"))
        key = (provider.casefold(), ident.casefold() or name.casefold())
        if key in seen:
            continue
        seen.add(key)
        countries = ",".join(c for c in row.get("countries", []) if isinstance(c, str))
        langs = ",".join(c for c in row.get("languages", []) if isinstance(c, str))
        status = clean(row.get("catalog_status", "catalog_only"))
        lines.extend([
            f'#EXTINF:-1 tvg-id="{ident}" tvg-name="{name}" group-title="{provider}",{name}',
            f"#EXTGRP:{provider} | {countries} | {langs} | {status}",
            url,
        ])
    return "\n".join(lines) + "\n"


def platform_filename(value):
    key = str(value or "other").strip().casefold()
    # Todas las variantes regionales de Samsung TV Plus pertenecen al mismo
    # inventario de plataforma; el territorio queda indicado en #EXTGRP.
    if key.startswith("samsung tv plus") or key.startswith("samsung_tv_plus"):
        return "SAMSUNG"
    return ALIASES.get(key, slug(value))


def main():
    data = json.loads(CATALOG.read_text(encoding="utf-8"))
    rows = data["records"]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "ALL.m3u").write_text(render(rows, "ALL"), encoding="utf-8")

    platforms = {}
    for row in rows:
        provider = row.get("provider", "other")
        platforms.setdefault(platform_filename(provider), []).append(row)
        for partner in row.get("distribution_partners", []):
            platforms.setdefault(platform_filename(partner), []).append(row)

    root = OUT / "PLATAFORMAS"
    root.mkdir(parents=True, exist_ok=True)
    # Evita que archivos M3U heredados de exportadores anteriores sobrevivan
    # al nuevo inventario y creen plataformas duplicadas o desactualizadas.
    for stale in root.glob("*.m3u"):
        stale.unlink()
    for filename, items in sorted(platforms.items()):
        (root / f"{filename}.m3u").write_text(render(items, filename), encoding="utf-8")

    print(f"FAST catalog M3U: ALL={len(rows)} records; {len(platforms)} platform/provider indexes.")


if __name__ == "__main__":
    main()
