#!/usr/bin/env python3
"""Export playback-only FAST M3U files from verified, authorized HLS sources.

Descriptive discovery records belong in JSON/CSV catalogs, never in IPTV M3U.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "sources"
OUT = ROOT / "output" / "playlists"
ALLOWED = {"public_official", "partner_authorized", "redistribution_permitted"}
SAFE_ID = re.compile(r"^[a-z0-9_-]+$")


def clean(value):
    return re.sub(r'[\r\n"]+', " ", str(value or "")).strip()


def render(rows, label):
    lines = ["#EXTM3U", f"# FAST PLAYBACK — {label}",
             "# Solo señales HLS verificadas y con autorización documentada."]
    seen = set()
    for row in sorted(rows, key=lambda x: clean(x.get("name")).casefold()):
        url = row.get("url")
        if not isinstance(url, str) or not url.startswith("https://") or not url.lower().split("?", 1)[0].endswith(".m3u8"):
            continue
        if row.get("status") != "verified" or row.get("authorization") not in ALLOWED:
            continue
        key = (clean(row.get("tvg_id")), url)
        if key in seen:
            continue
        seen.add(key)
        name = clean(row.get("name"))
        tvg_id = clean(row.get("tvg_id"))
        logo = clean(row.get("logo"))
        group = clean(row.get("group_title") or label)
        attrs = f'tvg-id="{tvg_id}" tvg-name="{name}"'
        if logo.startswith("https://"):
            attrs += f' tvg-logo="{logo}"'
        lines.extend([f"#EXTINF:-1 {attrs} group-title=\"{group}\",{name}", url])
    return "\n".join(lines) + "\n"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    grouped = {}
    for folder in sorted(SOURCES.iterdir()) if SOURCES.exists() else []:
        if not folder.is_dir() or not SAFE_ID.fullmatch(folder.name):
            continue
        file = folder / "channels.json"
        if not file.is_file():
            continue
        rows = json.loads(file.read_text(encoding="utf-8"))
        if not isinstance(rows, list):
            raise ValueError(f"Invalid channels file: {file}")
        for row in rows:
            if not isinstance(row, dict):
                continue
            if row.get("status") != "verified" or row.get("authorization") not in ALLOWED:
                continue
            grouped.setdefault(folder.name.upper(), []).append(row)

    all_rows = [row for rows in grouped.values() for row in rows]
    (OUT / "ALL.m3u").write_text(render(all_rows, "ALL"), encoding="utf-8")
    platform_dir = OUT / "PLATAFORMAS"
    platform_dir.mkdir(parents=True, exist_ok=True)
    for stale in platform_dir.glob("*.m3u"):
        stale.unlink()
    for platform, rows in sorted(grouped.items()):
        (platform_dir / f"{platform}.m3u").write_text(render(rows, platform), encoding="utf-8")
    total = sum(len(rows) for rows in grouped.values())
    print(f"FAST playback M3U: {total} verified/authorized channel entries across {len(grouped)} platforms.")
    if total == 0:
        print("No hay feeds autorizados: se generan M3U válidas vacías; el inventario descriptivo está en output/catalogos/.")


if __name__ == "__main__":
    main()
