#!/usr/bin/env python3
"""Restaura las dos señales Bob Esponja España sin tocar señales latinoamericanas."""
from __future__ import annotations
import argparse
import re
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

TARGETS = {
    "pluto_es": {"name": "Bob Esponja [Opción 2]", "tvg_id": "5f1aca0b4e448e00075e7c5e"},
    "de_es": {"name": "Bob Esponja (720p)", "tvg_id": "BobEsponja.de@ES"},
}

def parse_blocks(text):
    lines = text.replace("\r\n", "\n").replace("\r", "\n").splitlines()
    preamble, blocks, current = [], [], None
    for line in lines:
        if line.startswith("#EXTINF"):
            if current is not None:
                blocks.append(current)
            current = [line]
        elif current is None:
            preamble.append(line)
        else:
            current.append(line)
    if current is not None:
        blocks.append(current)
    return preamble, blocks

def name(block):
    return block[0].split(",", 1)[1].strip() if "," in block[0] else ""

def category(block):
    match = re.search(r'group-title="([^"]*)"', block[0], re.I)
    return match.group(1) if match else ""

def channel_id(block):
    match = re.search(r'\btvg-id="([^"]*)"', block[0], re.I)
    return match.group(1) if match else ""

def url(block):
    for line in block[1:]:
        value = line.strip()
        if value and not value.startswith("#"):
            return value
    return ""

def logos(block):
    return re.findall(r'\b(?:tvg-logo|logo)="([^"]*)"', block[0], re.I)

def set_spain(block, display_name, target_id):
    result = list(block)
    first = result[0]
    prefix, comma, _old_display = first.partition(",")
    if re.search(r'\btvg-id="[^"]*"', prefix, re.I):
        prefix = re.sub(r'\btvg-id="[^"]*"', f'tvg-id="{target_id}"', prefix, count=1, flags=re.I)
    else:
        prefix += f' tvg-id="{target_id}"'
    if re.search(r'\bgroup-title="[^"]*"', prefix, re.I):
        prefix = re.sub(r'\bgroup-title="[^"]*"', 'group-title="España"', prefix, count=1, flags=re.I)
    else:
        prefix += ' group-title="España"'
    result[0] = prefix + comma + display_name
    return result

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("playlist", type=Path)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()

    original = args.playlist.read_text(encoding="utf-8-sig", errors="replace")
    preamble, blocks = parse_blocks(original)
    before_urls = Counter(url(block) for block in blocks if url(block))
    before_logo_signatures = Counter((url(block), tuple(logos(block))) for block in blocks if url(block))

    found = {}
    result = []
    for block in blocks:
        cid = channel_id(block)
        stream_url = url(block)
        query = parse_qs(urlsplit(stream_url).query)
        pluto_es = (
            cid == "5f1aca0b4e448e00075e7c5e"
            and query.get("country", [""])[-1] == "ES"
            and query.get("preferredLanguage", [""])[-1] == "es-ES"
        )
        de_es = name(block) == "Bob Esponja (720p)"
        target_key = "pluto_es" if pluto_es else ("de_es" if de_es else None)
        if target_key:
            if target_key in found:
                raise SystemExit(f"ERROR: señal española duplicada: {target_key}")
            display_name = TARGETS[target_key]["name"]
            target_id = TARGETS[target_key]["tvg_id"]
            if category(block) not in ("Infantiles", "España"):
                raise SystemExit(f"ERROR: {display_name} está en carpeta inesperada: {category(block)}")
            found[target_key] = {"name": display_name, "tvg_id": target_id}
            result.append(set_spain(block, display_name, target_id))
        else:
            result.append(block)

    missing = set(TARGETS) - set(found)
    if missing:
        raise SystemExit(f"ERROR: no se encontraron las señales españolas esperadas: {sorted(missing)}")

    bob_all = [
        (name(block), category(block), channel_id(block))
        for block in result
        if "bob esponja" in name(block).casefold() or "spongebob" in name(block).casefold()
    ]
    after_urls = Counter(url(block) for block in result if url(block))
    after_logo_signatures = Counter((url(block), tuple(logos(block))) for block in result if url(block))
    if before_urls != after_urls:
        raise SystemExit("ERROR: cambió el conjunto de URLs")
    if before_logo_signatures != after_logo_signatures:
        raise SystemExit("ERROR: cambió un logo")

    output = list(preamble)
    for block in result:
        output.extend(block)
    args.playlist.write_text("\n".join(output).rstrip("\n") + "\n", encoding="utf-8", newline="\n")

    args.report.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Restauración de señales Bob Esponja España",
        "",
        "Se movieron únicamente las dos señales identificadas por los IDs históricos de España:",
        "- Bob Esponja [Opción 2] — Pluto TV España (ID 5f1aca0b4e448e00075e7c5e).",
        "- Bob Esponja (720p) — tvg-id restaurado a BobEsponja.de@ES, como en la corrección histórica.",
        "",
        "Las demás señales Bob Esponja no se movieron: se conservaron en sus carpetas originales.",
        "",
        "## Inventario después de la corrección",
    ]
    lines += [f"- {title} — {group} — {cid}" for title, group, cid in bob_all]
    lines += [
        "",
        "URLs y logos conservados exactamente. No se modificaron señales latinoamericanas, mexicanas ni brasileñas.",
    ]
    args.report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("MOVIDOS_A_ESPANA=2")
    for key, target in TARGETS.items():
        print(f"ESPAÑA | {target['name']} | tvg-id={target['tvg_id']} | selector={key}")
    print(f"OTRAS_SEÑALES_BOB_ESPOJA_CONSERVADAS={len(bob_all)-2}")

if __name__ == "__main__":
    main()
