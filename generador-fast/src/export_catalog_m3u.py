#!/usr/bin/env python3
"""Export catalog-only M3U indexes using official channel pages, not fake HLS feeds."""
import json, re
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "catalogs" / "catalog.json"
OUT = ROOT / "output" / "catalogos"

def slug(value):
    value = re.sub(r"[^A-Za-z0-9_-]+", "_", str(value).strip()).strip("_")
    return value.upper() or "OTHER"

def clean(value):
    return re.sub(r'[\r\n"]+', " ", str(value or "")).strip()

def render(rows, label):
    lines = ["#EXTM3U", f"# FAST CATALOG INDEX — {label}",
             "# NOTA: los enlaces son páginas/fuentes oficiales, no feeds HLS garantizados."]
    for row in sorted(rows, key=lambda x: clean(x.get("name")).casefold()):
        url = row.get("public_page_url") or row.get("source_url")
        if not url:
            continue
        name = clean(row.get("name"))
        provider = clean(row.get("provider"))
        ident = clean(row.get("provider_channel_id"))
        countries = ",".join(row.get("countries", []))
        langs = ",".join(row.get("languages", []))
        status = clean(row.get("catalog_status", "catalog_only"))
        lines.extend([
            f'#EXTINF:-1 tvg-id="{ident}" tvg-name="{name}" group-title="{provider}",{name}',
            f"#EXTGRP:{provider} | {countries} | {langs} | {status}",
            url
        ])
    return "\n".join(lines) + "\n"

def main():
    data = json.loads(CATALOG.read_text(encoding="utf-8"))
    rows = data["records"]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "ALL.m3u").write_text(render(rows, "ALL"), encoding="utf-8")
    platforms = {}
    for row in rows:
        platforms.setdefault(row.get("provider", "other"), []).append(row)
        for partner in row.get("distribution_partners", []):
            platforms.setdefault(partner, []).append(row)
    root = OUT / "PLATAFORMAS"
    root.mkdir(parents=True, exist_ok=True)
    for platform, items in platforms.items():
        filename = "PLEX.m3u" if platform.casefold() == "plex" else (
            "SAMSUNG.m3u" if platform.casefold() in {"samsung", "samsung tv plus"}
            else slug(platform) + ".m3u"
        )
        (root / filename).write_text(render(items, platform), encoding="utf-8")
    print(f"FAST catalog M3U: ALL={len(rows)} records; {len(platforms)} platform/provider indexes.")

if __name__ == "__main__":
    main()
