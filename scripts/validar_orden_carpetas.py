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
    """Valida agrupación editorial en Deportes y Entretenimiento Premium."""
    errors = []
    entries = []
    for line in text.splitlines():
        if not line.startswith("#EXTINF"):
            continue
        group_match = re.search(r'group-title="([^"]*)"', line)
        name_match = re.search(r'tvg-name="([^"]*)"', line)
        display = line.split(",", 1)[1].strip() if "," in line else ""
        group = normalize(group_match.group(1)) if group_match else ""
        entries.append((group, display, name_match.group(1) if name_match else "", line))

    # Las familias repetidas con el mismo tvg-name deben permanecer juntas
    # en las categorías donde se exige agrupación editorial. No se aplica a
    # carpetas nacionales, donde una misma emisora puede aparecer por fuente.
    positions = {}
    for index, (group, _display, tvg_name, _line) in enumerate(entries):
        if group not in {"deportes", "entretenimiento premium"}:
            continue
        family = normalize(tvg_name)
        if family and family not in {
            "cine", "movie", "movies", "tv", "canal", "channel", "radio",
            "deportes", "sports", "noticias", "news", "hd", "sd",
        }:
            positions.setdefault((group, family), []).append(index)
    for (group, family), indexes in positions.items():
        if len(indexes) > 1 and indexes != list(range(indexes[0], indexes[-1] + 1)):
            errors.append(
                f"Franquicia separada en varios bloques dentro de '{group}': "
                f"'{family}' aparece en posiciones {indexes}."
            )

    movies = [name for group, name, _tvg, _line in entries if group == "peliculas"]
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
        max_positions = [i for i, name in enumerate(movies) if normalize(name).startswith("max")]
        if max_positions and max_positions != list(range(len(ent) + len(nitro), len(ent) + len(nitro) + len(max_positions))):
            errors.append("Películas: todos los MAX deben ir inmediatamente después de Nitro y agrupados por franquicia.")
        west_positions = [
            i for i, name in enumerate(movies)
            if normalize(name).startswith("grjngo") or "peliculas del oeste" in normalize(name)
        ]
        if west_positions:
            west_start = max_positions[-1] + 1 if max_positions else len(ent) + len(nitro)
            if west_positions != list(range(west_start, west_start + len(west_positions))):
                errors.append("Películas: Grjngo / Películas del Oeste debe quedar agrupado después de MAX.")

    azteca = [
        i for i, (group, name, _tvg, _line) in enumerate(entries)
        if group == "entretenimiento premium"
        and normalize(name).startswith("azteca uno sd")
    ]
    if azteca and azteca != list(range(azteca[0], azteca[-1] + 1)):
        errors.append("Entretenimiento Premium: las señales Azteca UNO SD deben estar agrupadas sin interrupciones.")

    premium = [name for group, name, _tvg, _line in entries if group == "entretenimiento premium"]
    premium_families = {
        "Telemundo": lambda name: normalize(name).startswith("telemundo"),
        "TNT": lambda name: normalize(name).startswith("tnt"),
        "Azteca": lambda name: normalize(name).startswith(("azteca", "azcorazon")),
        "RCN": lambda name: normalize(name).startswith("rcn"),
        "Canal 9": lambda name: normalize(name).startswith("canal 9") or normalize(name) == "nueve",
    }
    for label, predicate in premium_families.items():
        indexes = [i for i, name in enumerate(premium) if predicate(name)]
        if len(indexes) > 1 and indexes != list(range(indexes[0], indexes[-1] + 1)):
            errors.append(f"Entretenimiento Premium: la franquicia {label} debe permanecer agrupada.")

    azteca_internacional = [i for i, name in enumerate(premium) if normalize(name).startswith("azteca internacional")]
    azteca_uno = [i for i, name in enumerate(premium) if normalize(name).startswith("azteca uno")]
    if azteca_internacional and azteca_uno and azteca_uno[0] != azteca_internacional[-1] + 1:
        errors.append("Entretenimiento Premium: Azteca UNO debe ir inmediatamente después de Azteca Internacional.")

    tnt_series = [i for i, name in enumerate(premium) if normalize(name).startswith("tnt series")]
    tnt_novelas = [i for i, name in enumerate(premium) if normalize(name).startswith("tnt novelas")]
    if tnt_series and tnt_novelas and tnt_novelas[0] != tnt_series[-1] + 1:
        errors.append("Entretenimiento Premium: TNT Novelas debe quedar junto a TNT Series.")

    music = [name for group, name, _tvg, _line in entries if group == "musica"]
    mtv = [i for i, name in enumerate(music) if normalize(name).startswith("mtv")]
    vevo = [i for i, name in enumerate(music) if "vevo" in normalize(name)]
    totalmusic = [i for i, name in enumerate(music) if normalize(name).startswith("totalmusic")]
    if mtv and mtv != list(range(0, len(mtv))):
        errors.append("Música: todos los MTV deben quedar al principio.")
    if vevo and vevo != list(range(len(mtv), len(mtv) + len(vevo))):
        errors.append("Música: todos los VEVO deben quedar inmediatamente después de MTV.")
    if totalmusic and totalmusic != list(range(len(mtv) + len(vevo), len(mtv) + len(vevo) + len(totalmusic))):
        errors.append("Música: Totalmusic debe quedar después de VEVO.")

    sports = [name for group, name, _tvg, _line in entries if group == "deportes"]
    wwe_entries = [(group, name) for group, name, _tvg, _line in entries if "wwe" in normalize(name)]
    if any(group != "deportes" for group, _name in wwe_entries):
        errors.append("Deportes: los canales WWE no deben quedar en Competencia ni en otra categoría.")

    strongman_positions = [i for i, name in enumerate(sports) if normalize(name).startswith("strongman ") and not normalize(name).startswith("strongman champions league")]
    strongman_league_positions = [i for i, name in enumerate(sports) if normalize(name).startswith("strongman champions league")]
    if strongman_positions and strongman_league_positions:
        if strongman_league_positions != list(range(strongman_league_positions[0], strongman_league_positions[-1] + 1)):
            errors.append("Deportes: Strongman Champions League debe conservar sus opciones agrupadas.")
        if strongman_league_positions[0] != strongman_positions[-1] + 1:
            errors.append("Deportes: Strongman y Strongman Champions League deben quedar como familias separadas y contiguas.")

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
            "dsports", "d sports", "fifa+", "fox central", "real madrid", "realmadrid", "top barca",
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

    buckets = [sports_bucket(name) for name in sports]
    if buckets != sorted(buckets):
        errors.append(
            "Deportes: el orden debe ser combate, Strongman, fútbol, carreras/rally y otras disciplinas."
        )

    strongman_entries = []
    for _group, name, _tvg, line in entries:
        if _group == "deportes" and "strongman" in normalize(name):
            strongman_entries.append((name, line))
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
        def read_attr(line, key):
            match = re.search(r'(?<![\w-])' + re.escape(key) + r'="([^"]*)"', line, re.I)
            return match.group(1).strip() if match else ""
        if len(strongman_entries) == 4:
            main_line = strongman_entries[0][1]
            league_line = strongman_entries[3][1]
            expected_main_logo = "https://images-0.rakuten.tv/storage/global-live-channel/translation/artwork/30ccc088-dca7-4458-ad5a-328fef06e1ca-width200-quality90.png"
            expected_league_logo = "https://images-0.rakuten.tv/storage/global-live-channel/translation/artwork/30ccc088-dca7-4458-ad5a-328fef06e1ca-width200-quality90.png"
            if read_attr(main_line, "logo") != expected_main_logo or read_attr(main_line, "tvg-logo") != expected_main_logo:
                errors.append("Strongman 720p debe conservar su logo histórico en ambos campos.")
            if read_attr(league_line, "tvg-logo") != expected_league_logo:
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
