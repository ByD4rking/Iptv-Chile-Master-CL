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

    # Inventario ALL legible y archivos independientes por plataforma.
    # Son catálogos descriptivos: nunca se usan páginas web como URLs de TV.
    import csv
    import io
    public_root = ROOT / "output" / "catalogos"
    public_root.mkdir(parents=True, exist_ok=True)
    aliases = {"plex": "PLEX", "samsung": "SAMSUNG"}
    fields = ["platform", "provider_channel_id", "name", "countries", "languages", "genres", "catalog_status", "availability_status", "public_page_url", "source_url", "distribution_partners", "playback_sources", "availability_note"]
    def export_csv(path: Path, rows: list[dict], provider: str = "") -> None:
        buffer = io.StringIO(newline="")
        writer = csv.DictWriter(buffer, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            clean = dict(row)
            clean["platform"] = provider or row.get("provider", "")
            for key in ("countries", "languages", "genres", "distribution_partners", "playback_sources"):
                clean[key] = json.dumps(clean.get(key, []), ensure_ascii=False)
            writer.writerow(clean)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(buffer.getvalue(), encoding="utf-8-sig", newline="")
    all_rows = sorted(records, key=lambda r: (str(r.get("provider", "")), str(r.get("name", "")).casefold()))
    write(public_root / "ALL.json", {"schema_version": 1, "total_records": len(all_rows), "platform_count": len(platforms), "note": index["note"], "records": all_rows})
    export_csv(public_root / "ALL.csv", all_rows)
    platform_root = public_root / "PLATAFORMAS"
    platform_root.mkdir(parents=True, exist_ok=True)
    provider_config = json.loads((ROOT / "config" / "providers.json").read_text(encoding="utf-8")).get("providers", [])
    for provider, rows in sorted(platforms.items()):
        label = aliases.get(provider, provider.upper())
        provider_name = next((p.get("name", provider) for p in provider_config if p.get("id") == provider), provider)
        payload = {"schema_version": 1, "platform": provider, "platform_name": provider_name, "record_count": len(rows), "note": "Catálogo descriptivo. No implica feed HLS público, disponibilidad en Chile ni permiso de redistribución.", "records": rows}
        write(platform_root / f"{label}.json", payload)
        export_csv(platform_root / f"{label}.csv", rows, provider)
    # M3U de inventario: usa páginas públicas oficiales como destinos web.
    # No son feeds de vídeo; las señales reproducibles siguen saliendo solo del generador validado.
    def m3u_text(rows: list[dict]) -> str:
        lines = ["#EXTM3U"]
        for row in rows:
            page = row.get("public_page_url") or row.get("source_url") or ""
            if not isinstance(page, str) or not page.startswith(("https://", "http://")):
                continue
            provider = str(row.get("provider", "FAST")).upper()
            name = str(row.get("name", "Canal sin nombre")).replace("\\r", " ").replace("\\n", " ").replace(",", " ")
            countries = ",".join(c for c in row.get("countries", []) if isinstance(c, str))
            status = str(row.get("catalog_status", "unknown"))
            group = f"FAST - {provider}" + (f" - {countries}" if countries else "")
            lines.append(f'#EXTINF:-1 group-title="{group}" tvg-name="{name}" tvg-id="{row.get("provider_channel_id", "")}" tvg-country="{countries}" ,{name} [{status} - ENLACE WEB]')
            lines.append(page)
        return "\\n".join(lines) + "\\n"

    (public_root / "ALL.m3u").write_text(m3u_text(all_rows), encoding="utf-8")
    for provider, rows in sorted(platforms.items()):
        label = aliases.get(provider, provider.upper())
        (platform_root / f"{label}.m3u").write_text(m3u_text(rows), encoding="utf-8")
    print(f"Inventario FAST ALL: {len(all_rows)} canales; {len(platforms)} catálogos por plataforma y M3U de inventario.")
    return index


if __name__ == "__main__":
    result = build()
    print(f"FAST catalogs: {result['total_records']} records, {result['platform_count']} platforms, {result['country_count']} country catalogs.")
