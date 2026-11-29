#!/usr/bin/env python3
"""Audita el bloque M3U de 173 canales contra la lista maestra por URL exacta."""
from __future__ import annotations

import argparse
import base64
import csv
import gzip
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit


def norm(value: str) -> str:
    value = unicodedata.normalize("NFD", value or "")
    value = "".join(ch for ch in value if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", value).casefold().strip()


def canonical_name(value: str) -> str:
    value = norm(value)
    value = re.sub(r"\[[^\]]*(?:opci[oó]n|option|geo.blocked|not 24/7)[^\]]*\]", " ", value)
    value = re.sub(r"\b(?:2160p|1440p|1080p|720p|576p|480p|4k|uhd|fhd|hd|sd)\b", " ", value)
    value = re.sub(r"\([^)]*\)", " ", value)
    value = re.sub(r"\b(?:latin america|latam|south|north|panregional)\b", " ", value)
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def safe_url(value: str) -> str:
    parsed = urlsplit(value)
    suffix = "?[query redacted]" if parsed.query else ""
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path}{suffix}"


def parse_m3u(text: str):
    lines = text.replace("\r\n", "\n").replace("\r", "\n").splitlines()
    entries = []
    for i, line in enumerate(lines):
        if not line.startswith("#EXTINF"):
            continue
        name = line.split(",", 1)[1].strip() if "," in line else ""
        group_match = re.search(r'group-title="([^"]*)"', line, re.I) or re.search(r'\bgroup="([^"]*)"', line, re.I)
        logo_match = re.search(r'\b(?:tvg-logo|logo)="([^"]*)"', line, re.I)
        url = ""
        for candidate in lines[i + 1:]:
            candidate = candidate.strip()
            if not candidate:
                continue
            if candidate.startswith("#"):
                continue
            url = candidate
            break
        entries.append({
            "name": name,
            "key": canonical_name(name),
            "group": group_match.group(1) if group_match else "",
            "logo": logo_match.group(1) if logo_match else "",
            "url": url,
            "extinf": line,
        })
    return entries


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-b64", type=Path, required=True)
    parser.add_argument("--master", type=Path, required=True)
    parser.add_argument("--outdir", type=Path, required=True)
    args = parser.parse_args()

    packed = base64.b64decode(args.source_b64.read_text(encoding="ascii").strip())
    source_text = gzip.decompress(packed).decode("utf-8-sig", errors="replace")
    master_text = args.master.read_text(encoding="utf-8-sig", errors="replace")
    source = parse_m3u(source_text)
    master = parse_m3u(master_text)
    if len(source) != 173:
        raise SystemExit(f"ERROR: el bloque fuente debía tener 173 entradas y contiene {len(source)}")
    if not master:
        raise SystemExit("ERROR: la lista maestra no contiene entradas")

    master_urls = {entry["url"] for entry in master if entry["url"]}
    master_by_key = defaultdict(list)
    for entry in master:
        if entry["key"]:
            master_by_key[entry["key"]].append(entry)

    exact, alternatives, new = [], [], []
    for entry in source:
        if entry["url"] and entry["url"] in master_urls:
            exact.append(entry)
        elif entry["key"] and master_by_key.get(entry["key"]):
            item = dict(entry)
            item["matches"] = master_by_key[entry["key"]]
            alternatives.append(item)
        else:
            new.append(entry)

    source_url_counts = Counter(entry["url"] for entry in source if entry["url"])
    repeated_source_urls = {url: count for url, count in source_url_counts.items() if count > 1}
    spongebob_es = [
        entry for entry in master
        if norm(entry["group"]) == "espana"
        and ("bob esponja" in norm(entry["name"]) or "spongebob" in norm(entry["name"]))
    ]

    args.outdir.mkdir(parents=True, exist_ok=True)
    safe_alternatives = []
    for item in alternatives:
        safe_item = {key: value for key, value in item.items() if key != "matches"}
        safe_item["url"] = safe_url(item["url"])
        safe_item["matches"] = [
            {**match, "url": safe_url(match["url"])} for match in item["matches"]
        ]
        safe_alternatives.append(safe_item)
    safe_spongebob = [{**entry, "url": safe_url(entry["url"])} for entry in spongebob_es]
    safe_exact = [{**entry, "url": safe_url(entry["url"])} for entry in exact]
    safe_new = [{**entry, "url": safe_url(entry["url"])} for entry in new]
    safe_duplicate_urls = [
        {"url": safe_url(url), "count": count}
        for url, count in repeated_source_urls.items()
    ]
    report = {
        "source_file": args.source_b64.name,
        "source_count": len(source),
        "master_count": len(master),
        "exact_url_duplicates": len(exact),
        "same_name_different_url_candidates": len(alternatives),
        "new_name_candidates": len(new),
        "duplicate_urls_inside_source": safe_duplicate_urls,
        "spongebob_spain_in_master": safe_spongebob,
        "exact_duplicates": safe_exact,
        "alternative_candidates": safe_alternatives,
        "new_candidates": safe_new,
    }
    (args.outdir / "audit_173.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    with (args.outdir / "audit_173.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["classification", "name", "source_group", "source_url", "matched_master_names", "matched_master_groups", "matched_master_urls"])
        writer.writeheader()
        for entry in exact:
            writer.writerow({"classification": "DUPLICADO_URL_EXACTA", "name": entry["name"], "source_group": entry["group"], "source_url": safe_url(entry["url"])})
        for entry in alternatives:
            writer.writerow({
                "classification": "CANDIDATO_ALTERNATIVA_URL_DISTINTA",
                "name": entry["name"],
                "source_group": entry["group"],
                "source_url": safe_url(entry["url"]),
                "matched_master_names": " || ".join(match["name"] for match in entry["matches"]),
                "matched_master_groups": " || ".join(match["group"] for match in entry["matches"]),
                "matched_master_urls": " || ".join(safe_url(match["url"]) for match in entry["matches"]),
            })
        for entry in new:
            writer.writerow({"classification": "CANDIDATO_NUEVO_NO_COINCIDENCIA_NOMBRE", "name": entry["name"], "source_group": entry["group"], "source_url": entry["url"]})

    lines = [
        "# Auditoría de los 173 canales",
        "",
        f"- Entradas fuente: **{len(source)}**",
        f"- Entradas en lista maestra: **{len(master)}**",
        f"- Duplicados por URL exacta: **{len(exact)}** (no agregar)",
        f"- Candidatos a alternativa por mismo nombre normalizado y URL distinta: **{len(alternatives)}** (revisión por identidad)",
        f"- Candidatos nuevos sin coincidencia de nombre: **{len(new)}** (no agregar sin aprobación)",
        f"- URLs repetidas dentro del propio bloque: **{len(repeated_source_urls)}**",
        "",
        "## Candidatos a alternativa",
    ]
    lines += [f"- {e['name']} — {e['group']} — {safe_url(e['url'])}" for e in alternatives] or ["- Ninguno"]
    lines += ["", "## Candidatos nuevos"]
    lines += [f"- {e['name']} — {e['group']} — {safe_url(e['url'])}" for e in new] or ["- Ninguno"]
    lines += ["", "## Bob Esponja en carpeta España"]
    lines += [f"- {e['name']} — {safe_url(e['url'])}" for e in spongebob_es] or ["- No se encontraron entradas con ese nombre en la carpeta España."]
    lines += ["", "Nota: este informe clasifica candidatos por URL exacta y nombre normalizado; no aprueba incorporaciones por sí solo."]
    (args.outdir / "audit_173.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"ENTRADAS_FUENTE={len(source)}")
    print(f"ENTRADAS_MAESTRA={len(master)}")
    print(f"DUPLICADOS_URL_EXACTA={len(exact)}")
    print(f"CANDIDATOS_ALTERNATIVA={len(alternatives)}")
    print(f"CANDIDATOS_NUEVOS={len(new)}")
    print(f"BOB_ESPONJA_ESPANA={len(spongebob_es)}")
    print("ALTERNATIVAS:")
    for entry in alternatives:
        print(f"ALT | {entry['name']} | {entry['group']} | {safe_url(entry['url'])}")
    print("NUEVOS:")
    for entry in new:
        print(f"NEW | {entry['name']} | {entry['group']} | {safe_url(entry['url'])}")
    print("BOB_ESPONJA_ESPANA:")
    for entry in spongebob_es:
        print(f"SPONGE | {entry['name']} | {safe_url(entry['url'])}")


if __name__ == "__main__":
    main()
