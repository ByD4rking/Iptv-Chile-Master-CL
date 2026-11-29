#!/usr/bin/env python3
"""Restaura las dos señales Bob Esponja España sin tocar señales latinoamericanas."""
from __future__ import annotations
import argparse
import re
from collections import Counter
from pathlib import Path

TARGETS = {
    "5f1aca0b4e448e00075e7c5e": "Bob Esponja [Opción 2]",
    "BobEsponja.de@ES": "Bob Esponja (720p)",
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

def set_spain(block):
    result = list(block)
    first = result[0]
    if re.search(r'\bgroup-title="[^"]*"', first, re.I):
        first = re.sub(r'\bgroup-title="[^"]*"', 'group-title="España"', first, count=1, flags=re.I)
    else:
        prefix, comma, display = first.partition(",")
        first = prefix + ' group-title="España"' + comma + display
    result[0] = first
    return result

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("playlist", type=Path)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()

    original = args.playlist.read_text(encoding="utf-8-sig", errors="replace")
    preamble, blocks = parse_blocks(original)
    before_urls = Counter(url(block) for block in blocks if url(block))
    before_logos = {channel_id(block): logos(block) for block in blocks if channel_id(block)}

    found = {}
    bob_all = []
    result = []
    for block in blocks:
        cid = channel_id(block)
        title = name(block)
        if "bob esponja" in title.casefold() or "spongebob" in title.casefold():
            bob_all.append((title, category(block), cid))
        if cid in TARGETS:
            if title != TARGETS[cid]:
                raise SystemExit(f"ERROR: tvg-id {cid} tiene nombre inesperado: {title}")
            if cid in found:
                raise SystemExit(f"ERROR: tvg-id duplicado para señal objetivo: {cid}")
            found[cid] = title
            result.append(set_spain(block))
        else:
            result.append(block)

    missing = set(TARGETS) - set(found)
    if missing:
        raise SystemExit(f"ERROR: no se encontraron las señales españolas esperadas: {sorted(missing)}")

    after_urls = Counter(url(block) for block in result if url(block))
    after_logos = {channel_id(block): logos(block) for block in result if channel_id(block)}
    if before_urls != after_urls:
        raise SystemExit("ERROR: cambió el conjunto de URLs")
    if before_logos != after_logos:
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
        "- Bob Esponja (720p) — señal BobEsponja.de@ES.",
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
    for cid, title in TARGETS.items():
        print(f"ESPAÑA | {title} | {cid}")
    print(f"OTRAS_SEÑALES_BOB_ESPOJA_CONSERVADAS={len(bob_all)-2}")

if __name__ == "__main__":
    main()
