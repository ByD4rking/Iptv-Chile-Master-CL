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

def extract_entries(text):
    entries = []
    for line in text.splitlines():
        if not line.startswith("#EXTINF"):
            continue
        group = re.search(r'group-title="([^"]*)"', line)
        if not group:
            raise ValueError(f"Canal sin group-title: {line[:160]}")
        name = line.split(",", 1)[1].strip() if "," in line else ""
        entries.append((group.group(1), name))
    return entries

def channel_key(value):
    value = normalize(value)
    value = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", value)
    value = re.sub(r"[^a-z0-9+]+", " ", value)
    return " ".join(value.split()).strip()

def validate_special_placements(text):
    errors = []
    entries = extract_entries(text)
    chile = [(i, channel_key(name), name) for i, (group, name) in enumerate(entries) if normalize(group).strip() == "chile"]
    solo = [i for i, key, _ in chile if key.startswith("solo tv")]
    zona = [i for i, key, _ in chile if key.startswith("zona latina")]
    viax = [i for i, key, _ in chile if key.startswith("via x")]
    tvplus = [i for i, key, _ in chile if key.startswith("tv+") and "pet" not in key]
    if not solo:
        errors.append("Falta Solo TV en CHILE.")
    if not zona:
        errors.append("Falta Zona Latina en CHILE.")
    if not viax:
        errors.append("Falta Vía X en CHILE.")
    if not tvplus:
        errors.append("Falta TV+ en CHILE.")
    if solo and zona and min(zona) <= max(solo):
        errors.append("Zona Latina debe ir después de Solo TV en CHILE.")
    if zona and viax and min(viax) <= max(zona):
        errors.append("Vía X debe ir después de todas las señales de Zona Latina.")
    if viax and tvplus and min(tvplus) <= max(viax):
        errors.append("TV+ debe ir después de Vía X en CHILE.")

    entertainment = [(i, channel_key(name), name) for i, (group, name) in enumerate(entries) if normalize(group).strip() == "entretenimiento"]
    le_temes = [i for i, key, _ in entertainment if key.startswith("le temes a la oscuridad")]
    zoom = [i for i, key, _ in entertainment if "zoom tecnologico" in key]
    zoom_elsewhere = [name for group, name in entries if "zoom tecnologico" in channel_key(name) and normalize(group).strip() != "entretenimiento"]
    if zoom_elsewhere:
        errors.append(f"Zoom Tecnológico debe estar en Entretenimiento, no en otra carpeta: {zoom_elsewhere}")
    if zoom and not le_temes:
        errors.append("Falta ¿Le temes a la oscuridad? antes de Tecnología en Entretenimiento.")
    if zoom and le_temes and min(zoom) != max(le_temes) + 1:
        errors.append("Tecnología debe ir inmediatamente después de ¿Le temes a la oscuridad? en Entretenimiento.")

    pauta = [(group, name) for group, name in entries if channel_key(name).startswith("pauta")]
    if pauta and any(normalize(group).strip() != "noticieros" for group, _ in pauta):
        errors.append(f"Pauta TV debe estar en Noticieros. Encontradas: {pauta}")
    if not pauta:
        errors.append("Falta Pauta TV en Noticieros.")
    chocolate = [(group, name) for group, name in entries if channel_key(name).replace(" ", "").startswith("chocolatefm")]
    if chocolate and any(normalize(group).strip() != "musica" for group, _ in chocolate):
        errors.append(f"ChocolateFM debe estar en Música. Encontradas: {chocolate}")
    if not chocolate:
        errors.append("Falta ChocolateFM en Música.")

    bob_spain = [
        (group, name) for group, name in entries
        if normalize(group).strip() == "espana"
        and (normalize(name).strip() == "bob esponja [opcion 2]" or normalize(name).strip() == "bob esponja (720p)")
    ]
    bob_required = {"bob esponja [opcion 2]", "bob esponja (720p)"}
    bob_found = {normalize(name).strip() for _, name in bob_spain}
    if not bob_required.issubset(bob_found):
        errors.append("Las dos señales Bob Esponja España deben permanecer en la carpeta España.")
    for group, name in entries:
        if normalize(name).strip() in bob_required and normalize(group).strip() != "espana":
            errors.append(f"{name} debe estar en la carpeta España.")
    return errors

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
    try:
        content = path.read_text(encoding="utf-8-sig")
        errors = validate_groups(extract_groups(content)) + validate_special_placements(content)
    except (OSError,UnicodeError,ValueError) as exc: print(f"ERROR: {exc}",file=sys.stderr); return 1
    if errors:
        for error in errors: print(f"::error::{error}",file=sys.stderr)
        return 1
    print("OK: carpetas en el orden editorial autorizado, países en el orden solicitado y sin bloques partidos."); return 0
if __name__=="__main__": raise SystemExit(main())
