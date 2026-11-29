"""Valida el orden editorial explícito de carpetas y evita que una sincronización lo desordene."""
import argparse, re, sys, unicodedata
from pathlib import Path

PRIORITY_GROUPS = [
    "CHILE",
    "Anime",
    "Competencia",
    "Infantiles",
    "Entretenimiento",
    "Películas",
    "Entretenimiento Premium",
    "Películas Premium",
    "Documentales",
    "Doramas",
    "Comedia",
    "South Park",
    "Noticieros",
    "Deportes",
    "Música",
    "Reality",
    "Retro",
    "Series",
    "Novelas"
]
EXTRA_GROUPS = [
    "Cine",
    "Cultura",
    "Curiosidad",
    "Fashion",
    "Investigación",
    "Estilo De Vida",
    "Zona Paranormal",
    "LG Channels",
    "DSports",
    "ESPN",
    "FIFA+",
    "FOX",
    "FOX Sports",
    "Movistar Deportes",
    "Sky Sports",
    "Sony Channels",
    "Tigo Sports / Fox",
    "Win Sports",
    "Canela TV",
    "Rakuten TV",
    "RUN:TIME TV",
    "FreeTV",
    "Religiosos"
]
COUNTRY_ORDER = [
    "espana", "argentina", "peru", "bolivia", "venezuela", "ecuador",
    "costa rica", "colombia", "mexico", "brasil", "republica dominicana",
    "paraguay", "honduras", "guatemala", "el salvador", "panama", "uruguay",
]
COUNTRY_GROUPS = set(COUNTRY_ORDER)

def normalize(value):
    value = unicodedata.normalize("NFD", value)
    return "".join(c for c in value if unicodedata.category(c) != "Mn").casefold()

def extract_groups(text):
    groups=[]
    for line in text.splitlines():
        if line.startswith("#EXTINF"):
            match=re.search(r'group-title="([^"]*)"', line)
            if not match: raise ValueError(f"Canal sin group-title: {line[:160]}")
            groups.append(match.group(1))
    if not groups: raise ValueError("La playlist no contiene canales")
    return groups

def expected_group_order(groups):
    present=list(dict.fromkeys(groups))
    priority=[g for g in PRIORITY_GROUPS if g in present]
    extras=[g for g in EXTRA_GROUPS if g in present]
    countries=[g for country in COUNTRY_ORDER for g in present if normalize(g) == country]
    unknown=[g for g in present if g not in priority and g not in extras and normalize(g) not in COUNTRY_GROUPS]
    return priority+extras+unknown+countries

def validate_groups(groups):
    errors=[]
    actual=list(dict.fromkeys(groups)); expected=expected_group_order(groups)
    if actual != expected: errors.append(f"Orden incorrecto. Esperado: {expected}; encontrado: {actual}")
    known={normalize(g) for g in PRIORITY_GROUPS+EXTRA_GROUPS}|COUNTRY_GROUPS
    unknown=[g for g in actual if normalize(g) not in known]
    if unknown: errors.append(f"Carpetas no incluidas en el orden autorizado: {unknown}")
    closed=set(); previous=None
    for group in groups:
        if group != previous:
            if group in closed:
                errors.append(f"La carpeta '{group}' está dividida en varios bloques."); break
            if previous is not None: closed.add(previous)
            previous=group
    return errors

def main():
    parser=argparse.ArgumentParser(); parser.add_argument("playlist",type=Path); path=parser.parse_args().playlist
    try: errors=validate_groups(extract_groups(path.read_text(encoding="utf-8-sig")))
    except (OSError,UnicodeError,ValueError) as exc: print(f"ERROR: {exc}",file=sys.stderr); return 1
    if errors:
        for error in errors: print(f"::error::{error}",file=sys.stderr)
        return 1
    print("OK: carpetas en el orden editorial autorizado, países en el orden solicitado y sin bloques partidos."); return 0
if __name__=="__main__": raise SystemExit(main())
