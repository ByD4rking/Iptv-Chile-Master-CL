#!/usr/bin/env python3
"""Integra únicamente los cuatro canales del bloque 173 que el usuario autorizó."""
from __future__ import annotations

import argparse
import base64
import gzip
import re
import unicodedata
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit


APPROVED = {
    "Zona Latina (576p)": ("CHILE", "zona", "Zona Latina (576p) [Opción 2]"),
    "Via X (576p)": ("CHILE", "viax", "Vía X (576p)"),
    "Pauta (1080p)": ("Noticieros", "pauta", "Pauta TV (1080p) [Opción 2]"),
    "Chocolate FM (720p)": ("Música", "chocolate", "ChocolateFM (720p) [Opción 2]"),
}


def norm(value: str) -> str:
    value = unicodedata.normalize("NFD", value or "")
    value = "".join(ch for ch in value if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", value).casefold().strip()


def family(name: str) -> str:
    key = norm(name)
    key = re.sub(r"\[[^\]]*\]", " ", key)
    key = re.sub(r"\([^)]*\)", " ", key)
    key = re.sub(r"\b(?:2160p|1440p|1080p|720p|576p|480p|4k|uhd|fhd|hd|sd)\b", " ", key)
    key = re.sub(r"[^a-z0-9+]+", " ", key)
    key = re.sub(r"\s+", " ", key).strip()
    if key.startswith("zona latina"):
        return "zona"
    if key.startswith("via x"):
        return "viax"
    if key.startswith("pauta"):
        return "pauta"
    if key.replace(" ", "").startswith("chocolatefm"):
        return "chocolate"
    if key.startswith("solo tv"):
        return "solo"
    if re.match(r"^tv\s*\+", key) and "pet" not in key:
        return "tvplus"
    return key


def parse_blocks(text: str):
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


def block_name(block):
    line = block[0]
    return line.split(",", 1)[1].strip() if "," in line else ""


def block_category(block):
    line = block[0]
    match = re.search(r'group-title="([^"]*)"', line, re.I) or re.search(r'\bgroup="([^"]*)"', line, re.I)
    return match.group(1) if match else ""


def safe_url(value: str) -> str:
    parsed = urlsplit(value)
    suffix = "?[query redacted]" if parsed.query else ""
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path}{suffix}"


def block_url(block):
    for line in block[1:]:
        candidate = line.strip()
        if candidate and not candidate.startswith("#"):
            return candidate
    return ""


def set_category_and_name(block, target, display_name):
    result = list(block)
    prefix, _, _old_name = result[0].partition(",")
    if re.search(r'\bgroup="[^"]*"', prefix, re.I):
        prefix = re.sub(r'\bgroup="[^"]*"', f'group="{target}"', prefix, count=1, flags=re.I)
    else:
        prefix += f' group="{target}"'
    if re.search(r'\bgroup-title="[^"]*"', prefix, re.I):
        prefix = re.sub(r'\bgroup-title="[^"]*"', f'group-title="{target}"', prefix, count=1, flags=re.I)
    else:
        prefix += f' group-title="{target}"'
    result[0] = prefix + "," + display_name
    return result


