#!/usr/bin/env python3
"""Migración conservadora: reordena solo las carpetas-país al orden solicitado."""
from __future__ import annotations

import argparse
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

COUNTRY_ORDER = [
    "espana", "argentina", "peru", "bolivia", "venezuela", "ecuador",
    "costa rica", "colombia", "mexico", "brasil", "republica dominicana",
    "paraguay", "honduras", "guatemala", "el salvador", "panama", "uruguay",
]
COUNTRY_SET = set(COUNTRY_ORDER)
ALIASES = {"spain": "espana", "brazil": "brasil"}


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFD", value or "")
    value = "".join(ch for ch in value if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", value).casefold().strip()


def category(extinf: str) -> str:
    match = re.search(r'group-title="([^"]*)"', extinf, re.I)
    if not match:
        raise ValueError(f"Canal sin group-title: {extinf[:180]}")
    return match.group(1)


def country_key(value: str) -> str:
    key = normalize(value)
    if key.startswith("el salvador"):
        key = "el salvador"
    return ALIASES.get(key, key)


def playlist_blocks(lines):
    preamble, entries, current = [], [], None
    for line in lines:
        if line.startswith("#EXTINF"):
            if current is not None:
                entries.append(current)
            current = [line]
        elif current is None:
            preamble.append(line)
        else:
            current.append(line)
    if current is not None:
        entries.append(current)
    return preamble, entries


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("playlist", type=Path)
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()

    original = args.playlist.read_text(encoding="utf-8-sig", errors="replace")
    lines = original.replace("\r\n", "\n").replace("\r", "\n").splitlines()
    preamble, entries = playlist_blocks(lines)
    if not entries:
        raise SystemExit("ERROR: la playlist no contiene entradas")

    groups = defaultdict(list)
    order = []
    before_urls, before_logos = Counter(), Counter()
    for block in entries:
        cat = category(block[0])
        if cat not in groups:
            order.append(cat)
        groups[cat].append(block)
        for line in block:
            if re.match(r"^https?://\S+$", line.strip(), re.I):
                before_urls[line.strip()] += 1
        for logo in re.findall(r'\b(?:logo|tvg-logo)="([^"]*)"', block[0], re.I):
            before_logos[logo] += 1

    non_countries = [cat for cat in order if country_key(cat) not in COUNTRY_SET]
    countries_present = [cat for country in COUNTRY_ORDER for cat in order if country_key(cat) == country]
    remaining_countries = [cat for cat in order if country_key(cat) in COUNTRY_SET and cat not in countries_present]
    final_order = non_countries + countries_present + remaining_countries

    output = list(preamble)
    for cat in final_order:
        for block in groups[cat]:
            output.extend(block)
    result = "\n".join(output).rstrip("\n") + "\n"

    after_urls, after_logos = Counter(), Counter()
    for block in entries:
        for line in block:
            if re.match(r"^https?://\S+$", line.strip(), re.I):
                after_urls[line.strip()] += 1
        for logo in re.findall(r'\b(?:logo|tvg-logo)="([^"]*)"', block[0], re.I):
            after_logos[logo] += 1
    if before_urls != after_urls or before_logos != after_logos:
        raise SystemExit("ERROR: la migración alteró el conjunto de URLs o logos")
    if args.check_only:
        if result != original.replace("\ufeff", ""):
            raise SystemExit("ERROR: el orden de países aún no coincide con el solicitado")
        print("OK: el orden de países ya coincide.")
        return
    if result != original.replace("\ufeff", ""):
        args.playlist.write_text(result, encoding="utf-8", newline="\n")
        print("Orden de países actualizado; URLs y logos conservados exactamente.")
    else:
        print("Sin cambios: las carpetas ya están en el orden solicitado.")


if __name__ == "__main__":
    main()
