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
    west = [i for i, key, _ in entertainment if key == "west" or "western" in key]
    zoom = [i for i, key, _ in entertainment if "zoom tecnologico" in key]
    zoom_elsewhere = [name for group, name in entries if "zoom tecnologico" in channel_key(name) and normalize(group).strip() != "entretenimiento"]
    if zoom_elsewhere:
        errors.append(f"Zoom Tecnológico debe estar en Entretenimiento, no en otra carpeta: {zoom_elsewhere}")
    if zoom and len(west) < 2:
        errors.append("Deben existir los dos canales WEST antes de Zoom Tecnológico en Entretenimiento.")
    if zoom and west and max(west) >= min(zoom):
        errors.append("Zoom Tecnológico debe ir después de los dos canales WEST en Entretenimiento.")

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


def validate_franchise_layout(text):
    """Comprueba agrupación de franquicias y ubicaciones editoriales obligatorias."""
    errors = []
    entries = []
    for line in text.splitlines():
        if not line.startswith("#EXTINF"):
            continue
        group_match = re.search(r'group-title="([^"]*)"', line)
        name_match = re.search(r'tvg-name="([^"]*)"', line)
        display = line.split(",", 1)[1].strip() if "," in line else ""
        group = group_match.group(1) if group_match else ""
        entries.append((group, display, name_match.group(1) if name_match else ""))

    # Todas las alternativas con el mismo tvg-name deben permanecer contiguas
    # dentro de su carpeta. No se mezclan señales de categorías diferentes.
    positions = {}
    for index, (group, _display, tvg_name) in enumerate(entries):
        if tvg_name.strip() and normalize(tvg_name) not in {
            "cine", "movie", "movies", "tv", "canal", "channel", "radio",
            "deportes", "sports", "noticias", "news", "hd", "sd",
        }:
            key = (normalize(group), normalize(tvg_name))
            positions.setdefault(key, []).append(index)
    for (group, family), indexes in positions.items():
        if len(indexes) > 1 and indexes != list(range(indexes[0], indexes[-1] + 1)):
            errors.append(
                f"Franquicia separada en varios bloques dentro de '{group}': "
                f"'{family}' aparece en posiciones {indexes}."
            )

    movies = [name for group, name, _ in entries if normalize(group).strip() == "peliculas"]
    if movies:
        ent = [i for i, name in enumerate(movies) if normalize(name).startswith("ent ")]
        nitro = [i for i, name in enumerate(movies) if normalize(name).startswith("nitro")]
        if not ent or ent != list(range(len(ent))):
            errors.append("Películas: todas las señales ENT deben formar el primer bloque.")
        if not nitro or nitro != list(range(len(ent), len(ent) + len(nitro))):
            errors.append("Películas: Nitro debe formar el segundo bloque, inmediatamente después de ENT.")
        if len(nitro) >= 2:
            if not normalize(movies[nitro[0]]).startswith("nitro hd") or not normalize(movies[nitro[1]]).startswith("nitro latino hd"):
                errors.append("Películas: el bloque Nitro debe comenzar Nitro HD y luego Nitro Latino HD.")

    azteca = [
        i for i, (group, name, _tvg) in enumerate(entries)
        if normalize(group).strip() == "entretenimiento premium"
        and normalize(name).startswith("azteca uno sd")
    ]
    if azteca and azteca != list(range(azteca[0], azteca[-1] + 1)):
        errors.append("Entretenimiento Premium: las señales Azteca UNO deben estar agrupadas sin interrupciones.")

    competition_nxt = [
        name for group, name, _tvg in entries
        if normalize(group).strip() == "competencia"
        and normalize(name).startswith("cw presents wwe nxt")
    ]
    sports = [
        name for group, name, _tvg in entries
        if normalize(group).strip() == "deportes"
    ]
    sports_nxt = [i for i, name in enumerate(sports) if normalize(name).startswith("cw presents wwe nxt")]
    tna = [i for i, name in enumerate(sports) if normalize(name).startswith("tna wrestling")]
    if competition_nxt or sports_nxt or tna:
        if len(competition_nxt) != 2:
            errors.append("Competencia: deben conservarse las dos señales originales de CW Presents WWE NXT.")
        if len(sports_nxt) != 2:
            errors.append("Deportes: deben existir las dos copias de CW Presents WWE NXT.")
        if not tna or len(sports_nxt) != 2 or tna[0] < 2 or sports_nxt != [tna[0] - 2, tna[0] - 1]:
            errors.append("Deportes: las dos señales CW Presents WWE NXT deben quedar inmediatamente antes de TNA Wrestling.")

    # Orden temático de Deportes: combate, Strongman, fútbol, motor/rally y otras disciplinas.
    sports_names = [name for group, name, _tvg in entries if normalize(group).strip() == "deportes"]
    def sports_bucket(name):
        key = channel_key(name)
        if any(token in key for token in (
            "fightbox", "swerve combat", "glory kickboxing", "kickboxing", "mma",
            "ufc", "bellator", "wrest", "nxt", "tna", "lucha", "boxeo", "boxing",
            "combat", "comba tv", "combatv", "pfl", "hard knocks", "dominance fc",
            "sft combat", "pluto tv peleas",
        )):
            return 0
        if "strongman" in key:
            return 1
        if any(token in key for token in (
            "futbol", "football", "soccer", "win sports", "espn", "bein sports",
            "tnt sports", "tyc sports", "tudn", "goltv", "futv", "fox deportes",
            "dsports", "d sports", "fifa+", "real madrid", "realmadrid", "top barca",
            "barca 24h", "azteca deportes", "telemundo deportes", "bundes liga",
            "sportmax", "canal del futbol", "pluto tv futbol",
        )) or re.search(r"\bl1(?: max)?\b", key):
            return 2
        if any(token in key for token in (
            "rally", "racing", "motorvision", "dazn f1", "formula", "turf",
            "teletrak", "monterrico", "powernation", "fierro a fondo",
            "nitro hd eventos deportivos", "red bull tv",
        )) or re.search(r"\bf1\b", key):
            return 3
        return 4
    buckets = [sports_bucket(name) for name in sports_names]
    if buckets != sorted(buckets):
        errors.append(
            "Deportes: el orden debe ser combate, Strongman, fútbol, carreras/rally y otras disciplinas."
        )

    strongman_entries = []
    for line in text.splitlines():
        if not line.startswith("#EXTINF:"):
            continue
        group_match = re.search(r'group-title="([^"]*)"', line)
        display = line.split(",", 1)[1].strip() if "," in line else ""
        if group_match and normalize(group_match.group(1)).strip() == "deportes" and "strongman" in normalize(display):
            strongman_entries.append((display, line))
    if strongman_entries:
        expected_strongman = [
            "Strongman (720p)",
            "Strongman [OPCIÓN 2] (720p)",
            "Strongman [OPCIÓN 3] (720p)",
            "Strongman Champions League (1080p)",
        ]
        actual_strongman = [name for name, _line in strongman_entries]
        if actual_strongman != expected_strongman:
            errors.append(
                "Deportes: Strongman 720p y sus opciones 2/3 deben quedar juntas; "
                "Strongman Champions League 1080p debe permanecer como señal distinta después."
            )
        expected_logo = "https://images-0.rakuten.tv/storage/global-live-channel/translation/artwork/30ccc088-dca7-4458-ad5a-328fef06e1ca-width200-quality90.png"
        def read_attr(line, key):
            match = re.search(r'(?<![\\w-])' + re.escape(key) + r'="([^"]*)"', line, re.I)
            return match.group(1).strip() if match else ""
        if len(strongman_entries) == 4:
            main_line = strongman_entries[0][1]
            league_line = strongman_entries[3][1]
            if read_attr(main_line, "logo") != expected_logo or read_attr(main_line, "tvg-logo") != expected_logo:
                errors.append("Strongman 720p debe conservar el logo 1080p en ambos campos logo y tvg-logo.")
            if read_attr(league_line, "tvg-logo") != expected_logo:
                errors.append("Strongman Champions League 1080p debe conservar su logo original.")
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
        errors = validate_groups(extract_groups(content)) + validate_special_placements(content) + validate_franchise_layout(content)
    except (OSError,UnicodeError,ValueError) as exc: print(f"ERROR: {exc}",file=sys.stderr); return 1
    if errors:
        for error in errors: print(f"::error::{error}",file=sys.stderr)
        return 1
    print("OK: carpetas, franquicias, ubicaciones editoriales y bloques protegidos validados."); return 0
if __name__=="__main__": raise SystemExit(main())
