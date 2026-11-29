#!/usr/bin/env python3
"""Aplica las reglas editoriales fijas a la maestra sin alterar URLs ni logos."""
from __future__ import annotations
import argparse
import re
from collections import Counter
from pathlib import Path

from alimentar_principal import (
    categoria_forzada_por_nombre,
    extraer_categoria,
    extraer_nombre,
    normalizar,
    reemplazar_categoria,
    ordenar_y_normalizar_carpetas,
    mover_paises_al_final,
    reordenar_canales_especiales,
    ordenar_informativos,
    extract_groups,
    validate_groups,
    validate_special_placements,
)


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


def block_url(block):
    for line in block[1:]:
        value = line.strip()
        if value and not value.startswith("#") and re.match(r"^https?://", value, re.I):
            return value
    return ""


def block_logos(block):
    return tuple(re.findall(r'\b(?:tvg-logo|logo)="([^"]*)"', block[0], re.I))


def set_display_name(block, value):
    prefix, comma, _old = block[0].partition(",")
    block[0] = prefix + comma + value


def set_tvg_id(block, value):
    prefix, comma, display = block[0].partition(",")
    if re.search(r'\btvg-id="[^"]*"', prefix, re.I):
        prefix = re.sub(r'\btvg-id="[^"]*"', f'tvg-id="{value}"', prefix, count=1, flags=re.I)
    else:
        prefix += f' tvg-id="{value}"'
    block[0] = prefix + comma + display


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("playlist", type=Path)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()

    original = args.playlist.read_text(encoding="utf-8-sig", errors="replace")
    preamble, blocks = parse_blocks(original)
    before_urls = Counter(block_url(block) for block in blocks if block_url(block))
    before_logos = Counter((block_url(block), block_logos(block)) for block in blocks if block_url(block))

    categories = [extraer_categoria(block[0]) for block in blocks]
    moved = []
    for block in blocks:
        name = extraer_nombre(block[0])
        current = extraer_categoria(block[0])
        target = categoria_forzada_por_nombre(name)
        url = block_url(block)
        name_norm = normalizar(name)

        # Región ES explícita: mantener separadas las señales españolas y LATAM.
        if "bob esponja" in name_norm and "5f1aca0b4e448e00075e7c5e" in url.lower() and any(
            marker in url.lower() for marker in ("country=es", "preferredlanguage=es-es", "marketingregion=es")
        ):
            target = "España"
            set_display_name(block, "Bob Esponja [Opción 2]")
        elif name_norm == "bob esponja (720p)":
            target = "España"
            set_tvg_id(block, "BobEsponja.de@ES")
            set_display_name(block, "Bob Esponja (720p)")

        if target:
            matching = next((c for c in categories if normalizar(c) == normalizar(target)), None)
            if not matching:
                raise SystemExit(f"ERROR: falta la carpeta requerida {target} para {name}")
            if normalizar(current) != normalizar(matching):
                block[0] = reemplazar_categoria(block[0], matching)
                moved.append({"name": name, "from": current, "to": matching})

    lines = list(preamble)
    for block in blocks:
        lines.extend(block)
    lines, cambios_orden = ordenar_y_normalizar_carpetas(lines)
    lines = mover_paises_al_final(lines)
    lines = ordenar_informativos(lines)
    # Reaplica el orden de CHILE y WEST/Zoom después de ordenar Noticieros.
    lines = reordenar_canales_especiales(lines)

    content = "\n".join(lines).rstrip("\n") + "\n"
    errors = validate_groups(extract_groups(content)) + validate_special_placements(content)
    if errors:
        raise SystemExit("ERROR: validación editorial fallida: " + " | ".join(errors))

    _, after_blocks = parse_blocks(content)
    after_urls = Counter(block_url(block) for block in after_blocks if block_url(block))
    after_logos = Counter((block_url(block), block_logos(block)) for block in after_blocks if block_url(block))
    if before_urls != after_urls:
        raise SystemExit("ERROR: cambió el conjunto de URLs")
    if before_logos != after_logos:
        raise SystemExit("ERROR: cambió el conjunto de logos")

    args.playlist.write_text(content, encoding="utf-8", newline="\n")
    args.report.parent.mkdir(parents=True, exist_ok=True)
    report_lines = [
        "# Aplicación de reglas editoriales fijas",
        "",
        f"- Entradas antes/después: **{len(blocks)} / {len(after_blocks)}**",
        f"- Canales reclasificados por regla fija: **{len(moved)}**",
        "- URLs conservadas exactamente.",
        "- Logos conservados exactamente.",
        "",
        "## Reclasificaciones",
    ]
    report_lines += [
        f"- {item['name']}: {item['from']} → {item['to']}"
        for item in moved
    ] or ["- No se requirieron cambios de categoría."]
    report_lines += [
        "",
        "## Reglas que quedan protegidas en el sincronizador",
        "- Pauta TV → Noticieros.",
        "- ChocolateFM → Música.",
        "- Zoom Tecnológico Plus, Cine Western y WEST → Entretenimiento.",
        "- Bob Esponja España → España; las señales LATAM/MX y Brasil no se mueven.",
        "- Solo TV → Zona Latina → Vía X → TV+ en CHILE.",
        "- Los dos canales WEST preceden a Zoom Tecnológico en Entretenimiento.",
        "- La sincronización falla si no se cumple el orden editorial o de países.",
    ]
    args.report.write_text("\n".join(report_lines) + "\n", encoding="utf-8")
    print(f"ENTRADAS={len(after_blocks)}")
    print(f"RECLASIFICADOS={len(moved)}")
    for item in moved:
        print(f"MOVIDO | {item['name']} | {item['from']} -> {item['to']}")


if __name__ == "__main__":
    main()
