#!/usr/bin/env python3
"""Build descriptive FAST catalogs partitioned by platform and country.

These JSON catalogs preserve discovery metadata only. They are NOT playback
playlists; only catalog_export.py may project verified, authorized HLS feeds.
"""
import json
import re
import tempfile
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MASTER = ROOT / "catalogs" / "catalog.json"
OUT = ROOT / "catalogs" / "platforms"
SAFE = re.compile(r"^[a-z0-9_-]+$")
COUNTRY = re.compile(r"^[A-Z]{2}$")


def write(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def build(master: Path = MASTER, output: Path = OUT) -> dict:
    data = json.loads(master.read_text(encoding="utf-8"))
    records = data.get("records")
    if data.get("schema_version") != 1 or not isinstance(records, list):
        raise ValueError("Invalid FAST master catalog")
    platforms = {}
    countries = {}
    for row in records:
        if not isinstance(row, dict):
            continue
        provider = row.get("provider")
        if not isinstance(provider, str) or not SAFE.fullmatch(provider):
            raise ValueError(f"Invalid provider id: {provider!r}")
        platforms.setdefault(provider, []).append(row)
        codes = row.get("countries", [])
        if not isinstance(codes, list):
            continue
        for code in set(c for c in codes if isinstance(c, str) and COUNTRY.fullmatch(c)):
            countries.setdefault(code, []).append(row)

    output.mkdir(parents=True, exist_ok=True)
    platform_index = []
    for provider, rows in sorted(platforms.items()):
        rows.sort(key=lambda r: (str(r.get("name", "")).casefold(), str(r.get("provider_channel_id", ""))))
        write(output / "by-platform" / f"{provider}.json", {
            "schema_version": 1, "provider": provider, "record_count": len(rows), "records": rows
        })
        platform_index.append({"id": provider, "record_count": len(rows),
                               "countries": sorted({c for r in rows for c in r.get("countries", []) if isinstance(c, str) and COUNTRY.fullmatch(c)}),
                               "catalog": f"by-platform/{provider}.json"})
    country_index = []
    for code, rows in sorted(countries.items()):
        rows.sort(key=lambda r: (str(r.get("provider", "")), str(r.get("name", "")).casefold()))
        write(output / "by-country" / f"{code}.json", {
            "schema_version": 1, "country": code, "record_count": len(rows), "records": rows
        })
        country_index.append({"code": code, "record_count": len(rows), "catalog": f"by-country/{code}.json"})
    index = {
        "schema_version": 1,
        "source": "../catalog.json",
        "total_records": len(records),
        "platform_count": len(platforms),
        "country_count": len(countries),
        "platforms": platform_index,
        "countries": country_index,
        "note": "Descriptive catalog partitions only. A record here does not imply a public HLS feed, availability in Chile, or redistribution permission."
    }
    write(output / "index.json", index)
    return index


if __name__ == "__main__":
    result = build()
    print(f"FAST catalogs: {result['total_records']} records, {result['platform_count']} platforms, {result['country_count']} country catalogs.")