def is_spain_bob(block):
    name = norm(block_name(block))
    group = norm(block_category(block))
    if "bob esponja" not in name and "spongebob" not in name:
        return False
    return any(token in name or token in group for token in ("espana", "spain", "es-es"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-b64", type=Path, required=True)
    parser.add_argument("--master", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()

    source_bytes = gzip.decompress(base64.b64decode(args.source_b64.read_text(encoding="ascii").strip()))
    source_text = source_bytes.decode("utf-8-sig", errors="replace")
    master_text = args.master.read_text(encoding="utf-8-sig", errors="replace")
    source_preamble, source_blocks = parse_blocks(source_text)
    preamble, entries = parse_blocks(master_text)
    if len(source_blocks) != 173:
        raise SystemExit(f"ERROR: se esperaban 173 entradas fuente; hay {len(source_blocks)}")
    if not entries:
        raise SystemExit("ERROR: la maestra está vacía")

    source_by_name = {block_name(block): block for block in source_blocks}
    missing = [name for name in APPROVED if name not in source_by_name]
    if missing:
        raise SystemExit(f"ERROR: faltan canales aprobados en el archivo fuente: {missing}")

    before_count = len(entries)
    before_urls = Counter(block_url(block) for block in entries if block_url(block))
    before_logo_by_url = {}
    for block in entries:
        url = block_url(block)
        if url:
            before_logo_by_url[url] = re.findall(r'\b(?:logo|tvg-logo)="([^"]*)"', block[0], re.I)

    added = []
    skipped = []
    for source_name, (target_category, target_family, display_name) in APPROVED.items():
        source_block = source_by_name[source_name]
        url = block_url(source_block)
        if not url:
            raise SystemExit(f"ERROR: {source_name} no tiene URL")
        if before_urls[url] or any(block_url(block) == url for block in entries):
            skipped.append({"source": source_name, "reason": "URL exacta ya existe"})
            continue
        existing = [
            block for block in entries
            if norm(block_category(block)) == norm(target_category)
            and family(block_name(block)) == target_family
        ]
        final_name = display_name if existing else display_name.replace(" [Opción 2]", "")
        new_block = set_category_and_name(source_block, target_category, final_name)
        added.append({
            "source": source_name,
            "display_name": final_name,
            "category": target_category,
            "url": url,
            "type": "alternativa" if existing else "nuevo",
            "existing_names": [block_name(block) for block in existing],
        })
        entries.append(new_block)

    # En CHILE: Solo TV → Zona Latina (todas sus señales) → Vía X → TV+.
    chile = [i for i, block in enumerate(entries) if norm(block_category(block)) == "chile"]
    solo_indexes = [i for i in chile if family(block_name(entries[i])) == "solo"]
    if not solo_indexes:
        raise SystemExit("ERROR: no se encontró Solo TV en la carpeta CHILE")
    zona_blocks = [block for block in entries if norm(block_category(block)) == "chile" and family(block_name(block)) == "zona"]
    viax_blocks = [block for block in entries if norm(block_category(block)) == "chile" and family(block_name(block)) == "viax"]
    tvplus_blocks = [block for block in entries if norm(block_category(block)) == "chile" and family(block_name(block)) == "tvplus"]
    remove_ids = {id(block) for block in zona_blocks + viax_blocks + tvplus_blocks}
    entries = [block for block in entries if id(block) not in remove_ids]
    solo_indexes = [i for i, block in enumerate(entries) if norm(block_category(block)) == "chile" and family(block_name(block)) == "solo"]
    insert_at = solo_indexes[-1] + 1
    entries[insert_at:insert_at] = zona_blocks + viax_blocks + tvplus_blocks

    # Pauta TV en Noticieros y ChocolateFM en Música; alternativas pegadas a su canal.
    for target_family, target_category in (("pauta", "Noticieros"), ("chocolate", "Música")):
        related = [
            i for i, block in enumerate(entries)
            if norm(block_category(block)) == norm(target_category)
            and family(block_name(block)) == target_family
        ]
        if len(related) > 1:
            # La primera señal conserva prioridad; las alternativas quedan inmediatamente después.
            ordered = [entries[i] for i in related]
            first = related[0]
            entries = [block for i, block in enumerate(entries) if i not in set(related)]
            entries[first:first] = ordered

    # Eliminar solo Bob Esponja/SpongeBob identificado explícitamente como España.
    bob_all = [
        {"name": block_name(block), "group": block_category(block), "url": block_url(block), "spain": is_spain_bob(block)}
        for block in entries
        if "bob esponja" in norm(block_name(block)) or "spongebob" in norm(block_name(block))
    ]
    bob_remove_urls = {item["url"] for item in bob_all if item["spain"] and item["url"]}
    entries = [block for block in entries if block_url(block) not in bob_remove_urls]

    after_urls = Counter(block_url(block) for block in entries if block_url(block))
    expected_urls = before_urls.copy()
    for item in added:
        expected_urls[item["url"]] += 1
    for url in bob_remove_urls:
        if expected_urls[url]:
            expected_urls[url] -= 1
            if expected_urls[url] == 0:
                del expected_urls[url]
    if after_urls != expected_urls:
        raise SystemExit("ERROR: el conjunto de URLs no coincide con las altas/bajas autorizadas")
    for block in entries:
        url = block_url(block)
        if url in before_logo_by_url:
            logos = re.findall(r'\b(?:logo|tvg-logo)="([^"]*)"', block[0], re.I)
            if logos != before_logo_by_url[url]:
                raise SystemExit(f"ERROR: se alteró un logo existente para {url}")

    output = list(preamble)
    for block in entries:
        output.extend(block)
    args.master.write_text("\n".join(output).rstrip("\n") + "\n", encoding="utf-8", newline="\n")

    args.report.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Integración de canales aprobados del bloque de 173",
        "",
        f"- Entradas antes: **{before_count}**",
        f"- Entradas después: **{len(entries)}**",
        f"- Altas realizadas: **{len(added)}**",
        f"- URLs exactas ya presentes y omitidas: **{len(skipped)}**",
        f"- Bob Esponja/SpongeBob detectados: **{len(bob_all)}**",
        f"- Bob Esponja/SpongeBob identificados explícitamente como España y retirados: **{len(bob_remove_urls)}**",
        "",
        "## Canales integrados",
    ]
    lines += [
        f"- **{item['display_name']}** → {item['category']} ({item['type']}); URL: {item['url']}"
        for item in added
    ] or ["- Ninguno"]
    lines += ["", "## Canales omitidos por URL exacta"]
    lines += [f"- {item['source']}: {item['reason']}" for item in skipped] or ["- Ninguno"]
    lines += ["", "## Bob Esponja/SpongeBob encontrados en toda la maestra"]
    lines += [
        f"- {item['name']} — carpeta {item['group']} — España explícita: {'sí' if item['spain'] else 'no'} — {item['url']}"
        for item in bob_all
    ] or ["- No se encontraron entradas."]
    lines += [
        "",
        "## Exclusiones respetadas",
        "- No se importó TV+Pet: no es TV+ Chile.",
        "- No se importaron candidatos nuevos ni alternativas no aprobados expresamente.",
        "- No se modificaron logos de canales existentes ni sus URLs.",
        "- IPTV-CHILE-MAESTRA_GOD.m3u no se tocó.",
    ]
    args.report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"ENTRADAS_ANTES={before_count}")
    print(f"ENTRADAS_DESPUES={len(entries)}")
    print(f"ALTAS={len(added)}")
    print(f"BOB_ESPONJA_TOTAL={len(bob_all)}")
    print(f"BOB_ESPONJA_ESPANA_RETIRADOS={len(bob_remove_urls)}")
    for item in added:
        print(f"AGREGADO | {item['display_name']} | {item['category']} | {item['type']}")
    for item in bob_all:
        print(f"BOB | {item['name']} | {item['group']} | Spain={item['spain']}")


if __name__ == "__main__":
    main()
