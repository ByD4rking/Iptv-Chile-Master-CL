from pathlib import Path
import base64
import json
import re
import time
import unicodedata
import requests
from collections import defaultdict
from sincronizar_canales import sincronizar_enlaces_existentes as _sincronizar_enlaces_existentes
try:
    from scripts.validar_orden_carpetas import extract_groups, validate_groups, validate_special_placements
except ImportError:
    from validar_orden_carpetas import extract_groups, validate_groups, validate_special_placements


BASE = Path(__file__).resolve().parent.parent
PRINCIPAL = BASE / "IPTV-CHILE-MAESTRA_CORREGIDO.m3u"

# Todas las fuentes editables se administran en config/playlist_sources.json.
# Las reglas de importación y categorización permanecen en este script.
try:
    from scripts.orden_editorial import ordenar_zoom_despues_de_west, ordenar_entretenimiento
except ImportError:
    from orden_editorial import ordenar_zoom_despues_de_west, ordenar_entretenimiento

from playlist_sources import load_principal_settings

_SOURCE_SETTINGS = load_principal_settings()
_SPECIAL_SOURCES = _SOURCE_SETTINGS["special_sources"]
FUENTE_IPTVSV = _SPECIAL_SOURCES["iptvsv"]
FUENTE_PLUTO_ALTERNATIVAS = _SPECIAL_SOURCES["pluto_mx_alternatives"]
FUENTE_FEAR_FACTOR = _SPECIAL_SOURCES.get("fear_factor", "")

# Identidad histórica de Pluto TV Anime España; se mantiene fuera de Anime.
PLUTO_ES_ANIME_IDS_HISTORICOS = {"608035b8d8705f0007260287"}

# La principal conserva su orden: estas fuentes solo complementan.
FUENTES = _SOURCE_SETTINGS["sources"]
FUENTES_PLUTO = _SOURCE_SETTINGS["pluto_sources"]
FUENTE_PLUTO_CANONICA = FUENTES_PLUTO[0]
FUENTE_PLUTO_COMPETENCIA = next((fuente for fuente in FUENTES_PLUTO if fuente.lower().endswith("/00_competencia.m3u")), "")
FUENTES_PLUTO_REGIONALES = [fuente for fuente in FUENTES_PLUTO if fuente != FUENTE_PLUTO_COMPETENCIA]


def ordenar_fuentes_pluto():
    """Prioriza LATAM y luego la fuente curada antes de los mercados regionales."""
    return sorted(
        FUENTES_PLUTO,
        key=lambda fuente: (
            0 if fuente.lower().endswith("pluto_latam.m3u") else 1,
            0 if fuente == FUENTE_PLUTO_COMPETENCIA else 1,
            0 if fuente.lower().endswith("pluto.m3u") else 1,
            fuente,
        ),
    )
# Retro/Paranormal usan LATAM; Competencia usa LATAM más la fuente global curada.
PLUTO_CATEGORIAS_CANONICAS = {"retro", "zona paranormal", "competencia"}

CATEGORIAS_PAIS_NO_AUTORIZADAS = {
    "qatar", "palestina", "corea del norte", "corea del sur", "israel",
    "alemania", "francia", "iran", "rusia", "guinea ecuatorial",
    "estados unidos",
}

FUENTES_PLUTO_CATALOGO_EXTRA = _SOURCE_SETTINGS.get("pluto_catalog_sources", [])
# Las fuentes extra son exclusivamente de renovación: no se importan ni se usan
# para reclasificar canales, preservar así las categorías ya existentes.
FUENTES_PLUTO_CATALOGO = [
    *FUENTES_PLUTO[:2],
    FUENTE_PLUTO_ALTERNATIVAS,
    *FUENTES_PLUTO_REGIONALES[2:],
    *FUENTES_PLUTO_CATALOGO_EXTRA,
]
# Umbrales conservadores: una descarga truncada no debe provocar bajas masivas.
PLUTO_CATALOGO_MINIMOS = {
    FUENTES_PLUTO[0]: 100,
    FUENTES_PLUTO[1]: 50,
    FUENTE_PLUTO_ALTERNATIVAS: 50,
    **{fuente: 100 for fuente in [*FUENTES_PLUTO_REGIONALES[2:], *FUENTES_PLUTO_CATALOGO_EXTRA]},
}
FUENTES_PLUTO_ANTIGUAS = _SOURCE_SETTINGS["legacy_pluto_sources"]

PAIS_POR_FUENTE = {
    "/religiosos.m3u": "religiosos",
    "/musica.m3u": "musica",
    "/LATAM.m3u": "latam",
    "/CL.m3u": "chile",
    "/PE.m3u": "peru",
    "/PY.m3u": "paraguay",
    "/MX.m3u": "mexico",
    "/ES.m3u": "espana",
    "/EC.m3u": "ecuador",
    "/CR.m3u": "costa rica",
    "/CO.m3u": "colombia",
    "/BR.m3u": "brasil",
    "/BO.m3u": "bolivia",
    "/AR.m3u": "argentina",
    "/VE.m3u": "venezuela",
    "/DO.m3u": "republica dominicana",
}

CATEGORIAS_PAIS = {
    "peru": "Perú",
    "bolivia": "Bolivia",
    "argentina": "Argentina",
    "brasil": "Brasil",
    "colombia": "Colombia",
    "ecuador": "Ecuador",
    "venezuela": "Venezuela",
    "paraguay": "Paraguay",
    "mexico": "México",
    "espana": "España",
    "costa rica": "Costa Rica",
    "republica dominicana": "República Dominicana",
}

def normalizar(s):
    s = unicodedata.normalize("NFD", s or "")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", s.lower()).strip()


def normalizar_nombre_canal(value):
    """Clave de nombre estable para preservar orden entre fuentes con etiquetas distintas."""
    value = normalizar(value)
    value = re.sub(
        r"\s*(?:\[\s*(?:pluto(?:\s*tv)?(?:\s*(?:latam|mx|es|españa))?)\s*\]|\(\s*(?:pluto(?:\s*tv)?(?:\s*(?:latam|mx|es|españa))?)\s*\))\s*$",
        "",
        value,
        flags=re.I,
    )
    value = re.sub(
        r"\s*(?:\[\s*(?:opc(?:ion)?\.?|option)\s*\d+\s*\]|\(\s*(?:opcion|option)\s*\d+\s*\))\s*$",
        "",
        value,
        flags=re.I,
    )
    if not re.match(r"^cartoonito\s+hd\s*\(\s*opc\.?\s*\d+\s*\)$", value, re.I):
        value = re.sub(r"\s*\(\s*opc\.?\s*\d+\s*\)\s*$", "", value, flags=re.I)
    value = re.sub(r"\s*\|\s*(?:cl|co|do|chile)\s*$", "", value, flags=re.I)
    value = re.sub(r"\s*(?:\[\s*v2\s*\]|\(\s*v2\s*\)|v2)\s*$", " 2", value, flags=re.I)
    value = re.sub(
        r"\s+(?:pluto\s*(?:latam|mx|es))$",
        "",
        value,
        flags=re.I,
    )
    value = re.sub(r"[^a-z0-9]+", "", value)
    # [Geo-blocked] es metadato, no parte de la identidad del canal.
    return re.sub(r"geoblocked$", "", value)
TVG_IDS_INVALIDOS = {"", "-1", "0", "none", "null", "na", "n/a", "undefined"}

# Lista blanca estricta: ningún otro canal puede recibir cambios automáticos de logo.
NOMBRES_LOGOS_AUTORIZADOS_PRINCIPAL = {
    "TVN HD (LOCAL)",
    "TV Chile (1080p) [Geo-blocked]",
    "Caracola TV | CL",
    "La Chilena TV ✪ | CL",
    "Radio Rancagua | CL",
    "Radio Ritmovisión TV",
    "MAX Anime (1080p)",
    "Primire Anime",
    "TL+ (El Salvador)",
}
LOGOS_AUTORIZADOS_PRINCIPAL = {
    "TVN HD (LOCAL)": "https://i.imgur.com/3FKZHL4.png",
    "TV Chile (1080p) [Geo-blocked]": "https://i.imgur.com/3FKZHL4.png",
    "Caracola TV | CL": "https://i.imgur.com/QGvfqug.png",
    "La Chilena TV ✪ | CL": "https://i.imgur.com/GHJkxaB.png",
    "Radio Rancagua | CL": "https://i.imgur.com/ZzUc6je.png",
    "MAX Anime (1080p)": "https://upload.wikimedia.org/wikipedia/commons/f/fa/Max_Anime_Logo.png",
    "TL+ (El Salvador)": "https://kift.live/media/avatars/27ffc836-28d5-457b-9ebe-f65b0c2f5fb9/091fff8e-0e9e-46f9-b5ff-50cf24ce481b.png",
}


def tvg_id_valido(value):
    value = normalizar(value)
    return value if value and value not in TVG_IDS_INVALIDOS else ""


def seleccionar_canal_fear_factor(canales):
    """Selecciona exclusivamente Fear Factor con URL HTTP(S) reproducible."""
    return next((
        canal for canal in canales
        if normalizar(canal.get("nombre", "")) == "fear factor"
        and url_es_valida(canal.get("url", ""))
    ), None)

def url_es_valida(url):
    return bool(re.match(r"^https?://", url.strip(), re.I))

def extraer_categoria(linea):
    m = re.search(r'group-title="([^"]*)"', linea, re.I)
    return m.group(1).strip() if m else ""

def normalizar_extinf_linea(linea):
    """Corrige una coma omitida antes del nombre solo si el límite es inequívoco."""
    linea = str(linea or "").strip()
    if linea.upper().startswith("#EXTINF:") and "," not in linea:
        match = re.match(r'^(#EXTINF:.*"[^"]*")\s*(\S.*)$', linea)
        if match and match.group(2).strip():
            linea = f"{match.group(1)},{match.group(2).strip()}"
    return linea
def reemplazar_categoria(extinf, destino):
    if re.search(r'group-title="[^"]*"', extinf, re.I):
        return re.sub(
            r'group-title="[^"]*"',
            f'group-title="{destino}"',
            extinf,
            count=1,
            flags=re.I,
        )
    # Conserva la duración EXTINF existente e inserta group-title después de ella.
    return re.sub(
        r"^(#EXTINF:\s*[^,\s]+)(.*)$",
        lambda match: f'{match.group(1)} group-title="{destino}"{match.group(2)}',
        extinf,
        count=1,
        flags=re.I,
    )

def buscar_categoria_existente(nombre, categorias):
    objetivo = normalizar(nombre)
    if not objetivo:
        return None
    for categoria in categorias:
        if normalizar(categoria) == objetivo:
            return categoria
    return None

def encontrar_categoria_tematica(texto, categorias):
    texto = normalizar(texto)
    reglas = [
        ("ANIME", [r"\banime\b", r"\benergeek\s+fan\b"]),
        ("INFANTILES", [r"\b(infantil|infantiles|kids|kid|teen|nick)\b"]),
        ("DEPORTES", [r"\b(deporte|deportes|sport|sports|futbol|football)\b"]),
        ("MUSICA", [r"\b(musica|music)\b"]),
        ("CINE", [r"\b(cine|peliculas|pelicula|movies|movie|films?)\b"]),
        ("SERIES", [r"\b(series|serie)\b"]),
        ("ENTRETENIMIENTO", [r"\b(entretenimiento|entertainment|reto|reality|realities|concurso|concursos|programa|programas)\b"]),
        ("COMEDIA", [r"\b(comedia|comedy)\b"]),
        ("RELIGIOSOS", [r"\b(religioso|religiosos|religion)\b"]),
        ("DOCUMENTALES", [r"\b(documental|documentales|documentary)\b"]),
        ("NOTICIEROS", [
            r"\b(noticias|noticia|informativos|news|tn|todo noticias)\b",
            r"\brtve\b.*\b(24\s*horas|24h)\b",
            r"\b(24\s*horas|24h)\b.*\brtve\b",
        ]),

    ]
    for candidato, patrones in reglas:
        if any(re.search(p, texto) for p in patrones):
            destino = buscar_categoria_existente(candidato, categorias)
            if destino:
                return destino
    return None

PAISES_GENERICO_IPTVSV = {
    "peru", "bolivia", "argentina", "brasil", "colombia", "ecuador",
    "venezuela", "paraguay", "mexico", "espana", "costa rica",
    "republica dominicana", "chile", "el salvador", "el salvador - tcs", "guatemala", "honduras",
    "nicaragua", "panama", "cuba", "puerto rico", "uruguay"
}


def es_fuente_iptvsv(fuente):
    return fuente == FUENTE_IPTVSV


def es_categoria_pais_generica_iptvsv(categoria):
    c = normalizar(categoria)
    return c in PAISES_GENERICO_IPTVSV or bool(re.match(r"^(el )?(salvador|guatemala|honduras|nicaragua|panama|cuba|puerto rico|uruguay)$", c))


INFORMATIVOS_PRIORITARIOS = [
    r"^cnn chile(?:\b|$)",
    r"^24 horas tvn(?:\b|$)",
    r"^meganoticias(?:\b|$)",
    r"^tn(?:\s|$)",
    r"^n\+\s*mexico(?:\b|$)",
    r"^noticias caracol(?:\b|$)",
    r"^rcn noticias(?:\b|$)",
    r"^telesur$",
    r"^cnn en espanol(?:\b|$)",
    r"^bbc news mundo(?:\b|$)",
    r"^dw espanol(?:\b|$)",
    r"^france 24 espanol(?:\b|$)",
    r"^euronews espanol(?:\b|$)",
    r"^rtve canal 24 horas(?:\b|$)",
    r"^cgtn espanol(?:\b|$)",
    r"^telemundo noticias ahora(?:\b|$)",
    r"^pauta(?: tv)?(?:\b|$)",
]


def indice_prioridad_informativos(nombre):
    nombre = normalizar(nombre)
    for indice, patron in enumerate(INFORMATIVOS_PRIORITARIOS):
        if re.search(patron, nombre, re.I):
            return indice
    return None


def es_canal_prioritario_informativos(nombre):
    return indice_prioridad_informativos(nombre) is not None


REGIONALES_INFORMATIVOS = (
    "monterrey", "guadalajara", "tijuana", "culiacan", "los mochis",
    "mazatlan", "ciudad obregon", "neuquen", "andalucia", "santo domingo",
    "loja", "quito", "pichincha", "santiago", "la paz", "copiapo",
    "atacama", "antofagasta", "vina del mar", "valparaiso", "rancagua",
    "o'higgins", "constitucion", "maule", "concepcion", "bio bio",
    "coyhaique", "aysen", "misiones", "resistencia", "chaco", "santa fe",
    "san luis", "buenos aires", "la plata", "santa clara del mar",
    "tres arroyos", "puan", "punta arenas", "magallanes", "fuengirola",
    "malaga", "ciudad real", "castilla-la mancha", "chiclayo",
    "lambayeque", "la costa", "nuble", "linares", "california",
    "florida", "noreste", "texas",
)


def es_regional_informativos(nombre):
    if es_canal_prioritario_informativos(nombre):
        return False
    nombre = normalizar(nombre)
    if (
        re.match(r"^telesur(?:\s+english)?\s*\|\s*ve\b", nombre)
        or re.match(r"^telesur costa rica\b", nombre)
    ):
        return True
    if re.match(r"^telemundo noticias (california|florida|noreste|texas)\b", nombre):
        return True
    if any(ubicacion in nombre for ubicacion in REGIONALES_INFORMATIVOS):
        return True

    paises = {
        "argentina", "bolivia", "brasil", "chile", "colombia", "costa rica",
        "cuba", "ecuador", "el salvador", "espana", "estados unidos",
        "guatemala", "honduras", "mexico", "nicaragua", "panama", "paraguay",
        "peru", "puerto rico", "republica dominicana", "uruguay", "venezuela",
    }
    for ubicacion in re.findall(r"\(([^)]*)\)", nombre):
        if "nacional" in ubicacion or "internacional" in ubicacion:
            continue
        partes = [
            parte.strip()
            for parte in re.split(r"\s*[-/]\s*", ubicacion)
            if parte.strip()
        ]
        if len(partes) >= 2:
            if any(parte in paises for parte in partes) and any(parte not in paises for parte in partes):
                return True
            if all(parte not in paises for parte in partes):
                return True
    return False


def determinar_destino_iptvsv(categoria, nombre, categorias):
    """Conserva la carpeta de origen salvo prioridades informativas y alias explícitos."""
    categoria = (categoria or "").strip()
    if not categoria:
        return None

    categoria_norm = normalizar(categoria)
    if categoria_norm == "telemundo noticias" or es_canal_prioritario_informativos(nombre):
        return buscar_categoria_existente("Noticieros", categorias)

    tema = encontrar_categoria_tematica(nombre, categorias)
    if tema and normalizar(tema) in {"noticieros", "informativos"}:
        return tema

    aliases = {
        "chile": "CHILE",
        "el salvador": "EL Salvador",
        "el salvador - tcs": "EL Salvador",
        "el salvador local": "EL Salvador",
        "tv chichicasteca": "Guatemala",
        "cine / peliculas": "Películas",
        "cine / peliculas premium": "Películas Premium",
        "documentales y cultura": "Documentales",
        "doramas / asia": "Doramas",
        "entretenimiento / cine / series": "Entretenimiento",
        "documentales": "Documentales",
        "infantil": "Infantiles",
        "teen": "Infantiles",
        "noticias": "Noticieros",
        "informativos": "Noticieros",
        "tecnologia": "Entretenimiento",
    }
    if categoria_norm == "tv mas importantes de cada pais":
        return buscar_categoria_existente("TV MÁS IMPORTANTES DE CADA PAÍS", categorias)
    return buscar_categoria_existente(aliases.get(categoria_norm, categoria), categorias)
def validar_integridad_iptvsv(lineas, canales, categorias):
    """Barrera bloqueante para impedir que IPTVSV vuelva a perder categorías.

    Reglas:
      - La URL es la identidad del canal para deduplicación.
      - Si una URL de IPTVSV ya existe, su categoría debe coincidir con la
        categoría de origen, salvo alias canónicos explícitos.
      - Una categoría IPTVSV no-país no puede desaparecer de la principal
        mientras la fuente siga aportando canales de esa categoría.
      - Si la misma URL aparece en IPTVSV con categorías distintas, se detiene
        la actualización en lugar de elegir una categoría arbitrariamente.
      - Las categorías-país genéricas siguen excluidas por regla del proyecto.
    """
    urls_conflictivas_cuarentena = {
        "https://183.giatvcdn.com/giatvplayout7/giatv-209474/playlist.m3u8":
            "IPTVSV repite la misma URL como Delmi (Anime) y Laika Channel (ES) (Infantiles)",
    }
    canales_antes_cuarentena = len(canales)
    canales[:] = [
        canal for canal in canales
        if (canal.get("url") or "").strip() not in urls_conflictivas_cuarentena
    ]
    urls_cuarentena = canales_antes_cuarentena - len(canales)
    if urls_cuarentena:
        print("[IPTVSV][CUARENTENA] Se omiten registros con categoría ambigua; se preservan los canales actuales.")

    por_url = defaultdict(set)
    for canal in canales:
        url = (canal.get("url") or "").strip()
        categoria = (canal.get("categoria") or "").strip()
        if url and categoria:
            por_url[url].add(categoria)

    conflictos_fuente = {
        url: sorted(cats)
        for url, cats in por_url.items()
        if len({normalizar(c) for c in cats}) > 1
    }
    if conflictos_fuente:
        muestra = list(conflictos_fuente.items())[:10]
        raise RuntimeError(
            "IPTVSV BLOQUEADO: una misma URL trae categorías distintas en la fuente: "
            + "; ".join(f"{u} => {cats}" for u, cats in muestra)
        )

    # Construir mapa URL -> categorías actuales de la principal.
    actual_por_url = defaultdict(set)
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            i += 1
            continue
        extinf = lineas[i]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1
        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            actual_por_url[lineas[j].strip()].add(extraer_categoria(extinf))
            i = j + 1
        else:
            i = j

    errores = []
    categorias_faltantes = set()
    for categoria in sorted({c.get("categoria", "").strip() for c in canales if c.get("categoria", "").strip()}):
        if es_categoria_pais_generica_iptvsv(categoria):
            continue
        destino = determinar_destino_iptvsv(categoria, "", categorias)
        if not destino:
            categorias_faltantes.add(categoria)

    if categorias_faltantes:
        raise RuntimeError(
            "IPTVSV BLOQUEADO: faltan en la principal categorías de origen "
            "no-país que la fuente sigue usando: "
            + ", ".join(sorted(categorias_faltantes))
        )

    for canal in canales:
        url = (canal.get("url") or "").strip()
        categoria = (canal.get("categoria") or "").strip()
        if not url or not categoria or es_categoria_pais_generica_iptvsv(categoria):
            continue
        destino = determinar_destino_iptvsv(categoria, canal.get("nombre", ""), categorias)
        if not destino:
            continue
        actuales = actual_por_url.get(url, set())
        if not actuales:
            continue
        if any(normalizar(actual) != normalizar(destino) for actual in actuales):
            errores.append(
                f"{url} :: fuente='{categoria}' :: principal={sorted(actuales)} :: esperado='{destino}'"
            )

    if errores:
        muestra = errores[:20]
        raise RuntimeError(
            "IPTVSV BLOQUEADO: se detectaron canales existentes en una "
            "categoría distinta de la fuente. "
            + " | ".join(muestra)
        )

    return {
        "urls_fuente": len(por_url),
        "categorias_faltantes": len(categorias_faltantes),
        "conflictos_fuente": len(conflictos_fuente),
        "urls_cuarentena": urls_cuarentena,
        "errores_categoria": len(errores),
    }


def reclasificar_iptvsv_existente(lineas, canales, categorias):
    """Hace que la categoría declarada por IPTV-SV mande también para URLs ya existentes.

    No duplica enlaces. Solo cambia group-title de una URL que ya estaba en la
    principal. Telemundo Noticias y Sky Sports permanecen protegidos porque
    esas carpetas fueron definidas como canónicas para sus enlaces.
    """
    destino_por_url = {}
    conflictos = 0

    for canal in canales:
        url = (canal.get("url") or "").strip()
        if not url:
            continue
        destino = determinar_destino_iptvsv(
            canal.get("categoria", ""),
            canal.get("nombre", ""),
            categorias,
        )
        if not destino:
            continue
        anterior = destino_por_url.get(url)
        if anterior and normalizar(anterior) != normalizar(destino):
            conflictos += 1
            continue
        destino_por_url[url] = destino

    salida = []
    movidos = 0
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            salida.append(lineas[i])
            i += 1
            continue

        extinf = lineas[i]
        bloque = [extinf]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            bloque.append(lineas[j])
            j += 1

        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            url = lineas[j].strip()
            bloque.append(url)
            j += 1

            destino = destino_por_url.get(url)
            actual = extraer_categoria(extinf)
            if destino and normalizar(actual) != normalizar(destino):
                bloque[0] = reemplazar_categoria(extinf, destino)
                movidos += 1

        salida.extend(bloque)
        i = j

    return salida, movidos, conflictos

# Identidades editoriales protegidas. Esta lista es la única fuente de verdad
# para los clasificadores del alimentador y la sincronización incremental.
CLAVES_CANALES_COMPETENCIA_PROTEGIDOS = (
    "americanninjawarrior",
    "ninjawarrior",
    "plutotvcompetencias",
    "wipeout",
    "survivormexico",
    "desafiosuperhumanos",
    "americangladiators",
    "sharktankmexico",
    "minutoparaganar",
    "escapeperfecto",
    "monsterjam",
    "wwenxt",
    "dogelcazarrecompensas",
    "masterchef",
    "hellskitchen",
    "robotwars",
    "fearfactor",
)


def es_canal_competencia_protegido(nombre):
    """Reconoce franquicias de Competencia sin absorber señales regionales de Brasil."""
    nombre_clave = re.sub(r"[^a-z0-9]+", "", normalizar(nombre or ""))
    # MasterChef Brasil Profissionais y Mais MasterChef Brasil son señales
    # regionales brasileñas: su carpeta Brasil se conserva, no se reclasifican.
    if "masterchef" in nombre_clave and ("brasil" in nombre_clave or "brazil" in nombre_clave):
        return False
    return bool(nombre_clave) and any(
        clave in nombre_clave for clave in CLAVES_CANALES_COMPETENCIA_PROTEGIDOS
    )


def forzar_categoria_competencia_protegida(lineas):
    """Corrige group-title de todas las entradas protegidas sin tocar URL/logo."""
    salida = list(lineas)
    movidos = 0
    for indice, extinf in enumerate(salida):
        if not extinf.startswith("#EXTINF"):
            continue
        if es_canal_competencia_protegido(extraer_nombre(extinf)):
            if normalizar(extraer_categoria(extinf)) != "competencia":
                salida[indice] = reemplazar_categoria(extinf, "Competencia")
                movidos += 1
    return salida, movidos


def validar_categoria_competencia_protegida(lineas):
    """Falla cerrado si un canal editorial protegido sale de Competencia."""
    errores = []
    for indice, extinf in enumerate(lineas):
        if not extinf.startswith("#EXTINF"):
            continue
        nombre = extraer_nombre(extinf)
        if es_canal_competencia_protegido(nombre):
            categoria = extraer_categoria(extinf)
            if normalizar(categoria) != "competencia":
                errores.append((indice + 1, nombre, categoria))
    if errores:
        detalle = "; ".join(
            f"línea {linea}: {nombre!r} quedó en {categoria or '[sin categoría]'}"
            for linea, nombre, categoria in errores
        )
        raise RuntimeError(
            "BLINDAJE COMPETENCIA FALLIDO: canales protegidos fuera de Competencia: "
            + detalle
        )
    return True


def categoria_forzada_por_nombre(nombre):
    """Categorías editoriales fijas para canales que no deben cambiar de carpeta."""
    nombre_norm = normalizar(nombre or "")
    if es_canal_competencia_protegido(nombre):
        return "Competencia"
    if nombre_norm.startswith("pauta"):
        return "Noticieros"
    if re.match(r"^chocolate\s*fm\b", nombre_norm):
        return "Música"
    if "zoom tecnologico" in nombre_norm:
        return "Entretenimiento"
    if nombre_norm.startswith("cine western") or re.match(r"^west(?:\b|\s|\()", nombre_norm):
        return "Entretenimiento"
    return None


def determinar_destino(categoria, nombre, pais_fuente, categorias):
    texto = normalizar(f"{categoria or ''} {nombre or ''}")
    categoria_norm = normalizar(categoria or "")
    categoria_forzada = categoria_forzada_por_nombre(nombre)
    if categoria_forzada:
        destino_forzado = buscar_categoria_existente(categoria_forzada, categorias)
        if destino_forzado:
            return destino_forzado
    if categoria_norm == "informativos":
        return buscar_categoria_existente("Noticieros", categorias)
    if categoria_norm == "tecnologia":
        return buscar_categoria_existente("Entretenimiento", categorias)

    if pais_fuente == "religiosos":
        return buscar_categoria_existente("RELIGIOSOS", categorias)

    if pais_fuente == "musica":
        return buscar_categoria_existente("MÚSICA", categorias)

    # Excepción explícita: Pluto España no debe entrar en Anime.
    if pais_fuente == "espana" and re.search(r"\banime\b", texto):
        return buscar_categoria_existente("España", categorias)

    # La temática comprobable prevalece sobre el país: noticias a Informativos,
    # novelas a Novelas, deportes a Deportes, etc. País solo es fallback.
    if es_canal_prioritario_informativos(nombre):
        destino = buscar_categoria_existente("Noticieros", categorias)
        if destino:
            return destino

    destino_tematico = encontrar_categoria_tematica(texto, categorias)
    if destino_tematico and normalizar(destino_tematico) != "general":
        return destino_tematico

    # LATAM/Chile y los demás países solo se usan cuando no hay temática clara.
    if pais_fuente == "chile":
        return buscar_categoria_existente("CHILE", categorias)

    if pais_fuente in CATEGORIAS_PAIS:
        destino = buscar_categoria_existente(CATEGORIAS_PAIS[pais_fuente], categorias)
        if destino:
            return destino

    aliases = {
        "peru": ["peru"],
        "bolivia": ["bolivia"],
        "argentina": ["argentina"],
        "brasil": ["brasil", "brazil"],
        "colombia": ["colombia"],
        "ecuador": ["ecuador"],
        "venezuela": ["venezuela"],
        "paraguay": ["paraguay"],
        "mexico": ["mexico"],
        "espana": ["espana", "spain"],
        "costa rica": ["costa rica"],
        "republica dominicana": ["republica dominicana", "dominican republic"],
        "chile": ["chile"],
    }
    for pais, nombres in aliases.items():
        if any(normalizar(alias) in texto for alias in nombres):
            # Chile usa CHILE como destino, pero no se agrega al mapa general
            # de países: esa colección también controla el orden final y CHILE
            # debe permanecer siempre en la primera posición.
            categoria_destino = "CHILE" if pais == "chile" else CATEGORIAS_PAIS[pais]
            destino = buscar_categoria_existente(categoria_destino, categorias)
            if destino:
                return destino

    return None


def canal_excluido_pluto_es(fuente, canal):
    """Aplica exclusiones regionales explícitas sin borrar versiones LATAM."""
    categoria = normalizar(canal.get("categoria", ""))
    extinf = canal.get("extinf", "")
    tvg_name = re.search(r'tvg-name="([^"]*)"', extinf, re.I)
    nombre = normalizar(
        (tvg_name.group(1) if tvg_name else "") + " " +
        (canal.get("nombre") or extraer_nombre(extinf))
    )
    fuente_es = "pluto_es.m3u" in (fuente or "").lower()
    variante_espana = bool(re.search(r"\b(?:españa|spain)\b", nombre))
    pitufo_es = (
        ("pitufo tv" in nombre or "los pitufos" in nombre)
        and bool(re.search(r"\b(?:es|españa|spain)\b", nombre))
    )
    if categoria == "anime" and variante_espana:
        return True
    if pitufo_es:
        return True
    if fuente_es and (categoria == "anime" or "los pitufos" in nombre):
        return True
    return False


def determinar_destino_pluto(categoria, nombre, categorias):
    """
    Decide dónde va un canal Pluto respetando primero la carpeta declarada
    por Pluto y luego la temática de esa carpeta.

    Excepción fija: Pluto TV Brazil es contenido en portugués y va
    exclusivamente a la carpeta-país Brasil, nunca a una carpeta temática
    de la lista en español.

    Prioridad:
      1) Si la carpeta de Pluto coincide con una carpeta existente, usarla.
      2) Si la carpeta/nombre indica una temática (ANIME, INFANTILES, CINE,
         etc.), usar la carpeta temática existente.
      3) Si no hay coincidencia, el llamador conserva la categoría original
         de Pluto y la agrega al final.

    La deduplicación se hace globalmente por URL, por lo que:
      - tres Pokémon Pluto con tres URLs distintas => entran los 3;
      - la misma URL repetida en otra lista => entra solo 1.
    """
    categoria = (categoria or "").strip()
    nombre = (nombre or "").strip()
    texto = normalizar(f"{categoria} {nombre}")
    categoria_norm = normalizar(categoria)
    categoria_forzada = categoria_forzada_por_nombre(nombre)
    if categoria_forzada:
        return buscar_categoria_existente(categoria_forzada, categorias)
    if categoria_norm == "informativos":
        return buscar_categoria_existente("Noticieros", categorias)
    if categoria_norm == "tecnologia":
        return buscar_categoria_existente("Entretenimiento", categorias)

    # Pluto TV Brazil: exclusivamente carpeta-país Brasil.
    if re.search(r"\b(pluto\s*tv\s*)?(brazil|brasil)\b", texto):
        destino_brasil = buscar_categoria_existente("Brasil", categorias)
        return destino_brasil

    # NUNCA crear ni respetar una carpeta genérica "Pluto TV".
    # Se clasifica por nombre/tema y, si no hay destino seguro, se omite
    # para evitar que vuelva a aparecer esa carpeta.
    if normalizar(categoria) == "pluto tv":
        destino_especial = destino_especial_total_otros(nombre, categoria, categorias)
        if destino_especial and normalizar(destino_especial) != "pluto tv":
            return destino_especial
        return None

    exacta = buscar_categoria_existente(categoria, categorias)
    if exacta:
        return exacta

    destino_tematico = encontrar_categoria_tematica(
        f"{categoria} {nombre}",
        categorias,
    )
    return destino_tematico if destino_tematico else None

def construir_bloque(canal, destino):
    bloque = [
        reemplazar_categoria(canal["extinf"], destino),
    ]
    bloque.extend(canal.get("extras", []))
    bloque.append(canal["url"].strip())
    return bloque

def encontrar_rango_categoria(lineas, categoria):
    objetivo = normalizar(categoria)
    inicio = fin = None
    for i, linea in enumerate(lineas):
        if not linea.startswith("#EXTINF"):
            continue
        cat = normalizar(extraer_categoria(linea))
        if cat == objetivo:
            if inicio is None:
                inicio = i
            fin = i
        elif inicio is not None:
            break
    return (inicio, fin) if inicio is not None else None

def categorias_de_lineas(lineas):
    categorias = []
    for linea in lineas:
        if linea.startswith("#EXTINF"):
            cat = extraer_categoria(linea)
            if cat and not any(normalizar(cat) == normalizar(x) for x in categorias):
                categorias.append(cat)
    return categorias

def mapa_urls_principal(lineas):
    urls = set()
    for linea in lineas:
        if url_es_valida(linea.strip()):
            urls.add(linea.strip())
    return urls

def identidad_pluto(extinf, url):
    """
    Identidad estable de un canal Pluto:
      1) tvg-id, cuando existe;
      2) channel ID embebido en la URL;
      3) sin ID, no se fuerza deduplicación por nombre.
    Esto permite conservar canales con el mismo nombre pero IDs Pluto
    realmente distintos, y eliminar copias regionales del mismo canal.
    """
    m_id = re.search(r'tvg-id="([^"]+)"', extinf or "", re.I)
    if m_id and m_id.group(1).strip():
        return "id:" + m_id.group(1).strip().lower()
    cid = extraer_pluto_id(url)
    return "id:" + cid if cid else ""

def reclasificar_pluto_existente(lineas, session):
    """
    Revisa TODOS los Pluto que ya están en la principal y sincroniza su
    carpeta con la categoría declarada por nuestras listas Pluto propias.

    Esto corrige el caso en que un canal Pluto ya existía en la principal
    bajo una carpeta genérica (por ejemplo RETRO/COMPETENCIA/otra) pero la
    fuente oficial propia lo declara en una carpeta temática concreta.

    No cambia URL, nombre, logo ni otros metadatos: solo group-title.
    No elimina canales.
    """
    categorias_fuente = {}
    errores = 0

    # Pluto LATAM es la referencia temática principal. Las listas regionales
    # complementan, pero nunca deben sobrescribir una categoría ya declarada
    # por LATAM. Brasil se corrige después con su regla específica.
    fuentes_pluto_ordenadas = ordenar_fuentes_pluto()

    for fuente in fuentes_pluto_ordenadas:
        try:
            r = session.get(fuente, timeout=30)
            r.raise_for_status()
            for canal in parsear_m3u(r.text):
                identidad = identidad_pluto(
                    canal.get("extinf", ""),
                    canal.get("url", ""),
                )
                categoria = (canal.get("categoria") or "").strip()
                if identidad and categoria:
                    # LATAM conserva prioridad general; la fuente curada puede
                    # imponer la carpeta explícita de sus canales seleccionados.
                    if fuente == FUENTE_PLUTO_COMPETENCIA:
                        categorias_fuente[identidad] = categoria
                    else:
                        categorias_fuente.setdefault(identidad, categoria)
        except Exception as e:
            errores += 1
            print(f"  -> No se pudo consultar Pluto para sincronizar carpetas: {fuente} :: {e}")

    categorias_actuales = categorias_de_lineas(lineas)
    salida = []
    movidos = 0
    por_categoria = defaultdict(int)
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            salida.append(lineas[i])
            i += 1
            continue

        extinf = lineas[i]
        bloque = [extinf]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            bloque.append(lineas[j])
            j += 1

        if j >= len(lineas) or not url_es_valida(lineas[j].strip()):
            salida.extend(bloque)
            i = j
            continue

        url = lineas[j].strip()
        bloque.append(url)
        j += 1

        if not es_url_pluto(url):
            salida.extend(bloque)
            i = j
            continue

        identidad = identidad_pluto(extinf, url)
        categoria_fuente = categorias_fuente.get(identidad)
        if not categoria_fuente:
            salida.extend(bloque)
            i = j
            continue

        nombre_canal = extraer_nombre(extinf)
        categoria_forzada = categoria_forzada_por_nombre(nombre_canal)
        destino = (
            buscar_categoria_existente(categoria_forzada, categorias_actuales)
            if categoria_forzada
            else buscar_categoria_existente(categoria_fuente, categorias_actuales)
        )
        if not destino:
            salida.extend(bloque)
            i = j
            continue

        categoria_actual = extraer_categoria(extinf)
        if normalizar(categoria_actual) != normalizar(destino):
            bloque[0] = reemplazar_categoria(extinf, destino)
            movidos += 1
            por_categoria[destino] += 1
            if not any(normalizar(c) == normalizar(destino) for c in categorias_actuales):
                categorias_actuales.append(destino)

        salida.extend(bloque)
        i = j

    return salida, movidos, errores, dict(por_categoria)


def deduplicar_pluto_existente(lineas):
    """
    Elimina solo copias Pluto con el MISMO enlace de acceso.
    No deduplica por channel ID: dos regiones pueden compartir ID pero
    entregar URLs de acceso distintas y ambas deben conservarse.
    """
    salida = []
    urls_vistos = set()
    eliminados = 0
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            salida.append(lineas[i])
            i += 1
            continue

        extinf = lineas[i]
        bloque = [extinf]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            bloque.append(lineas[j])
            j += 1

        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            url = lineas[j].strip()
            bloque.append(url)
            j += 1

            if es_url_pluto(url):
                # Una misma señal puede estar autorizada en carpetas distintas
                # (por ejemplo, WWE NXT en Competencia y Deportes). Solo se
                # elimina una repetición dentro de la misma categoría.
                clave = (url, normalizar(extraer_categoria(extinf)))
                if clave in urls_vistos:
                    eliminados += 1
                    i = j
                    continue
                urls_vistos.add(clave)

        salida.extend(bloque)
        i = j

    return salida, eliminados

def auditar_urls_pluto(lineas, ahora=None):
    """Cuenta el inventario Pluto y su estado JWT sin exponer tokens."""
    from collections import Counter

    ahora = time.time() if ahora is None else ahora
    urls = []
    total_pluto = con_jwt = sin_jwt = expirados = renovar = invalidos = 0
    por_region = defaultdict(int)
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            i += 1
            continue
        extinf = lineas[i]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1
        if j >= len(lineas):
            i = j
            continue
        # Si falta la URL de este bloque, no saltarse el siguiente #EXTINF.
        if lineas[j].startswith("#EXTINF"):
            i = j
            continue
        url = lineas[j].strip()
        if not url_es_valida(url):
            i = j + 1
            continue
        # La identidad duplicada se evalúa dentro de cada carpeta. Una
        # URL compartida entre categorías distintas puede ser intencional.
        urls.append((url, normalizar(extraer_categoria(extinf))))
        if es_url_pluto(url):
            total_pluto += 1
            country = re.search(r"(?:[?&])country=([A-Za-z]{2})", url, re.I)
            por_region[(country.group(1).upper() if country else "SIN_COUNTRY")] += 1
            jwt = re.search(r"(?:[?&])jwt=([^&]+)", url, re.I)
            if not jwt:
                sin_jwt += 1
            else:
                con_jwt += 1
                token_parts = jwt.group(1).split(".")
                try:
                    if len(token_parts) != 3:
                        raise ValueError("JWT incompleto")
                    payload = token_parts[1]
                    payload += "=" * ((4 - len(payload) % 4) % 4)
                    data = json.loads(base64.urlsafe_b64decode(payload.encode("ascii")).decode("utf-8"))
                    exp = data.get("exp")
                    if isinstance(exp, str) and exp.isdigit():
                        exp = int(exp)
                    if not isinstance(exp, (int, float)):
                        raise ValueError("JWT sin exp")
                    if exp <= ahora:
                        expirados += 1
                    elif exp <= ahora + 5 * 60 * 60:
                        renovar += 1
                except Exception:
                    invalidos += 1
        i = j + 1

    duplicados = sum(count - 1 for count in Counter(urls).values() if count > 1)
    return {
        "pluto_total": total_pluto,
        "pluto_con_jwt": con_jwt,
        "pluto_sin_jwt": sin_jwt,
        "jwt_expirados": expirados,
        "jwt_por_vencer_5h": renovar,
        "jwt_no_decodificables": invalidos,
        "urls_exactas_duplicadas": duplicados,
        "pluto_por_country": dict(sorted(por_region.items())),
    }


def deduplicar_urls_exactas(lineas):
    """Elimina URL exactas repetidas dentro de una misma categoría.

    Conserva una URL compartida entre carpetas diferentes cuando la
    clasificación es intencional. Mantiene íntegro el primer bloque de cada
    combinación URL/categoría, incluidos sus metadatos y opciones.
    """
    salida = []
    urls_vistas = set()
    eliminados = 0
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            salida.append(lineas[i])
            i += 1
            continue

        bloque = [lineas[i]]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            bloque.append(lineas[j])
            j += 1

        url = lineas[j].strip() if j < len(lineas) and url_es_valida(lineas[j].strip()) else ""
        if url:
            bloque.append(lineas[j])
            j += 1
            clave = (url, normalizar(extraer_categoria(bloque[0])))
            if clave in urls_vistas:
                eliminados += 1
                i = j
                continue
            urls_vistas.add(clave)

        salida.extend(bloque)
        i = j

    return salida, eliminados


def deduplicar_pluto_por_prioridad(lineas, canales_por_id):
    """
    Consolida bloques del mismo channel ID sin perder URLs alternativas.
    La renovación LATAM > ES > MX ya se aplica antes; aquí se conserva un
    bloque principal y cada URL distinta como opción consecutiva.
    """
    patron_opcion = r"(?:\[\s*(?:opci[oó]n|opc|option)\s*\d+\s*\]|\(\s*(?:opci[oó]n|opc|option)\s*\d+\s*\)|\s+(?:opci[oó]n|opc|option)\s*\d+)\s*$"

    def es_opcion(extinf):
        return bool(re.search(patron_opcion, extraer_nombre(extinf), re.I))

    def quitar_sufijo_opcion(extinf):
        coma = extinf.find(",")
        if coma < 0:
            return extinf
        nombre = re.sub(patron_opcion, "", extinf[coma + 1:], flags=re.I).rstrip()
        return extinf[:coma + 1] + nombre

    def etiquetar_opcion(extinf, numero):
        return quitar_sufijo_opcion(extinf) + f" (OPCIÓN {numero})"

    bloques = []
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            bloques.append((lineas[i:i+1], "", "", False))
            i += 1
            continue

        inicio = i
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1
        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            j += 1

        bloque = lineas[inicio:j]
        url = ""
        if j > inicio + 1 and url_es_valida(bloque[-1].strip()):
            url = bloque[-1].strip()
        identidad = identidad_pluto(bloque[0], url) if url and es_url_pluto(url) else ""
        bloques.append((bloque, identidad, url, bool(identidad)))
        i = j

    grupos = defaultdict(list)
    for idx, (bloque, identidad, url, es_pluto_id) in enumerate(bloques):
        if es_pluto_id:
            grupos[identidad].append((idx, url, es_opcion(bloque[0]), bloque))

    emitir_en = {}
    eliminar = set()
    eliminados = 0

    for identidad, items in grupos.items():
        if len(items) <= 1:
            continue

        # La primera señal sin sufijo es la base; si solo hay opciones,
        # se promueve la primera para no dejar una familia sin canal principal.
        primarios = [item for item in items if not item[2]]
        principal = primarios[0] if primarios else items[0]
        primer_indice = items[0][0]
        bloque_principal = list(principal[3])
        if es_opcion(bloque_principal[0]):
            bloque_principal[0] = quitar_sufijo_opcion(bloque_principal[0])

        url_principal = principal[1]
        urls_vistas = {url_principal}
        opciones = []
        siguiente_opcion = 2

        for item in items:
            if item[0] == principal[0]:
                continue
            _, url, _, bloque = item
            if not url or url in urls_vistas:
                eliminados += 1
                continue

            # Normalizar todas las alternativas al formato que reconocen
            # los pasos de reubicación y agrupación: (OPCIÓN n).
            bloque_opcion = list(bloque)
            bloque_opcion[0] = etiquetar_opcion(bloque_opcion[0], siguiente_opcion)
            siguiente_opcion += 1
            opciones.append(bloque_opcion)
            urls_vistas.add(url)

        emitir_en[primer_indice] = [bloque_principal, *opciones]
        for idx, _, _, _ in items:
            if idx != primer_indice:
                eliminar.add(idx)

    salida = []
    for idx, (bloque, identidad, url, es_pluto_id) in enumerate(bloques):
        if idx in eliminar:
            continue
        if idx in emitir_en:
            for bloque_emitir in emitir_en[idx]:
                salida.extend(bloque_emitir)
        else:
            salida.extend(bloque)

    return salida, eliminados

def mover_pluto_brasil_a_brasil(lineas, session):
    """Compatibilidad histórica: ya no consulta ni crea una fuente Pluto BR."""
    return lineas, 0, 0

def extraer_pluto_id(url):
    """Obtiene el channel ID de URLs Pluto directas y jmp2.uk/plu-ID."""
    valor = url or ""
    m = re.search(r"/channel[s]?/([a-f0-9]{20,})", valor, re.I)
    if not m:
        m = re.search(r"/plu-([a-f0-9]{20,})", valor, re.I)
    return m.group(1).lower() if m else ""


def identidades_pluto(extinf, url):
    """Devuelve todas las identidades disponibles, no solo la preferida.

    En algunas M3U el tvg-id es un alias EPG y no coincide con el channel ID
    de la URL Pluto. Ambos identificadores deben poder reconocer la misma
    entrada al comprobar cobertura tras la normalización.
    """
    identidades = set()
    match = re.search(r'tvg-id="([^"]+)"', extinf or "", re.I)
    if match and match.group(1).strip():
        identidades.add("id:" + match.group(1).strip().lower())
    channel_id = extraer_pluto_id(url)
    if channel_id:
        identidades.add("id:" + channel_id)
    return identidades


def calcular_ids_pluto_faltantes(ids_requeridos, aliases_fuente, aliases_finales):
    """Exige que cada ID fuente sobreviva por al menos uno de sus alias."""
    return {
        identidad
        for identidad in ids_requeridos
        if not (aliases_fuente.get(identidad, {identidad}) & aliases_finales)
    }


def es_url_pluto(url):
    """Detecta URLs de streaming Pluto sin considerar el dominio."""
    u = (url or "").lower()
    return (
        "pluto.tv" in u
        or ("stitcher" in u and "pluto" in u)
        or ("pluto" in u and ("/channel/" in u or "/channels/" in u))
        or "jmp2.uk/plu-" in u
    )


def obtener_ids_pluto_existentes(lineas):
    """Identifica todos los IDs Pluto ya presentes para excluirlos del guardia de orden normal.

    El reubicador Pluto mueve deliberadamente los bloques Pluto al final de su
    categoría. Esos movimientos no deben confundirse con una reordenación de
    canales normales; el orden relativo de canales no-Pluto sigue protegido.
    """
    ids = set()
    for index, linea in enumerate(lineas):
        if not linea.startswith("#EXTINF"):
            continue
        j = index + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1
        if j >= len(lineas):
            continue
        url = lineas[j].strip()
        if not es_url_pluto(url):
            continue
        # El ID de URL y tvg-id pueden ser distintos en fuentes externas.
        # Excluir ambos evita que una reubicación Pluto parezca reordenar un
        # canal normal cuando su tvg-id no coincide con el channel ID.
        channel_id = extraer_pluto_id(url)
        if channel_id:
            ids.add(channel_id)
        match = re.search(r'tvg-id="([^"]+)"', linea, re.I)
        tvg_id = match.group(1).strip().lower() if match else ""
        if tvg_id:
            ids.add(tvg_id)
    return ids


def cargar_catalogo_pluto_propio(session):
    """Carga LATAM/ES/MX y catálogos regionales extra solo para renovar tokens."""
    por_id = {}
    por_nombre = {}
    por_region = defaultdict(dict)
    errores = 0
    fuentes_ok = 0

    for fuente in FUENTES_PLUTO_CATALOGO:
        try:
            r = session.get(fuente, timeout=30)
            r.raise_for_status()
            canales = parsear_m3u(r.text)
            minimo = PLUTO_CATALOGO_MINIMOS.get(fuente, 1)
            if len(canales) < minimo:
                errores += 1
                print(
                    f"  -> Catálogo Pluto incompleto ({len(canales)}/{minimo}); "
                    f"se protege la maestra: {fuente}"
                )
                continue
            fuentes_ok += 1

            if fuente == FUENTE_PLUTO_ALTERNATIVAS:
                region = "mx"
            else:
                m_region = re.search(r"pluto_([a-z]+)\.m3u$", fuente)
                region = m_region.group(1) if m_region else "all"

            for canal in canales:
                url = canal["url"].strip()
                if not url:
                    continue
                nombre = normalizar(canal.get("nombre", ""))
                m_id = re.search(r'tvg-id="([^"]+)"', canal["extinf"], re.I)
                tvg_id = m_id.group(1).strip().lower() if m_id else ""
                url_id = extraer_pluto_id(url)

                # Guardar ambas identidades: algunos tvg-id son alias EPG y
                # no coinciden con el channel ID real incluido en la URL.
                ids = []
                if tvg_id:
                    ids.append(tvg_id)
                if url_id and url_id not in ids:
                    ids.append(url_id)

                # El parámetro country del JWT indica el mercado de entrega,
                # no necesariamente el nombre de la playlist regional. LATAM
                # publica señales con country=MX y country=CL; registrar esos
                # alias permite reconocer huérfanos expirados solo cuando el
                # catálogo que cubre ese mercado se descargó completo.
                regiones_cubiertas = {region}
                country_match = re.search(r"(?:[?&])country=([A-Za-z]{2})", url, re.I)
                if country_match:
                    regiones_cubiertas.add(country_match.group(1).lower())
                for cid in ids:
                    # LATAM aparece primero y gana en el catálogo global.
                    por_id.setdefault(cid, canal)
                    for region_alias in regiones_cubiertas:
                        por_region[region_alias].setdefault(cid, canal)
                if nombre:
                    por_nombre.setdefault(nombre, canal)
        except Exception as e:
            errores += 1
            print(f"  -> No se pudo cargar Pluto propio: {fuente} :: {e}")

    catalogo_completo = (
        errores == 0
        and fuentes_ok == len(FUENTES_PLUTO_CATALOGO)
        and bool(por_id)
    )
    return por_id, por_nombre, por_region, errores, catalogo_completo


def jwt_expirado_en_url(url, ahora=None):
    """Devuelve True solo cuando el JWT de la URL se puede leer y ya venció."""
    m = re.search(r"(?:[?&])jwt=([^&]+)", url or "", re.I)
    if not m:
        return False
    partes = m.group(1).split(".")
    if len(partes) < 2:
        return False
    payload = partes[1]
    payload += "=" * ((4 - len(payload) % 4) % 4)
    try:
        datos = json.loads(base64.urlsafe_b64decode(payload.encode("ascii")).decode("utf-8"))
        exp = datos.get("exp")
        if isinstance(exp, str) and exp.isdigit():
            exp = int(exp)
        return isinstance(exp, (int, float)) and exp <= (ahora or time.time())
    except Exception:
        return False

def jwt_necesita_renovacion_en_url(url, margen_segundos=5 * 60 * 60, ahora=None):
    """True si el JWT vence ahora o dentro del margen preventivo configurado."""
    m = re.search(r"(?:[?&])jwt=([^&]+)", url or "", re.I)
    if not m:
        return False
    partes = m.group(1).split(".")
    if len(partes) < 2:
        return False
    payload = partes[1]
    payload += "=" * ((4 - len(payload) % 4) % 4)
    try:
        datos = json.loads(base64.urlsafe_b64decode(payload.encode("ascii")).decode("utf-8"))
        exp = datos.get("exp")
        if isinstance(exp, str) and exp.isdigit():
            exp = int(exp)
        if not isinstance(exp, (int, float)):
            return False
        return exp <= (ahora if ahora is not None else time.time()) + max(0, margen_segundos)
    except Exception:
        return False


def reemplazar_pluto_tercero_por_propio(lineas, session):
    """
    Renueva TODAS las URLs Pluto con JWT en cada ejecución, aunque el token
    actual todavía tenga vigencia. Prioridad LATAM > ES > MX.
    Si no se obtiene un JWT nuevo y vigente para cualquier señal tokenizada,
    aborta la actualización completa: no publica tokens antiguos ni elimina
    canales por ausencia temporal en el catálogo.
    Todo lo que no sea Pluto se conserva exactamente.
    """
    por_id, por_nombre, por_region, errores_catalogo, catalogo_completo = (
        cargar_catalogo_pluto_propio(session)
    )
    propias = {canal["url"].strip() for canal in por_id.values()}
    salida = []
    reemplazados = 0
    expirados_eliminados = 0
    conservados_sin_reemplazo = 0
    ya_propios = 0
    sin_jwt_conservados = 0
    no_pluto = 0

    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            salida.append(lineas[i])
            i += 1
            continue

        extinf = lineas[i]
        nombre = extraer_nombre(extinf)
        bloque = [extinf]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            bloque.append(lineas[j])
            j += 1

        if j >= len(lineas) or not url_es_valida(lineas[j].strip()):
            salida.extend(bloque)
            i = j
            continue

        url = lineas[j].strip()
        bloque.append(url)
        j += 1

        if not es_url_pluto(url):
            salida.extend(bloque)
            no_pluto += 1
            i = j
            continue

        # Las alternativas MX externas (por ejemplo jmp2.uk/plu-...)
        # no contienen JWT y son enlaces estables de reconexión. No deben
        # reemplazarse por LATAM: se conservan como opciones independientes.
        if not re.search(r"(?:[?&])jwt=", url, re.I):
            salida.extend(bloque)
            sin_jwt_conservados += 1
            i = j
            continue

        # Rotación obligatoria en CADA Action: no se conserva ningún JWT,
        # aunque todavía esté vigente. Se exige una URL recién obtenida del
        # catálogo actual para evitar cortes y no depender de su expiración.

        m_id = re.search(r'tvg-id="([^"]+)"', extinf, re.I)
        tvg_id = m_id.group(1).strip().lower() if m_id else ""
        url_id = extraer_pluto_id(url)
        ids = []
        if tvg_id:
            ids.append(tvg_id)
        if url_id and url_id not in ids:
            ids.append(url_id)

        country = re.search(r'(?:[?&])country=([A-Za-z]{2})', url, re.I)
        region = country.group(1).lower() if country else ""

        # La prioridad real es LATAM > ES > MX, no el parámetro country
        # del JWT. Pluto LATAM suele emitir URLs con country=MX incluso para
        # canales agregados desde Chile o Argentina; consultar primero por
        # región convertía esas señales a la variante MX y podía degradar la
        # reproducción respecto de la lista LATAM independiente.
        reemplazo = None
        for cid in ids:
            reemplazo = por_id.get(cid)
            if reemplazo is not None:
                break
        if reemplazo is None and region in por_region:
            for cid in ids:
                reemplazo = por_region[region].get(cid)
                if reemplazo is not None:
                    break
        if reemplazo is None:
            reemplazo = por_nombre.get(normalizar(nombre))

        if reemplazo is not None and jwt_necesita_renovacion_en_url(reemplazo["url"].strip()):
            reemplazo = None

        if reemplazo is None:
            # Regla fail-closed global: ninguna Action conserva JWT antiguos,
            # ni siquiera si aún no vencen. Tampoco se elimina el canal.
            # Se cancela la publicación completa y permanece intacta la última
            # M3U válida hasta recuperar un token nuevo para esa identidad.
            raise RuntimeError(
                "Renovación Pluto bloqueada: "
                f"{nombre!r} ({region or 'mercado sin country'}) no tiene "
                "un token nuevo y vigente en el catálogo actual. "
                "Se conserva el canal y se aborta la publicación completa."
            )

        salida.extend(bloque[:-1])
        salida.append(reemplazo["url"].strip())
        reemplazados += 1
        i = j

    return salida, {
        "reemplazados": reemplazados,
        "eliminados_sin_reemplazo": expirados_eliminados,
        "expirados_eliminados": expirados_eliminados,
        "conservados_sin_reemplazo": conservados_sin_reemplazo,
        "ya_propios": ya_propios,
        "sin_jwt_conservados": sin_jwt_conservados,
        "no_pluto": no_pluto,
        "errores_catalogo": errores_catalogo,
        "catalogo_completo": catalogo_completo,
    }

def limpiar_pluto_antiguo(lineas, session):
    """
    Elimina SOLO entradas de la principal que coincidan con una entrada
    conocida de las fuentes Pluto antiguas.

    La coincidencia usa URL + nombre normalizado. Esto evita borrar por
    accidente un canal no-Pluto que comparta una URL con una fuente antigua.
    Las fuentes propias se cargan después, por lo que sus URLs pueden entrar
    de nuevo como reemplazo estable.
    """
    firmas_antiguas = defaultdict(set)
    errores = 0
    fuentes_ok = 0

    for fuente in FUENTES_PLUTO_ANTIGUAS:
        try:
            r = session.get(fuente, timeout=30)
            r.raise_for_status()
            canales = parsear_m3u(r.text)
            fuentes_ok += 1
            for canal in canales:
                url = canal["url"].strip()
                nombre = normalizar(canal.get("nombre", ""))
                if url and nombre:
                    firmas_antiguas[url].add(nombre)
        except Exception as e:
            errores += 1
            print(f"  -> No se pudo consultar Pluto antiguo: {fuente} :: {e}")

    if not firmas_antiguas:
        print("  -> No se obtuvo ninguna firma de Pluto antiguo; no se elimina nada.")
        return lineas, 0, errores

    salida = []
    eliminados = 0
    i = 0

    while i < len(lineas):
        if lineas[i].startswith("#EXTINF"):
            extinf = lineas[i]
            nombre = normalizar_nombre_canal(extraer_nombre(extinf))
            bloque = [extinf]
            j = i + 1

            while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
                bloque.append(lineas[j])
                j += 1

            if j < len(lineas) and url_es_valida(lineas[j].strip()):
                url = lineas[j].strip()
                bloque.append(url)
                j += 1

                if nombre in firmas_antiguas.get(url, set()):
                    eliminados += 1
                    i = j
                    continue

                salida.extend(bloque)
                i = j
                continue

        salida.append(lineas[i])
        i += 1

    print(
        f"  -> Fuentes Pluto antiguas consultadas correctamente: "
        f"{fuentes_ok}/{len(FUENTES_PLUTO_ANTIGUAS)}"
    )
    return salida, eliminados, errores

def destino_especial_total_otros(nombre, categoria, categorias):
    """Clasifica entradas heredadas de TOTAL/OTROS y evita recrear esas carpetas."""
    categoria_forzada = categoria_forzada_por_nombre(nombre)
    if categoria_forzada:
        return buscar_categoria_existente(categoria_forzada, categorias)
    texto = normalizar(f"{categoria or ''} {nombre or ''}")
    # Una marca explícita de país tiene prioridad sobre la temática.
    if re.search(r"\b(españa|espana|spain)\b", texto):
        destino_es = buscar_categoria_existente("España", categorias)
        if destino_es:
            return destino_es
    reglas = [
        (r"\b(anime|animacion|anime station|anime zone)\b", "Anime"),
        (r"\b(infantil|kids|kid|junior|nick jr|rugrats|bob esponja|babyfirst|chiquilines|dreiko)\b", "Infantiles"),
        (r"\b(novela|novelas)\b", "Novelas"),
        (r"\b(series?|csi|drama)\b", "Series"),
        (r"\b(cine|pelicula|peliculas|horrorfy|fmtv)\b", "Películas"),
        (r"\b(reality|masterchef|survivor|hell.?s kitchen)\b", "Reality"),
        (r"\b(deporte|deportes|sport|sports|velocidad|motorvision|futbol)\b", "Deportes"),
        (r"\b(retro|clasica|clasico)\b", "Retro"),
        (r"\b(paranormal|misterio|misterios|extraterrestre)\b", "Zona Paranormal"),
        (r"\b(investiga|investigacion|cops|forense)\b", "Investigación"),
        (r"\b(documental|documentales|cultural|culturales|saber mas|rt doc)\b", "Documentales"),
        (r"\b(quiz|curiosidad|curioso|vida real)\b", "Curiosidad"),
        (r"\b(estilo de vida|paisajes|encantador de perros|autos|cocinando|viajes)\b", "Estilo De Vida"),
        (r"\b(musica|music|musical)\b", "Música"),
        (r"\b(comedia|humor)\b", "Comedia"),
        (r"\b(south park)\b", "South Park"),
        (r"\b(religioso|religiosos|supreme master|ad venir)\b", "Religiosos"),
        (r"\b(noticias|noticia|news|aljazeera|dw |france 24|rt |hispantv|palestine|kan 11|tv5 monde|tvge)\b", "Noticieros"),
        (r"\b(fashiontv|fashion)\b", "Fashion"),
        (r"\b(platzi|cloudflare)\b", "Entretenimiento"),
    ]
    for patron, destino in reglas:
        if re.search(patron, texto):
            encontrado = buscar_categoria_existente(destino, categorias)
            if encontrado:
                return encontrado
    # Países explícitos solo si ya existe su carpeta.
    aliases_pais = {
        "bolivia": "Bolivia", "brasil": "Brasil", "brazil": "Brasil",
        "chile": "CHILE", "venezuela": "Venezuela", "el salvador": "El Salvador",
        "guatemala": "Guatemala", "honduras": "Honduras", "costa rica": "Costa Rica",
        "mexico": "México", "colombia": "Colombia", "ecuador": "Ecuador",
        "peru": "Perú", "argentina": "Argentina", "paraguay": "Paraguay",
        "republica dominicana": "República Dominicana", "espana": "España",
    }
    for alias, destino in aliases_pais.items():
        if re.search(rf"\b{re.escape(alias)}\b", texto):
            encontrado = buscar_categoria_existente(destino, categorias)
            if encontrado:
                return encontrado
    return None  # Nunca recrear General; lo no clasificable debe bloquearse.


def blindar_categoria_general(lineas):
    """Reclasifica General por temática o país; falla cerrado si no hay evidencia."""
    categorias = categorias_de_lineas(lineas)
    pais_por_sufijo = {
        "cl": "CHILE", "ar": "Argentina", "pe": "Perú", "bo": "Bolivia",
        "br": "Brasil", "co": "Colombia", "ec": "Ecuador", "ve": "Venezuela",
        "mx": "México", "py": "Paraguay", "uy": "Uruguay", "cr": "Costa Rica",
        "sv": "El Salvador", "hn": "Honduras", "gt": "Guatemala", "pa": "Panamá",
        "do": "República Dominicana", "es": "España",
    }
    tematicas = [
        (r"\b(anime|animacion)\b", "Anime"),
        (r"\b(infantil|kids|junior)\b", "Infantiles"),
        (r"\b(novela|novelas|telenovela)\b", "Novelas"),
        (r"\b(series?|drama)\b", "Series"),
        (r"\b(cine|peliculas?|movies?)\b", "Películas"),
        (r"\b(religioso|religiosos|audaz tv)\b", "Religiosos"),
        (r"\b(noticias|noticia|news)\b", "Noticieros"),
        (r"\b(deportes?|sports?|futbol)\b", "Deportes"),
        (r"\b(musica|music|radio)\b", "Música"),
        (r"\b(documentales?|cultura)\b", "Documentales"),
    ]
    salida = list(lineas)
    movidos = 0
    for i, extinf in enumerate(list(salida)):
        if not extinf.startswith("#EXTINF") or normalizar(extraer_categoria(extinf)) != "general":
            continue
        nombre = extraer_nombre(extinf)
        j = i + 1
        while j < len(salida) and salida[j].startswith("#") and not salida[j].startswith("#EXTINF"):
            j += 1
        url = salida[j].strip() if j < len(salida) else ""
        tvg_id = re.search(r'tvg-id="([^"]+)"', extinf, re.I)
        id_value = tvg_id.group(1).strip().lower() if tvg_id else ""
        audaz = (
            "cloud2.streaminglivehd.com" in url.lower()
            and re.search(r"/8264/8264/", url)
        ) or (id_value.endswith(".ve") and normalizar(nombre) == "audaz tv")
        destino = buscar_categoria_existente("Religiosos", categorias) if audaz else None
        if audaz and normalizar(nombre) == "vivo tv":
            coma = extinf.find(",")
            if coma >= 0:
                extinf = extinf[:coma + 1] + "Audaz TV (Venezuela)"
                salida[i] = extinf

        texto = normalizar(nombre)
        if not destino:
            for patron, categoria in tematicas:
                if re.search(patron, texto):
                    destino = buscar_categoria_existente(categoria, categorias)
                    if destino:
                        break

        if not destino and id_value and "." in id_value:
            categoria_pais = pais_por_sufijo.get(id_value.rsplit(".", 1)[-1])
            if categoria_pais:
                destino = buscar_categoria_existente(categoria_pais, categorias)

        if not destino:
            paises = (
                ("venezuela", "Venezuela"), ("peru", "Perú"), ("argentina", "Argentina"),
                ("ecuador", "Ecuador"), ("chile", "CHILE"), ("mexico", "México"),
                ("espana", "España"), ("bolivia", "Bolivia"), ("brasil", "Brasil"),
                ("colombia", "Colombia"), ("paraguay", "Paraguay"), ("uruguay", "Uruguay"),
                ("honduras", "Honduras"), ("guatemala", "Guatemala"), ("panama", "Panamá"),
                ("costa rica", "Costa Rica"), ("el salvador", "El Salvador"),
                ("republica dominicana", "República Dominicana"),
            )
            for pais, categoria in paises:
                if pais in texto:
                    destino = buscar_categoria_existente(categoria, categorias)
                    if destino:
                        break

        if not destino:
            raise RuntimeError(
                "GENERAL BLOQUEADO: no se pudo demostrar temática ni país para "
                f"{nombre!r} ({url}). No se crea General; requiere auditoría manual."
            )
        salida[i] = reemplazar_categoria(salida[i], destino)
        movidos += 1

    if any(
        linea.startswith("#EXTINF")
        and normalizar(extraer_categoria(linea)) == "general"
        for linea in salida
    ):
        raise RuntimeError("BLINDAJE FALLIDO: la categoría General sigue presente.")
    if movidos:
        print(f"[BLINDAJE GENERAL] {movidos} canales reclasificados; categoría General eliminada.")
    return salida


def limpiar_total_otros_y_sin_nombre(lineas):
    """
    Limpia TOTAL/OTROS definitivamente.
    - Si la misma URL existe en otra carpeta, elimina la copia TOTAL/OTROS.
    - Si TOTAL y OTROS contienen la misma URL, conserva una sola y la reclasifica.
    - Los únicos se reclasifican.
    - Nunca deja ni crea TOTAL/OTROS.
    """
    categorias = categorias_de_lineas(lineas)
    bloques = []
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            i += 1
            continue
        inicio = i
        extinf = lineas[i]
        categoria = extraer_categoria(extinf)
        nombre = extraer_nombre(extinf)
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1
        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            bloques.append({"start":inicio,"end":j+1,"extinf":extinf,"categoria":categoria,"nombre":nombre,"url":lineas[j].strip()})
            i=j+1
        else:
            i=j

    categorias_por_url = defaultdict(set)
    for b in bloques:
        if b["categoria"]:
            categorias_por_url[b["url"]].add(normalizar(b["categoria"]))

    eliminar = set()
    reemplazos = {}
    sin_nombre_eliminados = 0
    duplicados_eliminados = 0
    movidos = defaultdict(int)
    especial_vistos = set()

    for idx,b in enumerate(bloques):
        cat=normalizar(b["categoria"])
        if not b["categoria"]:
            eliminar.add(idx); sin_nombre_eliminados += 1; continue
        if cat not in {"total","otros"}:
            continue

        otras={x for x in categorias_por_url[b["url"]] if x not in {"total","otros"}}
        if otras:
            eliminar.add(idx); duplicados_eliminados += 1; continue

        # Si TOTAL y OTROS comparten URL, conservar solo la primera aparición.
        if b["url"] in especial_vistos:
            eliminar.add(idx); duplicados_eliminados += 1; continue
        especial_vistos.add(b["url"])

        destino=destino_especial_total_otros(b["nombre"],b["categoria"],categorias)
        if destino and normalizar(destino) not in {"total","otros"}:
            reemplazos[idx]=destino; movidos[destino]+=1
        else:
            raise RuntimeError(
                "CLASIFICACIÓN BLOQUEADA: canal heredado de TOTAL/OTROS sin "
                f"temática ni país verificable: {b['nombre']!r} ({b['url']})."
            )

    salida=[]; bloque_idx=0; i=0
    while i<len(lineas):
        if bloque_idx<len(bloques) and i==bloques[bloque_idx]["start"]:
            b=bloques[bloque_idx]; idx=bloque_idx; bloque_idx+=1
            if idx in eliminar:
                i=b["end"]; continue
            if idx in reemplazos:
                salida.append(reemplazar_categoria(b["extinf"],reemplazos[idx]))
                i=b["start"]+1; continue
            salida.extend(lineas[b["start"]:b["end"]]); i=b["end"]; continue
        salida.append(lineas[i]); i+=1

    return salida,{
        "sin_nombre_eliminados":sin_nombre_eliminados,
        "total_otros_duplicados_eliminados":duplicados_eliminados,
        "total_otros_movidos":sum(movidos.values()),
        "movidos_por_categoria":dict(movidos),
    }

def obtener_respuesta_fuente(session, url, timeout=30):
    """Descarga M3U.CL con variantes HTTP normales; no elude controles de acceso."""
    from urllib.parse import urlparse

    host = (urlparse(url).hostname or "").lower()
    if host != "m3u.cl" and not host.endswith(".m3u.cl"):
        respuesta = session.get(url, timeout=timeout)
        respuesta.raise_for_status()
        return respuesta

    variantes = [
        {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36",
         "Accept": "text/plain, application/vnd.apple.mpegurl, application/x-mpegURL, */*"},
        {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36",
         "Accept": "text/plain, application/vnd.apple.mpegurl, application/x-mpegURL, */*",
         "Referer": "https://m3u.cl/"},
        {"User-Agent": "IPTV-Chile-Source-Audit/1.0", "Accept": "*/*", "Referer": "https://m3u.cl/"},
    ]
    ultimo_error = None
    for headers in variantes:
        try:
            respuesta = session.get(url, timeout=timeout, headers=headers)
            respuesta.raise_for_status()
            if not respuesta.text.lstrip("\ufeff \r\n").startswith("#EXTM3U"):
                raise ValueError("M3U.CL respondió sin cabecera #EXTM3U")
            return respuesta
        except Exception as exc:
            ultimo_error = exc

    # M3U.CL publica la lista LATAM en su página, pero el archivo estático
    # puede faltar en su servidor. En ese caso se reconstruye desde los datos
    # públicos de esa misma página; nunca se sustituye por otra fuente.
    if urlparse(url).path.lower() == "/lista/latam.m3u":
        try:
            from m3ucl_html_fallback import LATAM_PAGE, build_latam_m3u

            pagina = session.get(LATAM_PAGE, timeout=timeout, headers=variantes[1])
            pagina.raise_for_status()
            contenido = build_latam_m3u(pagina.text)
            respuesta = requests.Response()
            respuesta.status_code = 200
            respuesta.url = getattr(pagina, "url", LATAM_PAGE)
            respuesta.encoding = "utf-8"
            respuesta._content = contenido
            return respuesta
        except Exception as fallback_error:
            ultimo_error = RuntimeError(
                f"endpoint M3U y fallback HTML oficial fallaron: {fallback_error}"
            )
    raise RuntimeError(f"M3U.CL no entregó una playlist válida tras {len(variantes)} variantes HTTP: {ultimo_error}")


def debe_omitir_identidad_pluto(fuente, identidad, ids_pluto_fuentes):
    """Omit duplicate IDs from regional catalogs, but keep distinct URLs from the curated alternative source."""
    return bool(
        identidad
        and identidad in ids_pluto_fuentes
        and fuente != FUENTE_PLUTO_COMPETENCIA
    )


def agregar_bloque(canal, destino, urls_globales, bloques):
    url = canal["url"].strip()
    if url in urls_globales:
        return False
    bloques.append({
        "categoria": destino,
        "bloque": construir_bloque(canal, destino),
    })
    urls_globales.add(url)
    return True

def sincronizar_enlaces_existentes(lineas, canales_destinados):
    return _sincronizar_enlaces_existentes(
        lineas,
        canales_destinados,
        normalizar=normalizar,
        normalizar_nombre=normalizar_nombre_canal,
        extraer_nombre=extraer_nombre,
        extraer_categoria=extraer_categoria,
        reemplazar_categoria=reemplazar_categoria,
        url_es_valida=url_es_valida,
    )


def insertar_bloques(lineas, bloques):
    if not bloques:
        return lineas
    resultado = list(lineas)
    agrupados = {}
    for item in bloques:
        clave = normalizar(item["categoria"])
        agrupados.setdefault(clave, {
            "categoria": item["categoria"],
            "bloques": [],
        })
        agrupados[clave]["bloques"].append(item["bloque"])

    posiciones = []
    for datos in agrupados.values():
        rango = encontrar_rango_categoria(resultado, datos["categoria"])
        if rango:
            posiciones.append((rango[1] + 1, datos["bloques"]))
        else:
            # Regla estricta: las fuentes complementan; nunca crean carpetas.
            # Si la categoría no existe en la principal, se omiten esos bloques.
            continue

    for posicion, bloques_cat in sorted(posiciones, key=lambda x: x[0], reverse=True):
        insertar = []
        for bloque in bloques_cat:
            insertar.extend(bloque)
        resultado[posicion:posicion] = insertar
    return resultado


def reubicar_bloques_pluto_sin_reordenar_principal(lineas):
    """
    Consolida físicamente los bloques Pluto en su carpeta destino.

    IMPORTANTE:
      - Solo se mueven bloques cuyo URL es Pluto.
      - Todo bloque no-Pluto conserva su orden relativo exacto.
      - Dentro de cada carpeta, los Pluto conservan su orden relativo.
      - No se aplica ningún orden global de carpetas.
      - No se cambian URLs, nombres, logos ni metadatos.
    """
    prefijo = []
    bloques = []
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            i += 1
            continue

        inicio = i
        extinf = lineas[i]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1

        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            bloque = lineas[inicio:j + 1]
            url_bloque = lineas[j].strip()
            identidad = extraer_pluto_id(url_bloque)
            if not identidad:
                m_identidad = re.search(r'tvg-id="([a-f0-9]{20,})"', extinf, re.I)
                identidad = m_identidad.group(1).lower() if m_identidad else ""
            bloques.append({
                "lineas": bloque,
                "categoria": extraer_categoria(extinf),
                "url": url_bloque,
                "id": identidad,
                "after": [],
                "original": len(bloques),
            })
            i = j + 1
        else:
            prefijo.extend(lineas[inicio:j])
            i = j

    pluto = [b for b in bloques if es_url_pluto(b["url"])]

    # Algunas alternativas MX usan CDN que no contiene "pluto" en la URL.
    # Si su nombre/ID corresponde a un canal base Pluto, se consideran parte
    # del mismo bloque para que no queden separadas en no_pluto.
    ids_base_pluto = {
        b["id"] for b in pluto if b.get("id")
    }
    nombres_base_pluto = {
        (normalizar(b["categoria"]), normalizar(extraer_nombre(b["lineas"][0])))
        for b in pluto
        if not re.search(r"\(OPCIÓN\s+\d+\)$", extraer_nombre(b["lineas"][0]), re.I)
    }
    for bloque in bloques:
        nombre = extraer_nombre(bloque["lineas"][0])
        m_opcion = re.search(r"\s*\(OPCIÓN\s+\d+\)$", nombre, re.I)
        if not m_opcion or bloque in pluto:
            continue
        nombre_base = re.sub(r"\s*\(OPCIÓN\s+\d+\)$", "", nombre, flags=re.I).strip()
        coincide_base = (
            (bloque.get("id") and bloque["id"] in ids_base_pluto)
            or (normalizar(bloque["categoria"]), normalizar(nombre_base)) in nombres_base_pluto
        )
        if coincide_base:
            pluto.append(bloque)

    if not pluto:
        return lineas, 0, {}

    no_pluto = [b for b in bloques if b not in pluto]

    # Agrupa cada OPCIÓN junto a su canal base usando el ID Pluto compartido.
    # Así el siguiente ciclo de actualización no separa las alternativas.
    pluto_principales = []
    for bloque in pluto:
        nombre = extraer_nombre(bloque["lineas"][0])
        es_opcion = bool(re.search(r"\(OPCIÓN\s+\d+\)$", nombre, re.I))
        if es_opcion:
            nombre_base = re.sub(r"\s*\(OPCIÓN\s+\d+\)$", "", nombre, flags=re.I).strip()
            base = next((
                candidato for candidato in pluto
                if candidato is not bloque
                and not re.search(r"\(OPCIÓN\s+\d+\)$", extraer_nombre(candidato["lineas"][0]), re.I)
                and normalizar(candidato["categoria"]) == normalizar(bloque["categoria"])
                and (
                    (bloque.get("id") and candidato.get("id") == bloque.get("id"))
                    or normalizar(extraer_nombre(candidato["lineas"][0])) == normalizar(nombre_base)
                )
            ), None)
            if base is not None:
                base["after"].append(bloque)
                continue
        pluto_principales.append(bloque)

    # Pluto por categoría, manteniendo exactamente el orden original.
    por_categoria = defaultdict(list)
    primera_original = {}
    for b in pluto_principales:
        clave = normalizar(b["categoria"])
        por_categoria[clave].append(b)
        primera_original.setdefault(clave, b["original"])

    # Posición de inserción: después del último bloque NO-Pluto de la
    # categoría. Si la categoría solo contiene Pluto, se conserva la
    # posición aproximada del primer Pluto que había en ella.
    inserciones = []
    for clave, pluto_bloques in por_categoria.items():
        indices_no_pluto = [
            idx for idx, b in enumerate(no_pluto)
            if normalizar(b["categoria"]) == clave
        ]

        if indices_no_pluto:
            posicion = indices_no_pluto[-1] + 1
        else:
            posicion = sum(
                1 for b in no_pluto
                if b["original"] < primera_original[clave]
            )

        inserciones.append((
            posicion,
            primera_original[clave],
            pluto_bloques,
        ))

    # Insertar de atrás hacia adelante para no alterar las posiciones
    # calculadas. En una misma posición se conserva el orden original
    # entre categorías Pluto.
    inserciones.sort(key=lambda x: (x[0], x[1]), reverse=True)
    resultado = list(no_pluto)
    movidos = 0
    por_categoria_movidos = defaultdict(int)

    posiciones_originales = {
        id(b): idx for idx, b in enumerate(bloques)
    }

    for posicion, _, pluto_bloques in inserciones:
        for offset, b in enumerate(pluto_bloques):
            resultado.insert(posicion + offset, b)
            if posiciones_originales[id(b)] != posicion + offset:
                movidos += 1
                por_categoria_movidos[b["categoria"]] += 1

    salida = list(prefijo)
    for b in resultado:
        salida.extend(b["lineas"])
        for alternativa in b.get("after", []):
            salida.extend(alternativa["lineas"])

    return salida, movidos, dict(por_categoria_movidos)

# Catálogo amplio de carpetas-país: todas se ordenan al final aunque aún
# no exista una fuente dedicada en PAIS_POR_FUENTE.
PAISES_ORDEN_FINAL = {
    "afganistan", "albania", "alemania", "andorra", "angola",
    "antigua y barbuda", "arabia saudita", "argelia", "argentina",
    "armenia", "australia", "austria", "azerbaiyan", "bahamas",
    "banglades", "barbados", "barein", "belgica", "belice", "benin",
    "bielorrusia", "birmania", "bolivia", "bosnia y herzegovina",
    "botsuana", "brasil", "brazil", "brunei", "bulgaria", "burkina faso",
    "burundi", "butan", "cabo verde", "camboya", "camerun", "canada",
    "catar", "chad", "chipre", "chile", "china", "colombia", "comoras",
    "corea del norte", "corea del sur", "costa de marfil", "costa rica",
    "croacia", "cuba", "dinamarca", "dominica", "ecuador", "egipto",
    "el salvador", "emiratos arabes unidos", "eritrea", "eslovaquia",
    "eslovenia", "espana", "spain", "estados unidos", "estonia",
    "esuatini", "etiopia", "filipinas", "finlandia", "fiyi", "francia",
    "gabon", "gambia", "georgia", "ghana", "granada", "grecia",
    "guatemala", "guinea", "guinea ecuatorial", "guinea-bisau", "guyana",
    "haiti", "honduras", "hungria", "india", "indonesia", "irak",
    "iran", "irlanda", "islandia", "islas marshall", "islas salomon",
    "israel", "italia", "jamaica", "japon", "jordania", "kazajistan",
    "kenia", "kirguistan", "kiribati", "kuwait", "laos", "lesoto",
    "letonia", "libano", "liberia", "libia", "liechtenstein", "lituania",
    "luxemburgo", "madagascar", "malasia", "malaui", "maldivas", "mali",
    "malta", "marruecos", "mauricio", "mauritania", "mexico", "micronesia",
    "moldavia", "monaco", "mongolia", "montenegro", "mozambique", "namibia",
    "nauru", "nepal", "nicaragua", "niger", "nigeria", "noruega",
    "nueva zelanda", "oman", "paises bajos", "pakistan", "palaos",
    "palestina", "panama", "papua nueva guinea", "paraguay", "peru",
    "polonia", "portugal", "puerto rico", "reino unido", "republica centroafricana",
    "republica checa", "republica democratica del congo",
    "republica dominicana", "ruanda", "rumania", "rusia", "samoa",
    "san cristobal y nieves", "san marino", "san vicente y las granadinas",
    "santa lucia", "santo tome y principe", "senegal", "serbia",
    "seychelles", "sierra leona", "singapur", "siria", "somalia",
    "sri lanka", "sudafrica", "sudan", "sudan del sur", "suecia",
    "suiza", "surinam", "tailandia", "taiwan", "tanzania", "tayikistan",
    "timor oriental", "togo", "tonga", "trinidad y tobago", "tunez",
    "turkmenistan", "turquia", "tuvalu", "ucrania", "uganda", "uruguay",
    "uzbekistan", "vanuatu", "vaticano", "venezuela", "vietnam", "yemen",
    "yibuti", "zambia", "zimbabue",
}
ORDEN_PAISES_SOLICITADO = [
    "espana", "argentina", "peru", "bolivia", "venezuela", "ecuador",
    "costa rica", "colombia", "mexico", "brasil", "republica dominicana",
    "paraguay", "honduras", "guatemala", "el salvador", "panama", "uruguay",
]
ORDEN_PAISES_INDICE = {pais: indice for indice, pais in enumerate(ORDEN_PAISES_SOLICITADO)}
ALIASES_PAISES_ORDEN = {"spain": "espana", "brazil": "brasil"}

def indice_orden_pais(categoria):
    clave = normalizar(categoria)
    if clave.startswith("el salvador"):
        clave = "el salvador"
    clave = ALIASES_PAISES_ORDEN.get(clave, clave)
    return ORDEN_PAISES_INDICE.get(clave, len(ORDEN_PAISES_SOLICITADO))


# Alias de países: evita que "Brasil/Brazil" o "España/Spain" terminen
# en bloques físicos separados. La categoría visible queda en español.
PAISES_CANONICOS = {
    "brazil": "brasil",
    "spain": "espana",
}

# Alias físicos que nunca deben volver a generar carpetas separadas.
CATEGORIAS_CANONICAS = {
    "el salvador - tcs": "el salvador",
    "documentales y cultura": "documentales",
}


def limpiar_pluto_categorias_canonicas(lineas, session, identidades_protegidas=None):
    """Alinea categorías canónicas sin borrar señales históricas protegidas."""
    try:
        r = session.get(FUENTE_PLUTO_CANONICA, timeout=30)
        r.raise_for_status()
        fuente = parsear_m3u(r.text)
    except Exception as e:
        print(f"  -> AVISO: no se pudo consultar Pluto LATAM para la limpieza canónica: {e}")
        return lineas, 0, 0

    identidades_protegidas = set(identidades_protegidas or ())
    canonicos = {}
    for canal in fuente:
        cat = normalizar(canal.get("categoria", ""))
        if cat not in PLUTO_CATEGORIAS_CANONICAS:
            continue
        identidad = identidad_pluto(canal.get("extinf", ""), canal.get("url", ""))
        if identidad:
            canonicos.setdefault(identidad, canal.get("categoria", ""))

    # La fuente curada amplía Competencia sin importar catálogos completos de otros mercados.
    # Si falla, se conserva la maestra sin borrar canales.
    if FUENTE_PLUTO_COMPETENCIA:
        try:
            r_curada = session.get(FUENTE_PLUTO_COMPETENCIA, timeout=30)
            r_curada.raise_for_status()
            for canal in parsear_m3u(r_curada.text):
                cat = normalizar(canal.get("categoria", ""))
                if cat not in PLUTO_CATEGORIAS_CANONICAS:
                    continue
                identidad = identidad_pluto(canal.get("extinf", ""), canal.get("url", ""))
                if identidad:
                    canonicos.setdefault(identidad, canal.get("categoria", ""))
        except Exception as e:
            print(f"  -> AVISO: no se pudo cargar Competencia curada; no se eliminan canales: {e}")
            return lineas, 0, 0

    if not canonicos:
        return lineas, 0, 0

    salida = []
    eliminados = 0
    movidos = 0
    preservados_sin_catalogo = 0
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            salida.append(lineas[i])
            i += 1
            continue

        extinf = lineas[i]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1

        if j >= len(lineas) or not url_es_valida(lineas[j].strip()):
            salida.extend(lineas[i:j])
            i = j
            continue

        bloque = list(lineas[i:j + 1])
        cat = normalizar(extraer_categoria(extinf))

        if cat in PLUTO_CATEGORIAS_CANONICAS and es_url_pluto(lineas[j].strip()):
            identidad = identidad_pluto(extinf, lineas[j].strip())
            destino = canonicos.get(identidad)
            if not destino:
                if identidad in identidades_protegidas:
                    # Una fuente canónica incompleta no puede borrar una entrada
                    # que ya estaba publicada en la maestra de referencia.
                    preservados_sin_catalogo += 1
                    salida.extend(bloque)
                else:
                    # Las altas nuevas no autorizadas siguen sujetas a la
                    # limpieza canónica; no se relaja el filtro general.
                    eliminados += 1
                i = j + 1
                continue
            if normalizar(extraer_categoria(extinf)) != normalizar(destino):
                bloque[0] = reemplazar_categoria(extinf, destino)
                movidos += 1

        salida.extend(bloque)
        i = j + 1

    if preservados_sin_catalogo:
        print(
            "[PLUTO CANÓNICO] Señales históricas conservadas por ausencia "
            f"en el catálogo actual: {preservados_sin_catalogo}."
        )
    return salida, eliminados, movidos



def obtener_ids_pluto_canonicos(session):
    """Obtiene IDs canónicos de Retro/Paranormal desde LATAM y Competencia curada."""
    ids = set()
    try:
        r = session.get(FUENTE_PLUTO_CANONICA, timeout=30)
        r.raise_for_status()
        for canal in parsear_m3u(r.text):
            if normalizar(canal.get("categoria", "")) not in PLUTO_CATEGORIAS_CANONICAS:
                continue
            identidad = identidad_pluto(canal.get("extinf", ""), canal.get("url", ""))
            if identidad:
                ids.add(identidad)
    except Exception as e:
        print(f"  -> AVISO: no se pudo cargar el catálogo canónico Pluto LATAM: {e}")
    if FUENTE_PLUTO_COMPETENCIA:
        try:
            r_curada = session.get(FUENTE_PLUTO_COMPETENCIA, timeout=30)
            r_curada.raise_for_status()
            for canal in parsear_m3u(r_curada.text):
                if normalizar(canal.get("categoria", "")) not in PLUTO_CATEGORIAS_CANONICAS:
                    continue
                identidad = identidad_pluto(canal.get("extinf", ""), canal.get("url", ""))
                if identidad:
                    ids.add(identidad)
        except Exception as e:
            print(f"  -> AVISO: no se pudo cargar el catálogo curado de Competencia: {e}")
    return ids


def limpiar_extinf_huerfanos(lineas):
    """Elimina EXTINF sin URL causado por bloques consecutivos mal formados."""
    salida = []
    i = 0
    eliminados = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            salida.append(lineas[i])
            i += 1
            continue
        inicio = i
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1
        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            salida.extend(lineas[inicio:j + 1])
            i = j + 1
        else:
            eliminados += 1
            i = inicio + 1
    return salida, eliminados


def limpiar_duplicados_globales_y_carpetas_especiales(lineas):
    """
    Auditoría final de integridad:
      - elimina URLs exactas repetidas;
      - Telemundo Noticias y Sky Sports tienen prioridad si una misma URL
        aparece también en otra carpeta;
      - NO reclasifica canales por nombre (CNN, Women's Sports Network, etc.).
    """
    bloques = []
    prefijo = []
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            i += 1
            continue

        inicio = i
        extinf = lineas[i]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1

        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            bloques.append({
                "lineas": lineas[inicio:j + 1],
                "extinf": extinf,
                "categoria": extraer_categoria(extinf),
                "nombre": extraer_nombre(extinf),
                "url": lineas[j].strip(),
                "orden": len(bloques),
            })
            i = j + 1
        else:
            prefijo.extend(lineas[inicio:j])
            i = j

    # Carpetas especiales: solo conservan sus señales propias.
    bloques_filtrados = []
    for b in bloques:
        cat = normalizar(b["categoria"])
        nombre = normalizar(b["nombre"])

        if cat == "telemundo noticias":
            if not (
                nombre.startswith("telemundo noticias")
                or nombre == "telemundo live stream schedule"
            ):
                continue

        if cat == "sky sports":
            if not nombre.startswith("sky sports"):
                continue

        if cat in CATEGORIAS_PAIS_NO_AUTORIZADAS:
            continue

        bloques_filtrados.append(b)

    bloques = bloques_filtrados

    preferidos = {}
    for b in bloques:
        cat = normalizar(b["categoria"])
        if cat in {"telemundo noticias", "sky sports"}:
            preferidos.setdefault(b["url"], b)

    vistos = set()
    duplicados = 0
    salida = list(prefijo)

    for b in bloques:
        if b["url"] in preferidos and preferidos[b["url"]] is not b:
            duplicados += 1
            continue
        if b["url"] in vistos:
            duplicados += 1
            continue
        vistos.add(b["url"])
        salida.extend(b["lineas"])

    return salida, duplicados, {}


def ordenar_y_normalizar_carpetas(lineas):
    """
    Ordena y normaliza las carpetas de la principal sin cambiar URLs.

    Reglas:
      - CHILE queda primero.
      - INFANTIL e INFANTILES se unifican en INFANTILES.
      - TEEN se unifica en INFANTILES.
      - NOTICIAS se unifica en INFORMATIVOS.
      - Las carpetas de países, incluido El Salvador - TCS, quedan al final.
      - Dentro de cada carpeta se conserva el orden actual de sus canales.
    """
    bloques = []
    prefijo = []
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            i += 1
            continue

        inicio = i
        extinf = lineas[i]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1

        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            bloques.append({
                "extinf": extinf,
                "nombre": extraer_nombre(extinf),
                "categoria": extraer_categoria(extinf),
                "lineas": lineas[inicio:j + 1],
                "orden": len(bloques),
            })
            i = j + 1
        else:
            prefijo.extend(lineas[inicio:j])
            i = j

    # UNIFICACIÓN FIJA: El Salvador TCS + El Salvador -> EL Salvador.
    # Solo actúa si al menos una variante ya existe; nunca crea una carpeta
    # desde cero.
    el_salvador_variantes = {
        normalizar("el salvador"),
        normalizar("el salvador - tcs"),
        normalizar("el salvador tcs"),
    }
    el_salvador_habilitado = any(
        normalizar(b["categoria"]) in el_salvador_variantes
        for b in bloques
    )
    if el_salvador_habilitado:
        for b in bloques:
            if normalizar(b["categoria"]) in el_salvador_variantes:
                b["categoria"] = "EL Salvador"
                b["extinf"] = reemplazar_categoria(b["extinf"], "EL Salvador")
                b["lineas"][0] = b["extinf"]

    categorias = []
    grupos = {}
    cambios = {
        "infantil_a_infantiles": 0,
        "teen_a_infantiles": 0,
        "noticias_a_informativos": 0,
    }

    # Determinar primero las categorías canónicas existentes.
    cat_infantiles = next(
        (b["categoria"] for b in bloques
         if normalizar(b["categoria"]) == "infantiles"),
        None,
    )
    cat_informativos = next(
        (b["categoria"] for b in bloques
         if normalizar(b["categoria"]) in {"noticieros", "informativos"}),
        None,
    )

    for b in bloques:
        cat_norm = normalizar(b["categoria"])
        destino = b["categoria"]

        if cat_norm in {"infantil", "infantiles", "teen"} and cat_infantiles:
            destino = cat_infantiles
            if cat_norm == "infantil":
                cambios["infantil_a_infantiles"] += 1
            elif cat_norm == "teen":
                cambios["teen_a_infantiles"] += 1

        elif cat_norm == "noticias" and cat_informativos:
            destino = cat_informativos
            cambios["noticias_a_informativos"] += 1

        elif cat_norm == "documentales":
            destino_doc = buscar_categoria_existente("Documentales", [x["categoria"] for x in bloques])
            if destino_doc:
                destino = destino_doc

        if destino != b["categoria"]:
            b["extinf"] = reemplazar_categoria(b["extinf"], destino)
            b["lineas"][0] = b["extinf"]
            b["categoria"] = destino

        clave = normalizar(destino)
        # Unificar alias de categorías antes de crear el grupo físico.
        clave_canonica = CATEGORIAS_CANONICAS.get(clave, clave)
        clave_canonica = PAISES_CANONICOS.get(clave_canonica, clave_canonica)
        if clave_canonica != clave:
            nombres_canonicos = {
                "el salvador": "El Salvador",
                "documentales y cultura": "Documentales",
                "brasil": "Brasil",
                "espana": "España",
            }
            destino_canonico = nombres_canonicos.get(clave_canonica, destino)
            existente_canonico = buscar_categoria_existente(destino_canonico, [x["categoria"] for x in bloques])
            if existente_canonico:
                destino_canonico = existente_canonico
                b["extinf"] = reemplazar_categoria(b["extinf"], destino_canonico)
                b["lineas"][0] = b["extinf"]
                b["categoria"] = destino_canonico
                destino = destino_canonico
                clave = clave_canonica

        if clave not in grupos:
            grupos[clave] = {
                "categoria": destino,
                "bloques": [],
                "primera_orden": b["orden"],
            }
            categorias.append(clave)
        grupos[clave]["bloques"].append(b)

    # Orden maestro ACTUAL. Se obtuvo de la última estructura correcta
    # antes de la reorganización accidental. NO usar la lista antigua como
    # plantilla de carpetas: solo sirve para auditar dónde pertenece cada canal.
    ORDEN_MAESTRO_ACTUAL = [
        "chile",
        "anime",
        "competencia",
        "infantiles",
        "entretenimiento",
        "peliculas",
        "entretenimiento premium",
        "peliculas premium",
        "documentales",
        "doramas",
        "comedia",
        "south park",
        "noticieros",
        "deportes",
        "musica",
        "reality",
        "retro",
        "series",
        "novelas",
        "cine",
        "cultura",
        "curiosidad",
        "fashion",
        "investigacion",
        "estilo de vida",
        "zona paranormal",
        "lg channels",
        "dsports",
        "espn",
        "fifa+",
        "fox",
        "fox sports",
        "movistar deportes",
        "sky sports",
        "sony channels",
        "tigo sports / fox",
        "win sports",
        "canela tv",
        "rakuten tv",
        "run:time tv",
        "freetv",
        "religiosos",
    ]
    orden_indice = {cat: i for i, cat in enumerate(ORDEN_MAESTRO_ACTUAL)}

    # Los países van al final en el orden editorial explícito; otros países
    # reconocidos se mantienen después, conservando su orden de primera aparición.
    def prioridad(cat_key, primera_orden):
        if cat_key in orden_indice:
            return (10, orden_indice[cat_key])
        clave_pais = "el salvador" if cat_key.startswith("el salvador") else ALIASES_PAISES_ORDEN.get(cat_key, cat_key)
        if clave_pais in ORDEN_PAISES_INDICE:
            return (100, ORDEN_PAISES_INDICE[clave_pais])
        if cat_key in PAISES_ORDEN_FINAL:
            return (101, primera_orden)
        return (50, primera_orden)

    grupos_ordenados = sorted(
        grupos.values(),
        key=lambda g: prioridad(normalizar(g["categoria"]), g["primera_orden"]),
    )

    salida = list(prefijo)
    for grupo in grupos_ordenados:
        for b in grupo["bloques"]:
            salida.extend(b["lineas"])

    return salida, cambios


def consolidar_bloques_por_categoria(lineas):
    """Fusión final determinista: una sola sección física por categoría."""
    prefijo = []
    grupos = {}
    orden = []
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not grupos:
                prefijo.append(lineas[i])
            i += 1
            continue

        inicio = i
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1

        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            bloque = lineas[inicio:j + 1]
            categoria = extraer_categoria(lineas[i])
            clave = normalizar(categoria)
            if clave not in grupos:
                grupos[clave] = {"categoria": categoria, "bloques": []}
                orden.append(clave)
            grupos[clave]["bloques"].append(bloque)
            i = j + 1
        else:
            i = j

    salida = list(prefijo)
    for clave in orden:
        for bloque in grupos[clave]["bloques"]:
            salida.extend(bloque)

    return salida, len(orden)


def extraer_bloques_no_pluto_por_url(lineas):
    """Captura el estado inicial no-Pluto para impedir pérdidas accidentales."""
    resultado = {}
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            i += 1
            continue
        inicio = i
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1
        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            bloque = lineas[inicio:j + 1]
            url = lineas[j].strip()
            if not es_url_pluto(url):
                resultado.setdefault(url, bloque)
        i = j + 1 if j < len(lineas) and url_es_valida(lineas[j].strip()) else j
    return resultado


def restaurar_no_pluto_existente(lineas, iniciales):
    """
    Restaura canales históricos que desaparecieron por una limpieza accidental.

    Una URL antigua no se restaura si la misma identidad sigue publicada con
    una URL nueva. Así la autorrenovación de enlaces no vuelve a introducir
    streams obsoletos como duplicados.
    """
    # Compatibilidad: algunos callers históricos y pruebas entregan la M3U
    # completa; el orquestador nuevo entrega el índice URL -> bloque.
    # Normalizar aquí evita AttributeError y mantiene una sola ruta de restauración.
    if isinstance(iniciales, (list, tuple)):
        iniciales = extraer_bloques_no_pluto_por_url(iniciales)
    elif not isinstance(iniciales, dict):
        raise TypeError(
            "iniciales debe ser una M3U (lista de líneas) o un mapa URL -> bloque"
        )

    urls_actuales = mapa_urls_principal(lineas)
    categorias = categorias_de_lineas(lineas)
    bloques_por_categoria = defaultdict(list)
    ids_actuales = set()
    nombres_actuales = defaultdict(set)

    # Índice de identidades ya presentes en la salida actual.
    for bloque_actual in extraer_bloques_no_pluto_por_url(lineas).values():
        extinf_actual = bloque_actual[0]
        match_actual = re.search(r'tvg-id="([^"]+)"', extinf_actual, re.I)
        id_actual = normalizar(match_actual.group(1)) if match_actual and match_actual.group(1).strip() else ""
        nombre_actual = normalizar_nombre_canal(extraer_nombre(extinf_actual))
        categoria_actual = normalizar(extraer_categoria(extinf_actual))
        if id_actual:
            ids_actuales.add(id_actual)
        if nombre_actual:
            nombres_actuales[(categoria_actual, nombre_actual)].add(id_actual)

    restaurados = 0
    for url, bloque in iniciales.items():
        if url in urls_actuales:
            continue

        extinf = bloque[0]
        match = re.search(r'tvg-id="([^"]+)"', extinf, re.I)
        id_anterior = normalizar(match.group(1)) if match and match.group(1).strip() else ""
        nombre_anterior = normalizar_nombre_canal(extraer_nombre(extinf))
        categoria_anterior = normalizar(extraer_categoria(extinf))

        # Una URL primaria antigua no se resucita si el ID sigue presente.
        # Las alternativas explícitas [Opc.N] sí se conservan como opciones independientes.
        es_alternativa = bool(re.search(
            r"\[\s*(?:opc(?:i[oó]n)?\.?|option)\s*\d+\s*\]|\(\s*(?:opci[oó]n|option)\s*\d+\s*\)",
            extinf,
            re.I,
        ))
        if id_anterior and id_anterior in ids_actuales and not es_alternativa:
            continue

        # Sin ID estable, solo se acepta una coincidencia inequívoca por
        # nombre+categoría y cuando una de las dos versiones carece de ID.
        candidatos = nombres_actuales.get((categoria_anterior, nombre_anterior), set())
        if nombre_anterior and len(candidatos) == 1:
            id_actual = next(iter(candidatos))
            if not id_anterior or not id_actual:
                continue

        categoria_original = extraer_categoria(extinf)
        categoria_normalizada = normalizar(categoria_original)
        # Estas categorías se eliminan mediante reglas explícitas del proyecto;
        # la protección de no-regresión no debe resucitarlas.
        if (
            not categoria_normalizada
            or categoria_normalizada in {"total", "otros", "telemundo noticias", "sky sports"}
            or categoria_normalizada in CATEGORIAS_PAIS_NO_AUTORIZADAS
        ):
            continue

        destino = buscar_categoria_existente(categoria_original, categorias)

        # Si la carpeta histórica ya no existe, conservar el canal en su
        # categoría original al final de la M3U en vez de eliminarlo.
        if not destino:
            aliases = {
                "chile": "CHILE",
                "infantil": "INFANTILES",
                "teen": "INFANTILES",
                "noticias": "NOTICIEROS",
                "informativos": "NOTICIEROS",
                "tecnologia": "ENTRETENIMIENTO",
            }
            destino = buscar_categoria_existente(
                aliases.get(normalizar(categoria_original), categoria_original),
                categorias,
            ) or categoria_original

        if not destino:
            continue

        bloque_restaurado = list(bloque)
        bloque_restaurado[0] = reemplazar_categoria(extinf, destino)
        bloques_por_categoria[destino].append(bloque_restaurado)
        urls_actuales.add(url)
        restaurados += 1

    for categoria, bloques in bloques_por_categoria.items():
        rango = encontrar_rango_categoria(lineas, categoria)
        insertar = []
        for bloque in bloques:
            insertar.extend(bloque)
        if not rango:
            # La carpeta original ya no existe en el catálogo actual: reactivar
            # el group-title histórico al final de la playlist.
            lineas.extend(insertar)
            categorias.add(normalizar(categoria))
            continue
        # rango[1] apunta al último EXTINF, no al final del bloque.
        # Avanzar hasta la URL para no insertar metadatos entre EXTINF y stream.
        posicion = rango[1] + 1
        while posicion < len(lineas) and lineas[posicion].startswith("#") and not lineas[posicion].startswith("#EXTINF"):
            posicion += 1
        if posicion < len(lineas) and url_es_valida(lineas[posicion].strip()):
            posicion += 1
        lineas[posicion:posicion] = insertar

    return lineas, restaurados


def firma_orden_canales(lineas):
    """Orden de primera aparición por tvg-id o por grupo/nombre cuando falta."""
    orden = []
    vistos = set()
    for linea in lineas:
        if not linea.startswith("#EXTINF"):
            continue
        match = re.search(r'tvg-id="([^"]+)"', linea, re.I)
        channel_id = tvg_id_valido(match.group(1)) if match and match.group(1).strip() else ""
        if channel_id:
            clave = "id:" + channel_id
        else:
            clave = "name:" + normalizar(extraer_categoria(linea)) + ":" + normalizar_nombre_canal(extraer_nombre(linea))
        if clave != "name::" and clave not in vistos:
            vistos.add(clave)
            orden.append(clave)
    return orden


def restaurar_orden_original_por_categoria(lineas, lineas_anteriores, categorias_reordenables=None, ids_pluto=None):
    """Restaura el orden previo de canales existentes y deja los nuevos al final.

    La principal puede fusionar carpetas o reubicar canales durante la
    normalización. Este paso conserva el orden relativo de todas las URLs que
    ya estaban publicadas, agrega los canales nuevos después y mantiene Pluto
    al final de cada categoría según su regla específica.
    """
    categorias_especiales = {
        normalizar(x) for x in (categorias_reordenables or set())
    }
    ids_pluto = {str(x).strip().lower().removeprefix("id:") for x in (ids_pluto or set())}

    def extraer_bloques(contenido):
        prefijo = []
        bloques = []
        i = 0
        while i < len(contenido):
            if not contenido[i].startswith("#EXTINF"):
                if not bloques:
                    prefijo.append(contenido[i])
                i += 1
                continue
            inicio = i
            j = i + 1
            while j < len(contenido) and contenido[j].startswith("#") and not contenido[j].startswith("#EXTINF"):
                j += 1
            if j < len(contenido) and url_es_valida(contenido[j].strip()):
                extinf = contenido[inicio]
                bloques.append({
                    "categoria": normalizar(extraer_categoria(extinf)),
                    "url": contenido[j].strip(),
                    "lineas": contenido[inicio:j + 1],
                    "orden_actual": len(bloques),
                    "tvg_id": (
                        tvg_id_valido(re.search(r'tvg-id="([^"]+)"', extinf, re.I).group(1))
                        if re.search(r'tvg-id="([^"]+)"', extinf, re.I)
                        else ""
                    ),
                })
                i = j + 1
            else:
                i = j
        return prefijo, bloques

    _, anteriores = extraer_bloques(lineas_anteriores)
    prefijo, actuales = extraer_bloques(lineas)
    if not actuales:
        return lineas

    def categoria_canonica(categoria):
        key = normalizar(categoria)
        key = normalizar(CATEGORIAS_CANONICAS.get(key, key))
        key = normalizar(PAISES_CANONICOS.get(key, key))
        return key

    # Si una fuente entrega varias señales con IDs distintos bajo el mismo
    # nombre (p. ej. Canal Capital | CO, IDs 115 y 495), no deben heredar
    # todas la posición de un único alias histórico sin ID. Cada ID conserva
    # su posición propia; el fallback por nombre queda reservado al caso
    # inequívoco de una sola señal actual con ID (p. ej. C y G TV).
    ids_actuales_por_nombre = defaultdict(set)
    for bloque_actual in actuales:
        extinf_actual = bloque_actual["lineas"][0]
        id_actual, nombre_actual = (
            tvg_id_valido(re.search(r'tvg-id="([^"]+)"', extinf_actual, re.I).group(1))
            if re.search(r'tvg-id="([^"]+)"', extinf_actual, re.I)
            else "",
            normalizar_nombre_canal(extraer_nombre(extinf_actual)),
        )
        if id_actual and nombre_actual:
            ids_actuales_por_nombre[
                (categoria_canonica(extraer_categoria(extinf_actual)), nombre_actual)
            ].add(id_actual)

    def identidad(extinf):
        match = re.search(r'tvg-id="([^"]+)"', extinf, re.I)
        channel_id = tvg_id_valido(match.group(1)) if match and match.group(1).strip() else ""
        nombre = normalizar_nombre_canal(extraer_nombre(extinf))
        return channel_id, nombre

    # Índices separados por ID y nombre. El nombre solo sirve de fallback
    # cuando una de las dos versiones carece de tvg-id; dos IDs distintos
    # nunca heredan el orden por compartir una etiqueta.
    orden_por_categoria_id = defaultdict(list)
    orden_por_categoria_nombre = defaultdict(list)
    orden_por_categoria_url = defaultdict(list)
    identidad_anterior = []
    opciones_sin_base = defaultdict(list)
    categorias_con_base = set()

    def registrar_rango_original(categoria_original, channel_id, nombre, index, item):
        if channel_id:
            orden_por_categoria_id[(categoria_original, channel_id)].append(index)
        if nombre:
            orden_por_categoria_nombre[(categoria_original, nombre)].append(index)
        url_original = (item.get("url") or "").strip()
        if url_original:
            orden_por_categoria_url[(categoria_original, url_original)].append(index)

    for index, item in enumerate(anteriores):
        extinf = item["lineas"][0]
        categoria_original = categoria_canonica(extraer_categoria(extinf))
        channel_id, nombre = identidad(extinf)
        identidad_anterior.append((categoria_original, channel_id, nombre, index))
        nombre_original = extraer_nombre(extinf)
        es_alternativa_original = (
            bool(re.search(
                r"(?:\[\s*(?:opc(?:ion)?\.?|option)\s*\d+\s*\]|"
                r"\(\s*(?:opc(?:ion)?\.?|option)\s*\d+\s*\))$",
                nombre_original,
                re.I,
            ))
            and not bool(re.match(
                r"^cartoonito\s+hd\s*\(\s*opc\.?\s*\d+\s*\)$",
                nombre_original,
                re.I,
            ))
        )
        clave_nombre = (categoria_original, nombre)
        if es_alternativa_original:
            opciones_sin_base[clave_nombre].append((index, channel_id, item))
            continue
        categorias_con_base.add(clave_nombre)
        registrar_rango_original(categoria_original, channel_id, nombre, index, item)

    # Si la maestra histórica solo tenía alternativas y no un canal base,
    # la primera opción actúa como ancla de posición. Si sí existía base, las
    # alternativas nunca adelantan el grupo respecto de ese canal principal.
    for clave_nombre, opciones in opciones_sin_base.items():
        if clave_nombre in categorias_con_base or not opciones:
            continue
        index, channel_id, item = min(opciones, key=lambda value: value[0])
        registrar_rango_original(clave_nombre[0], channel_id, clave_nombre[1], index, item)

    grupos = {}
    orden_grupos = []
    for bloque in actuales:
        categoria = bloque["categoria"]
        if categoria not in grupos:
            grupos[categoria] = []
            orden_grupos.append(categoria)
        grupos[categoria].append(bloque)

    salida = list(prefijo)
    for categoria in orden_grupos:
        bloques = grupos[categoria]
        if categoria in categorias_especiales:
            ordenados = bloques
        else:
            es_bloque_pluto = lambda b: (
                es_url_pluto(b["url"])
                or (b.get("tvg_id") and b["tvg_id"] in ids_pluto)
                or (extraer_pluto_id(b["url"]) in ids_pluto)
            )
            pluto = [b for b in bloques if es_bloque_pluto(b)]
            normales = [b for b in bloques if not es_bloque_pluto(b)]
            for bloque in normales:
                extinf = bloque["lineas"][0]
                categoria_actual = categoria_canonica(extraer_categoria(extinf))
                channel_id, nombre = identidad(extinf)
                # La URL exacta es la identidad más fuerte para conservar posición:
                # el proveedor puede cambiar tvg-id o corregir el nombre visible.
                url_candidates = orden_por_categoria_url.get(
                    (categoria_actual, bloque["url"].strip()),
                    [],
                ) if bloque.get("url") else []
                ranks = url_candidates if len(url_candidates) == 1 else []
                if not ranks:
                    ranks = (
                        list(orden_por_categoria_id.get((categoria_actual, channel_id), []))
                        if channel_id else []
                    )
                if ranks:
                    # Un tvg-id puede ser reasignado por una fuente aunque solo
                    # exista una aparición histórica. El ID por sí solo no basta:
                    # exige que también coincida el nombre normalizado.
                    coincidencias_id_nombre = [
                        idx for idx in ranks
                        if identidad_anterior[idx][2] == nombre
                    ]
                    ranks = (
                        [min(coincidencias_id_nombre)]
                        if coincidencias_id_nombre
                        else []
                    )
                if nombre:
                    candidates = orden_por_categoria_nombre.get((categoria_actual, nombre), [])
                    sin_id = [
                        idx for idx in candidates
                        if not identidad_anterior[idx][1]
                    ]
                    if channel_id and sin_id:
                        # Solo asociar por nombre si hay una única señal actual
                        # con ID para ese nombre. Varias IDs bajo el mismo nombre
                        # son opciones independientes (p. ej. Canal Capital 115/495)
                        # y deben conservar sus posiciones históricas propias.
                        ids_actuales = ids_actuales_por_nombre.get(
                            (categoria_actual, nombre), set()
                        )
                        if len(ids_actuales) <= 1:
                            ranks = [min([*ranks, *sin_id])] if ranks else [min(sin_id)]
                    elif not channel_id and len(candidates) == 1:
                        # Sin ID en ambas versiones, el nombre solo es seguro
                        # cuando existe una única coincidencia histórica.
                        # Si hay homónimos, una señal nueva no hereda posiciones.
                        ranks = candidates
                # Cuando hay homónimos/variantes sin ID (p. ej. Golden HD/SD),
                # la URL exacta es una identidad inequívoca y conserva el orden
                # histórico sin confundir canales que comparten nombre base.
                if not ranks and bloque.get("url"):
                    url_candidates = orden_por_categoria_url.get(
                        (categoria_actual, bloque["url"].strip()),
                        [],
                    )
                    if len(url_candidates) == 1:
                        ranks = url_candidates
                bloque["orden_original"] = min(ranks) if ranks else None
            existentes = [b for b in normales if b["orden_original"] is not None]
            nuevos = [b for b in normales if b["orden_original"] is None]
            existentes.sort(key=lambda b: b["orden_original"])
            # Mantener el orden actual entre los canales nuevos y entre los Pluto.
            ordenados = existentes + nuevos + pluto
        for bloque in ordenados:
            salida.extend(bloque["lineas"])

    return salida




def clave_familia_canal(nombre):
    """Identifica familias conocidas sin fusionar canales por prefijos genéricos."""
    texto = normalizar(nombre)
    anterior = None
    while texto != anterior:
        anterior = texto
        # Acepta OPCIÓN 3 con o sin corchetes y también cuando la resolución
        # aparece después: "Monster Jam [OPCIÓN 3] (720p)".
        texto = re.sub(
            r"\s*(?:\[|\()?\s*(?:opc(?:ion)?|option)\.?\s*\d+\s*(?:\]|\))?\s*$",
            "",
            texto,
        )
        texto = re.sub(r"\s+(?:hd|sd|fhd|uhd|4k|1080p|720p|576p|geo)$", "", texto)
        texto = re.sub(r"\s*\|\s*(?:cl|co|do|chile)$", "", texto)
    # "Wipeout" y "Wipe Out" son variantes del mismo programa.
    if texto.replace(" ", "") == "wipeout":
        return "familia:wipe out"
    if not texto:
        return ""

    # Fox Sports 2 y sus señales regionales son una sola familia editorial.
    # Evita que la señal genérica se trate como una familia nueva y desplace
    # las variantes históricas USA/Chile/México/Sur al validar o reagrupar.
    if re.fullmatch(r"fox sports 2(?:\s*\((?:usa|chile|mexico|sur)\))?", texto):
        return "familia:fox sports 2"

    # Franquicias y marcas cuya relación es explícita. No usar "TV", "Canal",
    # "Radio" o "Cine" como clave común: son términos genéricos.
    if texto.startswith("el chavo"):
        return "familia:el chavo"
    if texto.startswith("chespirito"):
        return "familia:chespirito"
    if texto == "tve" or texto.startswith("tve "):
        return "familia:tve"
    if texto == "comedy central" or texto.startswith("comedy central "):
        return "familia:comedy central"
    if texto.startswith("los simpson"):
        return "familia:los simpson"
    if texto.startswith(("dragon ball", "dragonball")):
        return "familia:dragon ball"
    if texto.startswith("naruto"):
        return "familia:naruto"
    if texto.startswith(("super campeones", "capitan tsubasa")):
        return "familia:super campeones"
    if texto.startswith(("caballeros del zodiaco", "saint seiya")):
        return "familia:caballeros del zodiaco"

    # Franquicias infantiles: las continuaciones y variantes de nombre se
    # mantienen junto a la serie base, aunque la fuente las entregue separadas.
    if texto.startswith("rugrats"):
        return "familia:rugrats"
    if texto.startswith("bob esponja"):
        return "familia:bob esponja"
    if texto.startswith("los padrinos magicos"):
        return "familia:los padrinos magicos"
    if texto.startswith(("paw patrol", "patrulla canina")):
        return "familia:paw patrol"
    if texto.startswith("baby shark"):
        return "familia:baby shark"
    if texto.startswith("el reino infantil"):
        return "familia:el reino infantil"
    if texto.startswith("las tortugas ninja"):
        return "familia:las tortugas ninja"
    if texto.startswith("kenan y kel"):
        return "familia:kenan y kel"
    if texto.startswith(("icarly", "nickelodeon icarly")):
        return "familia:icarly"
    if texto.startswith(("nick jr", "nick jr.", "nick junior")):
        return "familia:nick jr"
    if texto.startswith(("disney jr", "disney junior")):
        return "familia:disney jr"

    if texto.startswith(("telemundo", "caracol", "univision")):
        return "familia:" + texto.split()[0]

    # El resto solo se agrupa cuando el nombre base es el mismo
    # (por ejemplo, Comedy Central y Comedy Central HD).
    return "canal:" + texto

def agrupar_familias_por_categoria(lineas, lineas_anteriores=None):
    """Agrupa familias respetando su orden histórico e inserta novedades al final del grupo."""

    def extraer_bloques(datos):
        bloques = []
        pendientes = []
        i = 0
        while i < len(datos):
            if not datos[i].startswith("#EXTINF"):
                pendientes.append(datos[i])
                i += 1
                continue

            inicio = list(pendientes)
            pendientes.clear()
            inicio.append(datos[i])
            j = i + 1
            while j < len(datos) and datos[j].startswith("#") and not datos[j].startswith("#EXTINF"):
                inicio.append(datos[j])
                j += 1

            if j < len(datos) and url_es_valida(datos[j].strip()):
                url = datos[j].strip()
                inicio.append(datos[j])
                extinf = datos[i]
                categoria = normalizar(extraer_categoria(extinf))
                nombre = extraer_nombre(extinf)
                familia = clave_familia_canal(nombre)

                m_id = re.search(r'tvg-id="([^"]+)"', extinf, re.I)
                channel_id = tvg_id_valido(m_id.group(1)) if m_id else ""
                nombre_key = normalizar_nombre_canal(nombre)
                if not familia:
                    familia = (
                        f"sin-nombre:id:{channel_id}"
                        if channel_id else f"sin-nombre:url:{url}"
                    )
                # Normalizar primero evita que variantes acentuadas de
                # "Opción" queden fuera de la identidad y se ordenen antes
                # de la señal base al insertar alternativas nuevas.
                nombre_opcion = normalizar(nombre)
                # Quitar resolución antes de leer el número de opción.
                nombre_opcion = re.sub(
                    r"\s+(?:hd|sd|fhd|uhd|4k|1080p|720p|576p)$",
                    "",
                    nombre_opcion,
                    flags=re.I,
                )
                m_opcion = re.search(
                    r"(?:\[|\()?\s*(?:opcion|opc|option)\.?\s*(\d+)\s*(?:\]|\))?\s*$",
                    nombre_opcion,
                    re.I,
                )
                numero_opcion = int(m_opcion.group(1)) if m_opcion else 1
                if channel_id:
                    identidad = ("id", channel_id, numero_opcion)
                elif nombre_key:
                    identidad = ("nombre", nombre_key, numero_opcion)
                else:
                    identidad = ("url", url)

                bloques.append({
                    "categoria": categoria,
                    "familia": familia,
                    "identidad": identidad,
                    "lineas": inicio,
                })
                i = j + 1
            else:
                pendientes.extend(inicio)
                i = j

        return bloques, pendientes

    bloques, pendientes = extraer_bloques(lineas)
    originales, _ = extraer_bloques(lineas_anteriores or [])

    familias_originales = defaultdict(list)
    identidades_originales = defaultdict(set)
    for bloque in originales:
        categoria = bloque["categoria"]
        familia = bloque["familia"]
        if familia not in familias_originales[categoria]:
            familias_originales[categoria].append(familia)
        identidades_originales[categoria].add(bloque["identidad"])

    # Consolidar cada categoría en un único bloque antes de ordenar familias.
    # Una fuente puede insertar señales de un país entre dos segmentos del
    # mismo país; procesar segmentos por separado adelanta esas altas y rompe
    # el orden histórico de familias.
    bloques_por_categoria = defaultdict(list)
    orden_categorias = []
    for bloque in bloques:
        categoria = bloque["categoria"]
        if categoria not in bloques_por_categoria:
            orden_categorias.append(categoria)
        bloques_por_categoria[categoria].append(bloque)
    segmentos = [bloques_por_categoria[categoria] for categoria in orden_categorias]

    # Estas carpetas tienen un orden específico aplicado por otras reglas;
    # el agrupador debe respetarlo en vez de restaurar su orden histórico.
    categorias_orden_intencional = {
        normalizar("Entretenimiento"),
        normalizar("Anime"),
        normalizar("Noticieros"),
        # Las carpetas premium tienen orden editorial manual por franquicias.
        # Competencia usa el orden histórico de familias de la maestra y agrega
        # las familias nuevas al final, sin reordenar opciones de una familia.
        normalizar("Entretenimiento Premium"),
        normalizar("Películas Premium"),
    }

    salida = []
    for segmento in segmentos:
        categoria = segmento[0]["categoria"]
        familias = {}
        orden_familias_actual = []
        for bloque in segmento:
            familia = bloque["familia"]
            if familia not in familias:
                familias[familia] = []
                orden_familias_actual.append(familia)
            familias[familia].append(bloque)

        # Las carpetas premium tienen orden editorial manual por franquicias.
        # Se conserva literalmente la secuencia de bloques ya ordenada en la
        # playlist: reagrupar por clave aquí movería familias completas.
        if categoria in {
            normalizar("Entretenimiento Premium"),
            normalizar("Películas Premium"),
        }:
            for bloque in segmento:
                salida.extend(bloque["lineas"])
            continue

        if categoria in categorias_orden_intencional:
            orden_familias = orden_familias_actual
        else:
            orden_historico = [
                familia for familia in familias_originales.get(categoria, [])
                if familia in familias
            ]
            conjunto_historico = set(orden_historico)
            orden_familias = orden_historico + [
                familia for familia in orden_familias_actual
                if familia not in conjunto_historico
            ]

        identidades = identidades_originales.get(categoria, set())
        for familia in orden_familias:
            grupo = familias[familia]
            if categoria in categorias_orden_intencional:
                # Anime e Informativos conservan sus reglas
                # especiales. Infantiles sí se agrupa por franquicia más abajo.
                grupo_ordenado = grupo
            else:
                # Primero las señales ya existentes, en su orden actual; después
                # las nuevas variantes, inmediatamente al final de esa familia.
                existentes = [
                    bloque for bloque in grupo
                    if bloque["identidad"] in identidades
                ]
                nuevas = [
                    bloque for bloque in grupo
                    if bloque["identidad"] not in identidades
                ]
                grupo_ordenado = existentes + nuevas

            # En Infantiles, la familia conserva la posición de su primera
            # aparición. Dentro de Rugrats, la serie original precede a
            # Rugrats Crecidos, independientemente del orden de entrada.
            if categoria == normalizar("Infantiles"):
                def prioridad_infantil(bloque):
                    extinf = next(
                        (linea for linea in bloque["lineas"] if linea.startswith("#EXTINF")),
                        "",
                    )
                    nombre = normalizar(extraer_nombre(extinf))
                    if nombre.startswith("rugrats crecidos"):
                        return 1
                    if nombre.startswith("rugrats"):
                        return 0
                    return 0
                grupo_ordenado = sorted(grupo_ordenado, key=prioridad_infantil)

            for bloque in grupo_ordenado:
                salida.extend(bloque["lineas"])

    salida.extend(pendientes)
    return salida

def validar_orden_canales(
    lineas_anteriores,
    lineas_nuevas,
    categorias_reordenables=None,
    ids_pluto_omitidos=None,
):
    """Protege el orden relativo de canales normales dentro de cada categoría."""
    categorias_omitidas = {
        normalizar(categoria) for categoria in (categorias_reordenables or set())
    }
    ids_pluto_omitidos = {str(x).strip().lower().removeprefix("id:") for x in (ids_pluto_omitidos or set())}
    avatar_id = "id:6759ee82bd523200083b4f0f"

    # Alias de identidad compartidos entre ambas versiones: si una versión
    # carece de tvg-id y la otra lo añade, el nombre puede mantener la identidad.
    ids_por_nombre = defaultdict(set)
    nombres_por_id = defaultdict(set)
    for contenido in (lineas_anteriores, lineas_nuevas):
        for extinf in contenido:
            if not extinf.startswith("#EXTINF"):
                continue
            match_id = re.search(r'tvg-id="([^"]+)"', extinf, re.I)
            channel_id = tvg_id_valido(match_id.group(1)) if match_id else ""
            nombre = normalizar_nombre_canal(extraer_nombre(extinf))
            if channel_id and nombre:
                ids_por_nombre[nombre].add(channel_id)
                nombres_por_id[channel_id].add(nombre)

    def firmas_por_categoria(lineas):
        resultado = {}
        vistos = {}
        index = 0
        while index < len(lineas):
            linea = lineas[index]
            if not linea.startswith("#EXTINF"):
                index += 1
                continue

            extinf = linea
            j = index + 1
            while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
                j += 1
            url = lineas[j].strip() if j < len(lineas) and url_es_valida(lineas[j].strip()) else ""

            # La restauración coloca Pluto al final de cada categoría por regla
            # propia. No comparar su posición con canales normales, incluso si
            # el ID de la variante externa no quedó incluido en la lista de IDs
            # Pluto protegidos.
            if url and es_url_pluto(url):
                index = j + 1
                continue

            categoria = normalizar(extraer_categoria(extinf))
            nombre_raw = extraer_nombre(extinf)
            nombre = normalizar_nombre_canal(nombre_raw)
            # Avatar cambia deliberadamente desde Anime a Infantiles; hay dos variantes.
            if nombre.startswith("avatar: la leyenda de aang"):
                index = j + 1 if url else index + 1
                continue
            # Detectar la marca de opción sobre el nombre original: la clave
            # normalizada ya elimina [Opc.N], por lo que comprobarla después
            # hacía que la primera alternativa se tomara como canal principal.
            if (
                re.search(
                    r"(?:\[\s*(?:opc(?:ion)?\.?|option)\s*\d+\s*\]|"
                    r"\(\s*(?:opc(?:ion)?\.?|option)\s*\d+\s*\))$",
                    nombre_raw,
                    re.I,
                )
                and not re.match(
                    r"^cartoonito\s+hd\s*\(\s*opc\.?\s*\d+\s*\)$",
                    nombre_raw,
                    re.I,
                )
            ):
                index = j + 1 if url else index + 1
                continue
            match = re.search(r'tvg-id="([^"]+)"', extinf, re.I)
            channel_id = tvg_id_valido(match.group(1)) if match and match.group(1).strip() else ""
            if (
                (channel_id and channel_id in ids_pluto_omitidos)
                or (not channel_id and not nombre)
                or (channel_id == avatar_id.removeprefix("id:"))
            ):
                index = j + 1 if url else index + 1
                continue
            familia = clave_familia_canal(nombre_raw)
            # La auditoría compara el orden de familias, no el orden interno
            # de sus señales: agrupar variantes no debe generar un falso fallo.
            orden_key = familia or nombre or ("id:" + channel_id if channel_id else "")
            vistos_categoria = vistos.setdefault(categoria, set())
            if orden_key not in vistos_categoria:
                vistos_categoria.add(orden_key)
                resultado.setdefault(categoria, []).append({
                    "id": "",
                    "name": orden_key,
                    "key": "family:" + orden_key,
                })
            index = j + 1 if url else index + 1
        return resultado

    anterior = firmas_por_categoria(lineas_anteriores)
    actual = firmas_por_categoria(lineas_nuevas)
    for categoria in set(anterior) | set(actual):
        if categoria in categorias_omitidas:
            continue
        # El usuario define manualmente el orden de franquicias de estas dos
        # carpetas; un cambio deliberado allí no es una regresión de sync.
        if categoria in {
            normalizar("Entretenimiento Premium"),
            normalizar("Películas Premium"),
        }:
            continue
        old_items = anterior.get(categoria, [])
        new_items = actual.get(categoria, [])

        # Única excepción solicitada: History y History 2 pueden adelantarse
        # al inicio de Documentales. Se excluyen de la comparación
        # posicional, pero el resto de familias sigue protegido.
        if categoria == normalizar("Documentales"):
            old_items = [
                item for item in old_items
                if not (
                    item["name"].split(":", 1)[-1].startswith("history")
                    or re.match(r"^h\s*2(?:\b|$)", item["name"].split(":", 1)[-1])
                )
            ]
            new_items = [
                item for item in new_items
                if not (
                    item["name"].split(":", 1)[-1].startswith("history")
                    or re.match(r"^h\s*2(?:\b|$)", item["name"].split(":", 1)[-1])
                )
            ]
        pairs = []
        used_old = set()
        used_new = set()

        # Primera pasada: coincidencia exacta por tvg-id.
        old_by_id = defaultdict(list)
        new_by_id = defaultdict(list)
        for i, item in enumerate(old_items):
            if item["id"]:
                old_by_id[item["id"]].append(i)
        for i, item in enumerate(new_items):
            if item["id"]:
                new_by_id[item["id"]].append(i)
        for channel_id in set(old_by_id) & set(new_by_id):
            if len(old_by_id[channel_id]) == 1 and len(new_by_id[channel_id]) == 1:
                oi, ni = old_by_id[channel_id][0], new_by_id[channel_id][0]
                # Un tvg-id puede ser reasignado a otro canal. La identidad
                # exacta exige que también coincida el nombre normalizado;
                # si no coincide, la entrada nueva no hereda el orden anterior.
                if old_items[oi]["name"] != new_items[ni]["name"]:
                    continue
                pairs.append((oi, ni))
                used_old.add(oi)
                used_new.add(ni)

        # Fallback por nombre solo si es inequívoco y al menos una versión
        # carece de ID. Dos IDs distintos con el mismo nombre no se mezclan.
        old_by_name = defaultdict(list)
        new_by_name = defaultdict(list)
        for i, item in enumerate(old_items):
            if i not in used_old and item["name"]:
                old_by_name[item["name"]].append(i)
        for i, item in enumerate(new_items):
            if i not in used_new and item["name"]:
                new_by_name[item["name"]].append(i)
        for name in set(old_by_name) & set(new_by_name):
            old_candidates = old_by_name[name]
            new_candidates = new_by_name[name]
            if len(old_candidates) != 1 or len(new_candidates) != 1:
                continue
            oi, ni = old_candidates[0], new_candidates[0]
            if old_items[oi]["id"] and new_items[ni]["id"]:
                continue
            pairs.append((oi, ni))
            used_old.add(oi)
            used_new.add(ni)

        old_order = [oi for oi, _ in sorted(pairs, key=lambda pair: pair[0])]
        new_order = [oi for oi, _ in sorted(pairs, key=lambda pair: pair[1])]
        if old_order != new_order:
            position = next(
                (
                    index for index, (before_index, after_index)
                    in enumerate(zip(old_order, new_order))
                    if before_index != after_index
                ),
                min(len(old_order), len(new_order)),
            )
            before_keys = [old_items[i]["key"] for i in old_order[position:position + 4]]
            after_keys = [old_items[i]["key"] for i in new_order[position:position + 4]]
            raise RuntimeError(
                "ORDEN BLOQUEADO: la actualización reordenó canales dentro de "
                f"la categoría '{categoria}'. Primera diferencia en posición {position}: "
                f"antes={before_keys}; después={after_keys}."
            )


def aplicar_reconexion_por_canal(lineas):
    """Añade directivas opcionales de reconexión a cada entrada no-Pluto.

    Son comentarios M3U/EXTVLCOPT: reproductores compatibles pueden usarlos
    para reabrir la conexión ante cortes transitorios. No cambia URLs, no
    mezcla canales y no se aplica a Pluto porque Pluto ya tiene su proxy propio.
    """
    salida = []
    agregados = 0
    i = 0
    while i < len(lineas):
        linea = lineas[i]
        if not linea.startswith("#EXTINF"):
            salida.append(linea)
            i += 1
            continue
        salida.append(linea)
        bloque = []
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            bloque.append(lineas[j])
            j += 1
        es_pluto = any(es_url_pluto(x.strip()) for x in bloque if url_es_valida(x.strip()))
        if not es_pluto:
            tiene_reconexion = False
            tiene_cache = False
            bloque_normalizado = []
            cache_pattern = re.compile(r"^#EXTVLCOPT:network-caching=\d+$", re.I)
            for opcion in bloque:
                valor = opcion.strip()
                if valor.lower() == "#extvlcopt:http-reconnect=true":
                    if not tiene_reconexion:
                        bloque_normalizado.append("#EXTVLCOPT:http-reconnect=true")
                        tiene_reconexion = True
                    continue
                if cache_pattern.fullmatch(valor):
                    if not tiene_cache:
                        bloque_normalizado.append("#EXTVLCOPT:network-caching=5000")
                        tiene_cache = True
                    continue
                bloque_normalizado.append(opcion)
            bloque = bloque_normalizado
            if not tiene_reconexion:
                salida.append("#EXTVLCOPT:http-reconnect=true")
                agregados += 1
            if not tiene_cache:
                salida.append("#EXTVLCOPT:network-caching=5000")
        salida.extend(bloque)
        i = j
    return salida, agregados




def integrar_pluto_mx(lineas, session):
    """Integra Pluto MX como alternativas sin borrar ni reordenar canales existentes."""
    try:
        respuesta_mx = session.get(FUENTE_PLUTO_ALTERNATIVAS, timeout=30)
        respuesta_mx.raise_for_status()
        contenido_mx = respuesta_mx.text or ""
        if not contenido_mx.lstrip().startswith("#EXTM3U"):
            raise ValueError("Pluto MX no devolvió una cabecera M3U válida")
        canales_mx = parsear_m3u(contenido_mx)
        if not canales_mx:
            raise ValueError("Pluto MX devolvió una lista vacía, sin canales")
        respuesta_latam = session.get(FUENTE_PLUTO_CANONICA, timeout=30)
        respuesta_latam.raise_for_status()
        canales_latam = parsear_m3u(respuesta_latam.text or "")
    except Exception as exc:
        # No escribir una M3U sin alternativas MX verificadas.
        # La deduplicación anterior puede haber retirado opciones previas;
        # si la fuente falla, se cancela la actualización completa.
        raise RuntimeError(
            f"No se pudo verificar Pluto MX/LATAM; se cancela la actualización "
            f"para conservar las alternativas existentes: {exc}"
        ) from exc

    def canal_id(canal):
        cid = extraer_pluto_id(canal.get("url", ""))
        if not cid:
            match = re.search(r'tvg-id="([a-f0-9]{20,})"', canal.get("extinf", ""), re.I)
            cid = match.group(1).lower() if match else ""
        return cid

    prefijo = []
    bloques = []
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            i += 1
            continue
        inicio = i
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            j += 1
        raw = lineas[inicio:j]
        extinf = raw[0]
        url = next((x.strip() for x in raw[1:] if url_es_valida(x.strip())), "")
        bloques.append({
            "lineas": raw,
            "extinf": extinf,
            "url": url,
            "categoria": extraer_categoria(extinf),
            "nombre": extraer_nombre(extinf),
            "id": canal_id({"extinf": extinf, "url": url}),
            "after": [],
        })
        i = j

    urls = {b["url"] for b in bloques if b["url"]}
    categorias = categorias_de_lineas(lineas)
    latam_por_id = {canal_id(c): c for c in canales_latam if canal_id(c)}
    agregadas = 0
    sin_coincidencia = 0
    bases_nuevas = 0

    def agregar_base(canal, destino):
        nonlocal bases_nuevas
        destino_existente = buscar_categoria_existente(destino, categorias)
        if not destino_existente:
            return None
        extinf = canal.get("extinf", "")
        if re.search(r'group-title="[^"]*"', extinf, re.I):
            extinf = re.sub(
                r'group-title="[^"]*"',
                f'group-title="{destino_existente}"',
                extinf,
                count=1,
                flags=re.I,
            )
        else:
            extinf = extinf.replace(",", f' group-title="{destino_existente}",', 1)
        cid = canal_id(canal)
        if cid:
            if re.search(r'tvg-id="[^"]*"', extinf, re.I):
                extinf = re.sub(r'tvg-id="[^"]*"', f'tvg-id="{cid}"', extinf, count=1, flags=re.I)
            else:
                extinf = re.sub(
                    r"^(#EXTINF:\s*[^,\s]+)(.*)$",
                    lambda match: f'{match.group(1)} tvg-id="{cid}"{match.group(2)}',
                    extinf,
                    count=1,
                    flags=re.I,
                )
        bloque = [extinf]
        bloque.extend(canal.get("extras", []))
        bloque.append(canal.get("url", "").strip())
        nuevo = {
            "lineas": bloque,
            "extinf": extinf,
            "url": canal.get("url", "").strip(),
            "categoria": destino_existente,
            "nombre": extraer_nombre(extinf),
            "id": cid,
            "after": [],
        }
        indices = [
            idx for idx, b in enumerate(bloques)
            if normalizar(b["categoria"]) == normalizar(destino_existente)
        ]
        if not indices:
            return None
        bloques.insert(indices[-1] + 1, nuevo)
        urls.add(nuevo["url"])
        bases_nuevas += 1
        return nuevo

    def agregar_alternativa(base, canal, numero):
        nonlocal agregadas
        cid = canal_id(canal)
        nombre_base = re.sub(
            r"\s*(?:\[\s*opc(?:ión)?\s*\d+\s*\]|\(\s*opci[oó]n\s*\d+\s*\))\s*$",
            "",
            base["nombre"],
            flags=re.I,
        ).strip()
        extinf = re.sub(r",(.*)$", f",{nombre_base} (OPCIÓN {numero})", base["extinf"], count=1)

        # La alternativa MX debe heredar el logo del mismo ID en el catálogo
        # canónico LATAM, no un logo que el feed MX pueda asociar erróneamente.
        # Esto protege la identidad visual histórica de Pluto y evita cruces.
        canonico_logo = latam_por_id.get(cid) if cid else None
        if canonico_logo:
            match_logo = re.search(
                r'tvg-logo="([^"]+)"',
                canonico_logo.get("extinf", ""),
                re.I,
            )
            logo_canonico = match_logo.group(1).strip() if match_logo else ""
            if logo_canonico and url_es_valida(logo_canonico):
                if re.search(r'tvg-logo="[^"]*"', extinf, re.I):
                    extinf = re.sub(
                        r'tvg-logo="[^"]*"',
                        f'tvg-logo="{logo_canonico}"',
                        extinf,
                        count=1,
                        flags=re.I,
                    )
                else:
                    extinf = re.sub(
                        r"^(#EXTINF:\s*[^,]+)",
                        lambda m: f'{m.group(1)} tvg-logo="{logo_canonico}"',
                        extinf,
                        count=1,
                        flags=re.I,
                    )
                if re.search(r'(?<![\w-])logo="[^"]*"', extinf, re.I):
                    extinf = re.sub(
                        r'(?<![\w-])logo="[^"]*"',
                        f'logo="{logo_canonico}"',
                        extinf,
                        count=1,
                        flags=re.I,
                    )

        if cid:
            if re.search(r'tvg-id="[^"]*"', extinf, re.I):
                extinf = re.sub(r'tvg-id="[^"]*"', f'tvg-id="{cid}"', extinf, count=1, flags=re.I)
            else:
                extinf = re.sub(
                    r"^(#EXTINF:\s*[^,\s]+)(.*)$",
                    lambda match: f'{match.group(1)} tvg-id="{cid}"{match.group(2)}',
                    extinf,
                    count=1,
                    flags=re.I,
                )
        bloque = [extinf]
        bloque.extend(canal.get("extras", []))
        bloque.append(canal.get("url", "").strip())
        base["after"].append(bloque)
        urls.add(canal.get("url", "").strip())
        agregadas += 1

    for canal in canales_mx:
        url = (canal.get("url") or "").strip()
        if not url or url in urls:
            continue
        cid = canal_id(canal)
        nombre = normalizar(canal.get("nombre", ""))
        base = next((b for b in bloques if cid and b["id"] == cid), None)

        if base is None and cid and cid in latam_por_id:
            canonico = latam_por_id[cid]
            # Primero reutilizar una base existente por la identidad canónica
            # del catálogo LATAM. No crear otra base si la maestra ya contiene
            # el canal con un tvg-id distinto o sin ID (caso Los Pitufos).
            clave_canonica = normalizar_nombre_canal(canonico.get("nombre", ""))
            bases_canonicas = [
                b for b in bloques
                if clave_canonica
                and normalizar_nombre_canal(b["nombre"]) == clave_canonica
            ]
            if len(bases_canonicas) == 1:
                base = bases_canonicas[0]
            elif not bases_canonicas:
                categoria = canonico.get("categoria", "")
                if normalizar(categoria) == "documentales":
                    categoria = "Documentales"
                base = agregar_base(canonico, categoria)

        # Si el feed MX no incluye ID, o el catálogo LATAM no lo relaciona,
        # se permite emparejar por nombre únicamente con una base inequívoca.
        if base is None and nombre:
            nombre_clave = normalizar_nombre_canal(nombre)
            coincidencias_nombre = [
                b for b in bloques
                if nombre_clave
                and normalizar_nombre_canal(b["nombre"]) == nombre_clave
            ]
            exactas_nombre = [
                b for b in coincidencias_nombre
                if normalizar(b["nombre"]) == normalizar(nombre)
            ]
            if len(exactas_nombre) == 1:
                base = exactas_nombre[0]
            elif not exactas_nombre and len(coincidencias_nombre) == 1:
                base = coincidencias_nombre[0]

        if base is None and "cazador de homicidas" in nombre:
            base = next((b for b in bloques if normalizar(b["nombre"]) == "cazador de homicidas"), None)
        if base is None and "claro sports" in nombre:
            base = next((b for b in bloques if "claro sports" in normalizar(b["nombre"])), None)

        if base is not None:
            existentes = sum(1 for b in bloques if cid and b["id"] == cid)
            numero = max(2, existentes + len(base["after"]) + 1)
            agregar_alternativa(base, canal, numero)
            continue

        if "mi obsesion favorita" in nombre:
            destino = "Estilo De Vida"
        elif "cazador de homicidas" in nombre:
            destino = "Investigación"
        elif "claro sports" in nombre:
            destino = "Deportes"
        else:
            sin_coincidencia += 1
            continue

        nuevo = agregar_base(canal, destino)
        if nuevo is None:
            sin_coincidencia += 1
            continue
        if "mi obsesion favorita" not in nombre:
            nuevo["nombre"] = nuevo["nombre"] + " (OPCIÓN 2)"
            nuevo["lineas"][0] = re.sub(r",(.*)$", f",{nuevo['nombre']}", nuevo["extinf"], count=1)
            nuevo["extinf"] = nuevo["lineas"][0]

    salida = list(prefijo)
    for bloque in bloques:
        salida.extend(bloque["lineas"])
        for alternativa in bloque["after"]:
            salida.extend(alternativa)
    return salida, {
        "fuente_ok": True,
        "agregadas": agregadas,
        "bases_nuevas": bases_nuevas,
        "sin_coincidencia": sin_coincidencia,
    }


def cargar_ids_pluto_es_anime(session):
    """Carga identidades Pluto ES de Anime; si la fuente falla, aborta antes de publicar."""
    ids_pluto_es_anime = set(PLUTO_ES_ANIME_IDS_HISTORICOS)
    try:
        respuesta_es = session.get(FUENTES_PLUTO[1], timeout=30)
        respuesta_es.raise_for_status()
        contenido_es = respuesta_es.text or ""
        if "#EXTM3U" not in contenido_es:
            raise ValueError("la respuesta no contiene una cabecera M3U válida")

        canales_es = parsear_m3u(contenido_es)
        canales_anime = [
            canal for canal in canales_es
            if normalizar(canal.get("categoria", "")) == "anime"
        ]
        if not canales_anime:
            raise ValueError("el catálogo Pluto ES no contiene canales de Anime verificables")

        ids_obtenidos_fuente = set()
        canales_sin_identidad = []
        for canal_es in canales_anime:
            identidad_es = extraer_pluto_id(canal_es.get("url", ""))
            if not identidad_es:
                m_es = re.search(
                    r'tvg-id="([a-f0-9]{20,})"',
                    canal_es.get("extinf", ""),
                    re.I,
                )
                identidad_es = m_es.group(1).lower() if m_es else ""
            if identidad_es:
                ids_obtenidos_fuente.add(identidad_es)
            else:
                canales_sin_identidad.append(canal_es.get("nombre") or extraer_nombre(canal_es.get("extinf", "")))

        if canales_sin_identidad:
            muestra = ", ".join(canales_sin_identidad[:5])
            raise ValueError(
                f"el catálogo Pluto ES contiene canales Anime sin identidad verificable: {muestra}"
            )
        ids_pluto_es_anime.update(ids_obtenidos_fuente)
    except Exception as exc:
        raise RuntimeError(
            "No se pudo validar la identidad de Pluto ES; se cancela la actualización "
            "para evitar publicar Anime sin aplicar la exclusión."
        ) from exc

    return ids_pluto_es_anime


def aplicar_ajustes_referencia(lineas, ids_pluto_es_anime=None):
    """Aplica reglas explícitas de Anime, Infantiles y canales de referencia."""
    ids_pluto_es_anime = {str(x).lower() for x in (ids_pluto_es_anime or set())}
    prefijo, bloques, avatar = [], [], []
    prioritarios = {"popeye": [], "los pitufos": [], "heidi": []}
    eliminados_pluto_es_anime = eliminados_pitufos_es = 0
    categorias_existentes = categorias_de_lineas(lineas)
    movidos_espana_desde_anime = 0
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            i += 1
            continue
        inicio = i
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            j += 1
        bloque = list(lineas[inicio:j])
        categoria = normalizar(extraer_categoria(bloque[0]))
        nombre = extraer_nombre(bloque[0])
        url_bloque = next((x.strip() for x in bloque[1:] if url_es_valida(x.strip())), "")
        identidad = extraer_pluto_id(url_bloque)
        if not identidad:
            match_id = re.search(r'tvg-id="([a-f0-9]{20,})"', bloque[0], re.I)
            identidad = match_id.group(1).lower() if match_id else ""
        tvg_name_match = re.search(r'tvg-name="([^"]*)"', bloque[0], re.I)
        nombre_completo = normalizar((tvg_name_match.group(1) if tvg_name_match else "") + " " + nombre)
        url_es = any(marker in url_bloque.lower() for marker in (
            "country=es", "marketingregion=es", "preferredlanguage=es-es"
        ))

        # Restaurar las dos señales históricas de Bob Esponja España.
        if "bob esponja" in nombre_completo and url_es and "5f1aca0b4e448e00075e7c5e" in url_bloque.lower():
            destino_espana = buscar_categoria_existente("España", categorias_existentes)
            if destino_espana:
                bloque[0] = reemplazar_categoria(bloque[0], destino_espana)
                prefijo_extinf, separador, _ = bloque[0].partition(",")
                bloque[0] = prefijo_extinf + separador + "Bob Esponja [Opción 2]"
                categoria = normalizar(destino_espana)
        elif normalizar(nombre) == "bob esponja (720p)":
            destino_espana = buscar_categoria_existente("España", categorias_existentes)
            if destino_espana:
                bloque[0] = reemplazar_categoria(bloque[0], destino_espana)
                prefijo_extinf, separador, _ = bloque[0].partition(",")
                if re.search(r'\btvg-id="[^"]*"', prefijo_extinf, re.I):
                    prefijo_extinf = re.sub(r'\btvg-id="[^"]*"', 'tvg-id="BobEsponja.de@ES"', prefijo_extinf, count=1, flags=re.I)
                else:
                    prefijo_extinf += ' tvg-id="BobEsponja.de@ES"'
                bloque[0] = prefijo_extinf + separador + "Bob Esponja (720p)"
                categoria = normalizar(destino_espana)

        categoria_forzada = categoria_forzada_por_nombre(nombre)
        if categoria_forzada:
            destino_forzado = buscar_categoria_existente(categoria_forzada, categorias_existentes)
            if destino_forzado:
                bloque[0] = reemplazar_categoria(bloque[0], destino_forzado)
                categoria = normalizar(destino_forzado)

        es_pitufos = "los pitufos" in nombre_completo
        if es_pitufos and (
            url_es or bool(re.search(r"\b(?:pluto\s*es|espanol|espana)\b", nombre_completo))
        ):
            eliminados_pitufos_es += 1
            i = j
            continue

        # "Español" en el título no basta para clasificar una entrada como
        # Pluto ES: LATAM/MX también puede publicar audio o títulos en español.
        # Exigir región ES para esos marcadores evita borrar la variante válida
        # cuando comparte identidad con el catálogo español.
        etiqueta_pluto_es = (
            "[pluto es]" in nombre_completo or "pluto es" in nombre_completo
        )
        etiqueta_espanola = "espanol" in nombre_completo or "espana" in nombre_completo
        es_pluto_es = (
            etiqueta_pluto_es
            or (etiqueta_espanola and url_es)
            or bool(identidad and identidad in ids_pluto_es_anime and url_es)
        )
        if categoria == "anime" and es_pluto_es:
            eliminados_pluto_es_anime += 1
            i = j
            continue

        country_match = re.search(r'tvg-country="([^"]*)"', bloque[0], re.I)
        country_value = normalizar(country_match.group(1)) if country_match else ""
        es_canal_de_espana = (
            bool(re.search(r"\b(?:espana|españa|spain)\b", nombre_completo))
            or country_value in {"es", "espana", "spain"}
        )
        if categoria == "anime" and es_canal_de_espana:
            destino_espana = buscar_categoria_existente("España", categorias_existentes)
            if destino_espana:
                bloque[0] = reemplazar_categoria(bloque[0], destino_espana)
                categoria = normalizar(destino_espana)
                movidos_espana_desde_anime += 1

        if "delmi" in nombre_completo and (
            "v2" in nombre_completo or "version 2" in nombre_completo or nombre_completo.endswith(" 2")
        ):
            bloque[0] = reemplazar_categoria(bloque[0], "Anime")
            bloque[0] = re.sub(r",.*$", ",Delmi TV 2", bloque[0])
            bloques.append(bloque)
            i = j
            continue

        nombre_sin_opcion = re.sub(
            r"\s*(?:\[\s*(?:opc(?:i[oó]n)?\.?|option)\s*\d+\s*\]|\(\s*(?:opci[oó]n|option)\s*\d+\s*\))\s*$",
            "",
            nombre,
            flags=re.I,
        ).strip()
        nombre_kid = normalizar(nombre_sin_opcion)
        kid_key = next((key for key in prioritarios if nombre_kid.startswith(key)), None)
        if kid_key:
            bloque[0] = reemplazar_categoria(bloque[0], "Infantiles")
            prioritarios[kid_key].append(bloque)
        elif normalizar(nombre).startswith("avatar: la leyenda de aang"):
            if categoria != "infantiles":
                bloque[0] = reemplazar_categoria(bloque[0], "Infantiles")
            avatar.append(bloque)
        else:
            bloques.append(bloque)
        i = j

    if avatar:
        posicion = next((
            idx for idx, bloque in enumerate(bloques)
            if bloque[0].startswith("#EXTINF")
            and normalizar(extraer_categoria(bloque[0])) == "infantiles"
            and "baby shark" in normalizar(extraer_nombre(bloque[0]))
        ), None)
        if posicion is None:
            posiciones = [
                idx for idx, bloque in enumerate(bloques)
                if bloque[0].startswith("#EXTINF")
                and normalizar(extraer_categoria(bloque[0])) == "infantiles"
            ]
            if not posiciones:
                raise RuntimeError("No existe Infantiles para ubicar Avatar.")
            posicion = posiciones[-1] + 1
        bloques[posicion:posicion] = avatar

    grupos_prioritarios = [
        bloque for clave in ("popeye", "los pitufos", "heidi") for bloque in prioritarios[clave]
    ]
    if grupos_prioritarios:
        primera_infantil = next((
            idx for idx, bloque in enumerate(bloques)
            if bloque and bloque[0].startswith("#EXTINF")
            and normalizar(extraer_categoria(bloque[0])) in {"infantil", "infantiles"}
        ), len(bloques))
        bloques[primera_infantil:primera_infantil] = grupos_prioritarios

    xumo_url = "https://d4whmvwm0rdvi.cloudfront.net/10007/99951318/hls/master.m3u8?ads.xumo_channelId=99951318&ads.asnw=169843&ads.afid=405342864&ads.sfid=19647852&ads.csid=xumo_web_NBCUAmericanNinjaWarrior_ssai_cro&ads._fw_is_lat=0&ads._fw_us_privacy=&ads._fw_coppa=0&ads._fw_did=a5090924-15b1-4b7f-b6cd-2f06e2ba51e1&ads._fw_vcid2=512116:a5090924-15b1-4b7f-b6cd-2f06e2ba51e1&ads._fw_app_bundle=web.xumo.com&ads._fw_app_store_url=&ads._fw_content_category=&ads._fw_content_genre=&ads._fw_content_language=en&ads._fw_content_rating=&ads._fw_deviceMake=GitHubAction&ads._fw_device_model=PythonScript&ads._fw_deviceType=3-Connected_TV&ads.appVersion=1.0.0&ads.appName=XumoPlay&ads.xumo_contentId=4063&ads.xumo_contentName=NBCUAmericanNinjaWarrior&ads.xumo_providerId=4063&ads.xumo_providerName=NBCUAmericanNinjaWarrior&ads.channelId=99951318"
    xumo_logo = "https://raw.githubusercontent.com/RoqueDJ/iptv-svg/main/1792421696158.png"
    xumo_presente = any(any(linea.strip() == xumo_url for linea in bloque) for bloque in bloques)
    xumo_agregado = 0
    if not xumo_presente:
        posiciones = [
            idx for idx, bloque in enumerate(bloques)
            if bloque[0].startswith("#EXTINF")
            and normalizar(extraer_categoria(bloque[0])) == "competencia"
        ]
        if not posiciones:
            print("  -> AVISO: no existe Competencia en esta M3U de prueba; American Ninja Warrior se omite sin crear categoría.")
        else:
            nuevo = [
                f'#EXTINF:-1 tvg-logo="{xumo_logo}" group-title="Competencia",American Ninja Warrior',
                "#EXTVLCOPT:http-reconnect=true",
                "#EXTVLCOPT:network-caching=5000",
                xumo_url,
            ]
            bloques.insert(posiciones[-1] + 1, nuevo)
            xumo_agregado = 1

    salida = list(prefijo)
    for bloque in bloques:
        salida.extend(bloque)
    print(
        f"Ajustes referencia: Pluto ES Anime retirados={eliminados_pluto_es_anime}; "
        f"Los Pitufos ES retirados={eliminados_pitufos_es}; Avatar movidos={len(avatar)}; "
        f"American Ninja Warrior agregado={xumo_agregado}."
    )
    return salida



def agrupar_alternativas_por_identidad(lineas):
    """Agrupa URLs del mismo canal en la misma categoría y conserva todas las opciones."""
    bloques, prefijo = [], []
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            else:
                bloques[-1]["lineas"].append(lineas[i])
            i += 1
            continue
        inicio = i
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            j += 1
        raw = list(lineas[inicio:j])
        extinf = raw[0]
        url = next((x.strip() for x in raw[1:] if url_es_valida(x.strip())), "")
        display = extraer_nombre(extinf)
        display_base = re.sub(
            r"\s*(?:\[\s*(?:opc(?:i[oó]n)?\.?|option)\s*\d+\s*\]|\(\s*(?:opci[oó]n|option)\s*\d+\s*\))\s*$",
            "", display, flags=re.I,
        ).strip()
        display_base = re.sub(
            r"\s*(?:\[\s*(?:pluto(?:\s*tv)?(?:\s*(?:latam|mx|es|españa))?)\s*\]|\(\s*(?:pluto(?:\s*tv)?(?:\s*(?:latam|mx|es|españa))?)\s*\))\s*$",
            "", display_base, flags=re.I,
        ).strip()
        # HD/SD/FHD/UHD son variantes distintas y no deben fusionarse.
        canonical_base = display_base
        id_match = re.search(r'tvg-id="([^"]*)"', extinf, re.I)
        tvg_name_match = re.search(r'tvg-name="([^"]*)"', extinf, re.I)
        logo_match = re.search(r'tvg-logo="([^"]*)"', extinf, re.I)
        bloques.append({
            "lineas": raw, "url": url,
            "categoria": normalizar(extraer_categoria(extinf)),
            "nombre": normalizar_nombre_canal(canonical_base), "display": display_base,
            "id": id_match.group(1).strip() if id_match else "",
            "tvg_name": tvg_name_match.group(1).strip() if tvg_name_match else "",
            "logo": logo_match.group(1).strip() if logo_match else "",
        })
        i = j

    grupos = defaultdict(list)
    for indice, bloque in enumerate(bloques):
        if bloque["url"] and bloque["nombre"] and bloque["categoria"]:
            grupos[(bloque["categoria"], bloque["nombre"])].append(indice)

    reemplazos, omitidos = {}, set()
    for indices in grupos.values():
        if len(indices) < 2:
            continue
        ids = {bloques[idx]["id"] for idx in indices if bloques[idx]["id"]}
        if len(ids) > 1:
            continue
        grupo = [bloques[idx] for idx in indices]
        base = next((item["display"] for item in grupo if item["display"]), "")
        canonical_id = next((item["id"] for item in grupo if item["id"]), "")
        canonical_tvg = next((item["tvg_name"] for item in grupo if item["tvg_name"]), base)
        normalizados, seen_urls = [], set()
        for item in grupo:
            if item["url"] in seen_urls:
                continue
            seen_urls.add(item["url"])
            raw = list(item["lineas"])
            extinf = raw[0]
            def set_attr(texto, key, value):
                if not value:
                    return texto
                pattern = r'(?<![\w-])' + re.escape(key) + r'="[^"]*"'
                replacement = f'{key}="{value}"'
                if re.search(pattern, texto, re.I):
                    return re.sub(pattern, lambda _: replacement, texto, count=1, flags=re.I)
                comma = texto.find(",")
                return texto[:comma].rstrip() + " " + replacement + texto[comma:] if comma >= 0 else texto
            # No propagar un ID nuevo a una entrada histórica que no lo tenía:
            # el guardia de orden debe poder reconocerla por nombre.
            extinf = set_attr(extinf, "tvg-id", item["id"])
            extinf = set_attr(extinf, "tvg-name", canonical_tvg)
            # Los logos son independientes por URL/opción: nunca copiarlos ni sobrescribirlos.
            current_logo = re.search(r'tvg-logo="([^"]*)"', extinf, re.I)
            legacy_logo = re.search(r'(?<![\w-])logo="([^"]*)"', extinf, re.I)
            if (not current_logo or not current_logo.group(1).strip()) and legacy_logo and legacy_logo.group(1).strip():
                extinf = set_attr(extinf, "tvg-logo", legacy_logo.group(1).strip())
            label = base if not normalizados else f"{base} [Opción {len(normalizados) + 1}]"
            raw[0] = re.sub(r",.*$", "," + label, extinf)
            normalizados.append(raw)
        if len(normalizados) > 1:
            reemplazos[indices[0]] = normalizados
            omitidos.update(indices[1:])

    salida = list(prefijo)
    for indice, bloque in enumerate(bloques):
        if indice in omitidos:
            continue
        if indice in reemplazos:
            for item in reemplazos[indice]:
                salida.extend(item)
        else:
            salida.extend(bloque["lineas"])
    return salida




def extraer_logos_bloqueados_por_url(lineas):
    """Captura logos válidos de la principal por URL exacta; ignora conflictos."""
    candidatos = defaultdict(set)
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            i += 1
            continue
        extinf = lineas[i]
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            j += 1
        url = next((x.strip() for x in lineas[i + 1:j] if url_es_valida(x.strip())), "")
        match = re.search(r'tvg-logo="([^"]*)"', extinf, re.I)
        logo = match.group(1).strip() if match else ""
        if url and url_es_valida(logo):
            candidatos[url].add(logo)
        i = j
    # Si una misma URL ya tiene logos contradictorios, no se congela ninguno.
    return {url: next(iter(logos)) for url, logos in candidatos.items() if len(logos) == 1}


def extraer_logos_bloqueados_por_identidad(lineas):
    """Congela logos por tvg-id o, sin ID, por categoria/nombre unicos; soporta URL rotada."""
    por_id = defaultdict(set)
    por_categoria_nombre = defaultdict(set)
    por_nombre = defaultdict(set)
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            i += 1
            continue
        extinf = lineas[i]
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            j += 1
        url = next((x.strip() for x in lineas[i + 1:j] if url_es_valida(x.strip())), "")
        m_id = re.search(r'tvg-id="([^"]*)"', extinf, re.I)
        m_logo = re.search(r'tvg-logo="([^"]*)"', extinf, re.I)
        m_legacy = re.search(r'(?<![\w-])logo="([^"]*)"', extinf, re.I)
        logo = (m_logo.group(1).strip() if m_logo else "") or (m_legacy.group(1).strip() if m_legacy else "")
        if url and url_es_valida(logo):
            cid = m_id.group(1).strip().lower() if m_id else ""
            categoria = normalizar(extraer_categoria(extinf))
            nombre = normalizar_nombre_canal(extraer_nombre(extinf))
            if cid and cid not in TVG_IDS_INVALIDOS:
                por_id[cid].add(logo)
            if categoria and nombre:
                por_categoria_nombre[(categoria, nombre)].add(logo)
            if nombre:
                por_nombre[nombre].add(logo)
        i = j
    return {
        "id": {k: next(iter(v)) for k, v in por_id.items() if len(v) == 1},
        "categoria_nombre": {k: next(iter(v)) for k, v in por_categoria_nombre.items() if len(v) == 1},
        # Para cambios de categoría sin tvg-id útil, solo protege si el nombre
        # identifica inequívocamente un único logo en la playlist original.
        "nombre": {k: next(iter(v)) for k, v in por_nombre.items() if len(v) == 1},
    }


def restaurar_logos_historicos(lineas, referencia, pluto_por_id=None, pluto_por_nombre=None, logos_por_url_prioritarios=None, logos_bloqueados_por_url=None, nombres_autorizados=None, logos_autorizados_por_nombre=None, logos_bloqueados_por_identidad=None):
    """Restaura logos y protege los logos válidos de la principal por URL exacta."""
    pluto_por_id = pluto_por_id or {}
    logos_bloqueados_por_url = logos_bloqueados_por_url or {}
    logos_bloqueados_por_identidad = logos_bloqueados_por_identidad or {}
    pluto_por_nombre = pluto_por_nombre or {}
    logos_por_url_prioritarios = logos_por_url_prioritarios or {}
    nombres_autorizados = (
        {normalizar_nombre_canal(x) for x in nombres_autorizados}
        if nombres_autorizados is not None else None
    )
    logos_autorizados_por_nombre = {
        normalizar_nombre_canal(nombre): logo
        for nombre, logo in (logos_autorizados_por_nombre or {}).items()
    }

    def bloques(datos):
        resultado = []
        i = 0
        while i < len(datos):
            if not datos[i].startswith("#EXTINF"):
                i += 1
                continue
            j = i + 1
            while j < len(datos) and not datos[j].startswith("#EXTINF"):
                j += 1
            extinf = datos[i]
            url = next((x.strip() for x in datos[i + 1:j] if url_es_valida(x.strip())), "")
            m_id = re.search(r'tvg-id="([^"]*)"', extinf, re.I)
            m_logo = re.search(r'tvg-logo="([^"]*)"', extinf, re.I)
            m_legacy = re.search(r'(?<![\w-])logo="([^"]*)"', extinf, re.I)
            logo = (m_logo.group(1).strip() if m_logo else "") or (
                m_legacy.group(1).strip() if m_legacy else ""
            )
            resultado.append({
                "index": i,
                "url": url,
                "id": m_id.group(1).strip().lower() if m_id else "",
                "category": normalizar(extraer_categoria(extinf)),
                "name": normalizar_nombre_canal(extraer_nombre(extinf)),
                "logo": logo,
            })
            i = j
        return resultado

    def poner_logo(extinf, logo):
        if not logo or not url_es_valida(logo):
            return extinf
        patron = r'(?<![\w-])tvg-logo="[^"]*"'
        reemplazo = f'tvg-logo="{logo}"'
        if re.search(patron, extinf, re.I):
            salida_extinf = re.sub(patron, lambda _: reemplazo, extinf, count=1, flags=re.I)
        else:
            coma = extinf.find(",")
            salida_extinf = (
                extinf[:coma].rstrip() + " " + reemplazo + extinf[coma:]
                if coma >= 0 else extinf
            )
        # Mantener sincronizados los dos atributos que usan los reproductores.
        patron_legacy = r'(?<![\w-])logo="[^"]*"'
        reemplazo_legacy = f'logo="{logo}"'
        if re.search(patron_legacy, salida_extinf, re.I):
            salida_extinf = re.sub(
                patron_legacy, lambda _: reemplazo_legacy,
                salida_extinf, count=1, flags=re.I
            )
        return salida_extinf

    anteriores = bloques(referencia)
    por_id, por_url, por_nombre, por_nombre_global = (
        defaultdict(set), defaultdict(set), defaultdict(set), defaultdict(set)
    )
    pluto_nombre_normalizado = {
        normalizar_nombre_canal(canal.get("nombre") or clave): canal
        for clave, canal in pluto_por_nombre.items()
    }
    for item in anteriores:
        if not item["logo"] or not url_es_valida(item["logo"]):
            continue
        if item["id"]:
            por_id[item["id"]].add(item["logo"])
        if item["url"]:
            por_url[item["url"]].add(item["logo"])
        if item["category"] and item["name"]:
            por_nombre[(item["category"], item["name"])].add(item["logo"])
        if item["name"]:
            por_nombre_global[item["name"]].add(item["logo"])

    restaurados_anteriores = 0
    restaurados_pluto = 0
    protegidos = 0
    pendientes = 0
    salida = list(lineas)
    for item in bloques(salida):
        # En la maestra solo se permite restaurar/cambiar los logos que el
        # usuario autorizó expresamente. El resto queda intocable aunque falte.
        extinf = salida[item["index"]]
        actual = re.search(r'tvg-logo="([^"]*)"', extinf, re.I)
        logo_autorizado = logos_autorizados_por_nombre.get(item["name"], "")
        if logo_autorizado and url_es_valida(logo_autorizado):
            logo_actual = actual.group(1).strip() if actual else ""
            if logo_actual != logo_autorizado:
                salida[item["index"]] = poner_logo(extinf, logo_autorizado)
                protegidos += 1
            continue

        # Canales no autorizados: jamás se les asigna un logo nuevo. Se restaura
        # únicamente el logo que ya tenían en la maestra de entrada, usando
        # identidad estable para soportar renovaciones/cambios de URL.
        if nombres_autorizados is not None and item["name"] not in nombres_autorizados:
            logo_bloqueado = logos_bloqueados_por_url.get(item["url"], "") if item["url"] else ""
            if not logo_bloqueado and item["id"]:
                logo_bloqueado = logos_bloqueados_por_identidad.get("id", {}).get(item["id"], "")
            if not logo_bloqueado and item["category"] and item["name"]:
                logo_bloqueado = logos_bloqueados_por_identidad.get("categoria_nombre", {}).get((item["category"], item["name"]), "")
            if not logo_bloqueado and item["name"]:
                logo_bloqueado = logos_bloqueados_por_identidad.get("nombre", {}).get(item["name"], "")
            logo_actual = actual.group(1).strip() if actual else ""
            if logo_bloqueado and url_es_valida(logo_bloqueado) and logo_actual != logo_bloqueado:
                salida[item["index"]] = poner_logo(extinf, logo_bloqueado)
                protegidos += 1
            continue

        logo_bloqueado = logos_bloqueados_por_url.get(item["url"], "") if item["url"] else ""
        if logo_bloqueado and url_es_valida(logo_bloqueado):
            logo_actual = actual.group(1).strip() if actual else ""
            if logo_actual != logo_bloqueado:
                salida[item["index"]] = poner_logo(extinf, logo_bloqueado)
                protegidos += 1
            continue
        if actual and actual.group(1).strip() and url_es_valida(actual.group(1).strip()):
            continue

        # La playlist anterior tiene prioridad solo con coincidencia exacta de URL.
        logo = logos_por_url_prioritarios.get(item["url"], "") if item["url"] else ""
        legado = re.search(r'(?<![\w-])logo="([^"]*)"', extinf, re.I)
        if not logo:
            logo = legado.group(1).strip() if legado else ""
        if not logo and item["url"] and len(por_url.get(item["url"], set())) == 1:
            logo = next(iter(por_url[item["url"]]))
        if not logo and item["id"] and len(por_id.get(item["id"], set())) == 1:
            logo = next(iter(por_id[item["id"]]))
        if not logo and item["category"] and item["name"]:
            candidatos = por_nombre.get((item["category"], item["name"]), set())
            if len(candidatos) == 1:
                logo = next(iter(candidatos))
        if not logo and item["name"]:
            candidatos = por_nombre_global.get(item["name"], set())
            if len(candidatos) == 1:
                logo = next(iter(candidatos))
        if not logo and item["name"] == "deltatv50hd":
            logo = "https://imgur.com/Z1K1tyl.jpg"
        if logo:
            restaurados_anteriores += 1
        else:
            canal = pluto_por_id.get(item["id"]) if item["id"] else None
            if canal is None and item["name"]:
                canal = pluto_nombre_normalizado.get(item["name"])
            if canal:
                m_logo = re.search(r'tvg-logo="([^"]+)"', canal.get("extinf", ""), re.I)
                if m_logo and url_es_valida(m_logo.group(1).strip()):
                    logo = m_logo.group(1).strip()
                    restaurados_pluto += 1
        if logo:
            salida[item["index"]] = poner_logo(extinf, logo)
        else:
            pendientes += 1

    print(
        "  -> Logos restaurados: "
        f"lista anterior={restaurados_anteriores}; Pluto={restaurados_pluto}; "
        f"sin referencia verificable={pendientes}."
    )
    return salida, {
        "lista_anterior": restaurados_anteriores,
        "pluto": restaurados_pluto,
        "protegidos": protegidos,
        "sin_referencia": pendientes,
    }

def clave_orden_anime(nombre, indice=0):
    """Clave canónica: franquicia alfabética, saga en orden narrativo y opciones juntas."""
    nombre = (nombre or "").strip()
    match = re.search(
        r"\s*(?:\[\s*(?:opci[oó]n|opc)\s*\.?\s*(\d+)\s*\]|"
        r"\(\s*(?:opci[oó]n|opc)\s*\.?\s*(\d+)\s*\))$",
        nombre,
        re.I,
    )
    opcion = int(match.group(1) or match.group(2)) if match else 1
    base = nombre[:match.start()].strip() if match else nombre
    canon = normalizar(base)
    familia, saga, alias = canon, 0, 0

    if canon.startswith("dragon ball"):
        familia = "dragon ball"
        if "pelicul" in canon or "movie" in canon:
            saga = 4
        elif "dragon ball / dragon ball z" in canon:
            saga = 0.5
        elif re.search(r"\bgt\b", canon):
            saga = 3
        elif re.search(r"\bsuper\b", canon):
            saga = 2
        elif re.search(r"\bz\b", canon):
            saga = 1
    elif canon.startswith("naruto") or canon.startswith("boruto"):
        familia = "naruto"
        if "pelicul" in canon or "movie" in canon:
            saga = 3
        elif canon.startswith("boruto"):
            saga = 2
        elif "shippuden" in canon:
            saga = 1
    elif "super campeones" in canon or "captain tsubasa" in canon:
        familia = "super campeones"
        alias = 0 if "super campeones" in canon else 1
    elif "caballeros del zodiaco" in canon or "saint seiya" in canon:
        familia = "caballeros del zodiaco"

    return (familia, saga, alias, opcion, canon, indice)


def ordenar_anime_alfabeticamente(lineas):
    """Ordena Anime por franquicia y saga; mantiene opciones contiguas."""
    prefijo, bloques = [], []
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            else:
                bloques[-1]["lineas"].append(lineas[i])
            i += 1
            continue
        inicio = i
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            j += 1
        raw = list(lineas[inicio:j])
        bloques.append({
            "lineas": raw,
            "anime": normalizar(extraer_categoria(raw[0])) == "anime",
            "clave": clave_orden_anime(extraer_nombre(raw[0]), len(bloques)),
        })
        i = j

    anime = sorted(
        (bloque for bloque in bloques if bloque["anime"]),
        key=lambda bloque: bloque["clave"],
    )
    siguiente = iter(anime)
    salida = list(prefijo)
    for bloque in bloques:
        elegido = next(siguiente) if bloque["anime"] else bloque
        salida.extend(elegido["lineas"])
    return salida

def ordenar_musica(lineas):
    """Ordena Música por bloques MTV -> TotalMusic -> Vevo y conserva el resto."""
    indices = [i for i, line in enumerate(lineas) if line.startswith("#EXTINF")]
    if not indices:
        return list(lineas)

    prefijo = list(lineas[:indices[0]])
    bloques = []
    for position, start in enumerate(indices):
        end = indices[position + 1] if position + 1 < len(indices) else len(lineas)
        bloque = list(lineas[start:end])
        extinf = bloque[0]
        categoria = normalizar(extraer_categoria(extinf))
        nombre = normalizar(extraer_nombre(extinf))
        if categoria == normalizar("Música"):
            if nombre == "mtv" or nombre.startswith("mtv "):
                prioridad = 0
            elif nombre.startswith(("totalmusic", "total music")):
                prioridad = 1
            elif nombre.startswith("vevo"):
                prioridad = 2
            else:
                prioridad = 3
        else:
            prioridad = None
        bloques.append({
            "categoria": categoria,
            "prioridad": prioridad,
            "nombre": nombre,
            "lineas": bloque,
        })

    indices_musica = [
        index for index, bloque in enumerate(bloques)
        if bloque["categoria"] == normalizar("Música")
    ]
    if len(indices_musica) < 2:
        return list(lineas)

    musica = [bloques[index] for index in indices_musica]
    # El sort es estable: conserva el orden original dentro de cada prioridad.
    musica.sort(key=lambda bloque: bloque["prioridad"])

    salida = list(prefijo)
    insertado = False
    for bloque in bloques:
        if bloque["categoria"] == normalizar("Música"):
            if not insertado:
                for item in musica:
                    salida.extend(item["lineas"])
                insertado = True
            continue
        salida.extend(bloque["lineas"])
    return salida


def mover_paises_al_final(lineas):
    """Deja CHILE primero y todas las carpetas-país al final.

    Los países se reconocen por el catálogo maestro y por PAIS_POR_FUENTE,
    así una nueva fuente-país queda protegida sin tener que tocar esta función.
    No reclasifica canales ni altera el orden interno de sus bloques.
    """
    prefijo, bloques = [], []
    categorias_pais = set(PAISES_ORDEN_FINAL)
    categorias_pais.update(normalizar(valor) for valor in CATEGORIAS_PAIS.values())
    categorias_pais.update(
        normalizar(valor)
        for valor in PAIS_POR_FUENTE.values()
        if normalizar(valor) not in {"religiosos", "musica", "latam"}
    )
    # CHILE es una carpeta prioritaria, no una carpeta-país del bloque final.
    categorias_pais.discard("chile")

    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            else:
                bloques[-1]["lineas"].append(lineas[i])
            i += 1
            continue

        inicio = i
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            j += 1
        raw = lineas[inicio:j]
        categoria = normalizar(extraer_categoria(raw[0]))
        es_chile = categoria == "chile"
        es_pais = categoria in categorias_pais or categoria.startswith("el salvador")
        bloques.append({"lineas": raw, "pais": es_pais, "chile": es_chile})
        i = j

    chile = [bloque for bloque in bloques if bloque["chile"]]
    normales = [bloque for bloque in bloques if not bloque["chile"] and not bloque["pais"]]
    paises = [bloque for bloque in bloques if bloque["pais"]]
    paises.sort(key=lambda bloque: indice_orden_pais(extraer_categoria(bloque["lineas"][0])))
    salida = list(prefijo)
    for bloque in chile + normales + paises:
        salida.extend(bloque["lineas"])
    return salida
def ordenar_informativos(lineas):
    """Prioriza los canales informativos acordados y deja las señales regionales al final."""
    prefijo, bloques = [], []
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            else:
                bloques[-1]["lineas"].append(lineas[i])
            i += 1
            continue
        inicio = i
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            j += 1
        raw = lineas[inicio:j]
        categoria = normalizar(extraer_categoria(raw[0]))
        nombre = extraer_nombre(raw[0])
        es_informativo = categoria in {"noticieros", "informativos"}
        bloques.append({
            "lineas": raw,
            "informativo": es_informativo,
            "prioridad": indice_prioridad_informativos(nombre) if es_informativo else None,
            "regional": es_regional_informativos(nombre) if es_informativo else False,
            "orden": len(bloques),
        })
        i = j

    informativos = [bloque for bloque in bloques if bloque["informativo"]]
    if not informativos:
        return list(lineas)
    prioritarios = sorted(
        (bloque for bloque in informativos if bloque["prioridad"] is not None),
        key=lambda bloque: (bloque["prioridad"], bloque["orden"]),
    )
    otros = [
        bloque for bloque in informativos
        if bloque["prioridad"] is None and not bloque["regional"]
    ]
    regionales = [bloque for bloque in informativos if bloque["regional"]]

    # Orden estable de señales regionales conocidas; las demás conservan
    # su orden relativo de origen.
    def prioridad_regional(bloque):
        nombre = normalizar(extraer_nombre(bloque["lineas"][0]))
        if re.match(r"^telesur english\s*\|\s*ve\b", nombre):
            return (0, bloque["orden"])
        if re.match(r"^telemundo noticias (?:california|florida|noreste|texas)\b", nombre):
            return (1, bloque["orden"])
        if re.match(r"^canal 33 tijuana\b", nombre):
            return (2, bloque["orden"])
        if re.match(r"^telesur\s*\|\s*ve\b", nombre):
            return (3, bloque["orden"])
        if re.match(r"^telesur costa rica\b", nombre):
            return (4, bloque["orden"])
        return (5, bloque["orden"])

    regionales.sort(key=prioridad_regional)
    ordenados = iter(prioritarios + otros + regionales)

    salida = list(prefijo)
    for bloque in bloques:
        elegido = next(ordenados) if bloque["informativo"] else bloque
        salida.extend(elegido["lineas"])
    return salida



def reordenar_canales_especiales(lineas):
    """Fija posiciones de CHILE y de WEST/Zoom después de todas las fusiones."""
    prefijo, bloques = [], []
    actual = None
    for linea in lineas:
        if linea.startswith("#EXTINF"):
            if actual is not None:
                bloques.append(actual)
            actual = [linea]
        elif actual is None:
            prefijo.append(linea)
        else:
            actual.append(linea)
    if actual is not None:
        bloques.append(actual)

    def categoria_bloque(bloque):
        return normalizar(extraer_categoria(bloque[0]))

    def clave_bloque(bloque):
        nombre = normalizar(extraer_nombre(bloque[0]))
        nombre = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", nombre)
        return " ".join(nombre.split()).strip()

    # CHILE: Solo TV → Zona Latina → Vía X → TV+.
    zona = [b for b in bloques if categoria_bloque(b) == "chile" and clave_bloque(b).startswith("zona latina")]
    viax = [b for b in bloques if categoria_bloque(b) == "chile" and clave_bloque(b).startswith("via x")]
    tvplus = [b for b in bloques if categoria_bloque(b) == "chile" and re.match(r"^tv\s*\+", clave_bloque(b)) and "pet" not in clave_bloque(b)]
    if zona and viax:
        mover = zona + viax + tvplus
        ids = {id(b) for b in mover}
        restantes = [b for b in bloques if id(b) not in ids]
        anclas = [i for i, b in enumerate(restantes) if categoria_bloque(b) == "chile" and clave_bloque(b).startswith("solo tv")]
        if anclas:
            restantes[anclas[-1] + 1:anclas[-1] + 1] = mover
            bloques = restantes

    # Agrupar base y alternativas en CHILE, Noticieros y Música.
    for categoria_objetivo, prefijo_familia in (("chile", "zona latina"), ("musica", "chocolatefm")):
        def coincide(b):
            key = clave_bloque(b)
            if categoria_bloque(b) != categoria_objetivo:
                return False
            return key.startswith(prefijo_familia) if prefijo_familia != "chocolatefm" else key.replace(" ", "").startswith("chocolatefm")
        familia = [b for b in bloques if coincide(b)]
        if len(familia) > 1:
            ids = {id(b) for b in familia}
            restantes = [b for b in bloques if id(b) not in ids]
            anclas = [i for i, b in enumerate(restantes) if categoria_bloque(b) == categoria_objetivo]
            if anclas:
                base = [b for b in familia if "opcion" not in normalizar(extraer_nombre(b[0]))]
                alternativas = [b for b in familia if "opcion" in normalizar(extraer_nombre(b[0]))]
                restantes[anclas[-1] + 1:anclas[-1] + 1] = base + alternativas
                bloques = restantes

    # Reaplicar el orden de CHILE después de agrupar alternativas de Zona Latina.
    zona = [b for b in bloques if categoria_bloque(b) == "chile" and clave_bloque(b).startswith("zona latina")]
    viax = [b for b in bloques if categoria_bloque(b) == "chile" and clave_bloque(b).startswith("via x")]
    tvplus = [b for b in bloques if categoria_bloque(b) == "chile" and re.match(r"^tv\s*\+", clave_bloque(b)) and "pet" not in clave_bloque(b)]
    if zona and viax:
        mover = zona + viax + tvplus
        ids = {id(b) for b in mover}
        restantes = [b for b in bloques if id(b) not in ids]
        anclas = [i for i, b in enumerate(restantes) if categoria_bloque(b) == "chile" and clave_bloque(b).startswith("solo tv")]
        if anclas:
            restantes[anclas[-1] + 1:anclas[-1] + 1] = mover
            bloques = restantes

    # Pauta TV es prioridad nacional: agrupar sus alternativas sin enviarlas
    # detrás de las señales regionales.
    pauta = [b for b in bloques if categoria_bloque(b) == "noticieros" and clave_bloque(b).startswith("pauta")]
    if len(pauta) > 1:
        ids = {id(b) for b in pauta}
        indices = [i for i, b in enumerate(bloques) if id(b) in ids]
        primera = min(indices)
        base = [b for b in pauta if "opcion" not in normalizar(extraer_nombre(b[0]))]
        alternativas = [b for b in pauta if "opcion" in normalizar(extraer_nombre(b[0]))]
        restantes = [b for b in bloques if id(b) not in ids]
        restantes[primera:primera] = base + alternativas
        bloques = restantes

    salida = list(prefijo)
    for bloque in bloques:
        salida.extend(bloque)

    # Aplicar la misma regla antes de la validación inicial y al final del
    # orquestador: WEST 1080p y WEST TV deben preceder a toda la familia Zoom.
    # Cine Western no se considera una señal WEST.
    salida, _ = ordenar_zoom_despues_de_west(salida)
    return salida


def extraer_nombre(linea):
    """Obtiene el nombre del canal desde una línea EXTINF normalizada."""
    linea = normalizar_extinf_linea(linea)
    return linea.split(",", 1)[1].strip() if "," in linea else ""


def parsear_m3u(texto):
    """Parsea entradas M3U y conserva directivas asociadas a cada canal."""
    resultado = []
    actual = None
    for linea in str(texto or "").splitlines():
        linea = linea.strip()
        if not linea:
            continue
        if linea.upper().startswith("#EXTINF"):
            if actual and actual.get("url"):
                resultado.append(actual)
            linea = normalizar_extinf_linea(linea)
            actual = {
                "extinf": linea,
                "nombre": extraer_nombre(linea),
                "categoria": extraer_categoria(linea),
                "extras": [],
            }
        elif linea.startswith("#") and actual:
            actual["extras"].append(linea)
        elif not linea.startswith("#") and url_es_valida(linea) and actual:
            actual["url"] = linea
            resultado.append(actual)
            actual = None
    return resultado


def main():
    print("=" * 72)
    print("        ALIMENTADOR / COMPLEMENTADOR DE LA PRINCIPAL")
    print("=" * 72)

    if not PRINCIPAL.exists():
        print(f"ERROR: no existe: {PRINCIPAL}")
        raise SystemExit(1)

    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0"})

    lineas = PRINCIPAL.read_text(
        encoding="utf-8",
        errors="replace",
    ).splitlines()
    # Reparación temprana: recuperar cualquier entrada protegida que una
    # ejecución anterior haya dejado en Reality, país u otra carpeta.
    lineas, competencia_reparados_inicio = forzar_categoria_competencia_protegida(lineas)
    if competencia_reparados_inicio:
        print(
            "[BLINDAJE COMPETENCIA] "
            f"{competencia_reparados_inicio} entradas corregidas al iniciar."
        )
    lineas_iniciales = list(lineas)

    total_inicial = sum(1 for x in lineas if x.startswith("#EXTINF"))

    bloques_no_pluto_iniciales = extraer_bloques_no_pluto_por_url(lineas)

    # 1) Pluto: sustituir automáticamente cualquier enlace de terceros
    # por nuestra URL vigente. Solo se elimina un Pluto tercero cuando no
    # existe reemplazo propio; los canales no-Pluto no se tocan.
    lineas, pluto_reemplazo = reemplazar_pluto_tercero_por_propio(
        lineas,
        session,
    )
    pluto_errores = pluto_reemplazo.get("errores_catalogo", 0)

    # 2) Pluto: sincronizar las carpetas de los canales que YA estaban
    # en la principal con la categoría declarada por nuestras fuentes.
    # Solo cambia group-title; no elimina ni cambia URLs.
    (
        lineas,
        pluto_reubicados,
        pluto_reubicados_errores,
        pluto_reubicados_por_categoria,
    ) = reclasificar_pluto_existente(lineas, session)

    # 3) Pluto: las fuentes permitidas son LATAM, ES, MX y Competencia curada.
    # No se consulta ninguna playlist regional Pluto eliminada.
    pluto_brasil_movidos = 0
    pluto_brasil_errores = 0

    # 4) Pluto: una sola entrada por channel ID en toda la principal.
    # Conserva la primera aparición y elimina copias regionales del mismo
    # canal, aunque tengan URLs Pluto distintas.
    lineas, pluto_duplicados_existentes = deduplicar_pluto_existente(lineas)

    # 5) Pluto: Retro/Paranormal usan LATAM; Competencia usa LATAM + fuente curada global.
    (
        lineas,
        pluto_canonicos_eliminados,
        pluto_canonicos_movidos,
    ) = limpiar_pluto_categorias_canonicas(
        lineas,
        session,
        identidades_protegidas={
            identidad_pluto(canal.get("extinf", ""), canal.get("url", ""))
            for canal in parsear_m3u("\n".join(lineas))
            if es_url_pluto(canal.get("url", ""))
        },
    )

    # 6) Limpieza de TOTAL, OTROS y categoría vacía.
    lineas, limpieza = limpiar_total_otros_y_sin_nombre(lineas)

    categorias = categorias_de_lineas(lineas)
    categorias_iniciales_normalizadas = {normalizar(x) for x in categorias}
    urls_globales = mapa_urls_principal(lineas)

    # Pluto sí se deduplica por identidad/channel ID entre nuestras fuentes:
    # LATAM tiene prioridad; ES y MX solo complementan IDs que aún no existen.
    # Para fuentes normales, agregar_bloque() evita repetir la URL exacta.
    pluto_ids_canonicos = obtener_ids_pluto_canonicos(session)

    ids_pluto_fuentes = set()
    aliases_pluto_fuentes = defaultdict(set)
    urls_pluto_fuentes_por_id = defaultdict(set)
    canales_pluto_fuentes_por_id = defaultdict(list)
    urls_pluto_fuentes = set()

    bloques_nuevos = []
    agregados_normales = 0
    agregados_pluto = 0
    omitidos_duplicados = 0
    errores = pluto_errores

    # --------------------------------------------------------
    # FUENTES COLABORADORAS
    # --------------------------------------------------------
    referencias_canales_logo = []
    for i, fuente in enumerate(FUENTES, 1):
        print(f"\n[FUENTE {i}/{len(FUENTES)}] {fuente}")
        try:
            r = obtener_respuesta_fuente(session, fuente, timeout=30)
            canales = parsear_m3u(r.text)
            referencias_canales_logo.extend(canales)
            if fuente_es_iptvsv := es_fuente_iptvsv(fuente):
                # Primero sincronizar group-title de las URLs que ya existen.
                # Validar antes de esta reconciliación bloqueaba toda la fuente
                # precisamente cuando IPTV-SV traía una categoría actualizada.
                lineas, iptvsv_reclasificados, iptvsv_conflictos = reclasificar_iptvsv_existente(
                    lineas,
                    canales,
                    categorias,
                )
                if iptvsv_reclasificados:
                    print(f"  -> IPTVSV URLs existentes reclasificadas: {iptvsv_reclasificados}")
                if iptvsv_conflictos:
                    print(f"  -> IPTVSV conflictos de categoría por URL: {iptvsv_conflictos}")
                iptvsv_auditoria = validar_integridad_iptvsv(
                    lineas,
                    canales,
                    categorias,
                )
                print(
                    "  -> IPTVSV integridad: "
                    f"{iptvsv_auditoria['urls_fuente']} URLs fuente, "
                    f"{iptvsv_auditoria['conflictos_fuente']} conflictos de URL, "
                    f"{iptvsv_auditoria['errores_categoria']} categorías incorrectas."
                )
            pais_fuente = next(
                (pais for clave, pais in PAIS_POR_FUENTE.items()
                 if clave.lower() in fuente.lower()),
                None,
            )
            nuevos = 0
            omitidos_regla_especial = 0
            canales_destinados = []
            for canal in canales:
                if canal_excluido_pluto_es(fuente, canal):
                    omitidos_regla_especial += 1
                    continue
                if fuente_es_iptvsv:
                    destino = determinar_destino_iptvsv(
                        canal.get("categoria", ""),
                        canal.get("nombre", ""),
                        categorias,
                    )
                    if destino is None:
                        omitidos_regla_especial += 1
                        continue
                else:
                    destino = determinar_destino(
                        canal.get("categoria", ""),
                        canal.get("nombre", ""),
                        pais_fuente,
                        categorias,
                    )

                if not destino and normalizar(canal.get("categoria", "")) in {"total", "otros"}:
                    destino = destino_especial_total_otros(
                        canal.get("nombre", ""),
                        canal.get("categoria", ""),
                        categorias,
                    )
                if not destino or normalizar(destino) in {"total", "otros"}:
                    continue
                canales_destinados.append((canal, destino))

            lineas, sincronizacion = sincronizar_enlaces_existentes(lineas, canales_destinados)
            urls_globales = mapa_urls_principal(lineas)
            # Las fuentes previas del mismo ciclo aún pueden tener bloques
            # pendientes de insertar; no perder sus URLs al recalcular el mapa.
            urls_globales.update(
                item["bloque"][-1].strip()
                for item in bloques_nuevos
                if item.get("bloque") and url_es_valida(item["bloque"][-1].strip())
            )
            if any(sincronizacion.values()):
                print(
                    "  -> sincronización de canales existentes: "
                    f"{sincronizacion['urls_actualizadas']} URLs, "
                    f"{sincronizacion['nombres_actualizados']} nombres, "
                    f"{sincronizacion['categorias_actualizadas']} categorías."
                )

            for canal, destino in canales_destinados:
                if agregar_bloque(canal, destino, urls_globales, bloques_nuevos):
                    agregados_normales += 1
                    nuevos += 1
                else:
                    omitidos_duplicados += 1
            print(f"  -> nuevos: {nuevos}")
            if fuente_es_iptvsv and omitidos_regla_especial:
                print(f"  -> IPTVSV omitidos por regla especial (país genérico): {omitidos_regla_especial}")
        except Exception as e:
            errores += 1
            print(f"  -> ERROR: {e}")

    # --------------------------------------------------------
    # FUENTE COMPLEMENTARIA DE UN SOLO CANAL: FEAR FACTOR (no importar el resto del catálogo).
    if FUENTE_FEAR_FACTOR:
        print(f"\n[CANAL ÚNICO] Fear Factor <- {FUENTE_FEAR_FACTOR}")
        try:
            respuesta = session.get(FUENTE_FEAR_FACTOR, timeout=30)
            respuesta.raise_for_status()
            canal = seleccionar_canal_fear_factor(parsear_m3u(respuesta.text))
            if canal:
                referencias_canales_logo.append(canal)
            if not canal:
                raise RuntimeError("No existe bloque reproducible con nombre exacto Fear Factor.")
            logo = re.search(r'tvg-logo="([^"]+)"', canal.get("extinf", ""), re.I)
            if not logo or not url_es_valida(logo.group(1)):
                raise RuntimeError("Fear Factor no trae logo HTTP(S) válido.")
            destino = buscar_categoria_existente("Competencia", categorias)
            if not destino:
                raise RuntimeError("La categoría Competencia no existe; no se crean categorías nuevas.")
            url_fear = canal["url"].strip()
            logo_fear = logo.group(1).strip()
            existente = False
            for indice_url, linea_url in enumerate(lineas):
                if linea_url.strip() != url_fear:
                    continue
                indice_extinf = indice_url - 1
                while indice_extinf >= 0 and not lineas[indice_extinf].startswith("#EXTINF"):
                    indice_extinf -= 1
                if indice_extinf < 0:
                    continue
                extinf = lineas[indice_extinf]
                logo_existente = re.search(r'tvg-logo="([^"]*)"', extinf, re.I)
                if not logo_existente:
                    logo_existente = re.search(r'(?<![\w-])logo="([^"]*)"', extinf, re.I)
                # Fear Factor conserva cualquier logo que ya tenga la maestra.
                # La fuente solo completa el atributo cuando realmente falta.
                if not logo_existente or not url_es_valida(logo_existente.group(1)):
                    coma = extinf.find(",")
                    extinf = (
                        extinf[:coma].rstrip() + " tvg-logo=\"" + logo_fear + "\"" + extinf[coma:]
                        if coma >= 0 else extinf
                    )
                extinf = reemplazar_categoria(extinf, destino)
                if "," in extinf:
                    extinf = extinf.rsplit(",", 1)[0] + ",Fear Factor"
                lineas[indice_extinf] = extinf
                existente = True
            if existente:
                print("  -> Fear Factor existente actualizado: Competencia + logo oficial de la fuente.")
            else:
                urls = mapa_urls_principal(lineas)
                urls.update(item["bloque"][-1].strip() for item in bloques_nuevos
                            if item.get("bloque") and url_es_valida(item["bloque"][-1].strip()))
                if agregar_bloque(canal, destino, urls, bloques_nuevos):
                    agregados_normales += 1
                    print("  -> Fear Factor agregado a Competencia con URL y logo fuente.")
                else:
                    print("  -> Fear Factor omitido: URL ya presente en un bloque pendiente.")
        except Exception as error_fear:
            errores += 1
            print(f"  -> ERROR Fear Factor: {error_fear}")
    # --------------------------------------------------------

    # PLUTO: proceso independiente.
    # --------------------------------------------------------
    print("\n" + "=" * 72)
    print("PLUTO — SOLO FUENTES PROPIAS")
    print("=" * 72)

    fuentes_pluto_importacion = ordenar_fuentes_pluto()
    for i, fuente in enumerate(fuentes_pluto_importacion, 1):
        print(f"\n[PLUTO {i}/{len(fuentes_pluto_importacion)}] {fuente}")
        try:
            r = session.get(fuente, timeout=30)
            r.raise_for_status()
            canales = parsear_m3u(r.text)
            referencias_canales_logo.extend(canales)
            nuevos = 0
            sin_categoria = 0

            for canal in canales:
                # Pluto ES no debe reinsertar Anime ni la variante regional
                # no funcional de Los Pitufos, ni siquiera en la reparación final.
                if canal_excluido_pluto_es(fuente, canal):
                    continue

                destino = determinar_destino_pluto(
                    canal.get("categoria", ""),
                    canal.get("nombre", ""),
                    categorias,
                )

                if not destino:
                    # No crear carpetas genéricas Pluto TV ni categorías vacías.
                    sin_categoria += 1
                    continue

                url_pluto_fuente = canal.get("url", "").strip()
                if url_pluto_fuente:
                    urls_pluto_fuentes.add(url_pluto_fuente)

                identidad = identidad_pluto(canal.get("extinf", ""), url_pluto_fuente)
                if identidad:
                    urls_pluto_fuentes_por_id[identidad].add(canal.get("url", "").strip())
                    canales_pluto_fuentes_por_id[identidad].append(canal)

                            # Pluto se deduplica por channel ID global: LATAM gana y
                # ES/MX solo aportan IDs todavía ausentes.
                if (
                    identidad
                    and normalizar(destino) in PLUTO_CATEGORIAS_CANONICAS
                    and pluto_ids_canonicos
                    and identidad not in pluto_ids_canonicos
                ):
                    omitidos_duplicados += 1
                    continue

                if debe_omitir_identidad_pluto(fuente, identidad, ids_pluto_fuentes):
                    omitidos_duplicados += 1
                    continue

                # Solo los IDs que realmente aceptamos entran en la cobertura
                # obligatoria. Copias regionales/JWT del mismo ID no se exigen.
                if identidad:
                    ids_pluto_fuentes.add(identidad)
                    aliases_pluto_fuentes[identidad].update(
                        identidades_pluto(canal.get("extinf", ""), url_pluto_fuente)
                    )

                if agregar_bloque(canal, destino, urls_globales, bloques_nuevos):
                    agregados_pluto += 1
                    nuevos += 1
                else:
                    omitidos_duplicados += 1

            print(f"  -> nuevos: {nuevos}")
            if sin_categoria:
                print(f"  -> sin categoría: {sin_categoria}")
        except Exception as e:
            errores += 1
            print(f"  -> ERROR: {e}")

    # 6) Insertar primero los canales nuevos dentro de sus carpetas existentes.
    # Regla estricta: las fuentes nunca crean categorías nuevas.
    lineas = insertar_bloques(lineas, bloques_nuevos)

    # Reaplicar categorías después de insertar las fuentes propias: así la
    # fuente curada puede mover a Competencia canales que ya existían en ES.
    (
        lineas,
        pluto_reubicados_post_import,
        pluto_reubicados_post_import_errores,
        pluto_reubicados_post_import_por_categoria,
    ) = reclasificar_pluto_existente(lineas, session)
    pluto_reubicados += pluto_reubicados_post_import
    pluto_reubicados_errores += pluto_reubicados_post_import_errores

    # 7) Consolidar Pluto sin perder alternativas; la renovación anterior
    # ya aplicó prioridad LATAM > ES > MX.
    lineas, pluto_prioridad_eliminados = deduplicar_pluto_por_prioridad(
        lineas,
        canales_pluto_fuentes_por_id,
    )

    # 8) Consolidar físicamente SOLO Pluto. Esto elimina bloques Pluto
    # intercalados entre categorías ajenas sin mover ningún bloque no-Pluto.
    (
        lineas,
        pluto_movidos_fisicamente,
        pluto_movidos_fisicamente_por_categoria,
    ) = reubicar_bloques_pluto_sin_reordenar_principal(lineas)

    # 9) Limpieza de seguridad: nunca conservar EXTINF sin URL.
    lineas, extinf_huerfanos_eliminados = limpiar_extinf_huerfanos(lineas)

    # 10) Auditoría/normalización FINAL: consolida las carpetas y aplica
    # exclusivamente el orden maestro ACTUAL. La lista antigua no se usa
    # para volver a imponer un orden histórico.
    lineas, cambios_orden = ordenar_y_normalizar_carpetas(lineas)

    # 11) Auditoría final: exact-URL dedupe y limpieza de carpetas especiales.
    (
        lineas,
        duplicados_limpieza_final,
        movimientos_especiales,
    ) = limpiar_duplicados_globales_y_carpetas_especiales(lineas)

    # La limpieza puede vaciar bloques o mover canales, por lo que se vuelve
    # a aplicar el orden maestro una sola vez, sin tocar el orden interno.
    lineas, cambios_orden_final = ordenar_y_normalizar_carpetas(lineas)
    for clave, valor in cambios_orden_final.items():
        if isinstance(valor, int):
            cambios_orden[clave] = cambios_orden.get(clave, 0) + valor

    orden_carpetas = cambios_orden

    # 12) Validación final de URLs duplicadas globales.
    vistos = set()
    duplicados_finales = 0
    for linea in lineas:
        u = linea.strip()
        if url_es_valida(u):
            if u in vistos:
                duplicados_finales += 1
            vistos.add(u)

    # Consolidar de nuevo las categorías después de los ajustes previos.
    # La restauración de canales no-Pluto se ejecuta más abajo, al final.
    lineas, cambios_orden_post_restauracion = ordenar_y_normalizar_carpetas(lineas)
    if cambios_orden_post_restauracion:
        print("Orden final tras autorreparación aplicado.")

    # 14) Consolidación física definitiva: una sola sección por categoría.
    lineas, categorias_fisicas = consolidar_bloques_por_categoria(lineas)
    print(f"Consolidación física final: {categorias_fisicas} categorías.")

    # 15) VALIDACIÓN BLOQUEANTE ANTES DE ESCRIBIR LA PRINCIPAL.
    # Si falla, el workflow se detiene y NO publica una lista incompleta.
    categorias_finales = []
    bloques_finales = []
    categoria_actual = None
    for linea_final in lineas:
        if not linea_final.startswith("#EXTINF"):
            continue
        cat_final = extraer_categoria(linea_final)
        if cat_final != categoria_actual:
            bloques_finales.append(cat_final)
            categoria_actual = cat_final
        categorias_finales.append(normalizar(cat_final))

    prohibidas = {"pluto tv", "total", "otros"}
    categorias_finales_normalizadas = {normalizar(x) for x in categorias_finales}
    alias_permitidos = {
        "el salvador": "el salvador - tcs",
        "documentales y cultura": "documentales",
    }
    categorias_nuevas = {
        cat for cat in categorias_finales_normalizadas
        if cat not in categorias_iniciales_normalizadas
        and alias_permitidos.get(cat) not in categorias_iniciales_normalizadas
        and cat != normalizar("el salvador")
    }
    if categorias_nuevas:
        raise RuntimeError(
            "VALIDACION DE CATEGORIAS FALLIDA: se crearon carpetas nuevas: "
            + ", ".join(sorted(categorias_nuevas))
        )
    presentes_prohibidas = sorted(set(categorias_finales) & prohibidas)
    if presentes_prohibidas:
        raise RuntimeError(
            "VALIDACION DE CARPETAS FALLIDA: siguen presentes "
            + ", ".join(presentes_prohibidas)
        )

    repetidas_bloques = [
        cat for cat in set(bloques_finales)
        if bloques_finales.count(cat) > 1
    ]
    if repetidas_bloques:
        raise RuntimeError(
            "VALIDACION DE BLOQUES FALLIDA: categorías físicas repetidas: "
            + ", ".join(sorted(repetidas_bloques))
        )

    if not lineas or not any(x.startswith("#EXTINF") for x in lineas):
        raise RuntimeError("VALIDACION FALLIDA: la principal quedó sin canales.")

    # Validar después del reordenamiento editorial final: antes se validaba
    # el orden previo y el propio script reordenaba WEST/Zoom recién después.
    lineas = reordenar_canales_especiales(lineas)
    lineas, orden_entretenimiento_stats = ordenar_entretenimiento(lineas)
    print("[EDITORIAL] Entretenimiento restaurado:", orden_entretenimiento_stats)

    # Al mover Pluto TV Motor a Deportes, la categoría puede aparecer antes
    # por la posición de la fuente importada. Reaplicar el orden global de
    # carpetas sin alterar el orden interno de los canales.
    try:
        from scripts.blindajes_principal import ordenar_categorias_definitivo
    except ImportError:
        from blindajes_principal import ordenar_categorias_definitivo
    lineas = ordenar_categorias_definitivo(lineas)

    texto_final = "\n".join(lineas)
    errores_estructura = validate_groups(extract_groups(texto_final)) + validate_special_placements(texto_final)
    if errores_estructura:
        raise RuntimeError("La lista no supera la validación editorial: " + " | ".join(errores_estructura))
    if not texto_final.endswith("\n"):
        texto_final += "\n"

    total_final = sum(1 for x in lineas if x.startswith("#EXTINF"))

    # 17) BLOQUEO DE SEGURIDAD: ninguna señal Pluto presente en las fuentes propias
    # puede desaparecer silenciosamente por una deduplicación por ID.
    ids_pluto_finales = set()
    for i_final, linea_final in enumerate(lineas):
        if linea_final.startswith("#EXTINF"):
            j_final = i_final + 1
            while j_final < len(lineas) and lineas[j_final].startswith("#"):
                j_final += 1
            if j_final < len(lineas) and url_es_valida(lineas[j_final].strip()):
                identidad_final = identidad_pluto(linea_final, lineas[j_final].strip())
                if identidad_final:
                    ids_pluto_finales.add(identidad_final)

    urls_finales = {
        linea_final.strip()
        for linea_final in lineas
        if url_es_valida(linea_final.strip())
    }

    # AUTORREPARACIÓN PLUTO: si una identidad fuente desapareció durante
    # alguna limpieza posterior, reinsertar una representación válida de la
    # misma fuente antes de declarar la principal incompleta.
    ids_pluto_finales_pre = set()
    for i_pre, linea_pre in enumerate(lineas):
        if linea_pre.startswith("#EXTINF"):
            j_pre = i_pre + 1
            while j_pre < len(lineas) and lineas[j_pre].startswith("#"):
                j_pre += 1
            if j_pre < len(lineas) and url_es_valida(lineas[j_pre].strip()):
                identidad_pre = identidad_pluto(linea_pre, lineas[j_pre].strip())
                if identidad_pre:
                    ids_pluto_finales_pre.add(identidad_pre)

    reparados_pluto = 0
    for identidad, canales_fuente in canales_pluto_fuentes_por_id.items():
        if identidad in ids_pluto_finales_pre:
            continue
        canal_fuente = next(
            (c for c in canales_fuente if c.get("url", "").strip() not in urls_finales),
            None,
        )
        if not canal_fuente:
            continue
        destino_fuente = determinar_destino_pluto(
            canal_fuente.get("categoria", ""),
            canal_fuente.get("nombre", ""),
            categorias_de_lineas(lineas),
        )
        if not destino_fuente:
            continue
        extinf_reparado = reemplazar_categoria(
            canal_fuente.get("extinf", ""),
            destino_fuente,
        )
        bloque_reparado = [extinf_reparado]
        bloque_reparado.extend(canal_fuente.get("extras", []))
        bloque_reparado.append(canal_fuente.get("url", "").strip())
        lineas.extend(bloque_reparado)
        urls_finales.add(canal_fuente.get("url", "").strip())
        reparados_pluto += 1

    if reparados_pluto:
        lineas, _ = deduplicar_pluto_existente(lineas)
        lineas, _ = ordenar_y_normalizar_carpetas(lineas)
        urls_finales = {
            linea_final.strip()
            for linea_final in lineas
            if url_es_valida(linea_final.strip())
        }

    # Repetir validación física después del autorreparo.
    categorias_finales_post = []
    bloques_finales_post = []
    categoria_actual_post = None
    for linea_post in lineas:
        if not linea_post.startswith("#EXTINF"):
            continue
        cat_post = extraer_categoria(linea_post)
        if cat_post != categoria_actual_post:
            bloques_finales_post.append(cat_post)
            categoria_actual_post = cat_post
        categorias_finales_post.append(normalizar(cat_post))

    repetidas_post = [
        cat for cat in set(bloques_finales_post)
        if bloques_finales_post.count(cat) > 1
    ]
    if repetidas_post:
        raise RuntimeError(
            "VALIDACION FINAL DE BLOQUES FALLIDA: categorías físicas repetidas: "
            + ", ".join(sorted(repetidas_post))
        )

    # Integrar Pluto MX externo después de las limpiezas para conservar alternativas.
    lineas, pluto_mx_auditoria = integrar_pluto_mx(lineas, session)
    print(
        "Pluto MX externo: "
        f"{pluto_mx_auditoria['agregadas']} agregadas; "
        f"{pluto_mx_auditoria['bases_nuevas']} bases nuevas; "
        f"{pluto_mx_auditoria['sin_coincidencia']} sin coincidencia."
    )

    # La identidad de Pluto ES es obligatoria para esta limpieza. Si no se puede
    # verificar el catálogo, se aborta antes de escribir la lista principal.
    ids_pluto_es_anime = cargar_ids_pluto_es_anime(session)

    # Las reglas de referencia se aplican después de restaurar
    # los canales existentes, para que ninguna reconciliación posterior los deshaga.

    # Restaurar al FINAL de todas las limpiezas y ajustes. Antes se hacía
    # demasiado pronto: las correcciones de referencia y otras normalizaciones
    # posteriores podían volver a retirar los canales recién recuperados.
    # Las categorías eliminadas explícitamente se excluyen dentro del restaurador.
    lineas, no_pluto_restaurados = restaurar_no_pluto_existente(
        lineas,
        bloques_no_pluto_iniciales,
    )
    if no_pluto_restaurados:
        print(f"Autorreparación final: {no_pluto_restaurados} canales no-Pluto restaurados.")

    # Restaurar primero el orden de los canales que ya estaban publicados.
    # Los nuevos se anexan; las carpetas especiales y Pluto conservan sus reglas.
    ids_pluto_orden_protegidos = (
        set(ids_pluto_fuentes)
        | set(pluto_ids_canonicos)
        | obtener_ids_pluto_existentes(lineas_iniciales)
    )
    lineas = restaurar_orden_original_por_categoria(
        lineas,
        lineas_iniciales,
        categorias_reordenables={"Entretenimiento"},
        ids_pluto=ids_pluto_orden_protegidos,
    )

    # Aplicar al FINAL las reglas solicitadas: la restauración histórica puede
    # volver a colocar canales infantiles en su categoría/posición anterior.
    lineas = aplicar_ajustes_referencia(lineas, ids_pluto_es_anime)

    lineas = agrupar_alternativas_por_identidad(lineas)
    total_final = sum(1 for x in lineas if x.startswith("#EXTINF"))

    # ÚLTIMA barrera Pluto: las correcciones posteriores pueden retirar una
    # entrada ya reparada. Restaurar después de TODAS las transformaciones.
    aliases_pluto_salida = set()
    for i_final, extinf_final in enumerate(lineas):
        if not extinf_final.startswith("#EXTINF"):
            continue
        j_final = i_final + 1
        while j_final < len(lineas) and lineas[j_final].startswith("#"):
            j_final += 1
        if j_final < len(lineas) and url_es_valida(lineas[j_final].strip()):
            aliases_pluto_salida.update(
                identidades_pluto(extinf_final, lineas[j_final].strip())
            )

    pluto_reinsertados_finales = []
    for identidad in sorted(ids_pluto_fuentes):
        aliases_fuente = aliases_pluto_fuentes.get(identidad, {identidad})
        if aliases_fuente & aliases_pluto_salida:
            continue
        candidatos = canales_pluto_fuentes_por_id.get(identidad, [])
        canal_fuente = next(
            (c for c in candidatos if (c.get("url") or "").strip()),
            None,
        )
        if not canal_fuente:
            raise RuntimeError(
                f"PLUTO BLOQUEADO: no existe bloque fuente para restaurar {identidad}."
            )
        destino = determinar_destino_pluto(
            canal_fuente.get("categoria", ""),
            canal_fuente.get("nombre", ""),
            categorias_de_lineas(lineas),
        )
        if not destino:
            raise RuntimeError(
                f"PLUTO BLOQUEADO: {identidad} no tiene una categoría existente válida "
                f"(fuente: {canal_fuente.get('categoria', '')!r})."
            )
        pluto_reinsertados_finales.append({
            "categoria": destino,
            "bloque": construir_bloque(canal_fuente, destino),
        })
        aliases_pluto_salida.update(identidades_pluto(
            canal_fuente.get("extinf", ""),
            canal_fuente.get("url", ""),
        ))

    if pluto_reinsertados_finales:
        # Insertar después del ÚLTIMO bloque completo de cada categoría.
        # encontrar_rango_categoria devuelve índices EXTINF; insertar justo
        # después de ese índice partiría el bloque anterior y corrompería la M3U.
        posiciones_por_categoria = {}
        i_pos = 0
        while i_pos < len(lineas):
            if not lineas[i_pos].startswith("#EXTINF"):
                i_pos += 1
                continue
            j_pos = i_pos + 1
            while j_pos < len(lineas) and lineas[j_pos].startswith("#") and not lineas[j_pos].startswith("#EXTINF"):
                j_pos += 1
            if j_pos < len(lineas) and url_es_valida(lineas[j_pos].strip()):
                clave_categoria = normalizar(extraer_categoria(lineas[i_pos]))
                posiciones_por_categoria[clave_categoria] = j_pos + 1
                i_pos = j_pos + 1
            else:
                i_pos = j_pos

        agrupados_pluto = defaultdict(list)
        for item in pluto_reinsertados_finales:
            agrupados_pluto.setdefault(normalizar(item["categoria"]), []).append(item["bloque"])

        inserciones = []
        for clave_categoria, bloques_categoria in agrupados_pluto.items():
            posicion = posiciones_por_categoria.get(clave_categoria)
            if posicion is None:
                raise RuntimeError(
                    f"PLUTO BLOQUEADO: no se encontró el cierre de la categoría {clave_categoria!r}."
                )
            bloque_conjunto = []
            for bloque in bloques_categoria:
                bloque_conjunto.extend(bloque)
            inserciones.append((posicion, bloque_conjunto))

        for posicion, contenido_insertar in sorted(inserciones, reverse=True):
            lineas[posicion:posicion] = contenido_insertar

        print(
            "Autorreparación Pluto final: "
            f"{len(pluto_reinsertados_finales)} canales reinsertados tras la última normalización."
        )

    # Consolidar alternativas ANTES de la restauración definitiva.
    # El agrupador conserva la primera aparición del bloque y podía adelantar
    # una identidad reasignada después de haber restaurado el orden histórico.
    lineas = agrupar_alternativas_por_identidad(lineas)

    # La última operación estructural debe ser restaurar el orden histórico:
    # así ninguna consolidación posterior puede mover un canal existente.
    lineas = restaurar_orden_original_por_categoria(
        lineas,
        lineas_iniciales,
        categorias_reordenables={
            "Entretenimiento",
            "Infantiles",
        },
        ids_pluto=ids_pluto_orden_protegidos,
    )
    lineas = blindar_categoria_general(lineas)

    # Restauración final de Pluto MX: la restauración histórica puede retirar
    # una URL externa aunque la alternativa se hubiera agregado antes.
    # La integración es idempotente (omite URLs ya presentes) y se ejecuta
    # después de la última restauración estructural.
    lineas, pluto_mx_final = integrar_pluto_mx(lineas, session)
    print(
        "Blindaje final Pluto MX: "
        f"{pluto_mx_final['agregadas']} alternativas recuperadas; "
        f"{pluto_mx_final['sin_coincidencia']} sin coincidencia."
    )

    # Prioridad informativa explícita: canales nacionales primero y señales
    # regionales al final, sin cambiar el orden de las demás categorías.
    lineas = ordenar_informativos(lineas)

    # Las variantes no-Pluto pueden compartir tvg-id con una URL Pluto.
    # Añadir los IDs observados en la salida final al conjunto protegido para
    # que una alternativa regional no se confunda con un canal normal reordenado.
    ids_pluto_orden_protegidos.update(obtener_ids_pluto_existentes(lineas))

    # Aplicar las directivas de reconexión a la representación final.
    lineas, reconexiones_agregadas = aplicar_reconexion_por_canal(lineas)
    # Reutilizar también los logos verificados que llegan en las fuentes Pluto propias.
    # Solo se aceptan identidades/nombres con un único logo candidato, para no cruzar marcas.
    logos_pluto_por_id = defaultdict(set)
    logos_pluto_por_nombre = defaultdict(set)
    canal_pluto_por_id = {}
    canal_pluto_por_nombre = {}
    for candidatos in canales_pluto_fuentes_por_id.values():
        for canal_pluto in candidatos:
            extinf_pluto = canal_pluto.get("extinf", "")
            match_id = re.search(r'tvg-id="([^"]+)"', extinf_pluto, re.I)
            match_logo = re.search(r'tvg-logo="([^"]+)"', extinf_pluto, re.I)
            logo_pluto = match_logo.group(1).strip() if match_logo else ""
            if not url_es_valida(logo_pluto):
                continue
            nombre_pluto = normalizar_nombre_canal(
                canal_pluto.get("nombre") or extraer_nombre(extinf_pluto)
            )
            if match_id:
                id_pluto = match_id.group(1).strip().lower()
                logos_pluto_por_id[id_pluto].add(logo_pluto)
                canal_pluto_por_id[id_pluto] = canal_pluto
            if nombre_pluto:
                logos_pluto_por_nombre[nombre_pluto].add(logo_pluto)
                canal_pluto_por_nombre[nombre_pluto] = canal_pluto

    pluto_por_id = {
        ident: canal_pluto_por_id[ident]
        for ident, logos in logos_pluto_por_id.items()
        if len(logos) == 1
    }
    pluto_por_nombre = {
        nombre: canal_pluto_por_nombre[nombre]
        for nombre, logos in logos_pluto_por_nombre.items()
        if len(logos) == 1
    }
    # Referencias de logos: lista de entrada + copia histórica GOD en solo lectura.
    # GOD nunca se escribe ni se modifica; solo sirve para recuperar metadatos ausentes.
    referencias_logos = list(lineas_iniciales)
    logos_historicos = {}
    archivo_referencias = BASE / "scripts" / "logo_references.json"
    if archivo_referencias.is_file():
        try:
            datos_referencias = json.loads(
                archivo_referencias.read_text(encoding="utf-8")
            )
            logos_historicos = {
                url: logo
                for url, logo in datos_referencias.get("logos", {}).items()
                if url_es_valida(url) and url_es_valida(logo)
            }
            print(f"Referencias históricas exactas de logo cargadas: {len(logos_historicos)}")
        except (OSError, ValueError, TypeError) as error_referencias:
            print(f"ADVERTENCIA: no se pudieron cargar referencias históricas de logos: {error_referencias}")
    for canal_ref in referencias_canales_logo:
        extinf_ref = str(canal_ref.get("extinf") or "").strip()
        url_ref = str(canal_ref.get("url") or "").strip()
        if extinf_ref.startswith("#EXTINF") and url_es_valida(url_ref):
            referencias_logos.extend((extinf_ref, url_ref))
    ruta_god = BASE / "IPTV-CHILE-MAESTRA_GOD.m3u"
    lineas_god = []
    if ruta_god.is_file():
        lineas_god = ruta_god.read_text(
            encoding="utf-8-sig", errors="replace"
        ).splitlines()
        referencias_logos.extend(lineas_god)
    # La identidad histórica de GOD tiene prioridad sobre la maestra de entrada:
    # si la maestra ya recibió un logo incorrecto, no debe convertirlo en referencia.
    logos_identidad_bloqueados = extraer_logos_bloqueados_por_identidad(lineas_iniciales)
    logos_identidad_bloqueados.update(
        extraer_logos_bloqueados_por_identidad(lineas_god)
    )
    lineas, logos_restaurados = restaurar_logos_historicos(
        lineas, referencias_logos, pluto_por_id, pluto_por_nombre, logos_historicos,
        logos_bloqueados_por_url=extraer_logos_bloqueados_por_url(lineas_iniciales),
        logos_bloqueados_por_identidad=logos_identidad_bloqueados,
        nombres_autorizados=NOMBRES_LOGOS_AUTORIZADOS_PRINCIPAL,
        logos_autorizados_por_nombre=LOGOS_AUTORIZADOS_PRINCIPAL,
    )
    # Ordenar Anime por franquicia/saga al final para que ninguna etapa posterior lo desordene.
    lineas = ordenar_anime_alfabeticamente(lineas)
    lineas = reordenar_canales_especiales(lineas)
    print(f"Restauración de logos desde la lista de entrada: {logos_restaurados}")
    validar_orden_canales(
        lineas_iniciales,
        lineas,
        # Anime puede recibir altas nuevas desde las fuentes. Su orden final
        # se restaura contra la maestra en el orquestador, después de sincronizar.
        categorias_reordenables={
            "Entretenimiento",
            "Infantiles",
            "Anime",
            # Informativos se ordena deliberadamente al final: nacionales/prioritarios
            # primero y señales regionales después. Su orden se valida con la prueba
            # específica de prioridad de Informativos, no con la protección histórica.
            "Noticieros",
            # España recibe canales reclasificados desde Anime; la restauración
            # conserva el orden de URLs, pero su validación por nombre es ambigua.
            "España",
            "CHILE",
            "Música",
        },
        ids_pluto_omitidos=ids_pluto_orden_protegidos,
    )
    print(f"Reconexión/caché aplicados en salida final: {reconexiones_agregadas}")

    # Reparación y barrera final antes de escribir: ninguna etapa de
    # ordenación, importación o reclasificación puede dejar estos canales fuera.
    lineas, competencia_reparados_final = forzar_categoria_competencia_protegida(lineas)
    if competencia_reparados_final:
        print(
            "[BLINDAJE COMPETENCIA] "
            f"{competencia_reparados_final} entradas corregidas al finalizar."
        )
    validar_categoria_competencia_protegida(lineas)

    texto_final = "\n".join(lineas)
    if not texto_final.endswith("\n"):
        texto_final += "\n"

    # Validación final después del autorreparo: una representación por ID
    # aceptado es suficiente; no se exige conservar cada JWT regional.
    aliases_pluto_finales_actualizados = set()
    for i_post, linea_post in enumerate(lineas):
        if not linea_post.startswith("#EXTINF"):
            continue
        j_post = i_post + 1
        while j_post < len(lineas) and lineas[j_post].startswith("#"):
            j_post += 1
        if j_post < len(lineas) and url_es_valida(lineas[j_post].strip()):
            aliases_pluto_finales_actualizados.update(
                identidades_pluto(linea_post, lineas[j_post].strip())
            )

    ids_pluto_ausentes = calcular_ids_pluto_faltantes(
        ids_pluto_fuentes,
        aliases_pluto_fuentes,
        aliases_pluto_finales_actualizados,
    )
    if ids_pluto_ausentes:
        detalle_ids = {
            identidad: sorted(aliases_pluto_fuentes.get(identidad, {identidad}))
            for identidad in sorted(ids_pluto_ausentes)
        }
        raise RuntimeError(
            "VALIDACION PLUTO FALLIDA: faltan "
            f"{len(ids_pluto_ausentes)} IDs de las fuentes propias "
            "después del autorreparo. "
            f"Identidades no encontradas y aliases: {detalle_ids}"
        )

    # Escritura segura: solo publicar en disco después de superar todas las
    # validaciones bloqueantes, evitando dejar una principal parcial al fallar.
    PRINCIPAL.write_text(
        texto_final,
        encoding="utf-8",
        newline="\n",
    )

    print("\n" + "=" * 72)
    print("RESUMEN")
    print("=" * 72)
    print(f"Canales iniciales:                 {total_inicial}")
    print(f"Pluto terceros reemplazados:         {pluto_reemplazo["reemplazados"]}")
    print(f"Pluto terceros sin reemplazo:        {pluto_reemplazo["eliminados_sin_reemplazo"]}")
    print(f"Pluto ya propios conservados:        {pluto_reemplazo["ya_propios"]}")
    print(f"Pluto reubicados por categoría:        {pluto_reubicados}")
    print(f"Errores sincronizando carpetas Pluto:   {pluto_reubicados_errores}")
    print(f"Pluto duplicados por URL exacta:       {pluto_duplicados_existentes}")
    print(f"Pluto canónicos eliminados (no LATAM):  {pluto_canonicos_eliminados}")
    print(f"Pluto canónicos movidos de carpeta:     {pluto_canonicos_movidos}")
    print(f"Pluto bloques reubicados físicamente: {pluto_movidos_fisicamente}")
    print(f"Pluto Brasil movidos a carpeta Brasil: {pluto_brasil_movidos}")
    print(f"Errores al revisar Pluto Brasil:       {pluto_brasil_errores}")
    print(f"Sin categoría eliminados:           {limpieza['sin_nombre_eliminados']}")
    print(f"TOTAL/OTROS duplicados eliminados:  {limpieza['total_otros_duplicados_eliminados']}")
    print(f"TOTAL/OTROS reclasificados:          {limpieza['total_otros_movidos']}")
    print(f"Canales colaborador agregados:      {agregados_normales}")
    print(f"Canales Pluto propios agregados:    {agregados_pluto}")
    print(f"Duplicados omitidos al agregar:     {omitidos_duplicados}")
    print(f"Duplicados exactos eliminados en auditoría final: {duplicados_limpieza_final}")
    print(f"Duplicados Pluto por prioridad LATAM>ES>MX eliminados: {pluto_prioridad_eliminados}")
    print(f"Duplicados finales detectados:      {duplicados_finales}")
    print(f"Fuentes con error:                  {errores}")
    print(f"Canales finales:                    {total_final}")
    print(f"Infantil -> INFANTILES:              {orden_carpetas['infantil_a_infantiles']}")
    print(f"Teen -> INFANTILES:                  {orden_carpetas['teen_a_infantiles']}")
    print(f"Noticias -> INFORMATIVOS:             {orden_carpetas['noticias_a_informativos']}")
    if movimientos_especiales:
        print("\nCARPETAS ESPECIALES corregidas:")
        for cat, cantidad in sorted(movimientos_especiales.items()):
            print(f"  - {cat}: {cantidad} canales")

    if pluto_movidos_fisicamente_por_categoria:
        print("\nPLUTO reubicados físicamente por carpeta:")
        for cat, cantidad in sorted(pluto_movidos_fisicamente_por_categoria.items()):
            print(f"  - {cat}: {cantidad} canales")

    if limpieza["movidos_por_categoria"]:
        print("\nTOTAL/OTROS movidos por categoría:")
        for cat, cantidad in sorted(limpieza["movidos_por_categoria"].items()):
            print(f"  - {cat}: {cantidad}")

    print("\nREGLAS ACTIVAS:")
    print("  - La principal conserva su orden existente.")
    print("  - IPTVSV.m3u usa reglas propias y NO hereda ninguna regla de Pluto.")
    print("  - IPTVSV: no crea/alimenta carpetas-país genéricas; se respetan solo excepciones explícitas.")
    print("  - Dedupe global por URL para fuentes normales.")
    print("  - Pluto: dedupe por URL exacta; URLs distintas del mismo canal se conservan como opciones.")
    print("  - Auditoría final: una URL exacta solo puede quedar una vez en toda la principal.")
    print("  - Telemundo Noticias conserva solo señales Telemundo; Sky Sports solo señales Sky Sports.")
    print("  - Pluto: las carpetas existentes se sincronizan con la categoría de la fuente propia.")
    if pluto_reubicados_por_categoria:
        for cat, cantidad in sorted(pluto_reubicados_por_categoria.items()):
            print(f"      * {cat}: {cantidad} canales reubicados")
    print("  - Pluto: una sola entrada por channel ID global; mismo nombre con ID distinto se conserva.")
    print("  - No se eliminan canales existentes salvo limpieza explícita:")
    print("      * Pluto antiguo")
    print("      * categoría sin nombre")
    print("      * duplicados dentro de TOTAL/OTROS")
    print("  - TOTAL/OTROS únicos se reclasifican cuando es posible.")
    print("  - Ninguna fuente puede crear categorías nuevas.")
    print("  - Pluto antiguo se elimina antes de cargar Pluto propio.")
    print("  - Pluto propio usa exclusivamente FUENTES_PLUTO.")
    print("  - CHILE de fuentes normales -> CHILE.")
    print("  - LATAM.m3u NO crea carpeta LATAM: sus canales se redistribuyen por país/temática; los no clasificables se omiten.")
    print("=" * 72)


def reemplazar_categoria(extinf, destino):
    if re.search(r'group-title="[^"]*"', extinf, re.I):
        return re.sub(
            r'group-title="[^"]*"',
            f'group-title="{destino}"',
            extinf,
            count=1,
            flags=re.I,
        )
    # Conserva la duración EXTINF existente e inserta group-title después de ella.
    return re.sub(
        r"^(#EXTINF:\s*[^,\s]+)(.*)$",
        lambda match: f'{match.group(1)} group-title="{destino}"{match.group(2)}',
        extinf,
        count=1,
        flags=re.I,
    )

def buscar_categoria_existente(nombre, categorias):
    objetivo = normalizar(nombre)
    if not objetivo:
        return None
    for categoria in categorias:
        if normalizar(categoria) == objetivo:
            return categoria
    return None

def encontrar_categoria_tematica(texto, categorias):
    texto = normalizar(texto)
    reglas = [
        ("ANIME", [r"\banime\b", r"\benergeek\s+fan\b"]),
        ("INFANTILES", [r"\b(infantil|infantiles|kids|kid|teen|nick)\b"]),
        ("DEPORTES", [r"\b(deporte|deportes|sport|sports|futbol|football)\b"]),
        ("MUSICA", [r"\b(musica|music)\b"]),
        ("CINE", [r"\b(cine|peliculas|pelicula|movies|movie|films?)\b"]),
        ("SERIES", [r"\b(series|serie)\b"]),
        ("ENTRETENIMIENTO", [r"\b(entretenimiento|entertainment|reto|reality|realities|concurso|concursos|programa|programas)\b"]),
        ("COMEDIA", [r"\b(comedia|comedy)\b"]),
        ("RELIGIOSOS", [r"\b(religioso|religiosos|religion)\b"]),
        ("DOCUMENTALES", [r"\b(documental|documentales|documentary)\b"]),
        ("NOTICIEROS", [
            r"\b(noticias|noticia|informativos|news|tn|todo noticias)\b",
            r"\brtve\b.*\b(24\s*horas|24h)\b",
            r"\b(24\s*horas|24h)\b.*\brtve\b",
        ]),

    ]
    for candidato, patrones in reglas:
        if any(re.search(p, texto) for p in patrones):
            destino = buscar_categoria_existente(candidato, categorias)
            if destino:
                return destino
    return None

PAISES_GENERICO_IPTVSV = {
    "peru", "bolivia", "argentina", "brasil", "colombia", "ecuador",
    "venezuela", "paraguay", "mexico", "espana", "costa rica",
    "republica dominicana", "chile", "el salvador", "el salvador - tcs", "guatemala", "honduras",
    "nicaragua", "panama", "cuba", "puerto rico", "uruguay"
}


def es_fuente_iptvsv(fuente):
    return fuente == FUENTE_IPTVSV


def es_categoria_pais_generica_iptvsv(categoria):
    c = normalizar(categoria)
    return c in PAISES_GENERICO_IPTVSV or bool(re.match(r"^(el )?(salvador|guatemala|honduras|nicaragua|panama|cuba|puerto rico|uruguay)$", c))


INFORMATIVOS_PRIORITARIOS = [
    r"^cnn chile(?:\b|$)",
    r"^24 horas tvn(?:\b|$)",
    r"^meganoticias(?:\b|$)",
    r"^tn(?:\s|$)",
    r"^n\+\s*mexico(?:\b|$)",
    r"^noticias caracol(?:\b|$)",
    r"^rcn noticias(?:\b|$)",
    r"^telesur$",
    r"^cnn en espanol(?:\b|$)",
    r"^bbc news mundo(?:\b|$)",
    r"^dw espanol(?:\b|$)",
    r"^france 24 espanol(?:\b|$)",
    r"^euronews espanol(?:\b|$)",
    r"^rtve canal 24 horas(?:\b|$)",
    r"^cgtn espanol(?:\b|$)",
    r"^telemundo noticias ahora(?:\b|$)",
    r"^pauta(?: tv)?(?:\b|$)",
]


def indice_prioridad_informativos(nombre):
    nombre = normalizar(nombre)
    for indice, patron in enumerate(INFORMATIVOS_PRIORITARIOS):
        if re.search(patron, nombre, re.I):
            return indice
    return None


def es_canal_prioritario_informativos(nombre):
    return indice_prioridad_informativos(nombre) is not None


REGIONALES_INFORMATIVOS = (
    "monterrey", "guadalajara", "tijuana", "culiacan", "los mochis",
    "mazatlan", "ciudad obregon", "neuquen", "andalucia", "santo domingo",
    "loja", "quito", "pichincha", "santiago", "la paz", "copiapo",
    "atacama", "antofagasta", "vina del mar", "valparaiso", "rancagua",
    "o'higgins", "constitucion", "maule", "concepcion", "bio bio",
    "coyhaique", "aysen", "misiones", "resistencia", "chaco", "santa fe",
    "san luis", "buenos aires", "la plata", "santa clara del mar",
    "tres arroyos", "puan", "punta arenas", "magallanes", "fuengirola",
    "malaga", "ciudad real", "castilla-la mancha", "chiclayo",
    "lambayeque", "la costa", "nuble", "linares", "california",
    "florida", "noreste", "texas",
)


def es_regional_informativos(nombre):
    if es_canal_prioritario_informativos(nombre):
        return False
    nombre = normalizar(nombre)
    if (
        re.match(r"^telesur(?:\s+english)?\s*\|\s*ve\b", nombre)
        or re.match(r"^telesur costa rica\b", nombre)
    ):
        return True
    if re.match(r"^telemundo noticias (california|florida|noreste|texas)\b", nombre):
        return True
    if any(ubicacion in nombre for ubicacion in REGIONALES_INFORMATIVOS):
        return True

    paises = {
        "argentina", "bolivia", "brasil", "chile", "colombia", "costa rica",
        "cuba", "ecuador", "el salvador", "espana", "estados unidos",
        "guatemala", "honduras", "mexico", "nicaragua", "panama", "paraguay",
        "peru", "puerto rico", "republica dominicana", "uruguay", "venezuela",
    }
    for ubicacion in re.findall(r"\(([^)]*)\)", nombre):
        if "nacional" in ubicacion or "internacional" in ubicacion:
            continue
        partes = [
            parte.strip()
            for parte in re.split(r"\s*[-/]\s*", ubicacion)
            if parte.strip()
        ]
        if len(partes) >= 2:
            if any(parte in paises for parte in partes) and any(parte not in paises for parte in partes):
                return True
            if all(parte not in paises for parte in partes):
                return True
    return False


def determinar_destino_iptvsv(categoria, nombre, categorias):
    """Conserva la carpeta de origen salvo prioridades informativas y alias explícitos."""
    categoria = (categoria or "").strip()
    if not categoria:
        return None

    categoria_norm = normalizar(categoria)
    if categoria_norm == "telemundo noticias" or es_canal_prioritario_informativos(nombre):
        return buscar_categoria_existente("Noticieros", categorias)

    tema = encontrar_categoria_tematica(nombre, categorias)
    if tema and normalizar(tema) in {"noticieros", "informativos"}:
        return tema

    aliases = {
        "chile": "CHILE",
        "el salvador": "EL Salvador",
        "el salvador - tcs": "EL Salvador",
        "el salvador local": "EL Salvador",
        "tv chichicasteca": "Guatemala",
        "cine / peliculas": "Películas",
        "cine / peliculas premium": "Películas Premium",
        "documentales y cultura": "Documentales",
        "doramas / asia": "Doramas",
        "entretenimiento / cine / series": "Entretenimiento",
        "documentales": "Documentales",
        "infantil": "Infantiles",
        "teen": "Infantiles",
        "noticias": "Noticieros",
        "informativos": "Noticieros",
        "tecnologia": "Entretenimiento",
    }
    if categoria_norm == "tv mas importantes de cada pais":
        return buscar_categoria_existente("TV MÁS IMPORTANTES DE CADA PAÍS", categorias)
    return buscar_categoria_existente(aliases.get(categoria_norm, categoria), categorias)
def validar_integridad_iptvsv(lineas, canales, categorias):
    """Barrera bloqueante para impedir que IPTVSV vuelva a perder categorías.

    Reglas:
      - La URL es la identidad del canal para deduplicación.
      - Si una URL de IPTVSV ya existe, su categoría debe coincidir con la
        categoría de origen, salvo alias canónicos explícitos.
      - Una categoría IPTVSV no-país no puede desaparecer de la principal
        mientras la fuente siga aportando canales de esa categoría.
      - Si la misma URL aparece en IPTVSV con categorías distintas, se detiene
        la actualización en lugar de elegir una categoría arbitrariamente.
      - Las categorías-país genéricas siguen excluidas por regla del proyecto.
    """
    urls_conflictivas_cuarentena = {
        "https://183.giatvcdn.com/giatvplayout7/giatv-209474/playlist.m3u8":
            "IPTVSV repite la misma URL como Delmi (Anime) y Laika Channel (ES) (Infantiles)",
    }
    canales_antes_cuarentena = len(canales)
    canales[:] = [
        canal for canal in canales
        if (canal.get("url") or "").strip() not in urls_conflictivas_cuarentena
    ]
    urls_cuarentena = canales_antes_cuarentena - len(canales)
    if urls_cuarentena:
        print("[IPTVSV][CUARENTENA] Se omiten registros con categoría ambigua; se preservan los canales actuales.")

    por_url = defaultdict(set)
    for canal in canales:
        url = (canal.get("url") or "").strip()
        categoria = (canal.get("categoria") or "").strip()
        if url and categoria:
            por_url[url].add(categoria)

    conflictos_fuente = {
        url: sorted(cats)
        for url, cats in por_url.items()
        if len({normalizar(c) for c in cats}) > 1
    }
    if conflictos_fuente:
        muestra = list(conflictos_fuente.items())[:10]
        raise RuntimeError(
            "IPTVSV BLOQUEADO: una misma URL trae categorías distintas en la fuente: "
            + "; ".join(f"{u} => {cats}" for u, cats in muestra)
        )

    # Construir mapa URL -> categorías actuales de la principal.
    actual_por_url = defaultdict(set)
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            i += 1
            continue
        extinf = lineas[i]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1
        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            actual_por_url[lineas[j].strip()].add(extraer_categoria(extinf))
            i = j + 1
        else:
            i = j

    errores = []
    categorias_faltantes = set()
    for categoria in sorted({c.get("categoria", "").strip() for c in canales if c.get("categoria", "").strip()}):
        if es_categoria_pais_generica_iptvsv(categoria):
            continue
        destino = determinar_destino_iptvsv(categoria, "", categorias)
        if not destino:
            categorias_faltantes.add(categoria)

    if categorias_faltantes:
        raise RuntimeError(
            "IPTVSV BLOQUEADO: faltan en la principal categorías de origen "
            "no-país que la fuente sigue usando: "
            + ", ".join(sorted(categorias_faltantes))
        )

    for canal in canales:
        url = (canal.get("url") or "").strip()
        categoria = (canal.get("categoria") or "").strip()
        if not url or not categoria or es_categoria_pais_generica_iptvsv(categoria):
            continue
        destino = determinar_destino_iptvsv(categoria, canal.get("nombre", ""), categorias)
        if not destino:
            continue
        actuales = actual_por_url.get(url, set())
        if not actuales:
            continue
        if any(normalizar(actual) != normalizar(destino) for actual in actuales):
            errores.append(
                f"{url} :: fuente='{categoria}' :: principal={sorted(actuales)} :: esperado='{destino}'"
            )

    if errores:
        muestra = errores[:20]
        raise RuntimeError(
            "IPTVSV BLOQUEADO: se detectaron canales existentes en una "
            "categoría distinta de la fuente. "
            + " | ".join(muestra)
        )

    return {
        "urls_fuente": len(por_url),
        "categorias_faltantes": len(categorias_faltantes),
        "conflictos_fuente": len(conflictos_fuente),
        "urls_cuarentena": urls_cuarentena,
        "errores_categoria": len(errores),
    }


def reclasificar_iptvsv_existente(lineas, canales, categorias):
    """Hace que la categoría declarada por IPTV-SV mande también para URLs ya existentes.

    No duplica enlaces. Solo cambia group-title de una URL que ya estaba en la
    principal. Telemundo Noticias y Sky Sports permanecen protegidos porque
    esas carpetas fueron definidas como canónicas para sus enlaces.
    """
    destino_por_url = {}
    conflictos = 0

    for canal in canales:
        url = (canal.get("url") or "").strip()
        if not url:
            continue
        destino = determinar_destino_iptvsv(
            canal.get("categoria", ""),
            canal.get("nombre", ""),
            categorias,
        )
        if not destino:
            continue
        anterior = destino_por_url.get(url)
        if anterior and normalizar(anterior) != normalizar(destino):
            conflictos += 1
            continue
        destino_por_url[url] = destino

    salida = []
    movidos = 0
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            salida.append(lineas[i])
            i += 1
            continue

        extinf = lineas[i]
        bloque = [extinf]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            bloque.append(lineas[j])
            j += 1

        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            url = lineas[j].strip()
            bloque.append(url)
            j += 1

            destino = destino_por_url.get(url)
            actual = extraer_categoria(extinf)
            if destino and normalizar(actual) != normalizar(destino):
                bloque[0] = reemplazar_categoria(extinf, destino)
                movidos += 1

        salida.extend(bloque)
        i = j

    return salida, movidos, conflictos

# Identidades editoriales protegidas. Esta lista es la única fuente de verdad
# para los clasificadores del alimentador y la sincronización incremental.
CLAVES_CANALES_COMPETENCIA_PROTEGIDOS = (
    "americanninjawarrior",
    "ninjawarrior",
    "plutotvcompetencias",
    "wipeout",
    "survivormexico",
    "desafiosuperhumanos",
    "americangladiators",
    "sharktankmexico",
    "minutoparaganar",
    "escapeperfecto",
    "monsterjam",
    "wwenxt",
    "dogelcazarrecompensas",
    "masterchef",
    "hellskitchen",
    "robotwars",
    "fearfactor",
)


def es_canal_competencia_protegido(nombre):
    """Reconoce franquicias de Competencia sin absorber señales regionales de Brasil."""
    nombre_clave = re.sub(r"[^a-z0-9]+", "", normalizar(nombre or ""))
    # MasterChef Brasil Profissionais y Mais MasterChef Brasil son señales
    # regionales brasileñas: su carpeta Brasil se conserva, no se reclasifican.
    if "masterchef" in nombre_clave and ("brasil" in nombre_clave or "brazil" in nombre_clave):
        return False
    return bool(nombre_clave) and any(
        clave in nombre_clave for clave in CLAVES_CANALES_COMPETENCIA_PROTEGIDOS
    )


def forzar_categoria_competencia_protegida(lineas):
    """Corrige group-title de todas las entradas protegidas sin tocar URL/logo."""
    salida = list(lineas)
    movidos = 0
    for indice, extinf in enumerate(salida):
        if not extinf.startswith("#EXTINF"):
            continue
        if es_canal_competencia_protegido(extraer_nombre(extinf)):
            if normalizar(extraer_categoria(extinf)) != "competencia":
                salida[indice] = reemplazar_categoria(extinf, "Competencia")
                movidos += 1
    return salida, movidos


def validar_categoria_competencia_protegida(lineas):
    """Falla cerrado si un canal editorial protegido sale de Competencia."""
    errores = []
    for indice, extinf in enumerate(lineas):
        if not extinf.startswith("#EXTINF"):
            continue
        nombre = extraer_nombre(extinf)
        if es_canal_competencia_protegido(nombre):
            categoria = extraer_categoria(extinf)
            if normalizar(categoria) != "competencia":
                errores.append((indice + 1, nombre, categoria))
    if errores:
        detalle = "; ".join(
            f"línea {linea}: {nombre!r} quedó en {categoria or '[sin categoría]'}"
            for linea, nombre, categoria in errores
        )
        raise RuntimeError(
            "BLINDAJE COMPETENCIA FALLIDO: canales protegidos fuera de Competencia: "
            + detalle
        )
    return True


def categoria_forzada_por_nombre(nombre):
    """Categorías editoriales fijas para canales que no deben cambiar de carpeta."""
    nombre_norm = normalizar(nombre or "")
    if es_canal_competencia_protegido(nombre):
        return "Competencia"
    if nombre_norm.startswith("pauta"):
        return "Noticieros"
    if re.match(r"^chocolate\s*fm\b", nombre_norm):
        return "Música"
    if "zoom tecnologico" in nombre_norm:
        return "Entretenimiento"
    if nombre_norm.startswith("cine western") or re.match(r"^west(?:\b|\s|\()", nombre_norm):
        return "Entretenimiento"
    return None


def determinar_destino(categoria, nombre, pais_fuente, categorias):
    texto = normalizar(f"{categoria or ''} {nombre or ''}")
    categoria_norm = normalizar(categoria or "")
    categoria_forzada = categoria_forzada_por_nombre(nombre)
    if categoria_forzada:
        destino_forzado = buscar_categoria_existente(categoria_forzada, categorias)
        if destino_forzado:
            return destino_forzado
    if categoria_norm == "informativos":
        return buscar_categoria_existente("Noticieros", categorias)
    if categoria_norm == "tecnologia":
        return buscar_categoria_existente("Entretenimiento", categorias)

    if pais_fuente == "religiosos":
        return buscar_categoria_existente("RELIGIOSOS", categorias)

    if pais_fuente == "musica":
        return buscar_categoria_existente("MÚSICA", categorias)

    # Excepción explícita: Pluto España no debe entrar en Anime.
    if pais_fuente == "espana" and re.search(r"\banime\b", texto):
        return buscar_categoria_existente("España", categorias)

    # La temática comprobable prevalece sobre el país: noticias a Informativos,
    # novelas a Novelas, deportes a Deportes, etc. País solo es fallback.
    if es_canal_prioritario_informativos(nombre):
        destino = buscar_categoria_existente("Noticieros", categorias)
        if destino:
            return destino

    destino_tematico = encontrar_categoria_tematica(texto, categorias)
    if destino_tematico and normalizar(destino_tematico) != "general":
        return destino_tematico

    # LATAM/Chile y los demás países solo se usan cuando no hay temática clara.
    if pais_fuente == "chile":
        return buscar_categoria_existente("CHILE", categorias)

    if pais_fuente in CATEGORIAS_PAIS:
        destino = buscar_categoria_existente(CATEGORIAS_PAIS[pais_fuente], categorias)
        if destino:
            return destino

    aliases = {
        "peru": ["peru"],
        "bolivia": ["bolivia"],
        "argentina": ["argentina"],
        "brasil": ["brasil", "brazil"],
        "colombia": ["colombia"],
        "ecuador": ["ecuador"],
        "venezuela": ["venezuela"],
        "paraguay": ["paraguay"],
        "mexico": ["mexico"],
        "espana": ["espana", "spain"],
        "costa rica": ["costa rica"],
        "republica dominicana": ["republica dominicana", "dominican republic"],
        "chile": ["chile"],
    }
    for pais, nombres in aliases.items():
        if any(normalizar(alias) in texto for alias in nombres):
            # Chile usa CHILE como destino, pero no se agrega al mapa general
            # de países: esa colección también controla el orden final y CHILE
            # debe permanecer siempre en la primera posición.
            categoria_destino = "CHILE" if pais == "chile" else CATEGORIAS_PAIS[pais]
            destino = buscar_categoria_existente(categoria_destino, categorias)
            if destino:
                return destino

    return None


def canal_excluido_pluto_es(fuente, canal):
    """Aplica exclusiones regionales explícitas sin borrar versiones LATAM."""
    categoria = normalizar(canal.get("categoria", ""))
    extinf = canal.get("extinf", "")
    tvg_name = re.search(r'tvg-name="([^"]*)"', extinf, re.I)
    nombre = normalizar(
        (tvg_name.group(1) if tvg_name else "") + " " +
        (canal.get("nombre") or extraer_nombre(extinf))
    )
    fuente_es = "pluto_es.m3u" in (fuente or "").lower()
    variante_espana = bool(re.search(r"\b(?:españa|spain)\b", nombre))
    pitufo_es = (
        ("pitufo tv" in nombre or "los pitufos" in nombre)
        and bool(re.search(r"\b(?:es|españa|spain)\b", nombre))
    )
    if categoria == "anime" and variante_espana:
        return True
    if pitufo_es:
        return True
    if fuente_es and (categoria == "anime" or "los pitufos" in nombre):
        return True
    return False


def determinar_destino_pluto(categoria, nombre, categorias):
    """
    Decide dónde va un canal Pluto respetando primero la carpeta declarada
    por Pluto y luego la temática de esa carpeta.

    Excepción fija: Pluto TV Brazil es contenido en portugués y va
    exclusivamente a la carpeta-país Brasil, nunca a una carpeta temática
    de la lista en español.

    Prioridad:
      1) Si la carpeta de Pluto coincide con una carpeta existente, usarla.
      2) Si la carpeta/nombre indica una temática (ANIME, INFANTILES, CINE,
         etc.), usar la carpeta temática existente.
      3) Si no hay coincidencia, el llamador conserva la categoría original
         de Pluto y la agrega al final.

    La deduplicación se hace globalmente por URL, por lo que:
      - tres Pokémon Pluto con tres URLs distintas => entran los 3;
      - la misma URL repetida en otra lista => entra solo 1.
    """
    categoria = (categoria or "").strip()
    nombre = (nombre or "").strip()
    texto = normalizar(f"{categoria} {nombre}")
    categoria_norm = normalizar(categoria)
    categoria_forzada = categoria_forzada_por_nombre(nombre)
    if categoria_forzada:
        return buscar_categoria_existente(categoria_forzada, categorias)
    if categoria_norm == "informativos":
        return buscar_categoria_existente("Noticieros", categorias)
    if categoria_norm == "tecnologia":
        return buscar_categoria_existente("Entretenimiento", categorias)

    # Pluto TV Brazil: exclusivamente carpeta-país Brasil.
    if re.search(r"\b(pluto\s*tv\s*)?(brazil|brasil)\b", texto):
        destino_brasil = buscar_categoria_existente("Brasil", categorias)
        return destino_brasil

    # NUNCA crear ni respetar una carpeta genérica "Pluto TV".
    # Se clasifica por nombre/tema y, si no hay destino seguro, se omite
    # para evitar que vuelva a aparecer esa carpeta.
    if normalizar(categoria) == "pluto tv":
        destino_especial = destino_especial_total_otros(nombre, categoria, categorias)
        if destino_especial and normalizar(destino_especial) != "pluto tv":
            return destino_especial
        return None

    exacta = buscar_categoria_existente(categoria, categorias)
    if exacta:
        return exacta

    destino_tematico = encontrar_categoria_tematica(
        f"{categoria} {nombre}",
        categorias,
    )
    return destino_tematico if destino_tematico else None

def construir_bloque(canal, destino):
    bloque = [
        reemplazar_categoria(canal["extinf"], destino),
    ]
    bloque.extend(canal.get("extras", []))
    bloque.append(canal["url"].strip())
    return bloque

def encontrar_rango_categoria(lineas, categoria):
    objetivo = normalizar(categoria)
    inicio = fin = None
    for i, linea in enumerate(lineas):
        if not linea.startswith("#EXTINF"):
            continue
        cat = normalizar(extraer_categoria(linea))
        if cat == objetivo:
            if inicio is None:
                inicio = i
            fin = i
        elif inicio is not None:
            break
    return (inicio, fin) if inicio is not None else None

def categorias_de_lineas(lineas):
    categorias = []
    for linea in lineas:
        if linea.startswith("#EXTINF"):
            cat = extraer_categoria(linea)
            if cat and not any(normalizar(cat) == normalizar(x) for x in categorias):
                categorias.append(cat)
    return categorias

def mapa_urls_principal(lineas):
    urls = set()
    for linea in lineas:
        if url_es_valida(linea.strip()):
            urls.add(linea.strip())
    return urls

def identidad_pluto(extinf, url):
    """
    Identidad estable de un canal Pluto:
      1) tvg-id, cuando existe;
      2) channel ID embebido en la URL;
      3) sin ID, no se fuerza deduplicación por nombre.
    Esto permite conservar canales con el mismo nombre pero IDs Pluto
    realmente distintos, y eliminar copias regionales del mismo canal.
    """
    m_id = re.search(r'tvg-id="([^"]+)"', extinf or "", re.I)
    if m_id and m_id.group(1).strip():
        return "id:" + m_id.group(1).strip().lower()
    cid = extraer_pluto_id(url)
    return "id:" + cid if cid else ""

def reclasificar_pluto_existente(lineas, session):
    """
    Revisa TODOS los Pluto que ya están en la principal y sincroniza su
    carpeta con la categoría declarada por nuestras listas Pluto propias.

    Esto corrige el caso en que un canal Pluto ya existía en la principal
    bajo una carpeta genérica (por ejemplo RETRO/COMPETENCIA/otra) pero la
    fuente oficial propia lo declara en una carpeta temática concreta.

    No cambia URL, nombre, logo ni otros metadatos: solo group-title.
    No elimina canales.
    """
    categorias_fuente = {}
    errores = 0

    # Pluto LATAM es la referencia temática principal. Las listas regionales
    # complementan, pero nunca deben sobrescribir una categoría ya declarada
    # por LATAM. Brasil se corrige después con su regla específica.
    fuentes_pluto_ordenadas = ordenar_fuentes_pluto()

    for fuente in fuentes_pluto_ordenadas:
        try:
            r = session.get(fuente, timeout=30)
            r.raise_for_status()
            for canal in parsear_m3u(r.text):
                identidad = identidad_pluto(
                    canal.get("extinf", ""),
                    canal.get("url", ""),
                )
                categoria = (canal.get("categoria") or "").strip()
                if identidad and categoria:
                    # LATAM conserva prioridad general; la fuente curada puede
                    # imponer la carpeta explícita de sus canales seleccionados.
                    if fuente == FUENTE_PLUTO_COMPETENCIA:
                        categorias_fuente[identidad] = categoria
                    else:
                        categorias_fuente.setdefault(identidad, categoria)
        except Exception as e:
            errores += 1
            print(f"  -> No se pudo consultar Pluto para sincronizar carpetas: {fuente} :: {e}")

    categorias_actuales = categorias_de_lineas(lineas)
    salida = []
    movidos = 0
    por_categoria = defaultdict(int)
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            salida.append(lineas[i])
            i += 1
            continue

        extinf = lineas[i]
        bloque = [extinf]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            bloque.append(lineas[j])
            j += 1

        if j >= len(lineas) or not url_es_valida(lineas[j].strip()):
            salida.extend(bloque)
            i = j
            continue

        url = lineas[j].strip()
        bloque.append(url)
        j += 1

        if not es_url_pluto(url):
            salida.extend(bloque)
            i = j
            continue

        identidad = identidad_pluto(extinf, url)
        categoria_fuente = categorias_fuente.get(identidad)
        if not categoria_fuente:
            salida.extend(bloque)
            i = j
            continue

        nombre_canal = extraer_nombre(extinf)
        categoria_forzada = categoria_forzada_por_nombre(nombre_canal)
        destino = (
            buscar_categoria_existente(categoria_forzada, categorias_actuales)
            if categoria_forzada
            else buscar_categoria_existente(categoria_fuente, categorias_actuales)
        )
        if not destino:
            salida.extend(bloque)
            i = j
            continue

        categoria_actual = extraer_categoria(extinf)
        if normalizar(categoria_actual) != normalizar(destino):
            bloque[0] = reemplazar_categoria(extinf, destino)
            movidos += 1
            por_categoria[destino] += 1
            if not any(normalizar(c) == normalizar(destino) for c in categorias_actuales):
                categorias_actuales.append(destino)

        salida.extend(bloque)
        i = j

    return salida, movidos, errores, dict(por_categoria)


def deduplicar_pluto_existente(lineas):
    """
    Elimina solo copias Pluto con el MISMO enlace de acceso.
    No deduplica por channel ID: dos regiones pueden compartir ID pero
    entregar URLs de acceso distintas y ambas deben conservarse.
    """
    salida = []
    urls_vistos = set()
    eliminados = 0
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            salida.append(lineas[i])
            i += 1
            continue

        extinf = lineas[i]
        bloque = [extinf]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            bloque.append(lineas[j])
            j += 1

        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            url = lineas[j].strip()
            bloque.append(url)
            j += 1

            if es_url_pluto(url):
                # Una misma señal puede estar autorizada en carpetas distintas
                # (por ejemplo, WWE NXT en Competencia y Deportes). Solo se
                # elimina una repetición dentro de la misma categoría.
                clave = (url, normalizar(extraer_categoria(extinf)))
                if clave in urls_vistos:
                    eliminados += 1
                    i = j
                    continue
                urls_vistos.add(clave)

        salida.extend(bloque)
        i = j

    return salida, eliminados

def auditar_urls_pluto(lineas, ahora=None):
    """Cuenta el inventario Pluto y su estado JWT sin exponer tokens."""
    from collections import Counter

    ahora = time.time() if ahora is None else ahora
    urls = []
    total_pluto = con_jwt = sin_jwt = expirados = renovar = invalidos = 0
    por_region = defaultdict(int)
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            i += 1
            continue
        extinf = lineas[i]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1
        if j >= len(lineas):
            i = j
            continue
        # Si falta la URL de este bloque, no saltarse el siguiente #EXTINF.
        if lineas[j].startswith("#EXTINF"):
            i = j
            continue
        url = lineas[j].strip()
        if not url_es_valida(url):
            i = j + 1
            continue
        # La identidad duplicada se evalúa dentro de cada carpeta. Una
        # URL compartida entre categorías distintas puede ser intencional.
        urls.append((url, normalizar(extraer_categoria(extinf))))
        if es_url_pluto(url):
            total_pluto += 1
            country = re.search(r"(?:[?&])country=([A-Za-z]{2})", url, re.I)
            por_region[(country.group(1).upper() if country else "SIN_COUNTRY")] += 1
            jwt = re.search(r"(?:[?&])jwt=([^&]+)", url, re.I)
            if not jwt:
                sin_jwt += 1
            else:
                con_jwt += 1
                token_parts = jwt.group(1).split(".")
                try:
                    if len(token_parts) != 3:
                        raise ValueError("JWT incompleto")
                    payload = token_parts[1]
                    payload += "=" * ((4 - len(payload) % 4) % 4)
                    data = json.loads(base64.urlsafe_b64decode(payload.encode("ascii")).decode("utf-8"))
                    exp = data.get("exp")
                    if isinstance(exp, str) and exp.isdigit():
                        exp = int(exp)
                    if not isinstance(exp, (int, float)):
                        raise ValueError("JWT sin exp")
                    if exp <= ahora:
                        expirados += 1
                    elif exp <= ahora + 5 * 60 * 60:
                        renovar += 1
                except Exception:
                    invalidos += 1
        i = j + 1

    duplicados = sum(count - 1 for count in Counter(urls).values() if count > 1)
    return {
        "pluto_total": total_pluto,
        "pluto_con_jwt": con_jwt,
        "pluto_sin_jwt": sin_jwt,
        "jwt_expirados": expirados,
        "jwt_por_vencer_5h": renovar,
        "jwt_no_decodificables": invalidos,
        "urls_exactas_duplicadas": duplicados,
        "pluto_por_country": dict(sorted(por_region.items())),
    }


def deduplicar_urls_exactas(lineas):
    """Elimina URL exactas repetidas dentro de una misma categoría.

    Conserva una URL compartida entre carpetas diferentes cuando la
    clasificación es intencional. Mantiene íntegro el primer bloque de cada
    combinación URL/categoría, incluidos sus metadatos y opciones.
    """
    salida = []
    urls_vistas = set()
    eliminados = 0
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            salida.append(lineas[i])
            i += 1
            continue

        bloque = [lineas[i]]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            bloque.append(lineas[j])
            j += 1

        url = lineas[j].strip() if j < len(lineas) and url_es_valida(lineas[j].strip()) else ""
        if url:
            bloque.append(lineas[j])
            j += 1
            clave = (url, normalizar(extraer_categoria(bloque[0])))
            if clave in urls_vistas:
                eliminados += 1
                i = j
                continue
            urls_vistas.add(clave)

        salida.extend(bloque)
        i = j

    return salida, eliminados


def deduplicar_pluto_por_prioridad(lineas, canales_por_id):
    """
    Consolida bloques del mismo channel ID sin perder URLs alternativas.
    La renovación LATAM > ES > MX ya se aplica antes; aquí se conserva un
    bloque principal y cada URL distinta como opción consecutiva.
    """
    patron_opcion = r"(?:\[\s*(?:opci[oó]n|opc|option)\s*\d+\s*\]|\(\s*(?:opci[oó]n|opc|option)\s*\d+\s*\)|\s+(?:opci[oó]n|opc|option)\s*\d+)\s*$"

    def es_opcion(extinf):
        return bool(re.search(patron_opcion, extraer_nombre(extinf), re.I))

    def quitar_sufijo_opcion(extinf):
        coma = extinf.find(",")
        if coma < 0:
            return extinf
        nombre = re.sub(patron_opcion, "", extinf[coma + 1:], flags=re.I).rstrip()
        return extinf[:coma + 1] + nombre

    def etiquetar_opcion(extinf, numero):
        return quitar_sufijo_opcion(extinf) + f" (OPCIÓN {numero})"

    bloques = []
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            bloques.append((lineas[i:i+1], "", "", False))
            i += 1
            continue

        inicio = i
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1
        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            j += 1

        bloque = lineas[inicio:j]
        url = ""
        if j > inicio + 1 and url_es_valida(bloque[-1].strip()):
            url = bloque[-1].strip()
        identidad = identidad_pluto(bloque[0], url) if url and es_url_pluto(url) else ""
        bloques.append((bloque, identidad, url, bool(identidad)))
        i = j

    grupos = defaultdict(list)
    for idx, (bloque, identidad, url, es_pluto_id) in enumerate(bloques):
        if es_pluto_id:
            grupos[identidad].append((idx, url, es_opcion(bloque[0]), bloque))

    emitir_en = {}
    eliminar = set()
    eliminados = 0

    for identidad, items in grupos.items():
        if len(items) <= 1:
            continue

        # La primera señal sin sufijo es la base; si solo hay opciones,
        # se promueve la primera para no dejar una familia sin canal principal.
        primarios = [item for item in items if not item[2]]
        principal = primarios[0] if primarios else items[0]
        primer_indice = items[0][0]
        bloque_principal = list(principal[3])
        if es_opcion(bloque_principal[0]):
            bloque_principal[0] = quitar_sufijo_opcion(bloque_principal[0])

        url_principal = principal[1]
        urls_vistas = {url_principal}
        opciones = []
        siguiente_opcion = 2

        for item in items:
            if item[0] == principal[0]:
                continue
            _, url, _, bloque = item
            if not url or url in urls_vistas:
                eliminados += 1
                continue

            # Normalizar todas las alternativas al formato que reconocen
            # los pasos de reubicación y agrupación: (OPCIÓN n).
            bloque_opcion = list(bloque)
            bloque_opcion[0] = etiquetar_opcion(bloque_opcion[0], siguiente_opcion)
            siguiente_opcion += 1
            opciones.append(bloque_opcion)
            urls_vistas.add(url)

        emitir_en[primer_indice] = [bloque_principal, *opciones]
        for idx, _, _, _ in items:
            if idx != primer_indice:
                eliminar.add(idx)

    salida = []
    for idx, (bloque, identidad, url, es_pluto_id) in enumerate(bloques):
        if idx in eliminar:
            continue
        if idx in emitir_en:
            for bloque_emitir in emitir_en[idx]:
                salida.extend(bloque_emitir)
        else:
            salida.extend(bloque)

    return salida, eliminados

def mover_pluto_brasil_a_brasil(lineas, session):
    """Compatibilidad histórica: ya no consulta ni crea una fuente Pluto BR."""
    return lineas, 0, 0

def extraer_pluto_id(url):
    """Obtiene el channel ID de URLs Pluto directas y jmp2.uk/plu-ID."""
    valor = url or ""
    m = re.search(r"/channel[s]?/([a-f0-9]{20,})", valor, re.I)
    if not m:
        m = re.search(r"/plu-([a-f0-9]{20,})", valor, re.I)
    return m.group(1).lower() if m else ""


def identidades_pluto(extinf, url):
    """Devuelve todas las identidades disponibles, no solo la preferida.

    En algunas M3U el tvg-id es un alias EPG y no coincide con el channel ID
    de la URL Pluto. Ambos identificadores deben poder reconocer la misma
    entrada al comprobar cobertura tras la normalización.
    """
    identidades = set()
    match = re.search(r'tvg-id="([^"]+)"', extinf or "", re.I)
    if match and match.group(1).strip():
        identidades.add("id:" + match.group(1).strip().lower())
    channel_id = extraer_pluto_id(url)
    if channel_id:
        identidades.add("id:" + channel_id)
    return identidades


def calcular_ids_pluto_faltantes(ids_requeridos, aliases_fuente, aliases_finales):
    """Exige que cada ID fuente sobreviva por al menos uno de sus alias."""
    return {
        identidad
        for identidad in ids_requeridos
        if not (aliases_fuente.get(identidad, {identidad}) & aliases_finales)
    }


def es_url_pluto(url):
    """Detecta URLs de streaming Pluto sin considerar el dominio."""
    u = (url or "").lower()
    return (
        "pluto.tv" in u
        or ("stitcher" in u and "pluto" in u)
        or ("pluto" in u and ("/channel/" in u or "/channels/" in u))
        or "jmp2.uk/plu-" in u
    )


def obtener_ids_pluto_existentes(lineas):
    """Identifica todos los IDs Pluto ya presentes para excluirlos del guardia de orden normal.

    El reubicador Pluto mueve deliberadamente los bloques Pluto al final de su
    categoría. Esos movimientos no deben confundirse con una reordenación de
    canales normales; el orden relativo de canales no-Pluto sigue protegido.
    """
    ids = set()
    for index, linea in enumerate(lineas):
        if not linea.startswith("#EXTINF"):
            continue
        j = index + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1
        if j >= len(lineas):
            continue
        url = lineas[j].strip()
        if not es_url_pluto(url):
            continue
        # El ID de URL y tvg-id pueden ser distintos en fuentes externas.
        # Excluir ambos evita que una reubicación Pluto parezca reordenar un
        # canal normal cuando su tvg-id no coincide con el channel ID.
        channel_id = extraer_pluto_id(url)
        if channel_id:
            ids.add(channel_id)
        match = re.search(r'tvg-id="([^"]+)"', linea, re.I)
        tvg_id = match.group(1).strip().lower() if match else ""
        if tvg_id:
            ids.add(tvg_id)
    return ids


def cargar_catalogo_pluto_propio(session):
    """Carga LATAM/ES/MX y catálogos regionales extra solo para renovar tokens."""
    por_id = {}
    por_nombre = {}
    por_region = defaultdict(dict)
    errores = 0
    fuentes_ok = 0

    for fuente in FUENTES_PLUTO_CATALOGO:
        try:
            r = session.get(fuente, timeout=30)
            r.raise_for_status()
            canales = parsear_m3u(r.text)
            minimo = PLUTO_CATALOGO_MINIMOS.get(fuente, 1)
            if len(canales) < minimo:
                errores += 1
                print(
                    f"  -> Catálogo Pluto incompleto ({len(canales)}/{minimo}); "
                    f"se protege la maestra: {fuente}"
                )
                continue
            fuentes_ok += 1

            if fuente == FUENTE_PLUTO_ALTERNATIVAS:
                region = "mx"
            else:
                m_region = re.search(r"pluto_([a-z]+)\.m3u$", fuente)
                region = m_region.group(1) if m_region else "all"

            for canal in canales:
                url = canal["url"].strip()
                if not url:
                    continue
                nombre = normalizar(canal.get("nombre", ""))
                m_id = re.search(r'tvg-id="([^"]+)"', canal["extinf"], re.I)
                tvg_id = m_id.group(1).strip().lower() if m_id else ""
                url_id = extraer_pluto_id(url)

                # Guardar ambas identidades: algunos tvg-id son alias EPG y
                # no coinciden con el channel ID real incluido en la URL.
                ids = []
                if tvg_id:
                    ids.append(tvg_id)
                if url_id and url_id not in ids:
                    ids.append(url_id)

                # El parámetro country del JWT indica el mercado de entrega,
                # no necesariamente el nombre de la playlist regional. LATAM
                # publica señales con country=MX y country=CL; registrar esos
                # alias permite reconocer huérfanos expirados solo cuando el
                # catálogo que cubre ese mercado se descargó completo.
                regiones_cubiertas = {region}
                country_match = re.search(r"(?:[?&])country=([A-Za-z]{2})", url, re.I)
                if country_match:
                    regiones_cubiertas.add(country_match.group(1).lower())
                for cid in ids:
                    # LATAM aparece primero y gana en el catálogo global.
                    por_id.setdefault(cid, canal)
                    for region_alias in regiones_cubiertas:
                        por_region[region_alias].setdefault(cid, canal)
                if nombre:
                    por_nombre.setdefault(nombre, canal)
        except Exception as e:
            errores += 1
            print(f"  -> No se pudo cargar Pluto propio: {fuente} :: {e}")

    catalogo_completo = (
        errores == 0
        and fuentes_ok == len(FUENTES_PLUTO_CATALOGO)
        and bool(por_id)
    )
    return por_id, por_nombre, por_region, errores, catalogo_completo


def jwt_expirado_en_url(url, ahora=None):
    """Devuelve True solo cuando el JWT de la URL se puede leer y ya venció."""
    m = re.search(r"(?:[?&])jwt=([^&]+)", url or "", re.I)
    if not m:
        return False
    partes = m.group(1).split(".")
    if len(partes) < 2:
        return False
    payload = partes[1]
    payload += "=" * ((4 - len(payload) % 4) % 4)
    try:
        datos = json.loads(base64.urlsafe_b64decode(payload.encode("ascii")).decode("utf-8"))
        exp = datos.get("exp")
        if isinstance(exp, str) and exp.isdigit():
            exp = int(exp)
        return isinstance(exp, (int, float)) and exp <= (ahora or time.time())
    except Exception:
        return False

def jwt_necesita_renovacion_en_url(url, margen_segundos=5 * 60 * 60, ahora=None):
    """True si el JWT vence ahora o dentro del margen preventivo configurado."""
    m = re.search(r"(?:[?&])jwt=([^&]+)", url or "", re.I)
    if not m:
        return False
    partes = m.group(1).split(".")
    if len(partes) < 2:
        return False
    payload = partes[1]
    payload += "=" * ((4 - len(payload) % 4) % 4)
    try:
        datos = json.loads(base64.urlsafe_b64decode(payload.encode("ascii")).decode("utf-8"))
        exp = datos.get("exp")
        if isinstance(exp, str) and exp.isdigit():
            exp = int(exp)
        if not isinstance(exp, (int, float)):
            return False
        return exp <= (ahora if ahora is not None else time.time()) + max(0, margen_segundos)
    except Exception:
        return False


def reemplazar_pluto_tercero_por_propio(lineas, session):
    """
    Renueva TODAS las URLs Pluto con JWT en cada ejecución, aunque el token
    actual todavía tenga vigencia. Prioridad LATAM > ES > MX.
    Si no se obtiene un JWT nuevo y vigente para cualquier señal tokenizada,
    aborta la actualización completa: no publica tokens antiguos ni elimina
    canales por ausencia temporal en el catálogo.
    Todo lo que no sea Pluto se conserva exactamente.
    """
    por_id, por_nombre, por_region, errores_catalogo, catalogo_completo = (
        cargar_catalogo_pluto_propio(session)
    )
    propias = {canal["url"].strip() for canal in por_id.values()}
    salida = []
    reemplazados = 0
    expirados_eliminados = 0
    conservados_sin_reemplazo = 0
    ya_propios = 0
    sin_jwt_conservados = 0
    no_pluto = 0

    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            salida.append(lineas[i])
            i += 1
            continue

        extinf = lineas[i]
        nombre = extraer_nombre(extinf)
        bloque = [extinf]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            bloque.append(lineas[j])
            j += 1

        if j >= len(lineas) or not url_es_valida(lineas[j].strip()):
            salida.extend(bloque)
            i = j
            continue

        url = lineas[j].strip()
        bloque.append(url)
        j += 1

        if not es_url_pluto(url):
            salida.extend(bloque)
            no_pluto += 1
            i = j
            continue

        # Las alternativas MX externas (por ejemplo jmp2.uk/plu-...)
        # no contienen JWT y son enlaces estables de reconexión. No deben
        # reemplazarse por LATAM: se conservan como opciones independientes.
        if not re.search(r"(?:[?&])jwt=", url, re.I):
            salida.extend(bloque)
            sin_jwt_conservados += 1
            i = j
            continue

        # Rotación obligatoria en CADA Action: no se conserva ningún JWT,
        # aunque todavía esté vigente. Se exige una URL recién obtenida del
        # catálogo actual para evitar cortes y no depender de su expiración.

        m_id = re.search(r'tvg-id="([^"]+)"', extinf, re.I)
        tvg_id = m_id.group(1).strip().lower() if m_id else ""
        url_id = extraer_pluto_id(url)
        ids = []
        if tvg_id:
            ids.append(tvg_id)
        if url_id and url_id not in ids:
            ids.append(url_id)

        country = re.search(r'(?:[?&])country=([A-Za-z]{2})', url, re.I)
        region = country.group(1).lower() if country else ""

        # La prioridad real es LATAM > ES > MX, no el parámetro country
        # del JWT. Pluto LATAM suele emitir URLs con country=MX incluso para
        # canales agregados desde Chile o Argentina; consultar primero por
        # región convertía esas señales a la variante MX y podía degradar la
        # reproducción respecto de la lista LATAM independiente.
        reemplazo = None
        for cid in ids:
            reemplazo = por_id.get(cid)
            if reemplazo is not None:
                break
        if reemplazo is None and region in por_region:
            for cid in ids:
                reemplazo = por_region[region].get(cid)
                if reemplazo is not None:
                    break
        if reemplazo is None:
            reemplazo = por_nombre.get(normalizar(nombre))

        if reemplazo is not None and jwt_necesita_renovacion_en_url(reemplazo["url"].strip()):
            reemplazo = None

        if reemplazo is None:
            # Regla fail-closed global: ninguna Action conserva JWT antiguos,
            # ni siquiera si aún no vencen. Tampoco se elimina el canal.
            # Se cancela la publicación completa y permanece intacta la última
            # M3U válida hasta recuperar un token nuevo para esa identidad.
            raise RuntimeError(
                "Renovación Pluto bloqueada: "
                f"{nombre!r} ({region or 'mercado sin country'}) no tiene "
                "un token nuevo y vigente en el catálogo actual. "
                "Se conserva el canal y se aborta la publicación completa."
            )

        salida.extend(bloque[:-1])
        salida.append(reemplazo["url"].strip())
        reemplazados += 1
        i = j

    return salida, {
        "reemplazados": reemplazados,
        "eliminados_sin_reemplazo": expirados_eliminados,
        "expirados_eliminados": expirados_eliminados,
        "conservados_sin_reemplazo": conservados_sin_reemplazo,
        "ya_propios": ya_propios,
        "sin_jwt_conservados": sin_jwt_conservados,
        "no_pluto": no_pluto,
        "errores_catalogo": errores_catalogo,
        "catalogo_completo": catalogo_completo,
    }

def limpiar_pluto_antiguo(lineas, session):
    """
    Elimina SOLO entradas de la principal que coincidan con una entrada
    conocida de las fuentes Pluto antiguas.

    La coincidencia usa URL + nombre normalizado. Esto evita borrar por
    accidente un canal no-Pluto que comparta una URL con una fuente antigua.
    Las fuentes propias se cargan después, por lo que sus URLs pueden entrar
    de nuevo como reemplazo estable.
    """
    firmas_antiguas = defaultdict(set)
    errores = 0
    fuentes_ok = 0

    for fuente in FUENTES_PLUTO_ANTIGUAS:
        try:
            r = session.get(fuente, timeout=30)
            r.raise_for_status()
            canales = parsear_m3u(r.text)
            fuentes_ok += 1
            for canal in canales:
                url = canal["url"].strip()
                nombre = normalizar(canal.get("nombre", ""))
                if url and nombre:
                    firmas_antiguas[url].add(nombre)
        except Exception as e:
            errores += 1
            print(f"  -> No se pudo consultar Pluto antiguo: {fuente} :: {e}")

    if not firmas_antiguas:
        print("  -> No se obtuvo ninguna firma de Pluto antiguo; no se elimina nada.")
        return lineas, 0, errores

    salida = []
    eliminados = 0
    i = 0

    while i < len(lineas):
        if lineas[i].startswith("#EXTINF"):
            extinf = lineas[i]
            nombre = normalizar_nombre_canal(extraer_nombre(extinf))
            bloque = [extinf]
            j = i + 1

            while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
                bloque.append(lineas[j])
                j += 1

            if j < len(lineas) and url_es_valida(lineas[j].strip()):
                url = lineas[j].strip()
                bloque.append(url)
                j += 1

                if nombre in firmas_antiguas.get(url, set()):
                    eliminados += 1
                    i = j
                    continue

                salida.extend(bloque)
                i = j
                continue

        salida.append(lineas[i])
        i += 1

    print(
        f"  -> Fuentes Pluto antiguas consultadas correctamente: "
        f"{fuentes_ok}/{len(FUENTES_PLUTO_ANTIGUAS)}"
    )
    return salida, eliminados, errores

def destino_especial_total_otros(nombre, categoria, categorias):
    """Clasifica entradas heredadas de TOTAL/OTROS y evita recrear esas carpetas."""
    categoria_forzada = categoria_forzada_por_nombre(nombre)
    if categoria_forzada:
        return buscar_categoria_existente(categoria_forzada, categorias)
    texto = normalizar(f"{categoria or ''} {nombre or ''}")
    # Una marca explícita de país tiene prioridad sobre la temática.
    if re.search(r"\b(españa|espana|spain)\b", texto):
        destino_es = buscar_categoria_existente("España", categorias)
        if destino_es:
            return destino_es
    reglas = [
        (r"\b(anime|animacion|anime station|anime zone)\b", "Anime"),
        (r"\b(infantil|kids|kid|junior|nick jr|rugrats|bob esponja|babyfirst|chiquilines|dreiko)\b", "Infantiles"),
        (r"\b(novela|novelas)\b", "Novelas"),
        (r"\b(series?|csi|drama)\b", "Series"),
        (r"\b(cine|pelicula|peliculas|horrorfy|fmtv)\b", "Películas"),
        (r"\b(reality|masterchef|survivor|hell.?s kitchen)\b", "Reality"),
        (r"\b(deporte|deportes|sport|sports|velocidad|motorvision|futbol)\b", "Deportes"),
        (r"\b(retro|clasica|clasico)\b", "Retro"),
        (r"\b(paranormal|misterio|misterios|extraterrestre)\b", "Zona Paranormal"),
        (r"\b(investiga|investigacion|cops|forense)\b", "Investigación"),
        (r"\b(documental|documentales|cultural|culturales|saber mas|rt doc)\b", "Documentales"),
        (r"\b(quiz|curiosidad|curioso|vida real)\b", "Curiosidad"),
        (r"\b(estilo de vida|paisajes|encantador de perros|autos|cocinando|viajes)\b", "Estilo De Vida"),
        (r"\b(musica|music|musical)\b", "Música"),
        (r"\b(comedia|humor)\b", "Comedia"),
        (r"\b(south park)\b", "South Park"),
        (r"\b(religioso|religiosos|supreme master|ad venir)\b", "Religiosos"),
        (r"\b(noticias|noticia|news|aljazeera|dw |france 24|rt |hispantv|palestine|kan 11|tv5 monde|tvge)\b", "Noticieros"),
        (r"\b(fashiontv|fashion)\b", "Fashion"),
        (r"\b(platzi|cloudflare)\b", "Entretenimiento"),
    ]
    for patron, destino in reglas:
        if re.search(patron, texto):
            encontrado = buscar_categoria_existente(destino, categorias)
            if encontrado:
                return encontrado
    # Países explícitos solo si ya existe su carpeta.
    aliases_pais = {
        "bolivia": "Bolivia", "brasil": "Brasil", "brazil": "Brasil",
        "chile": "CHILE", "venezuela": "Venezuela", "el salvador": "El Salvador",
        "guatemala": "Guatemala", "honduras": "Honduras", "costa rica": "Costa Rica",
        "mexico": "México", "colombia": "Colombia", "ecuador": "Ecuador",
        "peru": "Perú", "argentina": "Argentina", "paraguay": "Paraguay",
        "republica dominicana": "República Dominicana", "espana": "España",
    }
    for alias, destino in aliases_pais.items():
        if re.search(rf"\b{re.escape(alias)}\b", texto):
            encontrado = buscar_categoria_existente(destino, categorias)
            if encontrado:
                return encontrado
    return None  # Nunca recrear General; lo no clasificable debe bloquearse.


def blindar_categoria_general(lineas):
    """Reclasifica General por temática o país; falla cerrado si no hay evidencia."""
    categorias = categorias_de_lineas(lineas)
    pais_por_sufijo = {
        "cl": "CHILE", "ar": "Argentina", "pe": "Perú", "bo": "Bolivia",
        "br": "Brasil", "co": "Colombia", "ec": "Ecuador", "ve": "Venezuela",
        "mx": "México", "py": "Paraguay", "uy": "Uruguay", "cr": "Costa Rica",
        "sv": "El Salvador", "hn": "Honduras", "gt": "Guatemala", "pa": "Panamá",
        "do": "República Dominicana", "es": "España",
    }
    tematicas = [
        (r"\b(anime|animacion)\b", "Anime"),
        (r"\b(infantil|kids|junior)\b", "Infantiles"),
        (r"\b(novela|novelas|telenovela)\b", "Novelas"),
        (r"\b(series?|drama)\b", "Series"),
        (r"\b(cine|peliculas?|movies?)\b", "Películas"),
        (r"\b(religioso|religiosos|audaz tv)\b", "Religiosos"),
        (r"\b(noticias|noticia|news)\b", "Noticieros"),
        (r"\b(deportes?|sports?|futbol)\b", "Deportes"),
        (r"\b(musica|music|radio)\b", "Música"),
        (r"\b(documentales?|cultura)\b", "Documentales"),
    ]
    salida = list(lineas)
    movidos = 0
    for i, extinf in enumerate(list(salida)):
        if not extinf.startswith("#EXTINF") or normalizar(extraer_categoria(extinf)) != "general":
            continue
        nombre = extraer_nombre(extinf)
        j = i + 1
        while j < len(salida) and salida[j].startswith("#") and not salida[j].startswith("#EXTINF"):
            j += 1
        url = salida[j].strip() if j < len(salida) else ""
        tvg_id = re.search(r'tvg-id="([^"]+)"', extinf, re.I)
        id_value = tvg_id.group(1).strip().lower() if tvg_id else ""
        audaz = (
            "cloud2.streaminglivehd.com" in url.lower()
            and re.search(r"/8264/8264/", url)
        ) or (id_value.endswith(".ve") and normalizar(nombre) == "audaz tv")
        destino = buscar_categoria_existente("Religiosos", categorias) if audaz else None
        if audaz and normalizar(nombre) == "vivo tv":
            coma = extinf.find(",")
            if coma >= 0:
                extinf = extinf[:coma + 1] + "Audaz TV (Venezuela)"
                salida[i] = extinf

        texto = normalizar(nombre)
        if not destino:
            for patron, categoria in tematicas:
                if re.search(patron, texto):
                    destino = buscar_categoria_existente(categoria, categorias)
                    if destino:
                        break

        if not destino and id_value and "." in id_value:
            categoria_pais = pais_por_sufijo.get(id_value.rsplit(".", 1)[-1])
            if categoria_pais:
                destino = buscar_categoria_existente(categoria_pais, categorias)

        if not destino:
            paises = (
                ("venezuela", "Venezuela"), ("peru", "Perú"), ("argentina", "Argentina"),
                ("ecuador", "Ecuador"), ("chile", "CHILE"), ("mexico", "México"),
                ("espana", "España"), ("bolivia", "Bolivia"), ("brasil", "Brasil"),
                ("colombia", "Colombia"), ("paraguay", "Paraguay"), ("uruguay", "Uruguay"),
                ("honduras", "Honduras"), ("guatemala", "Guatemala"), ("panama", "Panamá"),
                ("costa rica", "Costa Rica"), ("el salvador", "El Salvador"),
                ("republica dominicana", "República Dominicana"),
            )
            for pais, categoria in paises:
                if pais in texto:
                    destino = buscar_categoria_existente(categoria, categorias)
                    if destino:
                        break

        if not destino:
            raise RuntimeError(
                "GENERAL BLOQUEADO: no se pudo demostrar temática ni país para "
                f"{nombre!r} ({url}). No se crea General; requiere auditoría manual."
            )
        salida[i] = reemplazar_categoria(salida[i], destino)
        movidos += 1

    if any(
        linea.startswith("#EXTINF")
        and normalizar(extraer_categoria(linea)) == "general"
        for linea in salida
    ):
        raise RuntimeError("BLINDAJE FALLIDO: la categoría General sigue presente.")
    if movidos:
        print(f"[BLINDAJE GENERAL] {movidos} canales reclasificados; categoría General eliminada.")
    return salida


def limpiar_total_otros_y_sin_nombre(lineas):
    """
    Limpia TOTAL/OTROS definitivamente.
    - Si la misma URL existe en otra carpeta, elimina la copia TOTAL/OTROS.
    - Si TOTAL y OTROS contienen la misma URL, conserva una sola y la reclasifica.
    - Los únicos se reclasifican.
    - Nunca deja ni crea TOTAL/OTROS.
    """
    categorias = categorias_de_lineas(lineas)
    bloques = []
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            i += 1
            continue
        inicio = i
        extinf = lineas[i]
        categoria = extraer_categoria(extinf)
        nombre = extraer_nombre(extinf)
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1
        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            bloques.append({"start":inicio,"end":j+1,"extinf":extinf,"categoria":categoria,"nombre":nombre,"url":lineas[j].strip()})
            i=j+1
        else:
            i=j

    categorias_por_url = defaultdict(set)
    for b in bloques:
        if b["categoria"]:
            categorias_por_url[b["url"]].add(normalizar(b["categoria"]))

    eliminar = set()
    reemplazos = {}
    sin_nombre_eliminados = 0
    duplicados_eliminados = 0
    movidos = defaultdict(int)
    especial_vistos = set()

    for idx,b in enumerate(bloques):
        cat=normalizar(b["categoria"])
        if not b["categoria"]:
            eliminar.add(idx); sin_nombre_eliminados += 1; continue
        if cat not in {"total","otros"}:
            continue

        otras={x for x in categorias_por_url[b["url"]] if x not in {"total","otros"}}
        if otras:
            eliminar.add(idx); duplicados_eliminados += 1; continue

        # Si TOTAL y OTROS comparten URL, conservar solo la primera aparición.
        if b["url"] in especial_vistos:
            eliminar.add(idx); duplicados_eliminados += 1; continue
        especial_vistos.add(b["url"])

        destino=destino_especial_total_otros(b["nombre"],b["categoria"],categorias)
        if destino and normalizar(destino) not in {"total","otros"}:
            reemplazos[idx]=destino; movidos[destino]+=1
        else:
            raise RuntimeError(
                "CLASIFICACIÓN BLOQUEADA: canal heredado de TOTAL/OTROS sin "
                f"temática ni país verificable: {b['nombre']!r} ({b['url']})."
            )

    salida=[]; bloque_idx=0; i=0
    while i<len(lineas):
        if bloque_idx<len(bloques) and i==bloques[bloque_idx]["start"]:
            b=bloques[bloque_idx]; idx=bloque_idx; bloque_idx+=1
            if idx in eliminar:
                i=b["end"]; continue
            if idx in reemplazos:
                salida.append(reemplazar_categoria(b["extinf"],reemplazos[idx]))
                i=b["start"]+1; continue
            salida.extend(lineas[b["start"]:b["end"]]); i=b["end"]; continue
        salida.append(lineas[i]); i+=1

    return salida,{
        "sin_nombre_eliminados":sin_nombre_eliminados,
        "total_otros_duplicados_eliminados":duplicados_eliminados,
        "total_otros_movidos":sum(movidos.values()),
        "movidos_por_categoria":dict(movidos),
    }

def obtener_respuesta_fuente(session, url, timeout=30):
    """Descarga M3U.CL con variantes HTTP normales; no elude controles de acceso."""
    from urllib.parse import urlparse

    host = (urlparse(url).hostname or "").lower()
    if host != "m3u.cl" and not host.endswith(".m3u.cl"):
        respuesta = session.get(url, timeout=timeout)
        respuesta.raise_for_status()
        return respuesta

    variantes = [
        {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36",
         "Accept": "text/plain, application/vnd.apple.mpegurl, application/x-mpegURL, */*"},
        {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36",
         "Accept": "text/plain, application/vnd.apple.mpegurl, application/x-mpegURL, */*",
         "Referer": "https://m3u.cl/"},
        {"User-Agent": "IPTV-Chile-Source-Audit/1.0", "Accept": "*/*", "Referer": "https://m3u.cl/"},
    ]
    ultimo_error = None
    for headers in variantes:
        try:
            respuesta = session.get(url, timeout=timeout, headers=headers)
            respuesta.raise_for_status()
            if not respuesta.text.lstrip("\ufeff \r\n").startswith("#EXTM3U"):
                raise ValueError("M3U.CL respondió sin cabecera #EXTM3U")
            return respuesta
        except Exception as exc:
            ultimo_error = exc

    # M3U.CL publica la lista LATAM en su página, pero el archivo estático
    # puede faltar en su servidor. En ese caso se reconstruye desde los datos
    # públicos de esa misma página; nunca se sustituye por otra fuente.
    if urlparse(url).path.lower() == "/lista/latam.m3u":
        try:
            from m3ucl_html_fallback import LATAM_PAGE, build_latam_m3u

            pagina = session.get(LATAM_PAGE, timeout=timeout, headers=variantes[1])
            pagina.raise_for_status()
            contenido = build_latam_m3u(pagina.text)
            respuesta = requests.Response()
            respuesta.status_code = 200
            respuesta.url = getattr(pagina, "url", LATAM_PAGE)
            respuesta.encoding = "utf-8"
            respuesta._content = contenido
            return respuesta
        except Exception as fallback_error:
            ultimo_error = RuntimeError(
                f"endpoint M3U y fallback HTML oficial fallaron: {fallback_error}"
            )
    raise RuntimeError(f"M3U.CL no entregó una playlist válida tras {len(variantes)} variantes HTTP: {ultimo_error}")


def debe_omitir_identidad_pluto(fuente, identidad, ids_pluto_fuentes):
    """Omit duplicate IDs from regional catalogs, but keep distinct URLs from the curated alternative source."""
    return bool(
        identidad
        and identidad in ids_pluto_fuentes
        and fuente != FUENTE_PLUTO_COMPETENCIA
    )


def agregar_bloque(canal, destino, urls_globales, bloques):
    url = canal["url"].strip()
    if url in urls_globales:
        return False
    bloques.append({
        "categoria": destino,
        "bloque": construir_bloque(canal, destino),
    })
    urls_globales.add(url)
    return True

def sincronizar_enlaces_existentes(lineas, canales_destinados):
    return _sincronizar_enlaces_existentes(
        lineas,
        canales_destinados,
        normalizar=normalizar,
        normalizar_nombre=normalizar_nombre_canal,
        extraer_nombre=extraer_nombre,
        extraer_categoria=extraer_categoria,
        reemplazar_categoria=reemplazar_categoria,
        url_es_valida=url_es_valida,
    )


def insertar_bloques(lineas, bloques):
    if not bloques:
        return lineas
    resultado = list(lineas)
    agrupados = {}
    for item in bloques:
        clave = normalizar(item["categoria"])
        agrupados.setdefault(clave, {
            "categoria": item["categoria"],
            "bloques": [],
        })
        agrupados[clave]["bloques"].append(item["bloque"])

    posiciones = []
    for datos in agrupados.values():
        rango = encontrar_rango_categoria(resultado, datos["categoria"])
        if rango:
            posiciones.append((rango[1] + 1, datos["bloques"]))
        else:
            # Regla estricta: las fuentes complementan; nunca crean carpetas.
            # Si la categoría no existe en la principal, se omiten esos bloques.
            continue

    for posicion, bloques_cat in sorted(posiciones, key=lambda x: x[0], reverse=True):
        insertar = []
        for bloque in bloques_cat:
            insertar.extend(bloque)
        resultado[posicion:posicion] = insertar
    return resultado


def reubicar_bloques_pluto_sin_reordenar_principal(lineas):
    """
    Consolida físicamente los bloques Pluto en su carpeta destino.

    IMPORTANTE:
      - Solo se mueven bloques cuyo URL es Pluto.
      - Todo bloque no-Pluto conserva su orden relativo exacto.
      - Dentro de cada carpeta, los Pluto conservan su orden relativo.
      - No se aplica ningún orden global de carpetas.
      - No se cambian URLs, nombres, logos ni metadatos.
    """
    prefijo = []
    bloques = []
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            i += 1
            continue

        inicio = i
        extinf = lineas[i]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1

        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            bloque = lineas[inicio:j + 1]
            url_bloque = lineas[j].strip()
            identidad = extraer_pluto_id(url_bloque)
            if not identidad:
                m_identidad = re.search(r'tvg-id="([a-f0-9]{20,})"', extinf, re.I)
                identidad = m_identidad.group(1).lower() if m_identidad else ""
            bloques.append({
                "lineas": bloque,
                "categoria": extraer_categoria(extinf),
                "url": url_bloque,
                "id": identidad,
                "after": [],
                "original": len(bloques),
            })
            i = j + 1
        else:
            prefijo.extend(lineas[inicio:j])
            i = j

    pluto = [b for b in bloques if es_url_pluto(b["url"])]

    # Algunas alternativas MX usan CDN que no contiene "pluto" en la URL.
    # Si su nombre/ID corresponde a un canal base Pluto, se consideran parte
    # del mismo bloque para que no queden separadas en no_pluto.
    ids_base_pluto = {
        b["id"] for b in pluto if b.get("id")
    }
    nombres_base_pluto = {
        (normalizar(b["categoria"]), normalizar(extraer_nombre(b["lineas"][0])))
        for b in pluto
        if not re.search(r"\(OPCIÓN\s+\d+\)$", extraer_nombre(b["lineas"][0]), re.I)
    }
    for bloque in bloques:
        nombre = extraer_nombre(bloque["lineas"][0])
        m_opcion = re.search(r"\s*\(OPCIÓN\s+\d+\)$", nombre, re.I)
        if not m_opcion or bloque in pluto:
            continue
        nombre_base = re.sub(r"\s*\(OPCIÓN\s+\d+\)$", "", nombre, flags=re.I).strip()
        coincide_base = (
            (bloque.get("id") and bloque["id"] in ids_base_pluto)
            or (normalizar(bloque["categoria"]), normalizar(nombre_base)) in nombres_base_pluto
        )
        if coincide_base:
            pluto.append(bloque)

    if not pluto:
        return lineas, 0, {}

    no_pluto = [b for b in bloques if b not in pluto]

    # Agrupa cada OPCIÓN junto a su canal base usando el ID Pluto compartido.
    # Así el siguiente ciclo de actualización no separa las alternativas.
    pluto_principales = []
    for bloque in pluto:
        nombre = extraer_nombre(bloque["lineas"][0])
        es_opcion = bool(re.search(r"\(OPCIÓN\s+\d+\)$", nombre, re.I))
        if es_opcion:
            nombre_base = re.sub(r"\s*\(OPCIÓN\s+\d+\)$", "", nombre, flags=re.I).strip()
            base = next((
                candidato for candidato in pluto
                if candidato is not bloque
                and not re.search(r"\(OPCIÓN\s+\d+\)$", extraer_nombre(candidato["lineas"][0]), re.I)
                and normalizar(candidato["categoria"]) == normalizar(bloque["categoria"])
                and (
                    (bloque.get("id") and candidato.get("id") == bloque.get("id"))
                    or normalizar(extraer_nombre(candidato["lineas"][0])) == normalizar(nombre_base)
                )
            ), None)
            if base is not None:
                base["after"].append(bloque)
                continue
        pluto_principales.append(bloque)

    # Pluto por categoría, manteniendo exactamente el orden original.
    por_categoria = defaultdict(list)
    primera_original = {}
    for b in pluto_principales:
        clave = normalizar(b["categoria"])
        por_categoria[clave].append(b)
        primera_original.setdefault(clave, b["original"])

    # Posición de inserción: después del último bloque NO-Pluto de la
    # categoría. Si la categoría solo contiene Pluto, se conserva la
    # posición aproximada del primer Pluto que había en ella.
    inserciones = []
    for clave, pluto_bloques in por_categoria.items():
        indices_no_pluto = [
            idx for idx, b in enumerate(no_pluto)
            if normalizar(b["categoria"]) == clave
        ]

        if indices_no_pluto:
            posicion = indices_no_pluto[-1] + 1
        else:
            posicion = sum(
                1 for b in no_pluto
                if b["original"] < primera_original[clave]
            )

        inserciones.append((
            posicion,
            primera_original[clave],
            pluto_bloques,
        ))

    # Insertar de atrás hacia adelante para no alterar las posiciones
    # calculadas. En una misma posición se conserva el orden original
    # entre categorías Pluto.
    inserciones.sort(key=lambda x: (x[0], x[1]), reverse=True)
    resultado = list(no_pluto)
    movidos = 0
    por_categoria_movidos = defaultdict(int)

    posiciones_originales = {
        id(b): idx for idx, b in enumerate(bloques)
    }

    for posicion, _, pluto_bloques in inserciones:
        for offset, b in enumerate(pluto_bloques):
            resultado.insert(posicion + offset, b)
            if posiciones_originales[id(b)] != posicion + offset:
                movidos += 1
                por_categoria_movidos[b["categoria"]] += 1

    salida = list(prefijo)
    for b in resultado:
        salida.extend(b["lineas"])
        for alternativa in b.get("after", []):
            salida.extend(alternativa["lineas"])

    return salida, movidos, dict(por_categoria_movidos)

# Catálogo amplio de carpetas-país: todas se ordenan al final aunque aún
# no exista una fuente dedicada en PAIS_POR_FUENTE.
PAISES_ORDEN_FINAL = {
    "afganistan", "albania", "alemania", "andorra", "angola",
    "antigua y barbuda", "arabia saudita", "argelia", "argentina",
    "armenia", "australia", "austria", "azerbaiyan", "bahamas",
    "banglades", "barbados", "barein", "belgica", "belice", "benin",
    "bielorrusia", "birmania", "bolivia", "bosnia y herzegovina",
    "botsuana", "brasil", "brazil", "brunei", "bulgaria", "burkina faso",
    "burundi", "butan", "cabo verde", "camboya", "camerun", "canada",
    "catar", "chad", "chipre", "chile", "china", "colombia", "comoras",
    "corea del norte", "corea del sur", "costa de marfil", "costa rica",
    "croacia", "cuba", "dinamarca", "dominica", "ecuador", "egipto",
    "el salvador", "emiratos arabes unidos", "eritrea", "eslovaquia",
    "eslovenia", "espana", "spain", "estados unidos", "estonia",
    "esuatini", "etiopia", "filipinas", "finlandia", "fiyi", "francia",
    "gabon", "gambia", "georgia", "ghana", "granada", "grecia",
    "guatemala", "guinea", "guinea ecuatorial", "guinea-bisau", "guyana",
    "haiti", "honduras", "hungria", "india", "indonesia", "irak",
    "iran", "irlanda", "islandia", "islas marshall", "islas salomon",
    "israel", "italia", "jamaica", "japon", "jordania", "kazajistan",
    "kenia", "kirguistan", "kiribati", "kuwait", "laos", "lesoto",
    "letonia", "libano", "liberia", "libia", "liechtenstein", "lituania",
    "luxemburgo", "madagascar", "malasia", "malaui", "maldivas", "mali",
    "malta", "marruecos", "mauricio", "mauritania", "mexico", "micronesia",
    "moldavia", "monaco", "mongolia", "montenegro", "mozambique", "namibia",
    "nauru", "nepal", "nicaragua", "niger", "nigeria", "noruega",
    "nueva zelanda", "oman", "paises bajos", "pakistan", "palaos",
    "palestina", "panama", "papua nueva guinea", "paraguay", "peru",
    "polonia", "portugal", "puerto rico", "reino unido", "republica centroafricana",
    "republica checa", "republica democratica del congo",
    "republica dominicana", "ruanda", "rumania", "rusia", "samoa",
    "san cristobal y nieves", "san marino", "san vicente y las granadinas",
    "santa lucia", "santo tome y principe", "senegal", "serbia",
    "seychelles", "sierra leona", "singapur", "siria", "somalia",
    "sri lanka", "sudafrica", "sudan", "sudan del sur", "suecia",
    "suiza", "surinam", "tailandia", "taiwan", "tanzania", "tayikistan",
    "timor oriental", "togo", "tonga", "trinidad y tobago", "tunez",
    "turkmenistan", "turquia", "tuvalu", "ucrania", "uganda", "uruguay",
    "uzbekistan", "vanuatu", "vaticano", "venezuela", "vietnam", "yemen",
    "yibuti", "zambia", "zimbabue",
}
ORDEN_PAISES_SOLICITADO = [
    "espana", "argentina", "peru", "bolivia", "venezuela", "ecuador",
    "costa rica", "colombia", "mexico", "brasil", "republica dominicana",
    "paraguay", "honduras", "guatemala", "el salvador", "panama", "uruguay",
]
ORDEN_PAISES_INDICE = {pais: indice for indice, pais in enumerate(ORDEN_PAISES_SOLICITADO)}
ALIASES_PAISES_ORDEN = {"spain": "espana", "brazil": "brasil"}

def indice_orden_pais(categoria):
    clave = normalizar(categoria)
    if clave.startswith("el salvador"):
        clave = "el salvador"
    clave = ALIASES_PAISES_ORDEN.get(clave, clave)
    return ORDEN_PAISES_INDICE.get(clave, len(ORDEN_PAISES_SOLICITADO))


# Alias de países: evita que "Brasil/Brazil" o "España/Spain" terminen
# en bloques físicos separados. La categoría visible queda en español.
PAISES_CANONICOS = {
    "brazil": "brasil",
    "spain": "espana",
}

# Alias físicos que nunca deben volver a generar carpetas separadas.
CATEGORIAS_CANONICAS = {
    "el salvador - tcs": "el salvador",
    "documentales y cultura": "documentales",
}


def limpiar_pluto_categorias_canonicas(lineas, session, identidades_protegidas=None):
    """Alinea categorías canónicas sin borrar señales históricas protegidas."""
    try:
        r = session.get(FUENTE_PLUTO_CANONICA, timeout=30)
        r.raise_for_status()
        fuente = parsear_m3u(r.text)
    except Exception as e:
        print(f"  -> AVISO: no se pudo consultar Pluto LATAM para la limpieza canónica: {e}")
        return lineas, 0, 0

    identidades_protegidas = set(identidades_protegidas or ())
    canonicos = {}
    for canal in fuente:
        cat = normalizar(canal.get("categoria", ""))
        if cat not in PLUTO_CATEGORIAS_CANONICAS:
            continue
        identidad = identidad_pluto(canal.get("extinf", ""), canal.get("url", ""))
        if identidad:
            canonicos.setdefault(identidad, canal.get("categoria", ""))

    # La fuente curada amplía Competencia sin importar catálogos completos de otros mercados.
    # Si falla, se conserva la maestra sin borrar canales.
    if FUENTE_PLUTO_COMPETENCIA:
        try:
            r_curada = session.get(FUENTE_PLUTO_COMPETENCIA, timeout=30)
            r_curada.raise_for_status()
            for canal in parsear_m3u(r_curada.text):
                cat = normalizar(canal.get("categoria", ""))
                if cat not in PLUTO_CATEGORIAS_CANONICAS:
                    continue
                identidad = identidad_pluto(canal.get("extinf", ""), canal.get("url", ""))
                if identidad:
                    canonicos.setdefault(identidad, canal.get("categoria", ""))
        except Exception as e:
            print(f"  -> AVISO: no se pudo cargar Competencia curada; no se eliminan canales: {e}")
            return lineas, 0, 0

    if not canonicos:
        return lineas, 0, 0

    salida = []
    eliminados = 0
    movidos = 0
    preservados_sin_catalogo = 0
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            salida.append(lineas[i])
            i += 1
            continue

        extinf = lineas[i]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1

        if j >= len(lineas) or not url_es_valida(lineas[j].strip()):
            salida.extend(lineas[i:j])
            i = j
            continue

        bloque = list(lineas[i:j + 1])
        cat = normalizar(extraer_categoria(extinf))

        if cat in PLUTO_CATEGORIAS_CANONICAS and es_url_pluto(lineas[j].strip()):
            identidad = identidad_pluto(extinf, lineas[j].strip())
            destino = canonicos.get(identidad)
            if not destino:
                if identidad in identidades_protegidas:
                    # Una fuente canónica incompleta no puede borrar una entrada
                    # que ya estaba publicada en la maestra de referencia.
                    preservados_sin_catalogo += 1
                    salida.extend(bloque)
                else:
                    # Las altas nuevas no autorizadas siguen sujetas a la
                    # limpieza canónica; no se relaja el filtro general.
                    eliminados += 1
                i = j + 1
                continue
            if normalizar(extraer_categoria(extinf)) != normalizar(destino):
                bloque[0] = reemplazar_categoria(extinf, destino)
                movidos += 1

        salida.extend(bloque)
        i = j + 1

    if preservados_sin_catalogo:
        print(
            "[PLUTO CANÓNICO] Señales históricas conservadas por ausencia "
            f"en el catálogo actual: {preservados_sin_catalogo}."
        )
    return salida, eliminados, movidos



def obtener_ids_pluto_canonicos(session):
    """Obtiene IDs canónicos de Retro/Paranormal desde LATAM y Competencia curada."""
    ids = set()
    try:
        r = session.get(FUENTE_PLUTO_CANONICA, timeout=30)
        r.raise_for_status()
        for canal in parsear_m3u(r.text):
            if normalizar(canal.get("categoria", "")) not in PLUTO_CATEGORIAS_CANONICAS:
                continue
            identidad = identidad_pluto(canal.get("extinf", ""), canal.get("url", ""))
            if identidad:
                ids.add(identidad)
    except Exception as e:
        print(f"  -> AVISO: no se pudo cargar el catálogo canónico Pluto LATAM: {e}")
    if FUENTE_PLUTO_COMPETENCIA:
        try:
            r_curada = session.get(FUENTE_PLUTO_COMPETENCIA, timeout=30)
            r_curada.raise_for_status()
            for canal in parsear_m3u(r_curada.text):
                if normalizar(canal.get("categoria", "")) not in PLUTO_CATEGORIAS_CANONICAS:
                    continue
                identidad = identidad_pluto(canal.get("extinf", ""), canal.get("url", ""))
                if identidad:
                    ids.add(identidad)
        except Exception as e:
            print(f"  -> AVISO: no se pudo cargar el catálogo curado de Competencia: {e}")
    return ids


def limpiar_extinf_huerfanos(lineas):
    """Elimina EXTINF sin URL causado por bloques consecutivos mal formados."""
    salida = []
    i = 0
    eliminados = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            salida.append(lineas[i])
            i += 1
            continue
        inicio = i
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1
        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            salida.extend(lineas[inicio:j + 1])
            i = j + 1
        else:
            eliminados += 1
            i = inicio + 1
    return salida, eliminados


def limpiar_duplicados_globales_y_carpetas_especiales(lineas):
    """
    Auditoría final de integridad:
      - elimina URLs exactas repetidas;
      - Telemundo Noticias y Sky Sports tienen prioridad si una misma URL
        aparece también en otra carpeta;
      - NO reclasifica canales por nombre (CNN, Women's Sports Network, etc.).
    """
    bloques = []
    prefijo = []
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            i += 1
            continue

        inicio = i
        extinf = lineas[i]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1

        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            bloques.append({
                "lineas": lineas[inicio:j + 1],
                "extinf": extinf,
                "categoria": extraer_categoria(extinf),
                "nombre": extraer_nombre(extinf),
                "url": lineas[j].strip(),
                "orden": len(bloques),
            })
            i = j + 1
        else:
            prefijo.extend(lineas[inicio:j])
            i = j

    # Carpetas especiales: solo conservan sus señales propias.
    bloques_filtrados = []
    for b in bloques:
        cat = normalizar(b["categoria"])
        nombre = normalizar(b["nombre"])

        if cat == "telemundo noticias":
            if not (
                nombre.startswith("telemundo noticias")
                or nombre == "telemundo live stream schedule"
            ):
                continue

        if cat == "sky sports":
            if not nombre.startswith("sky sports"):
                continue

        if cat in CATEGORIAS_PAIS_NO_AUTORIZADAS:
            continue

        bloques_filtrados.append(b)

    bloques = bloques_filtrados

    preferidos = {}
    for b in bloques:
        cat = normalizar(b["categoria"])
        if cat in {"telemundo noticias", "sky sports"}:
            preferidos.setdefault(b["url"], b)

    vistos = set()
    duplicados = 0
    salida = list(prefijo)

    for b in bloques:
        if b["url"] in preferidos and preferidos[b["url"]] is not b:
            duplicados += 1
            continue
        if b["url"] in vistos:
            duplicados += 1
            continue
        vistos.add(b["url"])
        salida.extend(b["lineas"])

    return salida, duplicados, {}


def ordenar_y_normalizar_carpetas(lineas):
    """
    Ordena y normaliza las carpetas de la principal sin cambiar URLs.

    Reglas:
      - CHILE queda primero.
      - INFANTIL e INFANTILES se unifican en INFANTILES.
      - TEEN se unifica en INFANTILES.
      - NOTICIAS se unifica en INFORMATIVOS.
      - Las carpetas de países, incluido El Salvador - TCS, quedan al final.
      - Dentro de cada carpeta se conserva el orden actual de sus canales.
    """
    bloques = []
    prefijo = []
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            i += 1
            continue

        inicio = i
        extinf = lineas[i]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1

        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            bloques.append({
                "extinf": extinf,
                "nombre": extraer_nombre(extinf),
                "categoria": extraer_categoria(extinf),
                "lineas": lineas[inicio:j + 1],
                "orden": len(bloques),
            })
            i = j + 1
        else:
            prefijo.extend(lineas[inicio:j])
            i = j

    # UNIFICACIÓN FIJA: El Salvador TCS + El Salvador -> EL Salvador.
    # Solo actúa si al menos una variante ya existe; nunca crea una carpeta
    # desde cero.
    el_salvador_variantes = {
        normalizar("el salvador"),
        normalizar("el salvador - tcs"),
        normalizar("el salvador tcs"),
    }
    el_salvador_habilitado = any(
        normalizar(b["categoria"]) in el_salvador_variantes
        for b in bloques
    )
    if el_salvador_habilitado:
        for b in bloques:
            if normalizar(b["categoria"]) in el_salvador_variantes:
                b["categoria"] = "EL Salvador"
                b["extinf"] = reemplazar_categoria(b["extinf"], "EL Salvador")
                b["lineas"][0] = b["extinf"]

    categorias = []
    grupos = {}
    cambios = {
        "infantil_a_infantiles": 0,
        "teen_a_infantiles": 0,
        "noticias_a_informativos": 0,
    }

    # Determinar primero las categorías canónicas existentes.
    cat_infantiles = next(
        (b["categoria"] for b in bloques
         if normalizar(b["categoria"]) == "infantiles"),
        None,
    )
    cat_informativos = next(
        (b["categoria"] for b in bloques
         if normalizar(b["categoria"]) in {"noticieros", "informativos"}),
        None,
    )

    for b in bloques:
        cat_norm = normalizar(b["categoria"])
        destino = b["categoria"]

        if cat_norm in {"infantil", "infantiles", "teen"} and cat_infantiles:
            destino = cat_infantiles
            if cat_norm == "infantil":
                cambios["infantil_a_infantiles"] += 1
            elif cat_norm == "teen":
                cambios["teen_a_infantiles"] += 1

        elif cat_norm == "noticias" and cat_informativos:
            destino = cat_informativos
            cambios["noticias_a_informativos"] += 1

        elif cat_norm == "documentales":
            destino_doc = buscar_categoria_existente("Documentales", [x["categoria"] for x in bloques])
            if destino_doc:
                destino = destino_doc

        if destino != b["categoria"]:
            b["extinf"] = reemplazar_categoria(b["extinf"], destino)
            b["lineas"][0] = b["extinf"]
            b["categoria"] = destino

        clave = normalizar(destino)
        # Unificar alias de categorías antes de crear el grupo físico.
        clave_canonica = CATEGORIAS_CANONICAS.get(clave, clave)
        clave_canonica = PAISES_CANONICOS.get(clave_canonica, clave_canonica)
        if clave_canonica != clave:
            nombres_canonicos = {
                "el salvador": "El Salvador",
                "documentales y cultura": "Documentales",
                "brasil": "Brasil",
                "espana": "España",
            }
            destino_canonico = nombres_canonicos.get(clave_canonica, destino)
            existente_canonico = buscar_categoria_existente(destino_canonico, [x["categoria"] for x in bloques])
            if existente_canonico:
                destino_canonico = existente_canonico
                b["extinf"] = reemplazar_categoria(b["extinf"], destino_canonico)
                b["lineas"][0] = b["extinf"]
                b["categoria"] = destino_canonico
                destino = destino_canonico
                clave = clave_canonica

        if clave not in grupos:
            grupos[clave] = {
                "categoria": destino,
                "bloques": [],
                "primera_orden": b["orden"],
            }
            categorias.append(clave)
        grupos[clave]["bloques"].append(b)

    # Orden maestro ACTUAL. Se obtuvo de la última estructura correcta
    # antes de la reorganización accidental. NO usar la lista antigua como
    # plantilla de carpetas: solo sirve para auditar dónde pertenece cada canal.
    ORDEN_MAESTRO_ACTUAL = [
        "chile",
        "anime",
        "competencia",
        "infantiles",
        "entretenimiento",
        "peliculas",
        "entretenimiento premium",
        "peliculas premium",
        "documentales",
        "doramas",
        "comedia",
        "south park",
        "noticieros",
        "deportes",
        "musica",
        "reality",
        "retro",
        "series",
        "novelas",
        "cine",
        "cultura",
        "curiosidad",
        "fashion",
        "investigacion",
        "estilo de vida",
        "zona paranormal",
        "lg channels",
        "dsports",
        "espn",
        "fifa+",
        "fox",
        "fox sports",
        "movistar deportes",
        "sky sports",
        "sony channels",
        "tigo sports / fox",
        "win sports",
        "canela tv",
        "rakuten tv",
        "run:time tv",
        "freetv",
        "religiosos",
    ]
    orden_indice = {cat: i for i, cat in enumerate(ORDEN_MAESTRO_ACTUAL)}

    # Los países van al final en el orden editorial explícito; otros países
    # reconocidos se mantienen después, conservando su orden de primera aparición.
    def prioridad(cat_key, primera_orden):
        if cat_key in orden_indice:
            return (10, orden_indice[cat_key])
        clave_pais = "el salvador" if cat_key.startswith("el salvador") else ALIASES_PAISES_ORDEN.get(cat_key, cat_key)
        if clave_pais in ORDEN_PAISES_INDICE:
            return (100, ORDEN_PAISES_INDICE[clave_pais])
        if cat_key in PAISES_ORDEN_FINAL:
            return (101, primera_orden)
        return (50, primera_orden)

    grupos_ordenados = sorted(
        grupos.values(),
        key=lambda g: prioridad(normalizar(g["categoria"]), g["primera_orden"]),
    )

    salida = list(prefijo)
    for grupo in grupos_ordenados:
        for b in grupo["bloques"]:
            salida.extend(b["lineas"])

    return salida, cambios


def consolidar_bloques_por_categoria(lineas):
    """Fusión final determinista: una sola sección física por categoría."""
    prefijo = []
    grupos = {}
    orden = []
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not grupos:
                prefijo.append(lineas[i])
            i += 1
            continue

        inicio = i
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1

        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            bloque = lineas[inicio:j + 1]
            categoria = extraer_categoria(lineas[i])
            clave = normalizar(categoria)
            if clave not in grupos:
                grupos[clave] = {"categoria": categoria, "bloques": []}
                orden.append(clave)
            grupos[clave]["bloques"].append(bloque)
            i = j + 1
        else:
            i = j

    salida = list(prefijo)
    for clave in orden:
        for bloque in grupos[clave]["bloques"]:
            salida.extend(bloque)

    return salida, len(orden)


def extraer_bloques_no_pluto_por_url(lineas):
    """Captura el estado inicial no-Pluto para impedir pérdidas accidentales."""
    resultado = {}
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            i += 1
            continue
        inicio = i
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1
        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            bloque = lineas[inicio:j + 1]
            url = lineas[j].strip()
            if not es_url_pluto(url):
                resultado.setdefault(url, bloque)
        i = j + 1 if j < len(lineas) and url_es_valida(lineas[j].strip()) else j
    return resultado


def restaurar_no_pluto_existente(lineas, iniciales):
    """
    Restaura canales históricos que desaparecieron por una limpieza accidental.

    Una URL antigua no se restaura si la misma identidad sigue publicada con
    una URL nueva. Así la autorrenovación de enlaces no vuelve a introducir
    streams obsoletos como duplicados.
    """
    # Compatibilidad: algunos callers históricos y pruebas entregan la M3U
    # completa; el orquestador nuevo entrega el índice URL -> bloque.
    # Normalizar aquí evita AttributeError y mantiene una sola ruta de restauración.
    if isinstance(iniciales, (list, tuple)):
        iniciales = extraer_bloques_no_pluto_por_url(iniciales)
    elif not isinstance(iniciales, dict):
        raise TypeError(
            "iniciales debe ser una M3U (lista de líneas) o un mapa URL -> bloque"
        )

    urls_actuales = mapa_urls_principal(lineas)
    categorias = categorias_de_lineas(lineas)
    bloques_por_categoria = defaultdict(list)
    ids_actuales = set()
    nombres_actuales = defaultdict(set)

    # Índice de identidades ya presentes en la salida actual.
    for bloque_actual in extraer_bloques_no_pluto_por_url(lineas).values():
        extinf_actual = bloque_actual[0]
        match_actual = re.search(r'tvg-id="([^"]+)"', extinf_actual, re.I)
        id_actual = normalizar(match_actual.group(1)) if match_actual and match_actual.group(1).strip() else ""
        nombre_actual = normalizar_nombre_canal(extraer_nombre(extinf_actual))
        categoria_actual = normalizar(extraer_categoria(extinf_actual))
        if id_actual:
            ids_actuales.add(id_actual)
        if nombre_actual:
            nombres_actuales[(categoria_actual, nombre_actual)].add(id_actual)

    restaurados = 0
    for url, bloque in iniciales.items():
        if url in urls_actuales:
            continue

        extinf = bloque[0]
        match = re.search(r'tvg-id="([^"]+)"', extinf, re.I)
        id_anterior = normalizar(match.group(1)) if match and match.group(1).strip() else ""
        nombre_anterior = normalizar_nombre_canal(extraer_nombre(extinf))
        categoria_anterior = normalizar(extraer_categoria(extinf))

        # Una URL primaria antigua no se resucita si el ID sigue presente.
        # Las alternativas explícitas [Opc.N] sí se conservan como opciones independientes.
        es_alternativa = bool(re.search(
            r"\[\s*(?:opc(?:i[oó]n)?\.?|option)\s*\d+\s*\]|\(\s*(?:opci[oó]n|option)\s*\d+\s*\)",
            extinf,
            re.I,
        ))
        if id_anterior and id_anterior in ids_actuales and not es_alternativa:
            continue

        # Sin ID estable, solo se acepta una coincidencia inequívoca por
        # nombre+categoría y cuando una de las dos versiones carece de ID.
        candidatos = nombres_actuales.get((categoria_anterior, nombre_anterior), set())
        if nombre_anterior and len(candidatos) == 1:
            id_actual = next(iter(candidatos))
            if not id_anterior or not id_actual:
                continue

        categoria_original = extraer_categoria(extinf)
        categoria_normalizada = normalizar(categoria_original)
        # Estas categorías se eliminan mediante reglas explícitas del proyecto;
        # la protección de no-regresión no debe resucitarlas.
        if (
            not categoria_normalizada
            or categoria_normalizada in {"total", "otros", "telemundo noticias", "sky sports"}
            or categoria_normalizada in CATEGORIAS_PAIS_NO_AUTORIZADAS
        ):
            continue

        destino = buscar_categoria_existente(categoria_original, categorias)

        # Si la carpeta histórica ya no existe, conservar el canal en su
        # categoría original al final de la M3U en vez de eliminarlo.
        if not destino:
            aliases = {
                "chile": "CHILE",
                "infantil": "INFANTILES",
                "teen": "INFANTILES",
                "noticias": "NOTICIEROS",
                "informativos": "NOTICIEROS",
                "tecnologia": "ENTRETENIMIENTO",
            }
            destino = buscar_categoria_existente(
                aliases.get(normalizar(categoria_original), categoria_original),
                categorias,
            ) or categoria_original

        if not destino:
            continue

        bloque_restaurado = list(bloque)
        bloque_restaurado[0] = reemplazar_categoria(extinf, destino)
        bloques_por_categoria[destino].append(bloque_restaurado)
        urls_actuales.add(url)
        restaurados += 1

    for categoria, bloques in bloques_por_categoria.items():
        rango = encontrar_rango_categoria(lineas, categoria)
        insertar = []
        for bloque in bloques:
            insertar.extend(bloque)
        if not rango:
            # La carpeta original ya no existe en el catálogo actual: reactivar
            # el group-title histórico al final de la playlist.
            lineas.extend(insertar)
            categorias.add(normalizar(categoria))
            continue
        # rango[1] apunta al último EXTINF, no al final del bloque.
        # Avanzar hasta la URL para no insertar metadatos entre EXTINF y stream.
        posicion = rango[1] + 1
        while posicion < len(lineas) and lineas[posicion].startswith("#") and not lineas[posicion].startswith("#EXTINF"):
            posicion += 1
        if posicion < len(lineas) and url_es_valida(lineas[posicion].strip()):
            posicion += 1
        lineas[posicion:posicion] = insertar

    return lineas, restaurados


def firma_orden_canales(lineas):
    """Orden de primera aparición por tvg-id o por grupo/nombre cuando falta."""
    orden = []
    vistos = set()
    for linea in lineas:
        if not linea.startswith("#EXTINF"):
            continue
        match = re.search(r'tvg-id="([^"]+)"', linea, re.I)
        channel_id = tvg_id_valido(match.group(1)) if match and match.group(1).strip() else ""
        if channel_id:
            clave = "id:" + channel_id
        else:
            clave = "name:" + normalizar(extraer_categoria(linea)) + ":" + normalizar_nombre_canal(extraer_nombre(linea))
        if clave != "name::" and clave not in vistos:
            vistos.add(clave)
            orden.append(clave)
    return orden


def restaurar_orden_original_por_categoria(lineas, lineas_anteriores, categorias_reordenables=None, ids_pluto=None):
    """Restaura el orden previo de canales existentes y deja los nuevos al final.

    La principal puede fusionar carpetas o reubicar canales durante la
    normalización. Este paso conserva el orden relativo de todas las URLs que
    ya estaban publicadas, agrega los canales nuevos después y mantiene Pluto
    al final de cada categoría según su regla específica.
    """
    categorias_especiales = {
        normalizar(x) for x in (categorias_reordenables or set())
    }
    ids_pluto = {str(x).strip().lower().removeprefix("id:") for x in (ids_pluto or set())}

    def extraer_bloques(contenido):
        prefijo = []
        bloques = []
        i = 0
        while i < len(contenido):
            if not contenido[i].startswith("#EXTINF"):
                if not bloques:
                    prefijo.append(contenido[i])
                i += 1
                continue
            inicio = i
            j = i + 1
            while j < len(contenido) and contenido[j].startswith("#") and not contenido[j].startswith("#EXTINF"):
                j += 1
            if j < len(contenido) and url_es_valida(contenido[j].strip()):
                extinf = contenido[inicio]
                bloques.append({
                    "categoria": normalizar(extraer_categoria(extinf)),
                    "url": contenido[j].strip(),
                    "lineas": contenido[inicio:j + 1],
                    "orden_actual": len(bloques),
                    "tvg_id": (
                        tvg_id_valido(re.search(r'tvg-id="([^"]+)"', extinf, re.I).group(1))
                        if re.search(r'tvg-id="([^"]+)"', extinf, re.I)
                        else ""
                    ),
                })
                i = j + 1
            else:
                i = j
        return prefijo, bloques

    _, anteriores = extraer_bloques(lineas_anteriores)
    prefijo, actuales = extraer_bloques(lineas)
    if not actuales:
        return lineas

    def categoria_canonica(categoria):
        key = normalizar(categoria)
        key = normalizar(CATEGORIAS_CANONICAS.get(key, key))
        key = normalizar(PAISES_CANONICOS.get(key, key))
        return key

    # Si una fuente entrega varias señales con IDs distintos bajo el mismo
    # nombre (p. ej. Canal Capital | CO, IDs 115 y 495), no deben heredar
    # todas la posición de un único alias histórico sin ID. Cada ID conserva
    # su posición propia; el fallback por nombre queda reservado al caso
    # inequívoco de una sola señal actual con ID (p. ej. C y G TV).
    ids_actuales_por_nombre = defaultdict(set)
    for bloque_actual in actuales:
        extinf_actual = bloque_actual["lineas"][0]
        id_actual, nombre_actual = (
            tvg_id_valido(re.search(r'tvg-id="([^"]+)"', extinf_actual, re.I).group(1))
            if re.search(r'tvg-id="([^"]+)"', extinf_actual, re.I)
            else "",
            normalizar_nombre_canal(extraer_nombre(extinf_actual)),
        )
        if id_actual and nombre_actual:
            ids_actuales_por_nombre[
                (categoria_canonica(extraer_categoria(extinf_actual)), nombre_actual)
            ].add(id_actual)

    def identidad(extinf):
        match = re.search(r'tvg-id="([^"]+)"', extinf, re.I)
        channel_id = tvg_id_valido(match.group(1)) if match and match.group(1).strip() else ""
        nombre = normalizar_nombre_canal(extraer_nombre(extinf))
        return channel_id, nombre

    # Índices separados por ID y nombre. El nombre solo sirve de fallback
    # cuando una de las dos versiones carece de tvg-id; dos IDs distintos
    # nunca heredan el orden por compartir una etiqueta.
    orden_por_categoria_id = defaultdict(list)
    orden_por_categoria_nombre = defaultdict(list)
    orden_por_categoria_url = defaultdict(list)
    identidad_anterior = []
    opciones_sin_base = defaultdict(list)
    categorias_con_base = set()

    def registrar_rango_original(categoria_original, channel_id, nombre, index, item):
        if channel_id:
            orden_por_categoria_id[(categoria_original, channel_id)].append(index)
        if nombre:
            orden_por_categoria_nombre[(categoria_original, nombre)].append(index)
        url_original = (item.get("url") or "").strip()
        if url_original:
            orden_por_categoria_url[(categoria_original, url_original)].append(index)

    for index, item in enumerate(anteriores):
        extinf = item["lineas"][0]
        categoria_original = categoria_canonica(extraer_categoria(extinf))
        channel_id, nombre = identidad(extinf)
        identidad_anterior.append((categoria_original, channel_id, nombre, index))
        nombre_original = extraer_nombre(extinf)
        es_alternativa_original = (
            bool(re.search(
                r"(?:\[\s*(?:opc(?:ion)?\.?|option)\s*\d+\s*\]|"
                r"\(\s*(?:opc(?:ion)?\.?|option)\s*\d+\s*\))$",
                nombre_original,
                re.I,
            ))
            and not bool(re.match(
                r"^cartoonito\s+hd\s*\(\s*opc\.?\s*\d+\s*\)$",
                nombre_original,
                re.I,
            ))
        )
        clave_nombre = (categoria_original, nombre)
        if es_alternativa_original:
            opciones_sin_base[clave_nombre].append((index, channel_id, item))
            continue
        categorias_con_base.add(clave_nombre)
        registrar_rango_original(categoria_original, channel_id, nombre, index, item)

    # Si la maestra histórica solo tenía alternativas y no un canal base,
    # la primera opción actúa como ancla de posición. Si sí existía base, las
    # alternativas nunca adelantan el grupo respecto de ese canal principal.
    for clave_nombre, opciones in opciones_sin_base.items():
        if clave_nombre in categorias_con_base or not opciones:
            continue
        index, channel_id, item = min(opciones, key=lambda value: value[0])
        registrar_rango_original(clave_nombre[0], channel_id, clave_nombre[1], index, item)

    grupos = {}
    orden_grupos = []
    for bloque in actuales:
        categoria = bloque["categoria"]
        if categoria not in grupos:
            grupos[categoria] = []
            orden_grupos.append(categoria)
        grupos[categoria].append(bloque)

    salida = list(prefijo)
    for categoria in orden_grupos:
        bloques = grupos[categoria]
        if categoria in categorias_especiales:
            ordenados = bloques
        else:
            es_bloque_pluto = lambda b: (
                es_url_pluto(b["url"])
                or (b.get("tvg_id") and b["tvg_id"] in ids_pluto)
                or (extraer_pluto_id(b["url"]) in ids_pluto)
            )
            pluto = [b for b in bloques if es_bloque_pluto(b)]
            normales = [b for b in bloques if not es_bloque_pluto(b)]
            for bloque in normales:
                extinf = bloque["lineas"][0]
                categoria_actual = categoria_canonica(extraer_categoria(extinf))
                channel_id, nombre = identidad(extinf)
                # La URL exacta es la identidad más fuerte para conservar posición:
                # el proveedor puede cambiar tvg-id o corregir el nombre visible.
                url_candidates = orden_por_categoria_url.get(
                    (categoria_actual, bloque["url"].strip()),
                    [],
                ) if bloque.get("url") else []
                ranks = url_candidates if len(url_candidates) == 1 else []
                if not ranks:
                    ranks = (
                        list(orden_por_categoria_id.get((categoria_actual, channel_id), []))
                        if channel_id else []
                    )
                if ranks:
                    # Un tvg-id puede ser reasignado por una fuente aunque solo
                    # exista una aparición histórica. El ID por sí solo no basta:
                    # exige que también coincida el nombre normalizado.
                    coincidencias_id_nombre = [
                        idx for idx in ranks
                        if identidad_anterior[idx][2] == nombre
                    ]
                    ranks = (
                        [min(coincidencias_id_nombre)]
                        if coincidencias_id_nombre
                        else []
                    )
                if nombre:
                    candidates = orden_por_categoria_nombre.get((categoria_actual, nombre), [])
                    sin_id = [
                        idx for idx in candidates
                        if not identidad_anterior[idx][1]
                    ]
                    if channel_id and sin_id:
                        # Solo asociar por nombre si hay una única señal actual
                        # con ID para ese nombre. Varias IDs bajo el mismo nombre
                        # son opciones independientes (p. ej. Canal Capital 115/495)
                        # y deben conservar sus posiciones históricas propias.
                        ids_actuales = ids_actuales_por_nombre.get(
                            (categoria_actual, nombre), set()
                        )
                        if len(ids_actuales) <= 1:
                            ranks = [min([*ranks, *sin_id])] if ranks else [min(sin_id)]
                    elif not channel_id and len(candidates) == 1:
                        # Sin ID en ambas versiones, el nombre solo es seguro
                        # cuando existe una única coincidencia histórica.
                        # Si hay homónimos, una señal nueva no hereda posiciones.
                        ranks = candidates
                # Cuando hay homónimos/variantes sin ID (p. ej. Golden HD/SD),
                # la URL exacta es una identidad inequívoca y conserva el orden
                # histórico sin confundir canales que comparten nombre base.
                if not ranks and bloque.get("url"):
                    url_candidates = orden_por_categoria_url.get(
                        (categoria_actual, bloque["url"].strip()),
                        [],
                    )
                    if len(url_candidates) == 1:
                        ranks = url_candidates
                bloque["orden_original"] = min(ranks) if ranks else None
            existentes = [b for b in normales if b["orden_original"] is not None]
            nuevos = [b for b in normales if b["orden_original"] is None]
            existentes.sort(key=lambda b: b["orden_original"])
            # Mantener el orden actual entre los canales nuevos y entre los Pluto.
            ordenados = existentes + nuevos + pluto
        for bloque in ordenados:
            salida.extend(bloque["lineas"])

    return salida




def clave_familia_canal(nombre):
    """Identifica familias conocidas sin fusionar canales por prefijos genéricos."""
    texto = normalizar(nombre)
    anterior = None
    while texto != anterior:
        anterior = texto
        # Acepta OPCIÓN 3 con o sin corchetes y también cuando la resolución
        # aparece después: "Monster Jam [OPCIÓN 3] (720p)".
        texto = re.sub(
            r"\s*(?:\[|\()?\s*(?:opc(?:ion)?|option)\.?\s*\d+\s*(?:\]|\))?\s*$",
            "",
            texto,
        )
        texto = re.sub(r"\s+(?:hd|sd|fhd|uhd|4k|1080p|720p|576p|geo)$", "", texto)
        texto = re.sub(r"\s*\|\s*(?:cl|co|do|chile)$", "", texto)
    # "Wipeout" y "Wipe Out" son variantes del mismo programa.
    if texto.replace(" ", "") == "wipeout":
        return "familia:wipe out"
    if not texto:
        return ""

    # Fox Sports 2 y sus señales regionales son una sola familia editorial.
    # Evita que la señal genérica se trate como una familia nueva y desplace
    # las variantes históricas USA/Chile/México/Sur al validar o reagrupar.
    if re.fullmatch(r"fox sports 2(?:\s*\((?:usa|chile|mexico|sur)\))?", texto):
        return "familia:fox sports 2"

    # Franquicias y marcas cuya relación es explícita. No usar "TV", "Canal",
    # "Radio" o "Cine" como clave común: son términos genéricos.
    if texto.startswith("el chavo"):
        return "familia:el chavo"
    if texto.startswith("chespirito"):
        return "familia:chespirito"
    if texto == "tve" or texto.startswith("tve "):
        return "familia:tve"
    if texto == "comedy central" or texto.startswith("comedy central "):
        return "familia:comedy central"
    if texto.startswith("los simpson"):
        return "familia:los simpson"
    if texto.startswith(("dragon ball", "dragonball")):
        return "familia:dragon ball"
    if texto.startswith("naruto"):
        return "familia:naruto"
    if texto.startswith(("super campeones", "capitan tsubasa")):
        return "familia:super campeones"
    if texto.startswith(("caballeros del zodiaco", "saint seiya")):
        return "familia:caballeros del zodiaco"

    # Franquicias infantiles: las continuaciones y variantes de nombre se
    # mantienen junto a la serie base, aunque la fuente las entregue separadas.
    if texto.startswith("rugrats"):
        return "familia:rugrats"
    if texto.startswith("bob esponja"):
        return "familia:bob esponja"
    if texto.startswith("los padrinos magicos"):
        return "familia:los padrinos magicos"
    if texto.startswith(("paw patrol", "patrulla canina")):
        return "familia:paw patrol"
    if texto.startswith("baby shark"):
        return "familia:baby shark"
    if texto.startswith("el reino infantil"):
        return "familia:el reino infantil"
    if texto.startswith("las tortugas ninja"):
        return "familia:las tortugas ninja"
    if texto.startswith("kenan y kel"):
        return "familia:kenan y kel"
    if texto.startswith(("icarly", "nickelodeon icarly")):
        return "familia:icarly"
    if texto.startswith(("nick jr", "nick jr.", "nick junior")):
        return "familia:nick jr"
    if texto.startswith(("disney jr", "disney junior")):
        return "familia:disney jr"

    if texto.startswith(("telemundo", "caracol", "univision")):
        return "familia:" + texto.split()[0]

    # El resto solo se agrupa cuando el nombre base es el mismo
    # (por ejemplo, Comedy Central y Comedy Central HD).
    return "canal:" + texto

def agrupar_familias_por_categoria(lineas, lineas_anteriores=None):
    """Agrupa familias respetando su orden histórico e inserta novedades al final del grupo."""

    def extraer_bloques(datos):
        bloques = []
        pendientes = []
        i = 0
        while i < len(datos):
            if not datos[i].startswith("#EXTINF"):
                pendientes.append(datos[i])
                i += 1
                continue

            inicio = list(pendientes)
            pendientes.clear()
            inicio.append(datos[i])
            j = i + 1
            while j < len(datos) and datos[j].startswith("#") and not datos[j].startswith("#EXTINF"):
                inicio.append(datos[j])
                j += 1

            if j < len(datos) and url_es_valida(datos[j].strip()):
                url = datos[j].strip()
                inicio.append(datos[j])
                extinf = datos[i]
                categoria = normalizar(extraer_categoria(extinf))
                nombre = extraer_nombre(extinf)
                familia = clave_familia_canal(nombre)

                m_id = re.search(r'tvg-id="([^"]+)"', extinf, re.I)
                channel_id = tvg_id_valido(m_id.group(1)) if m_id else ""
                nombre_key = normalizar_nombre_canal(nombre)
                if not familia:
                    familia = (
                        f"sin-nombre:id:{channel_id}"
                        if channel_id else f"sin-nombre:url:{url}"
                    )
                # Normalizar primero evita que variantes acentuadas de
                # "Opción" queden fuera de la identidad y se ordenen antes
                # de la señal base al insertar alternativas nuevas.
                nombre_opcion = normalizar(nombre)
                # Quitar resolución antes de leer el número de opción.
                nombre_opcion = re.sub(
                    r"\s+(?:hd|sd|fhd|uhd|4k|1080p|720p|576p)$",
                    "",
                    nombre_opcion,
                    flags=re.I,
                )
                m_opcion = re.search(
                    r"(?:\[|\()?\s*(?:opcion|opc|option)\.?\s*(\d+)\s*(?:\]|\))?\s*$",
                    nombre_opcion,
                    re.I,
                )
                numero_opcion = int(m_opcion.group(1)) if m_opcion else 1
                if channel_id:
                    identidad = ("id", channel_id, numero_opcion)
                elif nombre_key:
                    identidad = ("nombre", nombre_key, numero_opcion)
                else:
                    identidad = ("url", url)

                bloques.append({
                    "categoria": categoria,
                    "familia": familia,
                    "identidad": identidad,
                    "lineas": inicio,
                })
                i = j + 1
            else:
                pendientes.extend(inicio)
                i = j

        return bloques, pendientes

    bloques, pendientes = extraer_bloques(lineas)
    originales, _ = extraer_bloques(lineas_anteriores or [])

    familias_originales = defaultdict(list)
    identidades_originales = defaultdict(set)
    for bloque in originales:
        categoria = bloque["categoria"]
        familia = bloque["familia"]
        if familia not in familias_originales[categoria]:
            familias_originales[categoria].append(familia)
        identidades_originales[categoria].add(bloque["identidad"])

    # Consolidar cada categoría en un único bloque antes de ordenar familias.
    # Una fuente puede insertar señales de un país entre dos segmentos del
    # mismo país; procesar segmentos por separado adelanta esas altas y rompe
    # el orden histórico de familias.
    bloques_por_categoria = defaultdict(list)
    orden_categorias = []
    for bloque in bloques:
        categoria = bloque["categoria"]
        if categoria not in bloques_por_categoria:
            orden_categorias.append(categoria)
        bloques_por_categoria[categoria].append(bloque)
    segmentos = [bloques_por_categoria[categoria] for categoria in orden_categorias]

    # Estas carpetas tienen un orden específico aplicado por otras reglas;
    # el agrupador debe respetarlo en vez de restaurar su orden histórico.
    categorias_orden_intencional = {
        normalizar("Entretenimiento"),
        normalizar("Anime"),
        normalizar("Noticieros"),
        # Las carpetas premium tienen orden editorial manual por franquicias.
        # Competencia usa el orden histórico de familias de la maestra y agrega
        # las familias nuevas al final, sin reordenar opciones de una familia.
        normalizar("Entretenimiento Premium"),
        normalizar("Películas Premium"),
    }

    salida = []
    for segmento in segmentos:
        categoria = segmento[0]["categoria"]
        familias = {}
        orden_familias_actual = []
        for bloque in segmento:
            familia = bloque["familia"]
            if familia not in familias:
                familias[familia] = []
                orden_familias_actual.append(familia)
            familias[familia].append(bloque)

        # Las carpetas premium tienen orden editorial manual por franquicias.
        # Se conserva literalmente la secuencia de bloques ya ordenada en la
        # playlist: reagrupar por clave aquí movería familias completas.
        if categoria in {
            normalizar("Entretenimiento Premium"),
            normalizar("Películas Premium"),
        }:
            for bloque in segmento:
                salida.extend(bloque["lineas"])
            continue

        if categoria in categorias_orden_intencional:
            orden_familias = orden_familias_actual
        else:
            orden_historico = [
                familia for familia in familias_originales.get(categoria, [])
                if familia in familias
            ]
            conjunto_historico = set(orden_historico)
            orden_familias = orden_historico + [
                familia for familia in orden_familias_actual
                if familia not in conjunto_historico
            ]

        identidades = identidades_originales.get(categoria, set())
        for familia in orden_familias:
            grupo = familias[familia]
            if categoria in categorias_orden_intencional:
                # Anime e Informativos conservan sus reglas
                # especiales. Infantiles sí se agrupa por franquicia más abajo.
                grupo_ordenado = grupo
            else:
                # Primero las señales ya existentes, en su orden actual; después
                # las nuevas variantes, inmediatamente al final de esa familia.
                existentes = [
                    bloque for bloque in grupo
                    if bloque["identidad"] in identidades
                ]
                nuevas = [
                    bloque for bloque in grupo
                    if bloque["identidad"] not in identidades
                ]
                grupo_ordenado = existentes + nuevas

            # En Infantiles, la familia conserva la posición de su primera
            # aparición. Dentro de Rugrats, la serie original precede a
            # Rugrats Crecidos, independientemente del orden de entrada.
            if categoria == normalizar("Infantiles"):
                def prioridad_infantil(bloque):
                    extinf = next(
                        (linea for linea in bloque["lineas"] if linea.startswith("#EXTINF")),
                        "",
                    )
                    nombre = normalizar(extraer_nombre(extinf))
                    if nombre.startswith("rugrats crecidos"):
                        return 1
                    if nombre.startswith("rugrats"):
                        return 0
                    return 0
                grupo_ordenado = sorted(grupo_ordenado, key=prioridad_infantil)

            for bloque in grupo_ordenado:
                salida.extend(bloque["lineas"])

    salida.extend(pendientes)
    return salida

def validar_orden_canales(
    lineas_anteriores,
    lineas_nuevas,
    categorias_reordenables=None,
    ids_pluto_omitidos=None,
):
    """Protege el orden relativo de canales normales dentro de cada categoría."""
    categorias_omitidas = {
        normalizar(categoria) for categoria in (categorias_reordenables or set())
    }
    ids_pluto_omitidos = {str(x).strip().lower().removeprefix("id:") for x in (ids_pluto_omitidos or set())}
    avatar_id = "id:6759ee82bd523200083b4f0f"

    # Alias de identidad compartidos entre ambas versiones: si una versión
    # carece de tvg-id y la otra lo añade, el nombre puede mantener la identidad.
    ids_por_nombre = defaultdict(set)
    nombres_por_id = defaultdict(set)
    for contenido in (lineas_anteriores, lineas_nuevas):
        for extinf in contenido:
            if not extinf.startswith("#EXTINF"):
                continue
            match_id = re.search(r'tvg-id="([^"]+)"', extinf, re.I)
            channel_id = tvg_id_valido(match_id.group(1)) if match_id else ""
            nombre = normalizar_nombre_canal(extraer_nombre(extinf))
            if channel_id and nombre:
                ids_por_nombre[nombre].add(channel_id)
                nombres_por_id[channel_id].add(nombre)

    def firmas_por_categoria(lineas):
        resultado = {}
        vistos = {}
        index = 0
        while index < len(lineas):
            linea = lineas[index]
            if not linea.startswith("#EXTINF"):
                index += 1
                continue

            extinf = linea
            j = index + 1
            while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
                j += 1
            url = lineas[j].strip() if j < len(lineas) and url_es_valida(lineas[j].strip()) else ""

            # La restauración coloca Pluto al final de cada categoría por regla
            # propia. No comparar su posición con canales normales, incluso si
            # el ID de la variante externa no quedó incluido en la lista de IDs
            # Pluto protegidos.
            if url and es_url_pluto(url):
                index = j + 1
                continue

            categoria = normalizar(extraer_categoria(extinf))
            nombre_raw = extraer_nombre(extinf)
            nombre = normalizar_nombre_canal(nombre_raw)
            # Avatar cambia deliberadamente desde Anime a Infantiles; hay dos variantes.
            if nombre.startswith("avatar: la leyenda de aang"):
                index = j + 1 if url else index + 1
                continue
            # Detectar la marca de opción sobre el nombre original: la clave
            # normalizada ya elimina [Opc.N], por lo que comprobarla después
            # hacía que la primera alternativa se tomara como canal principal.
            if (
                re.search(
                    r"(?:\[\s*(?:opc(?:ion)?\.?|option)\s*\d+\s*\]|"
                    r"\(\s*(?:opc(?:ion)?\.?|option)\s*\d+\s*\))$",
                    nombre_raw,
                    re.I,
                )
                and not re.match(
                    r"^cartoonito\s+hd\s*\(\s*opc\.?\s*\d+\s*\)$",
                    nombre_raw,
                    re.I,
                )
            ):
                index = j + 1 if url else index + 1
                continue
            match = re.search(r'tvg-id="([^"]+)"', extinf, re.I)
            channel_id = tvg_id_valido(match.group(1)) if match and match.group(1).strip() else ""
            if (
                (channel_id and channel_id in ids_pluto_omitidos)
                or (not channel_id and not nombre)
                or (channel_id == avatar_id.removeprefix("id:"))
            ):
                index = j + 1 if url else index + 1
                continue
            familia = clave_familia_canal(nombre_raw)
            # La auditoría compara el orden de familias, no el orden interno
            # de sus señales: agrupar variantes no debe generar un falso fallo.
            orden_key = familia or nombre or ("id:" + channel_id if channel_id else "")
            vistos_categoria = vistos.setdefault(categoria, set())
            if orden_key not in vistos_categoria:
                vistos_categoria.add(orden_key)
                resultado.setdefault(categoria, []).append({
                    "id": "",
                    "name": orden_key,
                    "key": "family:" + orden_key,
                })
            index = j + 1 if url else index + 1
        return resultado

    anterior = firmas_por_categoria(lineas_anteriores)
    actual = firmas_por_categoria(lineas_nuevas)
    for categoria in set(anterior) | set(actual):
        if categoria in categorias_omitidas:
            continue
        # El usuario define manualmente el orden de franquicias de estas dos
        # carpetas; un cambio deliberado allí no es una regresión de sync.
        if categoria in {
            normalizar("Entretenimiento Premium"),
            normalizar("Películas Premium"),
        }:
            continue
        old_items = anterior.get(categoria, [])
        new_items = actual.get(categoria, [])

        # Única excepción solicitada: History y History 2 pueden adelantarse
        # al inicio de Documentales. Se excluyen de la comparación
        # posicional, pero el resto de familias sigue protegido.
        if categoria == normalizar("Documentales"):
            old_items = [
                item for item in old_items
                if not (
                    item["name"].split(":", 1)[-1].startswith("history")
                    or re.match(r"^h\s*2(?:\b|$)", item["name"].split(":", 1)[-1])
                )
            ]
            new_items = [
                item for item in new_items
                if not (
                    item["name"].split(":", 1)[-1].startswith("history")
                    or re.match(r"^h\s*2(?:\b|$)", item["name"].split(":", 1)[-1])
                )
            ]
        pairs = []
        used_old = set()
        used_new = set()

        # Primera pasada: coincidencia exacta por tvg-id.
        old_by_id = defaultdict(list)
        new_by_id = defaultdict(list)
        for i, item in enumerate(old_items):
            if item["id"]:
                old_by_id[item["id"]].append(i)
        for i, item in enumerate(new_items):
            if item["id"]:
                new_by_id[item["id"]].append(i)
        for channel_id in set(old_by_id) & set(new_by_id):
            if len(old_by_id[channel_id]) == 1 and len(new_by_id[channel_id]) == 1:
                oi, ni = old_by_id[channel_id][0], new_by_id[channel_id][0]
                # Un tvg-id puede ser reasignado a otro canal. La identidad
                # exacta exige que también coincida el nombre normalizado;
                # si no coincide, la entrada nueva no hereda el orden anterior.
                if old_items[oi]["name"] != new_items[ni]["name"]:
                    continue
                pairs.append((oi, ni))
                used_old.add(oi)
                used_new.add(ni)

        # Fallback por nombre solo si es inequívoco y al menos una versión
        # carece de ID. Dos IDs distintos con el mismo nombre no se mezclan.
        old_by_name = defaultdict(list)
        new_by_name = defaultdict(list)
        for i, item in enumerate(old_items):
            if i not in used_old and item["name"]:
                old_by_name[item["name"]].append(i)
        for i, item in enumerate(new_items):
            if i not in used_new and item["name"]:
                new_by_name[item["name"]].append(i)
        for name in set(old_by_name) & set(new_by_name):
            old_candidates = old_by_name[name]
            new_candidates = new_by_name[name]
            if len(old_candidates) != 1 or len(new_candidates) != 1:
                continue
            oi, ni = old_candidates[0], new_candidates[0]
            if old_items[oi]["id"] and new_items[ni]["id"]:
                continue
            pairs.append((oi, ni))
            used_old.add(oi)
            used_new.add(ni)

        old_order = [oi for oi, _ in sorted(pairs, key=lambda pair: pair[0])]
        new_order = [oi for oi, _ in sorted(pairs, key=lambda pair: pair[1])]
        if old_order != new_order:
            position = next(
                (
                    index for index, (before_index, after_index)
                    in enumerate(zip(old_order, new_order))
                    if before_index != after_index
                ),
                min(len(old_order), len(new_order)),
            )
            before_keys = [old_items[i]["key"] for i in old_order[position:position + 4]]
            after_keys = [old_items[i]["key"] for i in new_order[position:position + 4]]
            raise RuntimeError(
                "ORDEN BLOQUEADO: la actualización reordenó canales dentro de "
                f"la categoría '{categoria}'. Primera diferencia en posición {position}: "
                f"antes={before_keys}; después={after_keys}."
            )


def aplicar_reconexion_por_canal(lineas):
    """Añade directivas opcionales de reconexión a cada entrada no-Pluto.

    Son comentarios M3U/EXTVLCOPT: reproductores compatibles pueden usarlos
    para reabrir la conexión ante cortes transitorios. No cambia URLs, no
    mezcla canales y no se aplica a Pluto porque Pluto ya tiene su proxy propio.
    """
    salida = []
    agregados = 0
    i = 0
    while i < len(lineas):
        linea = lineas[i]
        if not linea.startswith("#EXTINF"):
            salida.append(linea)
            i += 1
            continue
        salida.append(linea)
        bloque = []
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            bloque.append(lineas[j])
            j += 1
        es_pluto = any(es_url_pluto(x.strip()) for x in bloque if url_es_valida(x.strip()))
        if not es_pluto:
            tiene_reconexion = False
            tiene_cache = False
            bloque_normalizado = []
            cache_pattern = re.compile(r"^#EXTVLCOPT:network-caching=\d+$", re.I)
            for opcion in bloque:
                valor = opcion.strip()
                if valor.lower() == "#extvlcopt:http-reconnect=true":
                    if not tiene_reconexion:
                        bloque_normalizado.append("#EXTVLCOPT:http-reconnect=true")
                        tiene_reconexion = True
                    continue
                if cache_pattern.fullmatch(valor):
                    if not tiene_cache:
                        bloque_normalizado.append("#EXTVLCOPT:network-caching=5000")
                        tiene_cache = True
                    continue
                bloque_normalizado.append(opcion)
            bloque = bloque_normalizado
            if not tiene_reconexion:
                salida.append("#EXTVLCOPT:http-reconnect=true")
                agregados += 1
            if not tiene_cache:
                salida.append("#EXTVLCOPT:network-caching=5000")
        salida.extend(bloque)
        i = j
    return salida, agregados




def integrar_pluto_mx(lineas, session):
    """Integra Pluto MX como alternativas sin borrar ni reordenar canales existentes."""
    try:
        respuesta_mx = session.get(FUENTE_PLUTO_ALTERNATIVAS, timeout=30)
        respuesta_mx.raise_for_status()
        contenido_mx = respuesta_mx.text or ""
        if not contenido_mx.lstrip().startswith("#EXTM3U"):
            raise ValueError("Pluto MX no devolvió una cabecera M3U válida")
        canales_mx = parsear_m3u(contenido_mx)
        if not canales_mx:
            raise ValueError("Pluto MX devolvió una lista vacía, sin canales")
        respuesta_latam = session.get(FUENTE_PLUTO_CANONICA, timeout=30)
        respuesta_latam.raise_for_status()
        canales_latam = parsear_m3u(respuesta_latam.text or "")
    except Exception as exc:
        # No escribir una M3U sin alternativas MX verificadas.
        # La deduplicación anterior puede haber retirado opciones previas;
        # si la fuente falla, se cancela la actualización completa.
        raise RuntimeError(
            f"No se pudo verificar Pluto MX/LATAM; se cancela la actualización "
            f"para conservar las alternativas existentes: {exc}"
        ) from exc

    def canal_id(canal):
        cid = extraer_pluto_id(canal.get("url", ""))
        if not cid:
            match = re.search(r'tvg-id="([a-f0-9]{20,})"', canal.get("extinf", ""), re.I)
            cid = match.group(1).lower() if match else ""
        return cid

    prefijo = []
    bloques = []
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            i += 1
            continue
        inicio = i
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            j += 1
        raw = lineas[inicio:j]
        extinf = raw[0]
        url = next((x.strip() for x in raw[1:] if url_es_valida(x.strip())), "")
        bloques.append({
            "lineas": raw,
            "extinf": extinf,
            "url": url,
            "categoria": extraer_categoria(extinf),
            "nombre": extraer_nombre(extinf),
            "id": canal_id({"extinf": extinf, "url": url}),
            "after": [],
        })
        i = j

    urls = {b["url"] for b in bloques if b["url"]}
    categorias = categorias_de_lineas(lineas)
    latam_por_id = {canal_id(c): c for c in canales_latam if canal_id(c)}
    agregadas = 0
    sin_coincidencia = 0
    bases_nuevas = 0

    def agregar_base(canal, destino):
        nonlocal bases_nuevas
        destino_existente = buscar_categoria_existente(destino, categorias)
        if not destino_existente:
            return None
        extinf = canal.get("extinf", "")
        if re.search(r'group-title="[^"]*"', extinf, re.I):
            extinf = re.sub(
                r'group-title="[^"]*"',
                f'group-title="{destino_existente}"',
                extinf,
                count=1,
                flags=re.I,
            )
        else:
            extinf = extinf.replace(",", f' group-title="{destino_existente}",', 1)
        cid = canal_id(canal)
        if cid:
            if re.search(r'tvg-id="[^"]*"', extinf, re.I):
                extinf = re.sub(r'tvg-id="[^"]*"', f'tvg-id="{cid}"', extinf, count=1, flags=re.I)
            else:
                extinf = re.sub(
                    r"^(#EXTINF:\s*[^,\s]+)(.*)$",
                    lambda match: f'{match.group(1)} tvg-id="{cid}"{match.group(2)}',
                    extinf,
                    count=1,
                    flags=re.I,
                )
        bloque = [extinf]
        bloque.extend(canal.get("extras", []))
        bloque.append(canal.get("url", "").strip())
        nuevo = {
            "lineas": bloque,
            "extinf": extinf,
            "url": canal.get("url", "").strip(),
            "categoria": destino_existente,
            "nombre": extraer_nombre(extinf),
            "id": cid,
            "after": [],
        }
        indices = [
            idx for idx, b in enumerate(bloques)
            if normalizar(b["categoria"]) == normalizar(destino_existente)
        ]
        if not indices:
            return None
        bloques.insert(indices[-1] + 1, nuevo)
        urls.add(nuevo["url"])
        bases_nuevas += 1
        return nuevo

    def agregar_alternativa(base, canal, numero):
        nonlocal agregadas
        cid = canal_id(canal)
        nombre_base = re.sub(
            r"\s*(?:\[\s*opc(?:ión)?\s*\d+\s*\]|\(\s*opci[oó]n\s*\d+\s*\))\s*$",
            "",
            base["nombre"],
            flags=re.I,
        ).strip()
        extinf = re.sub(r",(.*)$", f",{nombre_base} (OPCIÓN {numero})", base["extinf"], count=1)

        # La alternativa MX debe heredar el logo del mismo ID en el catálogo
        # canónico LATAM, no un logo que el feed MX pueda asociar erróneamente.
        # Esto protege la identidad visual histórica de Pluto y evita cruces.
        canonico_logo = latam_por_id.get(cid) if cid else None
        if canonico_logo:
            match_logo = re.search(
                r'tvg-logo="([^"]+)"',
                canonico_logo.get("extinf", ""),
                re.I,
            )
            logo_canonico = match_logo.group(1).strip() if match_logo else ""
            if logo_canonico and url_es_valida(logo_canonico):
                if re.search(r'tvg-logo="[^"]*"', extinf, re.I):
                    extinf = re.sub(
                        r'tvg-logo="[^"]*"',
                        f'tvg-logo="{logo_canonico}"',
                        extinf,
                        count=1,
                        flags=re.I,
                    )
                else:
                    extinf = re.sub(
                        r"^(#EXTINF:\s*[^,]+)",
                        lambda m: f'{m.group(1)} tvg-logo="{logo_canonico}"',
                        extinf,
                        count=1,
                        flags=re.I,
                    )
                if re.search(r'(?<![\w-])logo="[^"]*"', extinf, re.I):
                    extinf = re.sub(
                        r'(?<![\w-])logo="[^"]*"',
                        f'logo="{logo_canonico}"',
                        extinf,
                        count=1,
                        flags=re.I,
                    )

        if cid:
            if re.search(r'tvg-id="[^"]*"', extinf, re.I):
                extinf = re.sub(r'tvg-id="[^"]*"', f'tvg-id="{cid}"', extinf, count=1, flags=re.I)
            else:
                extinf = re.sub(
                    r"^(#EXTINF:\s*[^,\s]+)(.*)$",
                    lambda match: f'{match.group(1)} tvg-id="{cid}"{match.group(2)}',
                    extinf,
                    count=1,
                    flags=re.I,
                )
        bloque = [extinf]
        bloque.extend(canal.get("extras", []))
        bloque.append(canal.get("url", "").strip())
        base["after"].append(bloque)
        urls.add(canal.get("url", "").strip())
        agregadas += 1

    for canal in canales_mx:
        url = (canal.get("url") or "").strip()
        if not url or url in urls:
            continue
        cid = canal_id(canal)
        nombre = normalizar(canal.get("nombre", ""))
        base = next((b for b in bloques if cid and b["id"] == cid), None)

        if base is None and cid and cid in latam_por_id:
            canonico = latam_por_id[cid]
            # Primero reutilizar una base existente por la identidad canónica
            # del catálogo LATAM. No crear otra base si la maestra ya contiene
            # el canal con un tvg-id distinto o sin ID (caso Los Pitufos).
            clave_canonica = normalizar_nombre_canal(canonico.get("nombre", ""))
            bases_canonicas = [
                b for b in bloques
                if clave_canonica
                and normalizar_nombre_canal(b["nombre"]) == clave_canonica
            ]
            if len(bases_canonicas) == 1:
                base = bases_canonicas[0]
            elif not bases_canonicas:
                categoria = canonico.get("categoria", "")
                if normalizar(categoria) == "documentales":
                    categoria = "Documentales"
                base = agregar_base(canonico, categoria)

        # Si el feed MX no incluye ID, o el catálogo LATAM no lo relaciona,
        # se permite emparejar por nombre únicamente con una base inequívoca.
        if base is None and nombre:
            nombre_clave = normalizar_nombre_canal(nombre)
            coincidencias_nombre = [
                b for b in bloques
                if nombre_clave
                and normalizar_nombre_canal(b["nombre"]) == nombre_clave
            ]
            exactas_nombre = [
                b for b in coincidencias_nombre
                if normalizar(b["nombre"]) == normalizar(nombre)
            ]
            if len(exactas_nombre) == 1:
                base = exactas_nombre[0]
            elif not exactas_nombre and len(coincidencias_nombre) == 1:
                base = coincidencias_nombre[0]

        if base is None and "cazador de homicidas" in nombre:
            base = next((b for b in bloques if normalizar(b["nombre"]) == "cazador de homicidas"), None)
        if base is None and "claro sports" in nombre:
            base = next((b for b in bloques if "claro sports" in normalizar(b["nombre"])), None)

        if base is not None:
            existentes = sum(1 for b in bloques if cid and b["id"] == cid)
            numero = max(2, existentes + len(base["after"]) + 1)
            agregar_alternativa(base, canal, numero)
            continue

        if "mi obsesion favorita" in nombre:
            destino = "Estilo De Vida"
        elif "cazador de homicidas" in nombre:
            destino = "Investigación"
        elif "claro sports" in nombre:
            destino = "Deportes"
        else:
            sin_coincidencia += 1
            continue

        nuevo = agregar_base(canal, destino)
        if nuevo is None:
            sin_coincidencia += 1
            continue
        if "mi obsesion favorita" not in nombre:
            nuevo["nombre"] = nuevo["nombre"] + " (OPCIÓN 2)"
            nuevo["lineas"][0] = re.sub(r",(.*)$", f",{nuevo['nombre']}", nuevo["extinf"], count=1)
            nuevo["extinf"] = nuevo["lineas"][0]

    salida = list(prefijo)
    for bloque in bloques:
        salida.extend(bloque["lineas"])
        for alternativa in bloque["after"]:
            salida.extend(alternativa)
    return salida, {
        "fuente_ok": True,
        "agregadas": agregadas,
        "bases_nuevas": bases_nuevas,
        "sin_coincidencia": sin_coincidencia,
    }


def cargar_ids_pluto_es_anime(session):
    """Carga identidades Pluto ES de Anime; si la fuente falla, aborta antes de publicar."""
    ids_pluto_es_anime = set(PLUTO_ES_ANIME_IDS_HISTORICOS)
    try:
        respuesta_es = session.get(FUENTES_PLUTO[1], timeout=30)
        respuesta_es.raise_for_status()
        contenido_es = respuesta_es.text or ""
        if "#EXTM3U" not in contenido_es:
            raise ValueError("la respuesta no contiene una cabecera M3U válida")

        canales_es = parsear_m3u(contenido_es)
        canales_anime = [
            canal for canal in canales_es
            if normalizar(canal.get("categoria", "")) == "anime"
        ]
        if not canales_anime:
            raise ValueError("el catálogo Pluto ES no contiene canales de Anime verificables")

        ids_obtenidos_fuente = set()
        canales_sin_identidad = []
        for canal_es in canales_anime:
            identidad_es = extraer_pluto_id(canal_es.get("url", ""))
            if not identidad_es:
                m_es = re.search(
                    r'tvg-id="([a-f0-9]{20,})"',
                    canal_es.get("extinf", ""),
                    re.I,
                )
                identidad_es = m_es.group(1).lower() if m_es else ""
            if identidad_es:
                ids_obtenidos_fuente.add(identidad_es)
            else:
                canales_sin_identidad.append(canal_es.get("nombre") or extraer_nombre(canal_es.get("extinf", "")))

        if canales_sin_identidad:
            muestra = ", ".join(canales_sin_identidad[:5])
            raise ValueError(
                f"el catálogo Pluto ES contiene canales Anime sin identidad verificable: {muestra}"
            )
        ids_pluto_es_anime.update(ids_obtenidos_fuente)
    except Exception as exc:
        raise RuntimeError(
            "No se pudo validar la identidad de Pluto ES; se cancela la actualización "
            "para evitar publicar Anime sin aplicar la exclusión."
        ) from exc

    return ids_pluto_es_anime


def aplicar_ajustes_referencia(lineas, ids_pluto_es_anime=None):
    """Aplica reglas explícitas de Anime, Infantiles y canales de referencia."""
    ids_pluto_es_anime = {str(x).lower() for x in (ids_pluto_es_anime or set())}
    prefijo, bloques, avatar = [], [], []
    prioritarios = {"popeye": [], "los pitufos": [], "heidi": []}
    eliminados_pluto_es_anime = eliminados_pitufos_es = 0
    categorias_existentes = categorias_de_lineas(lineas)
    movidos_espana_desde_anime = 0
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            i += 1
            continue
        inicio = i
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            j += 1
        bloque = list(lineas[inicio:j])
        categoria = normalizar(extraer_categoria(bloque[0]))
        nombre = extraer_nombre(bloque[0])
        url_bloque = next((x.strip() for x in bloque[1:] if url_es_valida(x.strip())), "")
        identidad = extraer_pluto_id(url_bloque)
        if not identidad:
            match_id = re.search(r'tvg-id="([a-f0-9]{20,})"', bloque[0], re.I)
            identidad = match_id.group(1).lower() if match_id else ""
        tvg_name_match = re.search(r'tvg-name="([^"]*)"', bloque[0], re.I)
        nombre_completo = normalizar((tvg_name_match.group(1) if tvg_name_match else "") + " " + nombre)
        url_es = any(marker in url_bloque.lower() for marker in (
            "country=es", "marketingregion=es", "preferredlanguage=es-es"
        ))

        # Restaurar las dos señales históricas de Bob Esponja España.
        if "bob esponja" in nombre_completo and url_es and "5f1aca0b4e448e00075e7c5e" in url_bloque.lower():
            destino_espana = buscar_categoria_existente("España", categorias_existentes)
            if destino_espana:
                bloque[0] = reemplazar_categoria(bloque[0], destino_espana)
                prefijo_extinf, separador, _ = bloque[0].partition(",")
                bloque[0] = prefijo_extinf + separador + "Bob Esponja [Opción 2]"
                categoria = normalizar(destino_espana)
        elif normalizar(nombre) == "bob esponja (720p)":
            destino_espana = buscar_categoria_existente("España", categorias_existentes)
            if destino_espana:
                bloque[0] = reemplazar_categoria(bloque[0], destino_espana)
                prefijo_extinf, separador, _ = bloque[0].partition(",")
                if re.search(r'\btvg-id="[^"]*"', prefijo_extinf, re.I):
                    prefijo_extinf = re.sub(r'\btvg-id="[^"]*"', 'tvg-id="BobEsponja.de@ES"', prefijo_extinf, count=1, flags=re.I)
                else:
                    prefijo_extinf += ' tvg-id="BobEsponja.de@ES"'
                bloque[0] = prefijo_extinf + separador + "Bob Esponja (720p)"
                categoria = normalizar(destino_espana)

        categoria_forzada = categoria_forzada_por_nombre(nombre)
        if categoria_forzada:
            destino_forzado = buscar_categoria_existente(categoria_forzada, categorias_existentes)
            if destino_forzado:
                bloque[0] = reemplazar_categoria(bloque[0], destino_forzado)
                categoria = normalizar(destino_forzado)

        es_pitufos = "los pitufos" in nombre_completo
        if es_pitufos and (
            url_es or bool(re.search(r"\b(?:pluto\s*es|espanol|espana)\b", nombre_completo))
        ):
            eliminados_pitufos_es += 1
            i = j
            continue

        # "Español" en el título no basta para clasificar una entrada como
        # Pluto ES: LATAM/MX también puede publicar audio o títulos en español.
        # Exigir región ES para esos marcadores evita borrar la variante válida
        # cuando comparte identidad con el catálogo español.
        etiqueta_pluto_es = (
            "[pluto es]" in nombre_completo or "pluto es" in nombre_completo
        )
        etiqueta_espanola = "espanol" in nombre_completo or "espana" in nombre_completo
        es_pluto_es = (
            etiqueta_pluto_es
            or (etiqueta_espanola and url_es)
            or bool(identidad and identidad in ids_pluto_es_anime and url_es)
        )
        if categoria == "anime" and es_pluto_es:
            eliminados_pluto_es_anime += 1
            i = j
            continue

        country_match = re.search(r'tvg-country="([^"]*)"', bloque[0], re.I)
        country_value = normalizar(country_match.group(1)) if country_match else ""
        es_canal_de_espana = (
            bool(re.search(r"\b(?:espana|españa|spain)\b", nombre_completo))
            or country_value in {"es", "espana", "spain"}
        )
        if categoria == "anime" and es_canal_de_espana:
            destino_espana = buscar_categoria_existente("España", categorias_existentes)
            if destino_espana:
                bloque[0] = reemplazar_categoria(bloque[0], destino_espana)
                categoria = normalizar(destino_espana)
                movidos_espana_desde_anime += 1

        if "delmi" in nombre_completo and (
            "v2" in nombre_completo or "version 2" in nombre_completo or nombre_completo.endswith(" 2")
        ):
            bloque[0] = reemplazar_categoria(bloque[0], "Anime")
            bloque[0] = re.sub(r",.*$", ",Delmi TV 2", bloque[0])
            bloques.append(bloque)
            i = j
            continue

        nombre_sin_opcion = re.sub(
            r"\s*(?:\[\s*(?:opc(?:i[oó]n)?\.?|option)\s*\d+\s*\]|\(\s*(?:opci[oó]n|option)\s*\d+\s*\))\s*$",
            "",
            nombre,
            flags=re.I,
        ).strip()
        nombre_kid = normalizar(nombre_sin_opcion)
        kid_key = next((key for key in prioritarios if nombre_kid.startswith(key)), None)
        if kid_key:
            bloque[0] = reemplazar_categoria(bloque[0], "Infantiles")
            prioritarios[kid_key].append(bloque)
        elif normalizar(nombre).startswith("avatar: la leyenda de aang"):
            if categoria != "infantiles":
                bloque[0] = reemplazar_categoria(bloque[0], "Infantiles")
            avatar.append(bloque)
        else:
            bloques.append(bloque)
        i = j

    if avatar:
        posicion = next((
            idx for idx, bloque in enumerate(bloques)
            if bloque[0].startswith("#EXTINF")
            and normalizar(extraer_categoria(bloque[0])) == "infantiles"
            and "baby shark" in normalizar(extraer_nombre(bloque[0]))
        ), None)
        if posicion is None:
            posiciones = [
                idx for idx, bloque in enumerate(bloques)
                if bloque[0].startswith("#EXTINF")
                and normalizar(extraer_categoria(bloque[0])) == "infantiles"
            ]
            if not posiciones:
                raise RuntimeError("No existe Infantiles para ubicar Avatar.")
            posicion = posiciones[-1] + 1
        bloques[posicion:posicion] = avatar

    grupos_prioritarios = [
        bloque for clave in ("popeye", "los pitufos", "heidi") for bloque in prioritarios[clave]
    ]
    if grupos_prioritarios:
        primera_infantil = next((
            idx for idx, bloque in enumerate(bloques)
            if bloque and bloque[0].startswith("#EXTINF")
            and normalizar(extraer_categoria(bloque[0])) in {"infantil", "infantiles"}
        ), len(bloques))
        bloques[primera_infantil:primera_infantil] = grupos_prioritarios

    xumo_url = "https://d4whmvwm0rdvi.cloudfront.net/10007/99951318/hls/master.m3u8?ads.xumo_channelId=99951318&ads.asnw=169843&ads.afid=405342864&ads.sfid=19647852&ads.csid=xumo_web_NBCUAmericanNinjaWarrior_ssai_cro&ads._fw_is_lat=0&ads._fw_us_privacy=&ads._fw_coppa=0&ads._fw_did=a5090924-15b1-4b7f-b6cd-2f06e2ba51e1&ads._fw_vcid2=512116:a5090924-15b1-4b7f-b6cd-2f06e2ba51e1&ads._fw_app_bundle=web.xumo.com&ads._fw_app_store_url=&ads._fw_content_category=&ads._fw_content_genre=&ads._fw_content_language=en&ads._fw_content_rating=&ads._fw_deviceMake=GitHubAction&ads._fw_device_model=PythonScript&ads._fw_deviceType=3-Connected_TV&ads.appVersion=1.0.0&ads.appName=XumoPlay&ads.xumo_contentId=4063&ads.xumo_contentName=NBCUAmericanNinjaWarrior&ads.xumo_providerId=4063&ads.xumo_providerName=NBCUAmericanNinjaWarrior&ads.channelId=99951318"
    xumo_logo = "https://raw.githubusercontent.com/RoqueDJ/iptv-svg/main/1792421696158.png"
    xumo_presente = any(any(linea.strip() == xumo_url for linea in bloque) for bloque in bloques)
    xumo_agregado = 0
    if not xumo_presente:
        posiciones = [
            idx for idx, bloque in enumerate(bloques)
            if bloque[0].startswith("#EXTINF")
            and normalizar(extraer_categoria(bloque[0])) == "competencia"
        ]
        if not posiciones:
            print("  -> AVISO: no existe Competencia en esta M3U de prueba; American Ninja Warrior se omite sin crear categoría.")
        else:
            nuevo = [
                f'#EXTINF:-1 tvg-logo="{xumo_logo}" group-title="Competencia",American Ninja Warrior',
                "#EXTVLCOPT:http-reconnect=true",
                "#EXTVLCOPT:network-caching=5000",
                xumo_url,
            ]
            bloques.insert(posiciones[-1] + 1, nuevo)
            xumo_agregado = 1

    salida = list(prefijo)
    for bloque in bloques:
        salida.extend(bloque)
    print(
        f"Ajustes referencia: Pluto ES Anime retirados={eliminados_pluto_es_anime}; "
        f"Los Pitufos ES retirados={eliminados_pitufos_es}; Avatar movidos={len(avatar)}; "
        f"American Ninja Warrior agregado={xumo_agregado}."
    )
    return salida



def agrupar_alternativas_por_identidad(lineas):
    """Agrupa URLs del mismo canal en la misma categoría y conserva todas las opciones."""
    bloques, prefijo = [], []
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            else:
                bloques[-1]["lineas"].append(lineas[i])
            i += 1
            continue
        inicio = i
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            j += 1
        raw = list(lineas[inicio:j])
        extinf = raw[0]
        url = next((x.strip() for x in raw[1:] if url_es_valida(x.strip())), "")
        display = extraer_nombre(extinf)
        display_base = re.sub(
            r"\s*(?:\[\s*(?:opc(?:i[oó]n)?\.?|option)\s*\d+\s*\]|\(\s*(?:opci[oó]n|option)\s*\d+\s*\))\s*$",
            "", display, flags=re.I,
        ).strip()
        display_base = re.sub(
            r"\s*(?:\[\s*(?:pluto(?:\s*tv)?(?:\s*(?:latam|mx|es|españa))?)\s*\]|\(\s*(?:pluto(?:\s*tv)?(?:\s*(?:latam|mx|es|españa))?)\s*\))\s*$",
            "", display_base, flags=re.I,
        ).strip()
        # HD/SD/FHD/UHD son variantes distintas y no deben fusionarse.
        canonical_base = display_base
        id_match = re.search(r'tvg-id="([^"]*)"', extinf, re.I)
        tvg_name_match = re.search(r'tvg-name="([^"]*)"', extinf, re.I)
        logo_match = re.search(r'tvg-logo="([^"]*)"', extinf, re.I)
        bloques.append({
            "lineas": raw, "url": url,
            "categoria": normalizar(extraer_categoria(extinf)),
            "nombre": normalizar_nombre_canal(canonical_base), "display": display_base,
            "id": id_match.group(1).strip() if id_match else "",
            "tvg_name": tvg_name_match.group(1).strip() if tvg_name_match else "",
            "logo": logo_match.group(1).strip() if logo_match else "",
        })
        i = j

    grupos = defaultdict(list)
    for indice, bloque in enumerate(bloques):
        if bloque["url"] and bloque["nombre"] and bloque["categoria"]:
            grupos[(bloque["categoria"], bloque["nombre"])].append(indice)

    reemplazos, omitidos = {}, set()
    for indices in grupos.values():
        if len(indices) < 2:
            continue
        ids = {bloques[idx]["id"] for idx in indices if bloques[idx]["id"]}
        if len(ids) > 1:
            continue
        grupo = [bloques[idx] for idx in indices]
        base = next((item["display"] for item in grupo if item["display"]), "")
        canonical_id = next((item["id"] for item in grupo if item["id"]), "")
        canonical_tvg = next((item["tvg_name"] for item in grupo if item["tvg_name"]), base)
        normalizados, seen_urls = [], set()
        for item in grupo:
            if item["url"] in seen_urls:
                continue
            seen_urls.add(item["url"])
            raw = list(item["lineas"])
            extinf = raw[0]
            def set_attr(texto, key, value):
                if not value:
                    return texto
                pattern = r'(?<![\w-])' + re.escape(key) + r'="[^"]*"'
                replacement = f'{key}="{value}"'
                if re.search(pattern, texto, re.I):
                    return re.sub(pattern, lambda _: replacement, texto, count=1, flags=re.I)
                comma = texto.find(",")
                return texto[:comma].rstrip() + " " + replacement + texto[comma:] if comma >= 0 else texto
            # No propagar un ID nuevo a una entrada histórica que no lo tenía:
            # el guardia de orden debe poder reconocerla por nombre.
            extinf = set_attr(extinf, "tvg-id", item["id"])
            extinf = set_attr(extinf, "tvg-name", canonical_tvg)
            # Los logos son independientes por URL/opción: nunca copiarlos ni sobrescribirlos.
            current_logo = re.search(r'tvg-logo="([^"]*)"', extinf, re.I)
            legacy_logo = re.search(r'(?<![\w-])logo="([^"]*)"', extinf, re.I)
            if (not current_logo or not current_logo.group(1).strip()) and legacy_logo and legacy_logo.group(1).strip():
                extinf = set_attr(extinf, "tvg-logo", legacy_logo.group(1).strip())
            label = base if not normalizados else f"{base} [Opción {len(normalizados) + 1}]"
            raw[0] = re.sub(r",.*$", "," + label, extinf)
            normalizados.append(raw)
        if len(normalizados) > 1:
            reemplazos[indices[0]] = normalizados
            omitidos.update(indices[1:])

    salida = list(prefijo)
    for indice, bloque in enumerate(bloques):
        if indice in omitidos:
            continue
        if indice in reemplazos:
            for item in reemplazos[indice]:
                salida.extend(item)
        else:
            salida.extend(bloque["lineas"])
    return salida




def extraer_logos_bloqueados_por_url(lineas):
    """Captura logos válidos de la principal por URL exacta; ignora conflictos."""
    candidatos = defaultdict(set)
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            i += 1
            continue
        extinf = lineas[i]
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            j += 1
        url = next((x.strip() for x in lineas[i + 1:j] if url_es_valida(x.strip())), "")
        match = re.search(r'tvg-logo="([^"]*)"', extinf, re.I)
        logo = match.group(1).strip() if match else ""
        if url and url_es_valida(logo):
            candidatos[url].add(logo)
        i = j
    # Si una misma URL ya tiene logos contradictorios, no se congela ninguno.
    return {url: next(iter(logos)) for url, logos in candidatos.items() if len(logos) == 1}


def extraer_logos_bloqueados_por_identidad(lineas):
    """Congela logos por tvg-id o, sin ID, por categoria/nombre unicos; soporta URL rotada."""
    por_id = defaultdict(set)
    por_categoria_nombre = defaultdict(set)
    por_nombre = defaultdict(set)
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            i += 1
            continue
        extinf = lineas[i]
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            j += 1
        url = next((x.strip() for x in lineas[i + 1:j] if url_es_valida(x.strip())), "")
        m_id = re.search(r'tvg-id="([^"]*)"', extinf, re.I)
        m_logo = re.search(r'tvg-logo="([^"]*)"', extinf, re.I)
        m_legacy = re.search(r'(?<![\w-])logo="([^"]*)"', extinf, re.I)
        logo = (m_logo.group(1).strip() if m_logo else "") or (m_legacy.group(1).strip() if m_legacy else "")
        if url and url_es_valida(logo):
            cid = m_id.group(1).strip().lower() if m_id else ""
            categoria = normalizar(extraer_categoria(extinf))
            nombre = normalizar_nombre_canal(extraer_nombre(extinf))
            if cid and cid not in TVG_IDS_INVALIDOS:
                por_id[cid].add(logo)
            if categoria and nombre:
                por_categoria_nombre[(categoria, nombre)].add(logo)
            if nombre:
                por_nombre[nombre].add(logo)
        i = j
    return {
        "id": {k: next(iter(v)) for k, v in por_id.items() if len(v) == 1},
        "categoria_nombre": {k: next(iter(v)) for k, v in por_categoria_nombre.items() if len(v) == 1},
        # Para cambios de categoría sin tvg-id útil, solo protege si el nombre
        # identifica inequívocamente un único logo en la playlist original.
        "nombre": {k: next(iter(v)) for k, v in por_nombre.items() if len(v) == 1},
    }


def restaurar_logos_historicos(lineas, referencia, pluto_por_id=None, pluto_por_nombre=None, logos_por_url_prioritarios=None, logos_bloqueados_por_url=None, nombres_autorizados=None, logos_autorizados_por_nombre=None, logos_bloqueados_por_identidad=None):
    """Restaura logos y protege los logos válidos de la principal por URL exacta."""
    pluto_por_id = pluto_por_id or {}
    logos_bloqueados_por_url = logos_bloqueados_por_url or {}
    logos_bloqueados_por_identidad = logos_bloqueados_por_identidad or {}
    pluto_por_nombre = pluto_por_nombre or {}
    logos_por_url_prioritarios = logos_por_url_prioritarios or {}
    nombres_autorizados = (
        {normalizar_nombre_canal(x) for x in nombres_autorizados}
        if nombres_autorizados is not None else None
    )
    logos_autorizados_por_nombre = {
        normalizar_nombre_canal(nombre): logo
        for nombre, logo in (logos_autorizados_por_nombre or {}).items()
    }

    def bloques(datos):
        resultado = []
        i = 0
        while i < len(datos):
            if not datos[i].startswith("#EXTINF"):
                i += 1
                continue
            j = i + 1
            while j < len(datos) and not datos[j].startswith("#EXTINF"):
                j += 1
            extinf = datos[i]
            url = next((x.strip() for x in datos[i + 1:j] if url_es_valida(x.strip())), "")
            m_id = re.search(r'tvg-id="([^"]*)"', extinf, re.I)
            m_logo = re.search(r'tvg-logo="([^"]*)"', extinf, re.I)
            m_legacy = re.search(r'(?<![\w-])logo="([^"]*)"', extinf, re.I)
            logo = (m_logo.group(1).strip() if m_logo else "") or (
                m_legacy.group(1).strip() if m_legacy else ""
            )
            resultado.append({
                "index": i,
                "url": url,
                "id": m_id.group(1).strip().lower() if m_id else "",
                "category": normalizar(extraer_categoria(extinf)),
                "name": normalizar_nombre_canal(extraer_nombre(extinf)),
                "logo": logo,
            })
            i = j
        return resultado

    def poner_logo(extinf, logo):
        if not logo or not url_es_valida(logo):
            return extinf
        patron = r'(?<![\w-])tvg-logo="[^"]*"'
        reemplazo = f'tvg-logo="{logo}"'
        if re.search(patron, extinf, re.I):
            salida_extinf = re.sub(patron, lambda _: reemplazo, extinf, count=1, flags=re.I)
        else:
            coma = extinf.find(",")
            salida_extinf = (
                extinf[:coma].rstrip() + " " + reemplazo + extinf[coma:]
                if coma >= 0 else extinf
            )
        # Mantener sincronizados los dos atributos que usan los reproductores.
        patron_legacy = r'(?<![\w-])logo="[^"]*"'
        reemplazo_legacy = f'logo="{logo}"'
        if re.search(patron_legacy, salida_extinf, re.I):
            salida_extinf = re.sub(
                patron_legacy, lambda _: reemplazo_legacy,
                salida_extinf, count=1, flags=re.I
            )
        return salida_extinf

    anteriores = bloques(referencia)
    por_id, por_url, por_nombre, por_nombre_global = (
        defaultdict(set), defaultdict(set), defaultdict(set), defaultdict(set)
    )
    pluto_nombre_normalizado = {
        normalizar_nombre_canal(canal.get("nombre") or clave): canal
        for clave, canal in pluto_por_nombre.items()
    }
    for item in anteriores:
        if not item["logo"] or not url_es_valida(item["logo"]):
            continue
        if item["id"]:
            por_id[item["id"]].add(item["logo"])
        if item["url"]:
            por_url[item["url"]].add(item["logo"])
        if item["category"] and item["name"]:
            por_nombre[(item["category"], item["name"])].add(item["logo"])
        if item["name"]:
            por_nombre_global[item["name"]].add(item["logo"])

    restaurados_anteriores = 0
    restaurados_pluto = 0
    protegidos = 0
    pendientes = 0
    salida = list(lineas)
    for item in bloques(salida):
        # En la maestra solo se permite restaurar/cambiar los logos que el
        # usuario autorizó expresamente. El resto queda intocable aunque falte.
        extinf = salida[item["index"]]
        actual = re.search(r'tvg-logo="([^"]*)"', extinf, re.I)
        logo_autorizado = logos_autorizados_por_nombre.get(item["name"], "")
        if logo_autorizado and url_es_valida(logo_autorizado):
            logo_actual = actual.group(1).strip() if actual else ""
            if logo_actual != logo_autorizado:
                salida[item["index"]] = poner_logo(extinf, logo_autorizado)
                protegidos += 1
            continue

        # Canales no autorizados: jamás se les asigna un logo nuevo. Se restaura
        # únicamente el logo que ya tenían en la maestra de entrada, usando
        # identidad estable para soportar renovaciones/cambios de URL.
        if nombres_autorizados is not None and item["name"] not in nombres_autorizados:
            logo_bloqueado = logos_bloqueados_por_url.get(item["url"], "") if item["url"] else ""
            if not logo_bloqueado and item["id"]:
                logo_bloqueado = logos_bloqueados_por_identidad.get("id", {}).get(item["id"], "")
            if not logo_bloqueado and item["category"] and item["name"]:
                logo_bloqueado = logos_bloqueados_por_identidad.get("categoria_nombre", {}).get((item["category"], item["name"]), "")
            if not logo_bloqueado and item["name"]:
                logo_bloqueado = logos_bloqueados_por_identidad.get("nombre", {}).get(item["name"], "")
            logo_actual = actual.group(1).strip() if actual else ""
            if logo_bloqueado and url_es_valida(logo_bloqueado) and logo_actual != logo_bloqueado:
                salida[item["index"]] = poner_logo(extinf, logo_bloqueado)
                protegidos += 1
            continue

        logo_bloqueado = logos_bloqueados_por_url.get(item["url"], "") if item["url"] else ""
        if logo_bloqueado and url_es_valida(logo_bloqueado):
            logo_actual = actual.group(1).strip() if actual else ""
            if logo_actual != logo_bloqueado:
                salida[item["index"]] = poner_logo(extinf, logo_bloqueado)
                protegidos += 1
            continue
        if actual and actual.group(1).strip() and url_es_valida(actual.group(1).strip()):
            continue

        # La playlist anterior tiene prioridad solo con coincidencia exacta de URL.
        logo = logos_por_url_prioritarios.get(item["url"], "") if item["url"] else ""
        legado = re.search(r'(?<![\w-])logo="([^"]*)"', extinf, re.I)
        if not logo:
            logo = legado.group(1).strip() if legado else ""
        if not logo and item["url"] and len(por_url.get(item["url"], set())) == 1:
            logo = next(iter(por_url[item["url"]]))
        if not logo and item["id"] and len(por_id.get(item["id"], set())) == 1:
            logo = next(iter(por_id[item["id"]]))
        if not logo and item["category"] and item["name"]:
            candidatos = por_nombre.get((item["category"], item["name"]), set())
            if len(candidatos) == 1:
                logo = next(iter(candidatos))
        if not logo and item["name"]:
            candidatos = por_nombre_global.get(item["name"], set())
            if len(candidatos) == 1:
                logo = next(iter(candidatos))
        if not logo and item["name"] == "deltatv50hd":
            logo = "https://imgur.com/Z1K1tyl.jpg"
        if logo:
            restaurados_anteriores += 1
        else:
            canal = pluto_por_id.get(item["id"]) if item["id"] else None
            if canal is None and item["name"]:
                canal = pluto_nombre_normalizado.get(item["name"])
            if canal:
                m_logo = re.search(r'tvg-logo="([^"]+)"', canal.get("extinf", ""), re.I)
                if m_logo and url_es_valida(m_logo.group(1).strip()):
                    logo = m_logo.group(1).strip()
                    restaurados_pluto += 1
        if logo:
            salida[item["index"]] = poner_logo(extinf, logo)
        else:
            pendientes += 1

    print(
        "  -> Logos restaurados: "
        f"lista anterior={restaurados_anteriores}; Pluto={restaurados_pluto}; "
        f"sin referencia verificable={pendientes}."
    )
    return salida, {
        "lista_anterior": restaurados_anteriores,
        "pluto": restaurados_pluto,
        "protegidos": protegidos,
        "sin_referencia": pendientes,
    }

def clave_orden_anime(nombre, indice=0):
    """Clave canónica: franquicia alfabética, saga en orden narrativo y opciones juntas."""
    nombre = (nombre or "").strip()
    match = re.search(
        r"\s*(?:\[\s*(?:opci[oó]n|opc)\s*\.?\s*(\d+)\s*\]|"
        r"\(\s*(?:opci[oó]n|opc)\s*\.?\s*(\d+)\s*\))$",
        nombre,
        re.I,
    )
    opcion = int(match.group(1) or match.group(2)) if match else 1
    base = nombre[:match.start()].strip() if match else nombre
    canon = normalizar(base)
    familia, saga, alias = canon, 0, 0

    if canon.startswith("dragon ball"):
        familia = "dragon ball"
        if "pelicul" in canon or "movie" in canon:
            saga = 4
        elif "dragon ball / dragon ball z" in canon:
            saga = 0.5
        elif re.search(r"\bgt\b", canon):
            saga = 3
        elif re.search(r"\bsuper\b", canon):
            saga = 2
        elif re.search(r"\bz\b", canon):
            saga = 1
    elif canon.startswith("naruto") or canon.startswith("boruto"):
        familia = "naruto"
        if "pelicul" in canon or "movie" in canon:
            saga = 3
        elif canon.startswith("boruto"):
            saga = 2
        elif "shippuden" in canon:
            saga = 1
    elif "super campeones" in canon or "captain tsubasa" in canon:
        familia = "super campeones"
        alias = 0 if "super campeones" in canon else 1
    elif "caballeros del zodiaco" in canon or "saint seiya" in canon:
        familia = "caballeros del zodiaco"

    return (familia, saga, alias, opcion, canon, indice)


def ordenar_anime_alfabeticamente(lineas):
    """Ordena Anime por franquicia y saga; mantiene opciones contiguas."""
    prefijo, bloques = [], []
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            else:
                bloques[-1]["lineas"].append(lineas[i])
            i += 1
            continue
        inicio = i
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            j += 1
        raw = list(lineas[inicio:j])
        bloques.append({
            "lineas": raw,
            "anime": normalizar(extraer_categoria(raw[0])) == "anime",
            "clave": clave_orden_anime(extraer_nombre(raw[0]), len(bloques)),
        })
        i = j

    anime = sorted(
        (bloque for bloque in bloques if bloque["anime"]),
        key=lambda bloque: bloque["clave"],
    )
    siguiente = iter(anime)
    salida = list(prefijo)
    for bloque in bloques:
        elegido = next(siguiente) if bloque["anime"] else bloque
        salida.extend(elegido["lineas"])
    return salida

def ordenar_musica(lineas):
    """Ordena Música por bloques MTV -> TotalMusic -> Vevo y conserva el resto."""
    indices = [i for i, line in enumerate(lineas) if line.startswith("#EXTINF")]
    if not indices:
        return list(lineas)

    prefijo = list(lineas[:indices[0]])
    bloques = []
    for position, start in enumerate(indices):
        end = indices[position + 1] if position + 1 < len(indices) else len(lineas)
        bloque = list(lineas[start:end])
        extinf = bloque[0]
        categoria = normalizar(extraer_categoria(extinf))
        nombre = normalizar(extraer_nombre(extinf))
        if categoria == normalizar("Música"):
            if nombre == "mtv" or nombre.startswith("mtv "):
                prioridad = 0
            elif nombre.startswith(("totalmusic", "total music")):
                prioridad = 1
            elif nombre.startswith("vevo"):
                prioridad = 2
            else:
                prioridad = 3
        else:
            prioridad = None
        bloques.append({
            "categoria": categoria,
            "prioridad": prioridad,
            "nombre": nombre,
            "lineas": bloque,
        })

    indices_musica = [
        index for index, bloque in enumerate(bloques)
        if bloque["categoria"] == normalizar("Música")
    ]
    if len(indices_musica) < 2:
        return list(lineas)

    musica = [bloques[index] for index in indices_musica]
    # El sort es estable: conserva el orden original dentro de cada prioridad.
    musica.sort(key=lambda bloque: bloque["prioridad"])

    salida = list(prefijo)
    insertado = False
    for bloque in bloques:
        if bloque["categoria"] == normalizar("Música"):
            if not insertado:
                for item in musica:
                    salida.extend(item["lineas"])
                insertado = True
            continue
        salida.extend(bloque["lineas"])
    return salida


def mover_paises_al_final(lineas):
    """Deja CHILE primero y todas las carpetas-país al final.

    Los países se reconocen por el catálogo maestro y por PAIS_POR_FUENTE,
    así una nueva fuente-país queda protegida sin tener que tocar esta función.
    No reclasifica canales ni altera el orden interno de sus bloques.
    """
    prefijo, bloques = [], []
    categorias_pais = set(PAISES_ORDEN_FINAL)
    categorias_pais.update(normalizar(valor) for valor in CATEGORIAS_PAIS.values())
    categorias_pais.update(
        normalizar(valor)
        for valor in PAIS_POR_FUENTE.values()
        if normalizar(valor) not in {"religiosos", "musica", "latam"}
    )
    # CHILE es una carpeta prioritaria, no una carpeta-país del bloque final.
    categorias_pais.discard("chile")

    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            else:
                bloques[-1]["lineas"].append(lineas[i])
            i += 1
            continue

        inicio = i
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            j += 1
        raw = lineas[inicio:j]
        categoria = normalizar(extraer_categoria(raw[0]))
        es_chile = categoria == "chile"
        es_pais = categoria in categorias_pais or categoria.startswith("el salvador")
        bloques.append({"lineas": raw, "pais": es_pais, "chile": es_chile})
        i = j

    chile = [bloque for bloque in bloques if bloque["chile"]]
    normales = [bloque for bloque in bloques if not bloque["chile"] and not bloque["pais"]]
    paises = [bloque for bloque in bloques if bloque["pais"]]
    paises.sort(key=lambda bloque: indice_orden_pais(extraer_categoria(bloque["lineas"][0])))
    salida = list(prefijo)
    for bloque in chile + normales + paises:
        salida.extend(bloque["lineas"])
    return salida
def ordenar_informativos(lineas):
    """Prioriza los canales informativos acordados y deja las señales regionales al final."""
    prefijo, bloques = [], []
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            else:
                bloques[-1]["lineas"].append(lineas[i])
            i += 1
            continue
        inicio = i
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            j += 1
        raw = lineas[inicio:j]
        categoria = normalizar(extraer_categoria(raw[0]))
        nombre = extraer_nombre(raw[0])
        es_informativo = categoria in {"noticieros", "informativos"}
        bloques.append({
            "lineas": raw,
            "informativo": es_informativo,
            "prioridad": indice_prioridad_informativos(nombre) if es_informativo else None,
            "regional": es_regional_informativos(nombre) if es_informativo else False,
            "orden": len(bloques),
        })
        i = j

    informativos = [bloque for bloque in bloques if bloque["informativo"]]
    if not informativos:
        return list(lineas)
    prioritarios = sorted(
        (bloque for bloque in informativos if bloque["prioridad"] is not None),
        key=lambda bloque: (bloque["prioridad"], bloque["orden"]),
    )
    otros = [
        bloque for bloque in informativos
        if bloque["prioridad"] is None and not bloque["regional"]
    ]
    regionales = [bloque for bloque in informativos if bloque["regional"]]

    # Orden estable de señales regionales conocidas; las demás conservan
    # su orden relativo de origen.
    def prioridad_regional(bloque):
        nombre = normalizar(extraer_nombre(bloque["lineas"][0]))
        if re.match(r"^telesur english\s*\|\s*ve\b", nombre):
            return (0, bloque["orden"])
        if re.match(r"^telemundo noticias (?:california|florida|noreste|texas)\b", nombre):
            return (1, bloque["orden"])
        if re.match(r"^canal 33 tijuana\b", nombre):
            return (2, bloque["orden"])
        if re.match(r"^telesur\s*\|\s*ve\b", nombre):
            return (3, bloque["orden"])
        if re.match(r"^telesur costa rica\b", nombre):
            return (4, bloque["orden"])
        return (5, bloque["orden"])

    regionales.sort(key=prioridad_regional)
    ordenados = iter(prioritarios + otros + regionales)

    salida = list(prefijo)
    for bloque in bloques:
        elegido = next(ordenados) if bloque["informativo"] else bloque
        salida.extend(elegido["lineas"])
    return salida



def reordenar_canales_especiales(lineas):
    """Fija posiciones de CHILE y de WEST/Zoom después de todas las fusiones."""
    prefijo, bloques = [], []
    actual = None
    for linea in lineas:
        if linea.startswith("#EXTINF"):
            if actual is not None:
                bloques.append(actual)
            actual = [linea]
        elif actual is None:
            prefijo.append(linea)
        else:
            actual.append(linea)
    if actual is not None:
        bloques.append(actual)

    def categoria_bloque(bloque):
        return normalizar(extraer_categoria(bloque[0]))

    def clave_bloque(bloque):
        nombre = normalizar(extraer_nombre(bloque[0]))
        nombre = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", nombre)
        return " ".join(nombre.split()).strip()

    # CHILE: Solo TV → Zona Latina → Vía X → TV+.
    zona = [b for b in bloques if categoria_bloque(b) == "chile" and clave_bloque(b).startswith("zona latina")]
    viax = [b for b in bloques if categoria_bloque(b) == "chile" and clave_bloque(b).startswith("via x")]
    tvplus = [b for b in bloques if categoria_bloque(b) == "chile" and re.match(r"^tv\s*\+", clave_bloque(b)) and "pet" not in clave_bloque(b)]
    if zona and viax:
        mover = zona + viax + tvplus
        ids = {id(b) for b in mover}
        restantes = [b for b in bloques if id(b) not in ids]
        anclas = [i for i, b in enumerate(restantes) if categoria_bloque(b) == "chile" and clave_bloque(b).startswith("solo tv")]
        if anclas:
            restantes[anclas[-1] + 1:anclas[-1] + 1] = mover
            bloques = restantes

    # Agrupar base y alternativas en CHILE, Noticieros y Música.
    for categoria_objetivo, prefijo_familia in (("chile", "zona latina"), ("musica", "chocolatefm")):
        def coincide(b):
            key = clave_bloque(b)
            if categoria_bloque(b) != categoria_objetivo:
                return False
            return key.startswith(prefijo_familia) if prefijo_familia != "chocolatefm" else key.replace(" ", "").startswith("chocolatefm")
        familia = [b for b in bloques if coincide(b)]
        if len(familia) > 1:
            ids = {id(b) for b in familia}
            restantes = [b for b in bloques if id(b) not in ids]
            anclas = [i for i, b in enumerate(restantes) if categoria_bloque(b) == categoria_objetivo]
            if anclas:
                base = [b for b in familia if "opcion" not in normalizar(extraer_nombre(b[0]))]
                alternativas = [b for b in familia if "opcion" in normalizar(extraer_nombre(b[0]))]
                restantes[anclas[-1] + 1:anclas[-1] + 1] = base + alternativas
                bloques = restantes

    # Reaplicar el orden de CHILE después de agrupar alternativas de Zona Latina.
    zona = [b for b in bloques if categoria_bloque(b) == "chile" and clave_bloque(b).startswith("zona latina")]
    viax = [b for b in bloques if categoria_bloque(b) == "chile" and clave_bloque(b).startswith("via x")]
    tvplus = [b for b in bloques if categoria_bloque(b) == "chile" and re.match(r"^tv\s*\+", clave_bloque(b)) and "pet" not in clave_bloque(b)]
    if zona and viax:
        mover = zona + viax + tvplus
        ids = {id(b) for b in mover}
        restantes = [b for b in bloques if id(b) not in ids]
        anclas = [i for i, b in enumerate(restantes) if categoria_bloque(b) == "chile" and clave_bloque(b).startswith("solo tv")]
        if anclas:
            restantes[anclas[-1] + 1:anclas[-1] + 1] = mover
            bloques = restantes

    # Pauta TV es prioridad nacional: agrupar sus alternativas sin enviarlas
    # detrás de las señales regionales.
    pauta = [b for b in bloques if categoria_bloque(b) == "noticieros" and clave_bloque(b).startswith("pauta")]
    if len(pauta) > 1:
        ids = {id(b) for b in pauta}
        indices = [i for i, b in enumerate(bloques) if id(b) in ids]
        primera = min(indices)
        base = [b for b in pauta if "opcion" not in normalizar(extraer_nombre(b[0]))]
        alternativas = [b for b in pauta if "opcion" in normalizar(extraer_nombre(b[0]))]
        restantes = [b for b in bloques if id(b) not in ids]
        restantes[primera:primera] = base + alternativas
        bloques = restantes

    salida = list(prefijo)
    for bloque in bloques:
        salida.extend(bloque)

    # Aplicar la misma regla antes de la validación inicial y al final del
    # orquestador: WEST 1080p y WEST TV deben preceder a toda la familia Zoom.
    # Cine Western no se considera una señal WEST.
    salida, _ = ordenar_zoom_despues_de_west(salida)
    return salida


def extraer_nombre(linea):
    """Obtiene el nombre del canal desde una línea EXTINF normalizada."""
    linea = normalizar_extinf_linea(linea)
    return linea.split(",", 1)[1].strip() if "," in linea else ""


def parsear_m3u(texto):
    """Parsea entradas M3U y conserva directivas asociadas a cada canal."""
    resultado = []
    actual = None
    for linea in str(texto or "").splitlines():
        linea = linea.strip()
        if not linea:
            continue
        if linea.upper().startswith("#EXTINF"):
            if actual and actual.get("url"):
                resultado.append(actual)
            linea = normalizar_extinf_linea(linea)
            actual = {
                "extinf": linea,
                "nombre": extraer_nombre(linea),
                "categoria": extraer_categoria(linea),
                "extras": [],
            }
        elif linea.startswith("#") and actual:
            actual["extras"].append(linea)
        elif not linea.startswith("#") and url_es_valida(linea) and actual:
            actual["url"] = linea
            resultado.append(actual)
            actual = None
    return resultado


def main():
    print("=" * 72)
    print("        ALIMENTADOR / COMPLEMENTADOR DE LA PRINCIPAL")
    print("=" * 72)

    if not PRINCIPAL.exists():
        print(f"ERROR: no existe: {PRINCIPAL}")
        raise SystemExit(1)

    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0"})

    lineas = PRINCIPAL.read_text(
        encoding="utf-8",
        errors="replace",
    ).splitlines()
    # Reparación temprana: recuperar cualquier entrada protegida que una
    # ejecución anterior haya dejado en Reality, país u otra carpeta.
    lineas, competencia_reparados_inicio = forzar_categoria_competencia_protegida(lineas)
    if competencia_reparados_inicio:
        print(
            "[BLINDAJE COMPETENCIA] "
            f"{competencia_reparados_inicio} entradas corregidas al iniciar."
        )
    lineas_iniciales = list(lineas)

    total_inicial = sum(1 for x in lineas if x.startswith("#EXTINF"))

    bloques_no_pluto_iniciales = extraer_bloques_no_pluto_por_url(lineas)

    # 1) Pluto: sustituir automáticamente cualquier enlace de terceros
    # por nuestra URL vigente. Solo se elimina un Pluto tercero cuando no
    # existe reemplazo propio; los canales no-Pluto no se tocan.
    lineas, pluto_reemplazo = reemplazar_pluto_tercero_por_propio(
        lineas,
        session,
    )
    pluto_errores = pluto_reemplazo.get("errores_catalogo", 0)

    # 2) Pluto: sincronizar las carpetas de los canales que YA estaban
    # en la principal con la categoría declarada por nuestras fuentes.
    # Solo cambia group-title; no elimina ni cambia URLs.
    (
        lineas,
        pluto_reubicados,
        pluto_reubicados_errores,
        pluto_reubicados_por_categoria,
    ) = reclasificar_pluto_existente(lineas, session)

    # 3) Pluto: las fuentes permitidas son LATAM, ES, MX y Competencia curada.
    # No se consulta ninguna playlist regional Pluto eliminada.
    pluto_brasil_movidos = 0
    pluto_brasil_errores = 0

    # 4) Pluto: una sola entrada por channel ID en toda la principal.
    # Conserva la primera aparición y elimina copias regionales del mismo
    # canal, aunque tengan URLs Pluto distintas.
    lineas, pluto_duplicados_existentes = deduplicar_pluto_existente(lineas)

    # 5) Pluto: Retro/Paranormal usan LATAM; Competencia usa LATAM + fuente curada global.
    (
        lineas,
        pluto_canonicos_eliminados,
        pluto_canonicos_movidos,
    ) = limpiar_pluto_categorias_canonicas(
        lineas,
        session,
        identidades_protegidas={
            identidad_pluto(canal.get("extinf", ""), canal.get("url", ""))
            for canal in parsear_m3u("\n".join(lineas))
            if es_url_pluto(canal.get("url", ""))
        },
    )

    # 6) Limpieza de TOTAL, OTROS y categoría vacía.
    lineas, limpieza = limpiar_total_otros_y_sin_nombre(lineas)

    categorias = categorias_de_lineas(lineas)
    categorias_iniciales_normalizadas = {normalizar(x) for x in categorias}
    urls_globales = mapa_urls_principal(lineas)

    # Pluto sí se deduplica por identidad/channel ID entre nuestras fuentes:
    # LATAM tiene prioridad; ES y MX solo complementan IDs que aún no existen.
    # Para fuentes normales, agregar_bloque() evita repetir la URL exacta.
    pluto_ids_canonicos = obtener_ids_pluto_canonicos(session)

    ids_pluto_fuentes = set()
    aliases_pluto_fuentes = defaultdict(set)
    urls_pluto_fuentes_por_id = defaultdict(set)
    canales_pluto_fuentes_por_id = defaultdict(list)
    urls_pluto_fuentes = set()

    bloques_nuevos = []
    agregados_normales = 0
    agregados_pluto = 0
    omitidos_duplicados = 0
    errores = pluto_errores

    # --------------------------------------------------------
    # FUENTES COLABORADORAS
    # --------------------------------------------------------
    referencias_canales_logo = []
    for i, fuente in enumerate(FUENTES, 1):
        print(f"\n[FUENTE {i}/{len(FUENTES)}] {fuente}")
        try:
            r = obtener_respuesta_fuente(session, fuente, timeout=30)
            canales = parsear_m3u(r.text)
            referencias_canales_logo.extend(canales)
            if fuente_es_iptvsv := es_fuente_iptvsv(fuente):
                # Primero sincronizar group-title de las URLs que ya existen.
                # Validar antes de esta reconciliación bloqueaba toda la fuente
                # precisamente cuando IPTV-SV traía una categoría actualizada.
                lineas, iptvsv_reclasificados, iptvsv_conflictos = reclasificar_iptvsv_existente(
                    lineas,
                    canales,
                    categorias,
                )
                if iptvsv_reclasificados:
                    print(f"  -> IPTVSV URLs existentes reclasificadas: {iptvsv_reclasificados}")
                if iptvsv_conflictos:
                    print(f"  -> IPTVSV conflictos de categoría por URL: {iptvsv_conflictos}")
                iptvsv_auditoria = validar_integridad_iptvsv(
                    lineas,
                    canales,
                    categorias,
                )
                print(
                    "  -> IPTVSV integridad: "
                    f"{iptvsv_auditoria['urls_fuente']} URLs fuente, "
                    f"{iptvsv_auditoria['conflictos_fuente']} conflictos de URL, "
                    f"{iptvsv_auditoria['errores_categoria']} categorías incorrectas."
                )
            pais_fuente = next(
                (pais for clave, pais in PAIS_POR_FUENTE.items()
                 if clave.lower() in fuente.lower()),
                None,
            )
            nuevos = 0
            omitidos_regla_especial = 0
            canales_destinados = []
            for canal in canales:
                if canal_excluido_pluto_es(fuente, canal):
                    omitidos_regla_especial += 1
                    continue
                if fuente_es_iptvsv:
                    destino = determinar_destino_iptvsv(
                        canal.get("categoria", ""),
                        canal.get("nombre", ""),
                        categorias,
                    )
                    if destino is None:
                        omitidos_regla_especial += 1
                        continue
                else:
                    destino = determinar_destino(
                        canal.get("categoria", ""),
                        canal.get("nombre", ""),
                        pais_fuente,
                        categorias,
                    )

                if not destino and normalizar(canal.get("categoria", "")) in {"total", "otros"}:
                    destino = destino_especial_total_otros(
                        canal.get("nombre", ""),
                        canal.get("categoria", ""),
                        categorias,
                    )
                if not destino or normalizar(destino) in {"total", "otros"}:
                    continue
                canales_destinados.append((canal, destino))

            lineas, sincronizacion = sincronizar_enlaces_existentes(lineas, canales_destinados)
            urls_globales = mapa_urls_principal(lineas)
            # Las fuentes previas del mismo ciclo aún pueden tener bloques
            # pendientes de insertar; no perder sus URLs al recalcular el mapa.
            urls_globales.update(
                item["bloque"][-1].strip()
                for item in bloques_nuevos
                if item.get("bloque") and url_es_valida(item["bloque"][-1].strip())
            )
            if any(sincronizacion.values()):
                print(
                    "  -> sincronización de canales existentes: "
                    f"{sincronizacion['urls_actualizadas']} URLs, "
                    f"{sincronizacion['nombres_actualizados']} nombres, "
                    f"{sincronizacion['categorias_actualizadas']} categorías."
                )

            for canal, destino in canales_destinados:
                if agregar_bloque(canal, destino, urls_globales, bloques_nuevos):
                    agregados_normales += 1
                    nuevos += 1
                else:
                    omitidos_duplicados += 1
            print(f"  -> nuevos: {nuevos}")
            if fuente_es_iptvsv and omitidos_regla_especial:
                print(f"  -> IPTVSV omitidos por regla especial (país genérico): {omitidos_regla_especial}")
        except Exception as e:
            errores += 1
            print(f"  -> ERROR: {e}")

    # --------------------------------------------------------
    # FUENTE COMPLEMENTARIA DE UN SOLO CANAL: FEAR FACTOR (no importar el resto del catálogo).
    if FUENTE_FEAR_FACTOR:
        print(f"\n[CANAL ÚNICO] Fear Factor <- {FUENTE_FEAR_FACTOR}")
        try:
            respuesta = session.get(FUENTE_FEAR_FACTOR, timeout=30)
            respuesta.raise_for_status()
            canal = seleccionar_canal_fear_factor(parsear_m3u(respuesta.text))
            if canal:
                referencias_canales_logo.append(canal)
            if not canal:
                raise RuntimeError("No existe bloque reproducible con nombre exacto Fear Factor.")
            logo = re.search(r'tvg-logo="([^"]+)"', canal.get("extinf", ""), re.I)
            if not logo or not url_es_valida(logo.group(1)):
                raise RuntimeError("Fear Factor no trae logo HTTP(S) válido.")
            destino = buscar_categoria_existente("Competencia", categorias)
            if not destino:
                raise RuntimeError("La categoría Competencia no existe; no se crean categorías nuevas.")
            url_fear = canal["url"].strip()
            logo_fear = logo.group(1).strip()
            existente = False
            for indice_url, linea_url in enumerate(lineas):
                if linea_url.strip() != url_fear:
                    continue
                indice_extinf = indice_url - 1
                while indice_extinf >= 0 and not lineas[indice_extinf].startswith("#EXTINF"):
                    indice_extinf -= 1
                if indice_extinf < 0:
                    continue
                extinf = lineas[indice_extinf]
                logo_existente = re.search(r'tvg-logo="([^"]*)"', extinf, re.I)
                if not logo_existente:
                    logo_existente = re.search(r'(?<![\w-])logo="([^"]*)"', extinf, re.I)
                # Fear Factor conserva cualquier logo que ya tenga la maestra.
                # La fuente solo completa el atributo cuando realmente falta.
                if not logo_existente or not url_es_valida(logo_existente.group(1)):
                    coma = extinf.find(",")
                    extinf = (
                        extinf[:coma].rstrip() + " tvg-logo=\"" + logo_fear + "\"" + extinf[coma:]
                        if coma >= 0 else extinf
                    )
                extinf = reemplazar_categoria(extinf, destino)
                if "," in extinf:
                    extinf = extinf.rsplit(",", 1)[0] + ",Fear Factor"
                lineas[indice_extinf] = extinf
                existente = True
            if existente:
                print("  -> Fear Factor existente actualizado: Competencia + logo oficial de la fuente.")
            else:
                urls = mapa_urls_principal(lineas)
                urls.update(item["bloque"][-1].strip() for item in bloques_nuevos
                            if item.get("bloque") and url_es_valida(item["bloque"][-1].strip()))
                if agregar_bloque(canal, destino, urls, bloques_nuevos):
                    agregados_normales += 1
                    print("  -> Fear Factor agregado a Competencia con URL y logo fuente.")
                else:
                    print("  -> Fear Factor omitido: URL ya presente en un bloque pendiente.")
        except Exception as error_fear:
            errores += 1
            print(f"  -> ERROR Fear Factor: {error_fear}")
    # --------------------------------------------------------

    # PLUTO: proceso independiente.
    # --------------------------------------------------------
    print("\n" + "=" * 72)
    print("PLUTO — SOLO FUENTES PROPIAS")
    print("=" * 72)

    fuentes_pluto_importacion = ordenar_fuentes_pluto()
    for i, fuente in enumerate(fuentes_pluto_importacion, 1):
        print(f"\n[PLUTO {i}/{len(fuentes_pluto_importacion)}] {fuente}")
        try:
            r = session.get(fuente, timeout=30)
            r.raise_for_status()
            canales = parsear_m3u(r.text)
            referencias_canales_logo.extend(canales)
            nuevos = 0
            sin_categoria = 0

            for canal in canales:
                # Pluto ES no debe reinsertar Anime ni la variante regional
                # no funcional de Los Pitufos, ni siquiera en la reparación final.
                if canal_excluido_pluto_es(fuente, canal):
                    continue

                destino = determinar_destino_pluto(
                    canal.get("categoria", ""),
                    canal.get("nombre", ""),
                    categorias,
                )

                if not destino:
                    # No crear carpetas genéricas Pluto TV ni categorías vacías.
                    sin_categoria += 1
                    continue

                url_pluto_fuente = canal.get("url", "").strip()
                if url_pluto_fuente:
                    urls_pluto_fuentes.add(url_pluto_fuente)

                identidad = identidad_pluto(canal.get("extinf", ""), url_pluto_fuente)
                if identidad:
                    urls_pluto_fuentes_por_id[identidad].add(canal.get("url", "").strip())
                    canales_pluto_fuentes_por_id[identidad].append(canal)

                            # Pluto se deduplica por channel ID global: LATAM gana y
                # ES/MX solo aportan IDs todavía ausentes.
                if (
                    identidad
                    and normalizar(destino) in PLUTO_CATEGORIAS_CANONICAS
                    and pluto_ids_canonicos
                    and identidad not in pluto_ids_canonicos
                ):
                    omitidos_duplicados += 1
                    continue

                if debe_omitir_identidad_pluto(fuente, identidad, ids_pluto_fuentes):
                    omitidos_duplicados += 1
                    continue

                # Solo los IDs que realmente aceptamos entran en la cobertura
                # obligatoria. Copias regionales/JWT del mismo ID no se exigen.
                if identidad:
                    ids_pluto_fuentes.add(identidad)
                    aliases_pluto_fuentes[identidad].update(
                        identidades_pluto(canal.get("extinf", ""), url_pluto_fuente)
                    )

                if agregar_bloque(canal, destino, urls_globales, bloques_nuevos):
                    agregados_pluto += 1
                    nuevos += 1
                else:
                    omitidos_duplicados += 1

            print(f"  -> nuevos: {nuevos}")
            if sin_categoria:
                print(f"  -> sin categoría: {sin_categoria}")
        except Exception as e:
            errores += 1
            print(f"  -> ERROR: {e}")

    # 6) Insertar primero los canales nuevos dentro de sus carpetas existentes.
    # Regla estricta: las fuentes nunca crean categorías nuevas.
    lineas = insertar_bloques(lineas, bloques_nuevos)

    # Reaplicar categorías después de insertar las fuentes propias: así la
    # fuente curada puede mover a Competencia canales que ya existían en ES.
    (
        lineas,
        pluto_reubicados_post_import,
        pluto_reubicados_post_import_errores,
        pluto_reubicados_post_import_por_categoria,
    ) = reclasificar_pluto_existente(lineas, session)
    pluto_reubicados += pluto_reubicados_post_import
    pluto_reubicados_errores += pluto_reubicados_post_import_errores

    # 7) Consolidar Pluto sin perder alternativas; la renovación anterior
    # ya aplicó prioridad LATAM > ES > MX.
    lineas, pluto_prioridad_eliminados = deduplicar_pluto_por_prioridad(
        lineas,
        canales_pluto_fuentes_por_id,
    )

    # 8) Consolidar físicamente SOLO Pluto. Esto elimina bloques Pluto
    # intercalados entre categorías ajenas sin mover ningún bloque no-Pluto.
    (
        lineas,
        pluto_movidos_fisicamente,
        pluto_movidos_fisicamente_por_categoria,
    ) = reubicar_bloques_pluto_sin_reordenar_principal(lineas)

    # 9) Limpieza de seguridad: nunca conservar EXTINF sin URL.
    lineas, extinf_huerfanos_eliminados = limpiar_extinf_huerfanos(lineas)

    # 10) Auditoría/normalización FINAL: consolida las carpetas y aplica
    # exclusivamente el orden maestro ACTUAL. La lista antigua no se usa
    # para volver a imponer un orden histórico.
    lineas, cambios_orden = ordenar_y_normalizar_carpetas(lineas)

    # 11) Auditoría final: exact-URL dedupe y limpieza de carpetas especiales.
    (
        lineas,
        duplicados_limpieza_final,
        movimientos_especiales,
    ) = limpiar_duplicados_globales_y_carpetas_especiales(lineas)

    # La limpieza puede vaciar bloques o mover canales, por lo que se vuelve
    # a aplicar el orden maestro una sola vez, sin tocar el orden interno.
    lineas, cambios_orden_final = ordenar_y_normalizar_carpetas(lineas)
    for clave, valor in cambios_orden_final.items():
        if isinstance(valor, int):
            cambios_orden[clave] = cambios_orden.get(clave, 0) + valor

    orden_carpetas = cambios_orden

    # 12) Validación final de URLs duplicadas globales.
    vistos = set()
    duplicados_finales = 0
    for linea in lineas:
        u = linea.strip()
        if url_es_valida(u):
            if u in vistos:
                duplicados_finales += 1
            vistos.add(u)

    # Consolidar de nuevo las categorías después de los ajustes previos.
    # La restauración de canales no-Pluto se ejecuta más abajo, al final.
    lineas, cambios_orden_post_restauracion = ordenar_y_normalizar_carpetas(lineas)
    if cambios_orden_post_restauracion:
        print("Orden final tras autorreparación aplicado.")

    # 14) Consolidación física definitiva: una sola sección por categoría.
    lineas, categorias_fisicas = consolidar_bloques_por_categoria(lineas)
    print(f"Consolidación física final: {categorias_fisicas} categorías.")

    # 15) VALIDACIÓN BLOQUEANTE ANTES DE ESCRIBIR LA PRINCIPAL.
    # Si falla, el workflow se detiene y NO publica una lista incompleta.
    categorias_finales = []
    bloques_finales = []
    categoria_actual = None
    for linea_final in lineas:
        if not linea_final.startswith("#EXTINF"):
            continue
        cat_final = extraer_categoria(linea_final)
        if cat_final != categoria_actual:
            bloques_finales.append(cat_final)
            categoria_actual = cat_final
        categorias_finales.append(normalizar(cat_final))

    prohibidas = {"pluto tv", "total", "otros"}
    categorias_finales_normalizadas = {normalizar(x) for x in categorias_finales}
    alias_permitidos = {
        "el salvador": "el salvador - tcs",
        "documentales y cultura": "documentales",
    }
    categorias_nuevas = {
        cat for cat in categorias_finales_normalizadas
        if cat not in categorias_iniciales_normalizadas
        and alias_permitidos.get(cat) not in categorias_iniciales_normalizadas
        and cat != normalizar("el salvador")
    }
    if categorias_nuevas:
        raise RuntimeError(
            "VALIDACION DE CATEGORIAS FALLIDA: se crearon carpetas nuevas: "
            + ", ".join(sorted(categorias_nuevas))
        )
    presentes_prohibidas = sorted(set(categorias_finales) & prohibidas)
    if presentes_prohibidas:
        raise RuntimeError(
            "VALIDACION DE CARPETAS FALLIDA: siguen presentes "
            + ", ".join(presentes_prohibidas)
        )

    repetidas_bloques = [
        cat for cat in set(bloques_finales)
        if bloques_finales.count(cat) > 1
    ]
    if repetidas_bloques:
        raise RuntimeError(
            "VALIDACION DE BLOQUES FALLIDA: categorías físicas repetidas: "
            + ", ".join(sorted(repetidas_bloques))
        )

    if not lineas or not any(x.startswith("#EXTINF") for x in lineas):
        raise RuntimeError("VALIDACION FALLIDA: la principal quedó sin canales.")

    # Validar después del reordenamiento editorial final: antes se validaba
    # el orden previo y el propio script reordenaba WEST/Zoom recién después.
    lineas = reordenar_canales_especiales(lineas)
    lineas, orden_entretenimiento_stats = ordenar_entretenimiento(lineas)
    print("[EDITORIAL] Entretenimiento restaurado:", orden_entretenimiento_stats)

    # Al mover Pluto TV Motor a Deportes, la categoría puede aparecer antes
    # por la posición de la fuente importada. Reaplicar el orden global de
    # carpetas sin alterar el orden interno de los canales.
    try:
        from scripts.blindajes_principal import ordenar_categorias_definitivo
    except ImportError:
        from blindajes_principal import ordenar_categorias_definitivo
    lineas = ordenar_categorias_definitivo(lineas)

    texto_final = "\n".join(lineas)
    errores_estructura = validate_groups(extract_groups(texto_final)) + validate_special_placements(texto_final)
    if errores_estructura:
        raise RuntimeError("La lista no supera la validación editorial: " + " | ".join(errores_estructura))
    if not texto_final.endswith("\n"):
        texto_final += "\n"

    total_final = sum(1 for x in lineas if x.startswith("#EXTINF"))

    # 17) BLOQUEO DE SEGURIDAD: ninguna señal Pluto presente en las fuentes propias
    # puede desaparecer silenciosamente por una deduplicación por ID.
    ids_pluto_finales = set()
    for i_final, linea_final in enumerate(lineas):
        if linea_final.startswith("#EXTINF"):
            j_final = i_final + 1
            while j_final < len(lineas) and lineas[j_final].startswith("#"):
                j_final += 1
            if j_final < len(lineas) and url_es_valida(lineas[j_final].strip()):
                identidad_final = identidad_pluto(linea_final, lineas[j_final].strip())
                if identidad_final:
                    ids_pluto_finales.add(identidad_final)

    urls_finales = {
        linea_final.strip()
        for linea_final in lineas
        if url_es_valida(linea_final.strip())
    }

    # AUTORREPARACIÓN PLUTO: si una identidad fuente desapareció durante
    # alguna limpieza posterior, reinsertar una representación válida de la
    # misma fuente antes de declarar la principal incompleta.
    ids_pluto_finales_pre = set()
    for i_pre, linea_pre in enumerate(lineas):
        if linea_pre.startswith("#EXTINF"):
            j_pre = i_pre + 1
            while j_pre < len(lineas) and lineas[j_pre].startswith("#"):
                j_pre += 1
            if j_pre < len(lineas) and url_es_valida(lineas[j_pre].strip()):
                identidad_pre = identidad_pluto(linea_pre, lineas[j_pre].strip())
                if identidad_pre:
                    ids_pluto_finales_pre.add(identidad_pre)

    reparados_pluto = 0
    for identidad, canales_fuente in canales_pluto_fuentes_por_id.items():
        if identidad in ids_pluto_finales_pre:
            continue
        canal_fuente = next(
            (c for c in canales_fuente if c.get("url", "").strip() not in urls_finales),
            None,
        )
        if not canal_fuente:
            continue
        destino_fuente = determinar_destino_pluto(
            canal_fuente.get("categoria", ""),
            canal_fuente.get("nombre", ""),
            categorias_de_lineas(lineas),
        )
        if not destino_fuente:
            continue
        extinf_reparado = reemplazar_categoria(
            canal_fuente.get("extinf", ""),
            destino_fuente,
        )
        bloque_reparado = [extinf_reparado]
        bloque_reparado.extend(canal_fuente.get("extras", []))
        bloque_reparado.append(canal_fuente.get("url", "").strip())
        lineas.extend(bloque_reparado)
        urls_finales.add(canal_fuente.get("url", "").strip())
        reparados_pluto += 1

    if reparados_pluto:
        lineas, _ = deduplicar_pluto_existente(lineas)
        lineas, _ = ordenar_y_normalizar_carpetas(lineas)
        urls_finales = {
            linea_final.strip()
            for linea_final in lineas
            if url_es_valida(linea_final.strip())
        }

    # Repetir validación física después del autorreparo.
    categorias_finales_post = []
    bloques_finales_post = []
    categoria_actual_post = None
    for linea_post in lineas:
        if not linea_post.startswith("#EXTINF"):
            continue
        cat_post = extraer_categoria(linea_post)
        if cat_post != categoria_actual_post:
            bloques_finales_post.append(cat_post)
            categoria_actual_post = cat_post
        categorias_finales_post.append(normalizar(cat_post))

    repetidas_post = [
        cat for cat in set(bloques_finales_post)
        if bloques_finales_post.count(cat) > 1
    ]
    if repetidas_post:
        raise RuntimeError(
            "VALIDACION FINAL DE BLOQUES FALLIDA: categorías físicas repetidas: "
            + ", ".join(sorted(repetidas_post))
        )

    # Integrar Pluto MX externo después de las limpiezas para conservar alternativas.
    lineas, pluto_mx_auditoria = integrar_pluto_mx(lineas, session)
    print(
        "Pluto MX externo: "
        f"{pluto_mx_auditoria['agregadas']} agregadas; "
        f"{pluto_mx_auditoria['bases_nuevas']} bases nuevas; "
        f"{pluto_mx_auditoria['sin_coincidencia']} sin coincidencia."
    )

    # La identidad de Pluto ES es obligatoria para esta limpieza. Si no se puede
    # verificar el catálogo, se aborta antes de escribir la lista principal.
    ids_pluto_es_anime = cargar_ids_pluto_es_anime(session)

    # Las reglas de referencia se aplican después de restaurar
    # los canales existentes, para que ninguna reconciliación posterior los deshaga.

    # Restaurar al FINAL de todas las limpiezas y ajustes. Antes se hacía
    # demasiado pronto: las correcciones de referencia y otras normalizaciones
    # posteriores podían volver a retirar los canales recién recuperados.
    # Las categorías eliminadas explícitamente se excluyen dentro del restaurador.
    lineas, no_pluto_restaurados = restaurar_no_pluto_existente(
        lineas,
        bloques_no_pluto_iniciales,
    )
    if no_pluto_restaurados:
        print(f"Autorreparación final: {no_pluto_restaurados} canales no-Pluto restaurados.")

    # Restaurar primero el orden de los canales que ya estaban publicados.
    # Los nuevos se anexan; las carpetas especiales y Pluto conservan sus reglas.
    ids_pluto_orden_protegidos = (
        set(ids_pluto_fuentes)
        | set(pluto_ids_canonicos)
        | obtener_ids_pluto_existentes(lineas_iniciales)
    )
    lineas = restaurar_orden_original_por_categoria(
        lineas,
        lineas_iniciales,
        categorias_reordenables={"Entretenimiento"},
        ids_pluto=ids_pluto_orden_protegidos,
    )

    # Aplicar al FINAL las reglas solicitadas: la restauración histórica puede
    # volver a colocar canales infantiles en su categoría/posición anterior.
    lineas = aplicar_ajustes_referencia(lineas, ids_pluto_es_anime)

    lineas = agrupar_alternativas_por_identidad(lineas)
    total_final = sum(1 for x in lineas if x.startswith("#EXTINF"))

    # ÚLTIMA barrera Pluto: las correcciones posteriores pueden retirar una
    # entrada ya reparada. Restaurar después de TODAS las transformaciones.
    aliases_pluto_salida = set()
    for i_final, extinf_final in enumerate(lineas):
        if not extinf_final.startswith("#EXTINF"):
            continue
        j_final = i_final + 1
        while j_final < len(lineas) and lineas[j_final].startswith("#"):
            j_final += 1
        if j_final < len(lineas) and url_es_valida(lineas[j_final].strip()):
            aliases_pluto_salida.update(
                identidades_pluto(extinf_final, lineas[j_final].strip())
            )

    pluto_reinsertados_finales = []
    for identidad in sorted(ids_pluto_fuentes):
        aliases_fuente = aliases_pluto_fuentes.get(identidad, {identidad})
        if aliases_fuente & aliases_pluto_salida:
            continue
        candidatos = canales_pluto_fuentes_por_id.get(identidad, [])
        canal_fuente = next(
            (c for c in candidatos if (c.get("url") or "").strip()),
            None,
        )
        if not canal_fuente:
            raise RuntimeError(
                f"PLUTO BLOQUEADO: no existe bloque fuente para restaurar {identidad}."
            )
        destino = determinar_destino_pluto(
            canal_fuente.get("categoria", ""),
            canal_fuente.get("nombre", ""),
            categorias_de_lineas(lineas),
        )
        if not destino:
            raise RuntimeError(
                f"PLUTO BLOQUEADO: {identidad} no tiene una categoría existente válida "
                f"(fuente: {canal_fuente.get('categoria', '')!r})."
            )
        pluto_reinsertados_finales.append({
            "categoria": destino,
            "bloque": construir_bloque(canal_fuente, destino),
        })
        aliases_pluto_salida.update(identidades_pluto(
            canal_fuente.get("extinf", ""),
            canal_fuente.get("url", ""),
        ))

    if pluto_reinsertados_finales:
        # Insertar después del ÚLTIMO bloque completo de cada categoría.
        # encontrar_rango_categoria devuelve índices EXTINF; insertar justo
        # después de ese índice partiría el bloque anterior y corrompería la M3U.
        posiciones_por_categoria = {}
        i_pos = 0
        while i_pos < len(lineas):
            if not lineas[i_pos].startswith("#EXTINF"):
                i_pos += 1
                continue
            j_pos = i_pos + 1
            while j_pos < len(lineas) and lineas[j_pos].startswith("#") and not lineas[j_pos].startswith("#EXTINF"):
                j_pos += 1
            if j_pos < len(lineas) and url_es_valida(lineas[j_pos].strip()):
                clave_categoria = normalizar(extraer_categoria(lineas[i_pos]))
                posiciones_por_categoria[clave_categoria] = j_pos + 1
                i_pos = j_pos + 1
            else:
                i_pos = j_pos

        agrupados_pluto = defaultdict(list)
        for item in pluto_reinsertados_finales:
            agrupados_pluto.setdefault(normalizar(item["categoria"]), []).append(item["bloque"])

        inserciones = []
        for clave_categoria, bloques_categoria in agrupados_pluto.items():
            posicion = posiciones_por_categoria.get(clave_categoria)
            if posicion is None:
                raise RuntimeError(
                    f"PLUTO BLOQUEADO: no se encontró el cierre de la categoría {clave_categoria!r}."
                )
            bloque_conjunto = []
            for bloque in bloques_categoria:
                bloque_conjunto.extend(bloque)
            inserciones.append((posicion, bloque_conjunto))

        for posicion, contenido_insertar in sorted(inserciones, reverse=True):
            lineas[posicion:posicion] = contenido_insertar

        print(
            "Autorreparación Pluto final: "
            f"{len(pluto_reinsertados_finales)} canales reinsertados tras la última normalización."
        )

    # Consolidar alternativas ANTES de la restauración definitiva.
    # El agrupador conserva la primera aparición del bloque y podía adelantar
    # una identidad reasignada después de haber restaurado el orden histórico.
    lineas = agrupar_alternativas_por_identidad(lineas)

    # La última operación estructural debe ser restaurar el orden histórico:
    # así ninguna consolidación posterior puede mover un canal existente.
    lineas = restaurar_orden_original_por_categoria(
        lineas,
        lineas_iniciales,
        categorias_reordenables={
            "Entretenimiento",
            "Infantiles",
        },
        ids_pluto=ids_pluto_orden_protegidos,
    )
    lineas = blindar_categoria_general(lineas)

    # Restauración final de Pluto MX: la restauración histórica puede retirar
    # una URL externa aunque la alternativa se hubiera agregado antes.
    # La integración es idempotente (omite URLs ya presentes) y se ejecuta
    # después de la última restauración estructural.
    lineas, pluto_mx_final = integrar_pluto_mx(lineas, session)
    print(
        "Blindaje final Pluto MX: "
        f"{pluto_mx_final['agregadas']} alternativas recuperadas; "
        f"{pluto_mx_final['sin_coincidencia']} sin coincidencia."
    )

    # Prioridad informativa explícita: canales nacionales primero y señales
    # regionales al final, sin cambiar el orden de las demás categorías.
    lineas = ordenar_informativos(lineas)

    # Las variantes no-Pluto pueden compartir tvg-id con una URL Pluto.
    # Añadir los IDs observados en la salida final al conjunto protegido para
    # que una alternativa regional no se confunda con un canal normal reordenado.
    ids_pluto_orden_protegidos.update(obtener_ids_pluto_existentes(lineas))

    # Aplicar las directivas de reconexión a la representación final.
    lineas, reconexiones_agregadas = aplicar_reconexion_por_canal(lineas)
    # Reutilizar también los logos verificados que llegan en las fuentes Pluto propias.
    # Solo se aceptan identidades/nombres con un único logo candidato, para no cruzar marcas.
    logos_pluto_por_id = defaultdict(set)
    logos_pluto_por_nombre = defaultdict(set)
    canal_pluto_por_id = {}
    canal_pluto_por_nombre = {}
    for candidatos in canales_pluto_fuentes_por_id.values():
        for canal_pluto in candidatos:
            extinf_pluto = canal_pluto.get("extinf", "")
            match_id = re.search(r'tvg-id="([^"]+)"', extinf_pluto, re.I)
            match_logo = re.search(r'tvg-logo="([^"]+)"', extinf_pluto, re.I)
            logo_pluto = match_logo.group(1).strip() if match_logo else ""
            if not url_es_valida(logo_pluto):
                continue
            nombre_pluto = normalizar_nombre_canal(
                canal_pluto.get("nombre") or extraer_nombre(extinf_pluto)
            )
            if match_id:
                id_pluto = match_id.group(1).strip().lower()
                logos_pluto_por_id[id_pluto].add(logo_pluto)
                canal_pluto_por_id[id_pluto] = canal_pluto
            if nombre_pluto:
                logos_pluto_por_nombre[nombre_pluto].add(logo_pluto)
                canal_pluto_por_nombre[nombre_pluto] = canal_pluto

    pluto_por_id = {
        ident: canal_pluto_por_id[ident]
        for ident, logos in logos_pluto_por_id.items()
        if len(logos) == 1
    }
    pluto_por_nombre = {
        nombre: canal_pluto_por_nombre[nombre]
        for nombre, logos in logos_pluto_por_nombre.items()
        if len(logos) == 1
    }
    # Referencias de logos: lista de entrada + copia histórica GOD en solo lectura.
    # GOD nunca se escribe ni se modifica; solo sirve para recuperar metadatos ausentes.
    referencias_logos = list(lineas_iniciales)
    logos_historicos = {}
    archivo_referencias = BASE / "scripts" / "logo_references.json"
    if archivo_referencias.is_file():
        try:
            datos_referencias = json.loads(
                archivo_referencias.read_text(encoding="utf-8")
            )
            logos_historicos = {
                url: logo
                for url, logo in datos_referencias.get("logos", {}).items()
                if url_es_valida(url) and url_es_valida(logo)
            }
            print(f"Referencias históricas exactas de logo cargadas: {len(logos_historicos)}")
        except (OSError, ValueError, TypeError) as error_referencias:
            print(f"ADVERTENCIA: no se pudieron cargar referencias históricas de logos: {error_referencias}")
    for canal_ref in referencias_canales_logo:
        extinf_ref = str(canal_ref.get("extinf") or "").strip()
        url_ref = str(canal_ref.get("url") or "").strip()
        if extinf_ref.startswith("#EXTINF") and url_es_valida(url_ref):
            referencias_logos.extend((extinf_ref, url_ref))
    ruta_god = BASE / "IPTV-CHILE-MAESTRA_GOD.m3u"
    lineas_god = []
    if ruta_god.is_file():
        lineas_god = ruta_god.read_text(
            encoding="utf-8-sig", errors="replace"
        ).splitlines()
        referencias_logos.extend(lineas_god)
    # La identidad histórica de GOD tiene prioridad sobre la maestra de entrada:
    # si la maestra ya recibió un logo incorrecto, no debe convertirlo en referencia.
    logos_identidad_bloqueados = extraer_logos_bloqueados_por_identidad(lineas_iniciales)
    logos_identidad_bloqueados.update(
        extraer_logos_bloqueados_por_identidad(lineas_god)
    )
    lineas, logos_restaurados = restaurar_logos_historicos(
        lineas, referencias_logos, pluto_por_id, pluto_por_nombre, logos_historicos,
        logos_bloqueados_por_url=extraer_logos_bloqueados_por_url(lineas_iniciales),
        logos_bloqueados_por_identidad=logos_identidad_bloqueados,
        nombres_autorizados=NOMBRES_LOGOS_AUTORIZADOS_PRINCIPAL,
        logos_autorizados_por_nombre=LOGOS_AUTORIZADOS_PRINCIPAL,
    )
    # Ordenar Anime por franquicia/saga al final para que ninguna etapa posterior lo desordene.
    lineas = ordenar_anime_alfabeticamente(lineas)
    lineas = reordenar_canales_especiales(lineas)
    print(f"Restauración de logos desde la lista de entrada: {logos_restaurados}")
    validar_orden_canales(
        lineas_iniciales,
        lineas,
        # Anime puede recibir altas nuevas desde las fuentes. Su orden final
        # se restaura contra la maestra en el orquestador, después de sincronizar.
        categorias_reordenables={
            "Entretenimiento",
            "Infantiles",
            "Anime",
            # Informativos se ordena deliberadamente al final: nacionales/prioritarios
            # primero y señales regionales después. Su orden se valida con la prueba
            # específica de prioridad de Informativos, no con la protección histórica.
            "Noticieros",
            # España recibe canales reclasificados desde Anime; la restauración
            # conserva el orden de URLs, pero su validación por nombre es ambigua.
            "España",
            "CHILE",
            "Música",
        },
        ids_pluto_omitidos=ids_pluto_orden_protegidos,
    )
    print(f"Reconexión/caché aplicados en salida final: {reconexiones_agregadas}")

    # Reparación y barrera final antes de escribir: ninguna etapa de
    # ordenación, importación o reclasificación puede dejar estos canales fuera.
    lineas, competencia_reparados_final = forzar_categoria_competencia_protegida(lineas)
    if competencia_reparados_final:
        print(
            "[BLINDAJE COMPETENCIA] "
            f"{competencia_reparados_final} entradas corregidas al finalizar."
        )
    validar_categoria_competencia_protegida(lineas)

    texto_final = "\n".join(lineas)
    if not texto_final.endswith("\n"):
        texto_final += "\n"

    # Validación final después del autorreparo: una representación por ID
    # aceptado es suficiente; no se exige conservar cada JWT regional.
    aliases_pluto_finales_actualizados = set()
    for i_post, linea_post in enumerate(lineas):
        if not linea_post.startswith("#EXTINF"):
            continue
        j_post = i_post + 1
        while j_post < len(lineas) and lineas[j_post].startswith("#"):
            j_post += 1
        if j_post < len(lineas) and url_es_valida(lineas[j_post].strip()):
            aliases_pluto_finales_actualizados.update(
                identidades_pluto(linea_post, lineas[j_post].strip())
            )

    ids_pluto_ausentes = calcular_ids_pluto_faltantes(
        ids_pluto_fuentes,
        aliases_pluto_fuentes,
        aliases_pluto_finales_actualizados,
    )
    if ids_pluto_ausentes:
        detalle_ids = {
            identidad: sorted(aliases_pluto_fuentes.get(identidad, {identidad}))
            for identidad in sorted(ids_pluto_ausentes)
        }
        raise RuntimeError(
            "VALIDACION PLUTO FALLIDA: faltan "
            f"{len(ids_pluto_ausentes)} IDs de las fuentes propias "
            "después del autorreparo. "
            f"Identidades no encontradas y aliases: {detalle_ids}"
        )

    # Escritura segura: solo publicar en disco después de superar todas las
    # validaciones bloqueantes, evitando dejar una principal parcial al fallar.
    PRINCIPAL.write_text(
        texto_final,
        encoding="utf-8",
        newline="\n",
    )

    print("\n" + "=" * 72)
    print("RESUMEN")
    print("=" * 72)
    print(f"Canales iniciales:                 {total_inicial}")
    print(f"Pluto terceros reemplazados:         {pluto_reemplazo["reemplazados"]}")
    print(f"Pluto terceros sin reemplazo:        {pluto_reemplazo["eliminados_sin_reemplazo"]}")
    print(f"Pluto ya propios conservados:        {pluto_reemplazo["ya_propios"]}")
    print(f"Pluto reubicados por categoría:        {pluto_reubicados}")
    print(f"Errores sincronizando carpetas Pluto:   {pluto_reubicados_errores}")
    print(f"Pluto duplicados por URL exacta:       {pluto_duplicados_existentes}")
    print(f"Pluto canónicos eliminados (no LATAM):  {pluto_canonicos_eliminados}")
    print(f"Pluto canónicos movidos de carpeta:     {pluto_canonicos_movidos}")
    print(f"Pluto bloques reubicados físicamente: {pluto_movidos_fisicamente}")
    print(f"Pluto Brasil movidos a carpeta Brasil: {pluto_brasil_movidos}")
    print(f"Errores al revisar Pluto Brasil:       {pluto_brasil_errores}")
    print(f"Sin categoría eliminados:           {limpieza['sin_nombre_eliminados']}")
    print(f"TOTAL/OTROS duplicados eliminados:  {limpieza['total_otros_duplicados_eliminados']}")
    print(f"TOTAL/OTROS reclasificados:          {limpieza['total_otros_movidos']}")
    print(f"Canales colaborador agregados:      {agregados_normales}")
    print(f"Canales Pluto propios agregados:    {agregados_pluto}")
    print(f"Duplicados omitidos al agregar:     {omitidos_duplicados}")
    print(f"Duplicados exactos eliminados en auditoría final: {duplicados_limpieza_final}")
    print(f"Duplicados Pluto por prioridad LATAM>ES>MX eliminados: {pluto_prioridad_eliminados}")
    print(f"Duplicados finales detectados:      {duplicados_finales}")
    print(f"Fuentes con error:                  {errores}")
    print(f"Canales finales:                    {total_final}")
    print(f"Infantil -> INFANTILES:              {orden_carpetas['infantil_a_infantiles']}")
    print(f"Teen -> INFANTILES:                  {orden_carpetas['teen_a_infantiles']}")
    print(f"Noticias -> INFORMATIVOS:             {orden_carpetas['noticias_a_informativos']}")
    if movimientos_especiales:
        print("\nCARPETAS ESPECIALES corregidas:")
        for cat, cantidad in sorted(movimientos_especiales.items()):
            print(f"  - {cat}: {cantidad} canales")

    if pluto_movidos_fisicamente_por_categoria:
        print("\nPLUTO reubicados físicamente por carpeta:")
        for cat, cantidad in sorted(pluto_movidos_fisicamente_por_categoria.items()):
            print(f"  - {cat}: {cantidad} canales")

    if limpieza["movidos_por_categoria"]:
        print("\nTOTAL/OTROS movidos por categoría:")
        for cat, cantidad in sorted(limpieza["movidos_por_categoria"].items()):
            print(f"  - {cat}: {cantidad}")

    print("\nREGLAS ACTIVAS:")
    print("  - La principal conserva su orden existente.")
    print("  - IPTVSV.m3u usa reglas propias y NO hereda ninguna regla de Pluto.")
    print("  - IPTVSV: no crea/alimenta carpetas-país genéricas; se respetan solo excepciones explícitas.")
    print("  - Dedupe global por URL para fuentes normales.")
    print("  - Pluto: dedupe por URL exacta; URLs distintas del mismo canal se conservan como opciones.")
    print("  - Auditoría final: una URL exacta solo puede quedar una vez en toda la principal.")
    print("  - Telemundo Noticias conserva solo señales Telemundo; Sky Sports solo señales Sky Sports.")
    print("  - Pluto: las carpetas existentes se sincronizan con la categoría de la fuente propia.")
    if pluto_reubicados_por_categoria:
        for cat, cantidad in sorted(pluto_reubicados_por_categoria.items()):
            print(f"      * {cat}: {cantidad} canales reubicados")
    print("  - Pluto: una sola entrada por channel ID global; mismo nombre con ID distinto se conserva.")
    print("  - No se eliminan canales existentes salvo limpieza explícita:")
    print("      * Pluto antiguo")
    print("      * categoría sin nombre")
    print("      * duplicados dentro de TOTAL/OTROS")
    print("  - TOTAL/OTROS únicos se reclasifican cuando es posible.")
    print("  - Ninguna fuente puede crear categorías nuevas.")
    print("  - Pluto antiguo se elimina antes de cargar Pluto propio.")
    print("  - Pluto propio usa exclusivamente FUENTES_PLUTO.")
    print("  - CHILE de fuentes normales -> CHILE.")
    print("  - LATAM.m3u NO crea carpeta LATAM: sus canales se redistribuyen por país/temática; los no clasificables se omiten.")
    print("=" * 72)



if __name__ == "__main__":
    main()
, linea)
        if match and match.group(2).strip():
            linea = f"{match.group(1)},{match.group(2).strip()}"
    return linea
def reemplazar_categoria(extinf, destino):
    if re.search(r'group-title="[^"]*"', extinf, re.I):
        return re.sub(
            r'group-title="[^"]*"',
            f'group-title="{destino}"',
            extinf,
            count=1,
            flags=re.I,
        )
    # Conserva la duración EXTINF existente e inserta group-title después de ella.
    return re.sub(
        r"^(#EXTINF:\s*[^,\s]+)(.*)$",
        lambda match: f'{match.group(1)} group-title="{destino}"{match.group(2)}',
        extinf,
        count=1,
        flags=re.I,
    )

def buscar_categoria_existente(nombre, categorias):
    objetivo = normalizar(nombre)
    if not objetivo:
        return None
    for categoria in categorias:
        if normalizar(categoria) == objetivo:
            return categoria
    return None

def encontrar_categoria_tematica(texto, categorias):
    texto = normalizar(texto)
    reglas = [
        ("ANIME", [r"\banime\b", r"\benergeek\s+fan\b"]),
        ("INFANTILES", [r"\b(infantil|infantiles|kids|kid|teen|nick)\b"]),
        ("DEPORTES", [r"\b(deporte|deportes|sport|sports|futbol|football)\b"]),
        ("MUSICA", [r"\b(musica|music)\b"]),
        ("CINE", [r"\b(cine|peliculas|pelicula|movies|movie|films?)\b"]),
        ("SERIES", [r"\b(series|serie)\b"]),
        ("ENTRETENIMIENTO", [r"\b(entretenimiento|entertainment|reto|reality|realities|concurso|concursos|programa|programas)\b"]),
        ("COMEDIA", [r"\b(comedia|comedy)\b"]),
        ("RELIGIOSOS", [r"\b(religioso|religiosos|religion)\b"]),
        ("DOCUMENTALES", [r"\b(documental|documentales|documentary)\b"]),
        ("NOTICIEROS", [
            r"\b(noticias|noticia|informativos|news|tn|todo noticias)\b",
            r"\brtve\b.*\b(24\s*horas|24h)\b",
            r"\b(24\s*horas|24h)\b.*\brtve\b",
        ]),

    ]
    for candidato, patrones in reglas:
        if any(re.search(p, texto) for p in patrones):
            destino = buscar_categoria_existente(candidato, categorias)
            if destino:
                return destino
    return None

PAISES_GENERICO_IPTVSV = {
    "peru", "bolivia", "argentina", "brasil", "colombia", "ecuador",
    "venezuela", "paraguay", "mexico", "espana", "costa rica",
    "republica dominicana", "chile", "el salvador", "el salvador - tcs", "guatemala", "honduras",
    "nicaragua", "panama", "cuba", "puerto rico", "uruguay"
}


def es_fuente_iptvsv(fuente):
    return fuente == FUENTE_IPTVSV


def es_categoria_pais_generica_iptvsv(categoria):
    c = normalizar(categoria)
    return c in PAISES_GENERICO_IPTVSV or bool(re.match(r"^(el )?(salvador|guatemala|honduras|nicaragua|panama|cuba|puerto rico|uruguay)$", c))


INFORMATIVOS_PRIORITARIOS = [
    r"^cnn chile(?:\b|$)",
    r"^24 horas tvn(?:\b|$)",
    r"^meganoticias(?:\b|$)",
    r"^tn(?:\s|$)",
    r"^n\+\s*mexico(?:\b|$)",
    r"^noticias caracol(?:\b|$)",
    r"^rcn noticias(?:\b|$)",
    r"^telesur$",
    r"^cnn en espanol(?:\b|$)",
    r"^bbc news mundo(?:\b|$)",
    r"^dw espanol(?:\b|$)",
    r"^france 24 espanol(?:\b|$)",
    r"^euronews espanol(?:\b|$)",
    r"^rtve canal 24 horas(?:\b|$)",
    r"^cgtn espanol(?:\b|$)",
    r"^telemundo noticias ahora(?:\b|$)",
    r"^pauta(?: tv)?(?:\b|$)",
]


def indice_prioridad_informativos(nombre):
    nombre = normalizar(nombre)
    for indice, patron in enumerate(INFORMATIVOS_PRIORITARIOS):
        if re.search(patron, nombre, re.I):
            return indice
    return None


def es_canal_prioritario_informativos(nombre):
    return indice_prioridad_informativos(nombre) is not None


REGIONALES_INFORMATIVOS = (
    "monterrey", "guadalajara", "tijuana", "culiacan", "los mochis",
    "mazatlan", "ciudad obregon", "neuquen", "andalucia", "santo domingo",
    "loja", "quito", "pichincha", "santiago", "la paz", "copiapo",
    "atacama", "antofagasta", "vina del mar", "valparaiso", "rancagua",
    "o'higgins", "constitucion", "maule", "concepcion", "bio bio",
    "coyhaique", "aysen", "misiones", "resistencia", "chaco", "santa fe",
    "san luis", "buenos aires", "la plata", "santa clara del mar",
    "tres arroyos", "puan", "punta arenas", "magallanes", "fuengirola",
    "malaga", "ciudad real", "castilla-la mancha", "chiclayo",
    "lambayeque", "la costa", "nuble", "linares", "california",
    "florida", "noreste", "texas",
)


def es_regional_informativos(nombre):
    if es_canal_prioritario_informativos(nombre):
        return False
    nombre = normalizar(nombre)
    if (
        re.match(r"^telesur(?:\s+english)?\s*\|\s*ve\b", nombre)
        or re.match(r"^telesur costa rica\b", nombre)
    ):
        return True
    if re.match(r"^telemundo noticias (california|florida|noreste|texas)\b", nombre):
        return True
    if any(ubicacion in nombre for ubicacion in REGIONALES_INFORMATIVOS):
        return True

    paises = {
        "argentina", "bolivia", "brasil", "chile", "colombia", "costa rica",
        "cuba", "ecuador", "el salvador", "espana", "estados unidos",
        "guatemala", "honduras", "mexico", "nicaragua", "panama", "paraguay",
        "peru", "puerto rico", "republica dominicana", "uruguay", "venezuela",
    }
    for ubicacion in re.findall(r"\(([^)]*)\)", nombre):
        if "nacional" in ubicacion or "internacional" in ubicacion:
            continue
        partes = [
            parte.strip()
            for parte in re.split(r"\s*[-/]\s*", ubicacion)
            if parte.strip()
        ]
        if len(partes) >= 2:
            if any(parte in paises for parte in partes) and any(parte not in paises for parte in partes):
                return True
            if all(parte not in paises for parte in partes):
                return True
    return False


def determinar_destino_iptvsv(categoria, nombre, categorias):
    """Conserva la carpeta de origen salvo prioridades informativas y alias explícitos."""
    categoria = (categoria or "").strip()
    if not categoria:
        return None

    categoria_norm = normalizar(categoria)
    if categoria_norm == "telemundo noticias" or es_canal_prioritario_informativos(nombre):
        return buscar_categoria_existente("Noticieros", categorias)

    tema = encontrar_categoria_tematica(nombre, categorias)
    if tema and normalizar(tema) in {"noticieros", "informativos"}:
        return tema

    aliases = {
        "chile": "CHILE",
        "el salvador": "EL Salvador",
        "el salvador - tcs": "EL Salvador",
        "el salvador local": "EL Salvador",
        "tv chichicasteca": "Guatemala",
        "cine / peliculas": "Películas",
        "cine / peliculas premium": "Películas Premium",
        "documentales y cultura": "Documentales",
        "doramas / asia": "Doramas",
        "entretenimiento / cine / series": "Entretenimiento",
        "documentales": "Documentales",
        "infantil": "Infantiles",
        "teen": "Infantiles",
        "noticias": "Noticieros",
        "informativos": "Noticieros",
        "tecnologia": "Entretenimiento",
    }
    if categoria_norm == "tv mas importantes de cada pais":
        return buscar_categoria_existente("TV MÁS IMPORTANTES DE CADA PAÍS", categorias)
    return buscar_categoria_existente(aliases.get(categoria_norm, categoria), categorias)
def validar_integridad_iptvsv(lineas, canales, categorias):
    """Barrera bloqueante para impedir que IPTVSV vuelva a perder categorías.

    Reglas:
      - La URL es la identidad del canal para deduplicación.
      - Si una URL de IPTVSV ya existe, su categoría debe coincidir con la
        categoría de origen, salvo alias canónicos explícitos.
      - Una categoría IPTVSV no-país no puede desaparecer de la principal
        mientras la fuente siga aportando canales de esa categoría.
      - Si la misma URL aparece en IPTVSV con categorías distintas, se detiene
        la actualización en lugar de elegir una categoría arbitrariamente.
      - Las categorías-país genéricas siguen excluidas por regla del proyecto.
    """
    urls_conflictivas_cuarentena = {
        "https://183.giatvcdn.com/giatvplayout7/giatv-209474/playlist.m3u8":
            "IPTVSV repite la misma URL como Delmi (Anime) y Laika Channel (ES) (Infantiles)",
    }
    canales_antes_cuarentena = len(canales)
    canales[:] = [
        canal for canal in canales
        if (canal.get("url") or "").strip() not in urls_conflictivas_cuarentena
    ]
    urls_cuarentena = canales_antes_cuarentena - len(canales)
    if urls_cuarentena:
        print("[IPTVSV][CUARENTENA] Se omiten registros con categoría ambigua; se preservan los canales actuales.")

    por_url = defaultdict(set)
    for canal in canales:
        url = (canal.get("url") or "").strip()
        categoria = (canal.get("categoria") or "").strip()
        if url and categoria:
            por_url[url].add(categoria)

    conflictos_fuente = {
        url: sorted(cats)
        for url, cats in por_url.items()
        if len({normalizar(c) for c in cats}) > 1
    }
    if conflictos_fuente:
        muestra = list(conflictos_fuente.items())[:10]
        raise RuntimeError(
            "IPTVSV BLOQUEADO: una misma URL trae categorías distintas en la fuente: "
            + "; ".join(f"{u} => {cats}" for u, cats in muestra)
        )

    # Construir mapa URL -> categorías actuales de la principal.
    actual_por_url = defaultdict(set)
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            i += 1
            continue
        extinf = lineas[i]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1
        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            actual_por_url[lineas[j].strip()].add(extraer_categoria(extinf))
            i = j + 1
        else:
            i = j

    errores = []
    categorias_faltantes = set()
    for categoria in sorted({c.get("categoria", "").strip() for c in canales if c.get("categoria", "").strip()}):
        if es_categoria_pais_generica_iptvsv(categoria):
            continue
        destino = determinar_destino_iptvsv(categoria, "", categorias)
        if not destino:
            categorias_faltantes.add(categoria)

    if categorias_faltantes:
        raise RuntimeError(
            "IPTVSV BLOQUEADO: faltan en la principal categorías de origen "
            "no-país que la fuente sigue usando: "
            + ", ".join(sorted(categorias_faltantes))
        )

    for canal in canales:
        url = (canal.get("url") or "").strip()
        categoria = (canal.get("categoria") or "").strip()
        if not url or not categoria or es_categoria_pais_generica_iptvsv(categoria):
            continue
        destino = determinar_destino_iptvsv(categoria, canal.get("nombre", ""), categorias)
        if not destino:
            continue
        actuales = actual_por_url.get(url, set())
        if not actuales:
            continue
        if any(normalizar(actual) != normalizar(destino) for actual in actuales):
            errores.append(
                f"{url} :: fuente='{categoria}' :: principal={sorted(actuales)} :: esperado='{destino}'"
            )

    if errores:
        muestra = errores[:20]
        raise RuntimeError(
            "IPTVSV BLOQUEADO: se detectaron canales existentes en una "
            "categoría distinta de la fuente. "
            + " | ".join(muestra)
        )

    return {
        "urls_fuente": len(por_url),
        "categorias_faltantes": len(categorias_faltantes),
        "conflictos_fuente": len(conflictos_fuente),
        "urls_cuarentena": urls_cuarentena,
        "errores_categoria": len(errores),
    }


def reclasificar_iptvsv_existente(lineas, canales, categorias):
    """Hace que la categoría declarada por IPTV-SV mande también para URLs ya existentes.

    No duplica enlaces. Solo cambia group-title de una URL que ya estaba en la
    principal. Telemundo Noticias y Sky Sports permanecen protegidos porque
    esas carpetas fueron definidas como canónicas para sus enlaces.
    """
    destino_por_url = {}
    conflictos = 0

    for canal in canales:
        url = (canal.get("url") or "").strip()
        if not url:
            continue
        destino = determinar_destino_iptvsv(
            canal.get("categoria", ""),
            canal.get("nombre", ""),
            categorias,
        )
        if not destino:
            continue
        anterior = destino_por_url.get(url)
        if anterior and normalizar(anterior) != normalizar(destino):
            conflictos += 1
            continue
        destino_por_url[url] = destino

    salida = []
    movidos = 0
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            salida.append(lineas[i])
            i += 1
            continue

        extinf = lineas[i]
        bloque = [extinf]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            bloque.append(lineas[j])
            j += 1

        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            url = lineas[j].strip()
            bloque.append(url)
            j += 1

            destino = destino_por_url.get(url)
            actual = extraer_categoria(extinf)
            if destino and normalizar(actual) != normalizar(destino):
                bloque[0] = reemplazar_categoria(extinf, destino)
                movidos += 1

        salida.extend(bloque)
        i = j

    return salida, movidos, conflictos

# Identidades editoriales protegidas. Esta lista es la única fuente de verdad
# para los clasificadores del alimentador y la sincronización incremental.
CLAVES_CANALES_COMPETENCIA_PROTEGIDOS = (
    "americanninjawarrior",
    "ninjawarrior",
    "plutotvcompetencias",
    "wipeout",
    "survivormexico",
    "desafiosuperhumanos",
    "americangladiators",
    "sharktankmexico",
    "minutoparaganar",
    "escapeperfecto",
    "monsterjam",
    "wwenxt",
    "dogelcazarrecompensas",
    "masterchef",
    "hellskitchen",
    "robotwars",
    "fearfactor",
)


def es_canal_competencia_protegido(nombre):
    """Reconoce franquicias de Competencia sin absorber señales regionales de Brasil."""
    nombre_clave = re.sub(r"[^a-z0-9]+", "", normalizar(nombre or ""))
    # MasterChef Brasil Profissionais y Mais MasterChef Brasil son señales
    # regionales brasileñas: su carpeta Brasil se conserva, no se reclasifican.
    if "masterchef" in nombre_clave and ("brasil" in nombre_clave or "brazil" in nombre_clave):
        return False
    return bool(nombre_clave) and any(
        clave in nombre_clave for clave in CLAVES_CANALES_COMPETENCIA_PROTEGIDOS
    )


def forzar_categoria_competencia_protegida(lineas):
    """Corrige group-title de todas las entradas protegidas sin tocar URL/logo."""
    salida = list(lineas)
    movidos = 0
    for indice, extinf in enumerate(salida):
        if not extinf.startswith("#EXTINF"):
            continue
        if es_canal_competencia_protegido(extraer_nombre(extinf)):
            if normalizar(extraer_categoria(extinf)) != "competencia":
                salida[indice] = reemplazar_categoria(extinf, "Competencia")
                movidos += 1
    return salida, movidos


def validar_categoria_competencia_protegida(lineas):
    """Falla cerrado si un canal editorial protegido sale de Competencia."""
    errores = []
    for indice, extinf in enumerate(lineas):
        if not extinf.startswith("#EXTINF"):
            continue
        nombre = extraer_nombre(extinf)
        if es_canal_competencia_protegido(nombre):
            categoria = extraer_categoria(extinf)
            if normalizar(categoria) != "competencia":
                errores.append((indice + 1, nombre, categoria))
    if errores:
        detalle = "; ".join(
            f"línea {linea}: {nombre!r} quedó en {categoria or '[sin categoría]'}"
            for linea, nombre, categoria in errores
        )
        raise RuntimeError(
            "BLINDAJE COMPETENCIA FALLIDO: canales protegidos fuera de Competencia: "
            + detalle
        )
    return True


def categoria_forzada_por_nombre(nombre):
    """Categorías editoriales fijas para canales que no deben cambiar de carpeta."""
    nombre_norm = normalizar(nombre or "")
    if es_canal_competencia_protegido(nombre):
        return "Competencia"
    if nombre_norm.startswith("pauta"):
        return "Noticieros"
    if re.match(r"^chocolate\s*fm\b", nombre_norm):
        return "Música"
    if "zoom tecnologico" in nombre_norm:
        return "Entretenimiento"
    if nombre_norm.startswith("cine western") or re.match(r"^west(?:\b|\s|\()", nombre_norm):
        return "Entretenimiento"
    return None


def determinar_destino(categoria, nombre, pais_fuente, categorias):
    texto = normalizar(f"{categoria or ''} {nombre or ''}")
    categoria_norm = normalizar(categoria or "")
    categoria_forzada = categoria_forzada_por_nombre(nombre)
    if categoria_forzada:
        destino_forzado = buscar_categoria_existente(categoria_forzada, categorias)
        if destino_forzado:
            return destino_forzado
    if categoria_norm == "informativos":
        return buscar_categoria_existente("Noticieros", categorias)
    if categoria_norm == "tecnologia":
        return buscar_categoria_existente("Entretenimiento", categorias)

    if pais_fuente == "religiosos":
        return buscar_categoria_existente("RELIGIOSOS", categorias)

    if pais_fuente == "musica":
        return buscar_categoria_existente("MÚSICA", categorias)

    # Excepción explícita: Pluto España no debe entrar en Anime.
    if pais_fuente == "espana" and re.search(r"\banime\b", texto):
        return buscar_categoria_existente("España", categorias)

    # La temática comprobable prevalece sobre el país: noticias a Informativos,
    # novelas a Novelas, deportes a Deportes, etc. País solo es fallback.
    if es_canal_prioritario_informativos(nombre):
        destino = buscar_categoria_existente("Noticieros", categorias)
        if destino:
            return destino

    destino_tematico = encontrar_categoria_tematica(texto, categorias)
    if destino_tematico and normalizar(destino_tematico) != "general":
        return destino_tematico

    # LATAM/Chile y los demás países solo se usan cuando no hay temática clara.
    if pais_fuente == "chile":
        return buscar_categoria_existente("CHILE", categorias)

    if pais_fuente in CATEGORIAS_PAIS:
        destino = buscar_categoria_existente(CATEGORIAS_PAIS[pais_fuente], categorias)
        if destino:
            return destino

    aliases = {
        "peru": ["peru"],
        "bolivia": ["bolivia"],
        "argentina": ["argentina"],
        "brasil": ["brasil", "brazil"],
        "colombia": ["colombia"],
        "ecuador": ["ecuador"],
        "venezuela": ["venezuela"],
        "paraguay": ["paraguay"],
        "mexico": ["mexico"],
        "espana": ["espana", "spain"],
        "costa rica": ["costa rica"],
        "republica dominicana": ["republica dominicana", "dominican republic"],
        "chile": ["chile"],
    }
    for pais, nombres in aliases.items():
        if any(normalizar(alias) in texto for alias in nombres):
            # Chile usa CHILE como destino, pero no se agrega al mapa general
            # de países: esa colección también controla el orden final y CHILE
            # debe permanecer siempre en la primera posición.
            categoria_destino = "CHILE" if pais == "chile" else CATEGORIAS_PAIS[pais]
            destino = buscar_categoria_existente(categoria_destino, categorias)
            if destino:
                return destino

    return None


def canal_excluido_pluto_es(fuente, canal):
    """Aplica exclusiones regionales explícitas sin borrar versiones LATAM."""
    categoria = normalizar(canal.get("categoria", ""))
    extinf = canal.get("extinf", "")
    tvg_name = re.search(r'tvg-name="([^"]*)"', extinf, re.I)
    nombre = normalizar(
        (tvg_name.group(1) if tvg_name else "") + " " +
        (canal.get("nombre") or extraer_nombre(extinf))
    )
    fuente_es = "pluto_es.m3u" in (fuente or "").lower()
    variante_espana = bool(re.search(r"\b(?:españa|spain)\b", nombre))
    pitufo_es = (
        ("pitufo tv" in nombre or "los pitufos" in nombre)
        and bool(re.search(r"\b(?:es|españa|spain)\b", nombre))
    )
    if categoria == "anime" and variante_espana:
        return True
    if pitufo_es:
        return True
    if fuente_es and (categoria == "anime" or "los pitufos" in nombre):
        return True
    return False


def determinar_destino_pluto(categoria, nombre, categorias):
    """
    Decide dónde va un canal Pluto respetando primero la carpeta declarada
    por Pluto y luego la temática de esa carpeta.

    Excepción fija: Pluto TV Brazil es contenido en portugués y va
    exclusivamente a la carpeta-país Brasil, nunca a una carpeta temática
    de la lista en español.

    Prioridad:
      1) Si la carpeta de Pluto coincide con una carpeta existente, usarla.
      2) Si la carpeta/nombre indica una temática (ANIME, INFANTILES, CINE,
         etc.), usar la carpeta temática existente.
      3) Si no hay coincidencia, el llamador conserva la categoría original
         de Pluto y la agrega al final.

    La deduplicación se hace globalmente por URL, por lo que:
      - tres Pokémon Pluto con tres URLs distintas => entran los 3;
      - la misma URL repetida en otra lista => entra solo 1.
    """
    categoria = (categoria or "").strip()
    nombre = (nombre or "").strip()
    texto = normalizar(f"{categoria} {nombre}")
    categoria_norm = normalizar(categoria)
    categoria_forzada = categoria_forzada_por_nombre(nombre)
    if categoria_forzada:
        return buscar_categoria_existente(categoria_forzada, categorias)
    if categoria_norm == "informativos":
        return buscar_categoria_existente("Noticieros", categorias)
    if categoria_norm == "tecnologia":
        return buscar_categoria_existente("Entretenimiento", categorias)

    # Pluto TV Brazil: exclusivamente carpeta-país Brasil.
    if re.search(r"\b(pluto\s*tv\s*)?(brazil|brasil)\b", texto):
        destino_brasil = buscar_categoria_existente("Brasil", categorias)
        return destino_brasil

    # NUNCA crear ni respetar una carpeta genérica "Pluto TV".
    # Se clasifica por nombre/tema y, si no hay destino seguro, se omite
    # para evitar que vuelva a aparecer esa carpeta.
    if normalizar(categoria) == "pluto tv":
        destino_especial = destino_especial_total_otros(nombre, categoria, categorias)
        if destino_especial and normalizar(destino_especial) != "pluto tv":
            return destino_especial
        return None

    exacta = buscar_categoria_existente(categoria, categorias)
    if exacta:
        return exacta

    destino_tematico = encontrar_categoria_tematica(
        f"{categoria} {nombre}",
        categorias,
    )
    return destino_tematico if destino_tematico else None

def construir_bloque(canal, destino):
    bloque = [
        reemplazar_categoria(canal["extinf"], destino),
    ]
    bloque.extend(canal.get("extras", []))
    bloque.append(canal["url"].strip())
    return bloque

def encontrar_rango_categoria(lineas, categoria):
    objetivo = normalizar(categoria)
    inicio = fin = None
    for i, linea in enumerate(lineas):
        if not linea.startswith("#EXTINF"):
            continue
        cat = normalizar(extraer_categoria(linea))
        if cat == objetivo:
            if inicio is None:
                inicio = i
            fin = i
        elif inicio is not None:
            break
    return (inicio, fin) if inicio is not None else None

def categorias_de_lineas(lineas):
    categorias = []
    for linea in lineas:
        if linea.startswith("#EXTINF"):
            cat = extraer_categoria(linea)
            if cat and not any(normalizar(cat) == normalizar(x) for x in categorias):
                categorias.append(cat)
    return categorias

def mapa_urls_principal(lineas):
    urls = set()
    for linea in lineas:
        if url_es_valida(linea.strip()):
            urls.add(linea.strip())
    return urls

def identidad_pluto(extinf, url):
    """
    Identidad estable de un canal Pluto:
      1) tvg-id, cuando existe;
      2) channel ID embebido en la URL;
      3) sin ID, no se fuerza deduplicación por nombre.
    Esto permite conservar canales con el mismo nombre pero IDs Pluto
    realmente distintos, y eliminar copias regionales del mismo canal.
    """
    m_id = re.search(r'tvg-id="([^"]+)"', extinf or "", re.I)
    if m_id and m_id.group(1).strip():
        return "id:" + m_id.group(1).strip().lower()
    cid = extraer_pluto_id(url)
    return "id:" + cid if cid else ""

def reclasificar_pluto_existente(lineas, session):
    """
    Revisa TODOS los Pluto que ya están en la principal y sincroniza su
    carpeta con la categoría declarada por nuestras listas Pluto propias.

    Esto corrige el caso en que un canal Pluto ya existía en la principal
    bajo una carpeta genérica (por ejemplo RETRO/COMPETENCIA/otra) pero la
    fuente oficial propia lo declara en una carpeta temática concreta.

    No cambia URL, nombre, logo ni otros metadatos: solo group-title.
    No elimina canales.
    """
    categorias_fuente = {}
    errores = 0

    # Pluto LATAM es la referencia temática principal. Las listas regionales
    # complementan, pero nunca deben sobrescribir una categoría ya declarada
    # por LATAM. Brasil se corrige después con su regla específica.
    fuentes_pluto_ordenadas = ordenar_fuentes_pluto()

    for fuente in fuentes_pluto_ordenadas:
        try:
            r = session.get(fuente, timeout=30)
            r.raise_for_status()
            for canal in parsear_m3u(r.text):
                identidad = identidad_pluto(
                    canal.get("extinf", ""),
                    canal.get("url", ""),
                )
                categoria = (canal.get("categoria") or "").strip()
                if identidad and categoria:
                    # LATAM conserva prioridad general; la fuente curada puede
                    # imponer la carpeta explícita de sus canales seleccionados.
                    if fuente == FUENTE_PLUTO_COMPETENCIA:
                        categorias_fuente[identidad] = categoria
                    else:
                        categorias_fuente.setdefault(identidad, categoria)
        except Exception as e:
            errores += 1
            print(f"  -> No se pudo consultar Pluto para sincronizar carpetas: {fuente} :: {e}")

    categorias_actuales = categorias_de_lineas(lineas)
    salida = []
    movidos = 0
    por_categoria = defaultdict(int)
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            salida.append(lineas[i])
            i += 1
            continue

        extinf = lineas[i]
        bloque = [extinf]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            bloque.append(lineas[j])
            j += 1

        if j >= len(lineas) or not url_es_valida(lineas[j].strip()):
            salida.extend(bloque)
            i = j
            continue

        url = lineas[j].strip()
        bloque.append(url)
        j += 1

        if not es_url_pluto(url):
            salida.extend(bloque)
            i = j
            continue

        identidad = identidad_pluto(extinf, url)
        categoria_fuente = categorias_fuente.get(identidad)
        if not categoria_fuente:
            salida.extend(bloque)
            i = j
            continue

        nombre_canal = extraer_nombre(extinf)
        categoria_forzada = categoria_forzada_por_nombre(nombre_canal)
        destino = (
            buscar_categoria_existente(categoria_forzada, categorias_actuales)
            if categoria_forzada
            else buscar_categoria_existente(categoria_fuente, categorias_actuales)
        )
        if not destino:
            salida.extend(bloque)
            i = j
            continue

        categoria_actual = extraer_categoria(extinf)
        if normalizar(categoria_actual) != normalizar(destino):
            bloque[0] = reemplazar_categoria(extinf, destino)
            movidos += 1
            por_categoria[destino] += 1
            if not any(normalizar(c) == normalizar(destino) for c in categorias_actuales):
                categorias_actuales.append(destino)

        salida.extend(bloque)
        i = j

    return salida, movidos, errores, dict(por_categoria)


def deduplicar_pluto_existente(lineas):
    """
    Elimina solo copias Pluto con el MISMO enlace de acceso.
    No deduplica por channel ID: dos regiones pueden compartir ID pero
    entregar URLs de acceso distintas y ambas deben conservarse.
    """
    salida = []
    urls_vistos = set()
    eliminados = 0
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            salida.append(lineas[i])
            i += 1
            continue

        extinf = lineas[i]
        bloque = [extinf]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            bloque.append(lineas[j])
            j += 1

        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            url = lineas[j].strip()
            bloque.append(url)
            j += 1

            if es_url_pluto(url):
                # Una misma señal puede estar autorizada en carpetas distintas
                # (por ejemplo, WWE NXT en Competencia y Deportes). Solo se
                # elimina una repetición dentro de la misma categoría.
                clave = (url, normalizar(extraer_categoria(extinf)))
                if clave in urls_vistos:
                    eliminados += 1
                    i = j
                    continue
                urls_vistos.add(clave)

        salida.extend(bloque)
        i = j

    return salida, eliminados

def auditar_urls_pluto(lineas, ahora=None):
    """Cuenta el inventario Pluto y su estado JWT sin exponer tokens."""
    from collections import Counter

    ahora = time.time() if ahora is None else ahora
    urls = []
    total_pluto = con_jwt = sin_jwt = expirados = renovar = invalidos = 0
    por_region = defaultdict(int)
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            i += 1
            continue
        extinf = lineas[i]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1
        if j >= len(lineas):
            i = j
            continue
        # Si falta la URL de este bloque, no saltarse el siguiente #EXTINF.
        if lineas[j].startswith("#EXTINF"):
            i = j
            continue
        url = lineas[j].strip()
        if not url_es_valida(url):
            i = j + 1
            continue
        # La identidad duplicada se evalúa dentro de cada carpeta. Una
        # URL compartida entre categorías distintas puede ser intencional.
        urls.append((url, normalizar(extraer_categoria(extinf))))
        if es_url_pluto(url):
            total_pluto += 1
            country = re.search(r"(?:[?&])country=([A-Za-z]{2})", url, re.I)
            por_region[(country.group(1).upper() if country else "SIN_COUNTRY")] += 1
            jwt = re.search(r"(?:[?&])jwt=([^&]+)", url, re.I)
            if not jwt:
                sin_jwt += 1
            else:
                con_jwt += 1
                token_parts = jwt.group(1).split(".")
                try:
                    if len(token_parts) != 3:
                        raise ValueError("JWT incompleto")
                    payload = token_parts[1]
                    payload += "=" * ((4 - len(payload) % 4) % 4)
                    data = json.loads(base64.urlsafe_b64decode(payload.encode("ascii")).decode("utf-8"))
                    exp = data.get("exp")
                    if isinstance(exp, str) and exp.isdigit():
                        exp = int(exp)
                    if not isinstance(exp, (int, float)):
                        raise ValueError("JWT sin exp")
                    if exp <= ahora:
                        expirados += 1
                    elif exp <= ahora + 5 * 60 * 60:
                        renovar += 1
                except Exception:
                    invalidos += 1
        i = j + 1

    duplicados = sum(count - 1 for count in Counter(urls).values() if count > 1)
    return {
        "pluto_total": total_pluto,
        "pluto_con_jwt": con_jwt,
        "pluto_sin_jwt": sin_jwt,
        "jwt_expirados": expirados,
        "jwt_por_vencer_5h": renovar,
        "jwt_no_decodificables": invalidos,
        "urls_exactas_duplicadas": duplicados,
        "pluto_por_country": dict(sorted(por_region.items())),
    }


def deduplicar_urls_exactas(lineas):
    """Elimina URL exactas repetidas dentro de una misma categoría.

    Conserva una URL compartida entre carpetas diferentes cuando la
    clasificación es intencional. Mantiene íntegro el primer bloque de cada
    combinación URL/categoría, incluidos sus metadatos y opciones.
    """
    salida = []
    urls_vistas = set()
    eliminados = 0
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            salida.append(lineas[i])
            i += 1
            continue

        bloque = [lineas[i]]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            bloque.append(lineas[j])
            j += 1

        url = lineas[j].strip() if j < len(lineas) and url_es_valida(lineas[j].strip()) else ""
        if url:
            bloque.append(lineas[j])
            j += 1
            clave = (url, normalizar(extraer_categoria(bloque[0])))
            if clave in urls_vistas:
                eliminados += 1
                i = j
                continue
            urls_vistas.add(clave)

        salida.extend(bloque)
        i = j

    return salida, eliminados


def deduplicar_pluto_por_prioridad(lineas, canales_por_id):
    """
    Consolida bloques del mismo channel ID sin perder URLs alternativas.
    La renovación LATAM > ES > MX ya se aplica antes; aquí se conserva un
    bloque principal y cada URL distinta como opción consecutiva.
    """
    patron_opcion = r"(?:\[\s*(?:opci[oó]n|opc|option)\s*\d+\s*\]|\(\s*(?:opci[oó]n|opc|option)\s*\d+\s*\)|\s+(?:opci[oó]n|opc|option)\s*\d+)\s*$"

    def es_opcion(extinf):
        return bool(re.search(patron_opcion, extraer_nombre(extinf), re.I))

    def quitar_sufijo_opcion(extinf):
        coma = extinf.find(",")
        if coma < 0:
            return extinf
        nombre = re.sub(patron_opcion, "", extinf[coma + 1:], flags=re.I).rstrip()
        return extinf[:coma + 1] + nombre

    def etiquetar_opcion(extinf, numero):
        return quitar_sufijo_opcion(extinf) + f" (OPCIÓN {numero})"

    bloques = []
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            bloques.append((lineas[i:i+1], "", "", False))
            i += 1
            continue

        inicio = i
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1
        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            j += 1

        bloque = lineas[inicio:j]
        url = ""
        if j > inicio + 1 and url_es_valida(bloque[-1].strip()):
            url = bloque[-1].strip()
        identidad = identidad_pluto(bloque[0], url) if url and es_url_pluto(url) else ""
        bloques.append((bloque, identidad, url, bool(identidad)))
        i = j

    grupos = defaultdict(list)
    for idx, (bloque, identidad, url, es_pluto_id) in enumerate(bloques):
        if es_pluto_id:
            grupos[identidad].append((idx, url, es_opcion(bloque[0]), bloque))

    emitir_en = {}
    eliminar = set()
    eliminados = 0

    for identidad, items in grupos.items():
        if len(items) <= 1:
            continue

        # La primera señal sin sufijo es la base; si solo hay opciones,
        # se promueve la primera para no dejar una familia sin canal principal.
        primarios = [item for item in items if not item[2]]
        principal = primarios[0] if primarios else items[0]
        primer_indice = items[0][0]
        bloque_principal = list(principal[3])
        if es_opcion(bloque_principal[0]):
            bloque_principal[0] = quitar_sufijo_opcion(bloque_principal[0])

        url_principal = principal[1]
        urls_vistas = {url_principal}
        opciones = []
        siguiente_opcion = 2

        for item in items:
            if item[0] == principal[0]:
                continue
            _, url, _, bloque = item
            if not url or url in urls_vistas:
                eliminados += 1
                continue

            # Normalizar todas las alternativas al formato que reconocen
            # los pasos de reubicación y agrupación: (OPCIÓN n).
            bloque_opcion = list(bloque)
            bloque_opcion[0] = etiquetar_opcion(bloque_opcion[0], siguiente_opcion)
            siguiente_opcion += 1
            opciones.append(bloque_opcion)
            urls_vistas.add(url)

        emitir_en[primer_indice] = [bloque_principal, *opciones]
        for idx, _, _, _ in items:
            if idx != primer_indice:
                eliminar.add(idx)

    salida = []
    for idx, (bloque, identidad, url, es_pluto_id) in enumerate(bloques):
        if idx in eliminar:
            continue
        if idx in emitir_en:
            for bloque_emitir in emitir_en[idx]:
                salida.extend(bloque_emitir)
        else:
            salida.extend(bloque)

    return salida, eliminados

def mover_pluto_brasil_a_brasil(lineas, session):
    """Compatibilidad histórica: ya no consulta ni crea una fuente Pluto BR."""
    return lineas, 0, 0

def extraer_pluto_id(url):
    """Obtiene el channel ID de URLs Pluto directas y jmp2.uk/plu-ID."""
    valor = url or ""
    m = re.search(r"/channel[s]?/([a-f0-9]{20,})", valor, re.I)
    if not m:
        m = re.search(r"/plu-([a-f0-9]{20,})", valor, re.I)
    return m.group(1).lower() if m else ""


def identidades_pluto(extinf, url):
    """Devuelve todas las identidades disponibles, no solo la preferida.

    En algunas M3U el tvg-id es un alias EPG y no coincide con el channel ID
    de la URL Pluto. Ambos identificadores deben poder reconocer la misma
    entrada al comprobar cobertura tras la normalización.
    """
    identidades = set()
    match = re.search(r'tvg-id="([^"]+)"', extinf or "", re.I)
    if match and match.group(1).strip():
        identidades.add("id:" + match.group(1).strip().lower())
    channel_id = extraer_pluto_id(url)
    if channel_id:
        identidades.add("id:" + channel_id)
    return identidades


def calcular_ids_pluto_faltantes(ids_requeridos, aliases_fuente, aliases_finales):
    """Exige que cada ID fuente sobreviva por al menos uno de sus alias."""
    return {
        identidad
        for identidad in ids_requeridos
        if not (aliases_fuente.get(identidad, {identidad}) & aliases_finales)
    }


def es_url_pluto(url):
    """Detecta URLs de streaming Pluto sin considerar el dominio."""
    u = (url or "").lower()
    return (
        "pluto.tv" in u
        or ("stitcher" in u and "pluto" in u)
        or ("pluto" in u and ("/channel/" in u or "/channels/" in u))
        or "jmp2.uk/plu-" in u
    )


def obtener_ids_pluto_existentes(lineas):
    """Identifica todos los IDs Pluto ya presentes para excluirlos del guardia de orden normal.

    El reubicador Pluto mueve deliberadamente los bloques Pluto al final de su
    categoría. Esos movimientos no deben confundirse con una reordenación de
    canales normales; el orden relativo de canales no-Pluto sigue protegido.
    """
    ids = set()
    for index, linea in enumerate(lineas):
        if not linea.startswith("#EXTINF"):
            continue
        j = index + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1
        if j >= len(lineas):
            continue
        url = lineas[j].strip()
        if not es_url_pluto(url):
            continue
        # El ID de URL y tvg-id pueden ser distintos en fuentes externas.
        # Excluir ambos evita que una reubicación Pluto parezca reordenar un
        # canal normal cuando su tvg-id no coincide con el channel ID.
        channel_id = extraer_pluto_id(url)
        if channel_id:
            ids.add(channel_id)
        match = re.search(r'tvg-id="([^"]+)"', linea, re.I)
        tvg_id = match.group(1).strip().lower() if match else ""
        if tvg_id:
            ids.add(tvg_id)
    return ids


def cargar_catalogo_pluto_propio(session):
    """Carga LATAM/ES/MX y catálogos regionales extra solo para renovar tokens."""
    por_id = {}
    por_nombre = {}
    por_region = defaultdict(dict)
    errores = 0
    fuentes_ok = 0

    for fuente in FUENTES_PLUTO_CATALOGO:
        try:
            r = session.get(fuente, timeout=30)
            r.raise_for_status()
            canales = parsear_m3u(r.text)
            minimo = PLUTO_CATALOGO_MINIMOS.get(fuente, 1)
            if len(canales) < minimo:
                errores += 1
                print(
                    f"  -> Catálogo Pluto incompleto ({len(canales)}/{minimo}); "
                    f"se protege la maestra: {fuente}"
                )
                continue
            fuentes_ok += 1

            if fuente == FUENTE_PLUTO_ALTERNATIVAS:
                region = "mx"
            else:
                m_region = re.search(r"pluto_([a-z]+)\.m3u$", fuente)
                region = m_region.group(1) if m_region else "all"

            for canal in canales:
                url = canal["url"].strip()
                if not url:
                    continue
                nombre = normalizar(canal.get("nombre", ""))
                m_id = re.search(r'tvg-id="([^"]+)"', canal["extinf"], re.I)
                tvg_id = m_id.group(1).strip().lower() if m_id else ""
                url_id = extraer_pluto_id(url)

                # Guardar ambas identidades: algunos tvg-id son alias EPG y
                # no coinciden con el channel ID real incluido en la URL.
                ids = []
                if tvg_id:
                    ids.append(tvg_id)
                if url_id and url_id not in ids:
                    ids.append(url_id)

                # El parámetro country del JWT indica el mercado de entrega,
                # no necesariamente el nombre de la playlist regional. LATAM
                # publica señales con country=MX y country=CL; registrar esos
                # alias permite reconocer huérfanos expirados solo cuando el
                # catálogo que cubre ese mercado se descargó completo.
                regiones_cubiertas = {region}
                country_match = re.search(r"(?:[?&])country=([A-Za-z]{2})", url, re.I)
                if country_match:
                    regiones_cubiertas.add(country_match.group(1).lower())
                for cid in ids:
                    # LATAM aparece primero y gana en el catálogo global.
                    por_id.setdefault(cid, canal)
                    for region_alias in regiones_cubiertas:
                        por_region[region_alias].setdefault(cid, canal)
                if nombre:
                    por_nombre.setdefault(nombre, canal)
        except Exception as e:
            errores += 1
            print(f"  -> No se pudo cargar Pluto propio: {fuente} :: {e}")

    catalogo_completo = (
        errores == 0
        and fuentes_ok == len(FUENTES_PLUTO_CATALOGO)
        and bool(por_id)
    )
    return por_id, por_nombre, por_region, errores, catalogo_completo


def jwt_expirado_en_url(url, ahora=None):
    """Devuelve True solo cuando el JWT de la URL se puede leer y ya venció."""
    m = re.search(r"(?:[?&])jwt=([^&]+)", url or "", re.I)
    if not m:
        return False
    partes = m.group(1).split(".")
    if len(partes) < 2:
        return False
    payload = partes[1]
    payload += "=" * ((4 - len(payload) % 4) % 4)
    try:
        datos = json.loads(base64.urlsafe_b64decode(payload.encode("ascii")).decode("utf-8"))
        exp = datos.get("exp")
        if isinstance(exp, str) and exp.isdigit():
            exp = int(exp)
        return isinstance(exp, (int, float)) and exp <= (ahora or time.time())
    except Exception:
        return False

def jwt_necesita_renovacion_en_url(url, margen_segundos=5 * 60 * 60, ahora=None):
    """True si el JWT vence ahora o dentro del margen preventivo configurado."""
    m = re.search(r"(?:[?&])jwt=([^&]+)", url or "", re.I)
    if not m:
        return False
    partes = m.group(1).split(".")
    if len(partes) < 2:
        return False
    payload = partes[1]
    payload += "=" * ((4 - len(payload) % 4) % 4)
    try:
        datos = json.loads(base64.urlsafe_b64decode(payload.encode("ascii")).decode("utf-8"))
        exp = datos.get("exp")
        if isinstance(exp, str) and exp.isdigit():
            exp = int(exp)
        if not isinstance(exp, (int, float)):
            return False
        return exp <= (ahora if ahora is not None else time.time()) + max(0, margen_segundos)
    except Exception:
        return False


def reemplazar_pluto_tercero_por_propio(lineas, session):
    """
    Renueva TODAS las URLs Pluto con JWT en cada ejecución, aunque el token
    actual todavía tenga vigencia. Prioridad LATAM > ES > MX.
    Si no se obtiene un JWT nuevo y vigente para cualquier señal tokenizada,
    aborta la actualización completa: no publica tokens antiguos ni elimina
    canales por ausencia temporal en el catálogo.
    Todo lo que no sea Pluto se conserva exactamente.
    """
    por_id, por_nombre, por_region, errores_catalogo, catalogo_completo = (
        cargar_catalogo_pluto_propio(session)
    )
    propias = {canal["url"].strip() for canal in por_id.values()}
    salida = []
    reemplazados = 0
    expirados_eliminados = 0
    conservados_sin_reemplazo = 0
    ya_propios = 0
    sin_jwt_conservados = 0
    no_pluto = 0

    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            salida.append(lineas[i])
            i += 1
            continue

        extinf = lineas[i]
        nombre = extraer_nombre(extinf)
        bloque = [extinf]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            bloque.append(lineas[j])
            j += 1

        if j >= len(lineas) or not url_es_valida(lineas[j].strip()):
            salida.extend(bloque)
            i = j
            continue

        url = lineas[j].strip()
        bloque.append(url)
        j += 1

        if not es_url_pluto(url):
            salida.extend(bloque)
            no_pluto += 1
            i = j
            continue

        # Las alternativas MX externas (por ejemplo jmp2.uk/plu-...)
        # no contienen JWT y son enlaces estables de reconexión. No deben
        # reemplazarse por LATAM: se conservan como opciones independientes.
        if not re.search(r"(?:[?&])jwt=", url, re.I):
            salida.extend(bloque)
            sin_jwt_conservados += 1
            i = j
            continue

        # Rotación obligatoria en CADA Action: no se conserva ningún JWT,
        # aunque todavía esté vigente. Se exige una URL recién obtenida del
        # catálogo actual para evitar cortes y no depender de su expiración.

        m_id = re.search(r'tvg-id="([^"]+)"', extinf, re.I)
        tvg_id = m_id.group(1).strip().lower() if m_id else ""
        url_id = extraer_pluto_id(url)
        ids = []
        if tvg_id:
            ids.append(tvg_id)
        if url_id and url_id not in ids:
            ids.append(url_id)

        country = re.search(r'(?:[?&])country=([A-Za-z]{2})', url, re.I)
        region = country.group(1).lower() if country else ""

        # La prioridad real es LATAM > ES > MX, no el parámetro country
        # del JWT. Pluto LATAM suele emitir URLs con country=MX incluso para
        # canales agregados desde Chile o Argentina; consultar primero por
        # región convertía esas señales a la variante MX y podía degradar la
        # reproducción respecto de la lista LATAM independiente.
        reemplazo = None
        for cid in ids:
            reemplazo = por_id.get(cid)
            if reemplazo is not None:
                break
        if reemplazo is None and region in por_region:
            for cid in ids:
                reemplazo = por_region[region].get(cid)
                if reemplazo is not None:
                    break
        if reemplazo is None:
            reemplazo = por_nombre.get(normalizar(nombre))

        if reemplazo is not None and jwt_necesita_renovacion_en_url(reemplazo["url"].strip()):
            reemplazo = None

        if reemplazo is None:
            # Regla fail-closed global: ninguna Action conserva JWT antiguos,
            # ni siquiera si aún no vencen. Tampoco se elimina el canal.
            # Se cancela la publicación completa y permanece intacta la última
            # M3U válida hasta recuperar un token nuevo para esa identidad.
            raise RuntimeError(
                "Renovación Pluto bloqueada: "
                f"{nombre!r} ({region or 'mercado sin country'}) no tiene "
                "un token nuevo y vigente en el catálogo actual. "
                "Se conserva el canal y se aborta la publicación completa."
            )

        salida.extend(bloque[:-1])
        salida.append(reemplazo["url"].strip())
        reemplazados += 1
        i = j

    return salida, {
        "reemplazados": reemplazados,
        "eliminados_sin_reemplazo": expirados_eliminados,
        "expirados_eliminados": expirados_eliminados,
        "conservados_sin_reemplazo": conservados_sin_reemplazo,
        "ya_propios": ya_propios,
        "sin_jwt_conservados": sin_jwt_conservados,
        "no_pluto": no_pluto,
        "errores_catalogo": errores_catalogo,
        "catalogo_completo": catalogo_completo,
    }

def limpiar_pluto_antiguo(lineas, session):
    """
    Elimina SOLO entradas de la principal que coincidan con una entrada
    conocida de las fuentes Pluto antiguas.

    La coincidencia usa URL + nombre normalizado. Esto evita borrar por
    accidente un canal no-Pluto que comparta una URL con una fuente antigua.
    Las fuentes propias se cargan después, por lo que sus URLs pueden entrar
    de nuevo como reemplazo estable.
    """
    firmas_antiguas = defaultdict(set)
    errores = 0
    fuentes_ok = 0

    for fuente in FUENTES_PLUTO_ANTIGUAS:
        try:
            r = session.get(fuente, timeout=30)
            r.raise_for_status()
            canales = parsear_m3u(r.text)
            fuentes_ok += 1
            for canal in canales:
                url = canal["url"].strip()
                nombre = normalizar(canal.get("nombre", ""))
                if url and nombre:
                    firmas_antiguas[url].add(nombre)
        except Exception as e:
            errores += 1
            print(f"  -> No se pudo consultar Pluto antiguo: {fuente} :: {e}")

    if not firmas_antiguas:
        print("  -> No se obtuvo ninguna firma de Pluto antiguo; no se elimina nada.")
        return lineas, 0, errores

    salida = []
    eliminados = 0
    i = 0

    while i < len(lineas):
        if lineas[i].startswith("#EXTINF"):
            extinf = lineas[i]
            nombre = normalizar_nombre_canal(extraer_nombre(extinf))
            bloque = [extinf]
            j = i + 1

            while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
                bloque.append(lineas[j])
                j += 1

            if j < len(lineas) and url_es_valida(lineas[j].strip()):
                url = lineas[j].strip()
                bloque.append(url)
                j += 1

                if nombre in firmas_antiguas.get(url, set()):
                    eliminados += 1
                    i = j
                    continue

                salida.extend(bloque)
                i = j
                continue

        salida.append(lineas[i])
        i += 1

    print(
        f"  -> Fuentes Pluto antiguas consultadas correctamente: "
        f"{fuentes_ok}/{len(FUENTES_PLUTO_ANTIGUAS)}"
    )
    return salida, eliminados, errores

def destino_especial_total_otros(nombre, categoria, categorias):
    """Clasifica entradas heredadas de TOTAL/OTROS y evita recrear esas carpetas."""
    categoria_forzada = categoria_forzada_por_nombre(nombre)
    if categoria_forzada:
        return buscar_categoria_existente(categoria_forzada, categorias)
    texto = normalizar(f"{categoria or ''} {nombre or ''}")
    # Una marca explícita de país tiene prioridad sobre la temática.
    if re.search(r"\b(españa|espana|spain)\b", texto):
        destino_es = buscar_categoria_existente("España", categorias)
        if destino_es:
            return destino_es
    reglas = [
        (r"\b(anime|animacion|anime station|anime zone)\b", "Anime"),
        (r"\b(infantil|kids|kid|junior|nick jr|rugrats|bob esponja|babyfirst|chiquilines|dreiko)\b", "Infantiles"),
        (r"\b(novela|novelas)\b", "Novelas"),
        (r"\b(series?|csi|drama)\b", "Series"),
        (r"\b(cine|pelicula|peliculas|horrorfy|fmtv)\b", "Películas"),
        (r"\b(reality|masterchef|survivor|hell.?s kitchen)\b", "Reality"),
        (r"\b(deporte|deportes|sport|sports|velocidad|motorvision|futbol)\b", "Deportes"),
        (r"\b(retro|clasica|clasico)\b", "Retro"),
        (r"\b(paranormal|misterio|misterios|extraterrestre)\b", "Zona Paranormal"),
        (r"\b(investiga|investigacion|cops|forense)\b", "Investigación"),
        (r"\b(documental|documentales|cultural|culturales|saber mas|rt doc)\b", "Documentales"),
        (r"\b(quiz|curiosidad|curioso|vida real)\b", "Curiosidad"),
        (r"\b(estilo de vida|paisajes|encantador de perros|autos|cocinando|viajes)\b", "Estilo De Vida"),
        (r"\b(musica|music|musical)\b", "Música"),
        (r"\b(comedia|humor)\b", "Comedia"),
        (r"\b(south park)\b", "South Park"),
        (r"\b(religioso|religiosos|supreme master|ad venir)\b", "Religiosos"),
        (r"\b(noticias|noticia|news|aljazeera|dw |france 24|rt |hispantv|palestine|kan 11|tv5 monde|tvge)\b", "Noticieros"),
        (r"\b(fashiontv|fashion)\b", "Fashion"),
        (r"\b(platzi|cloudflare)\b", "Entretenimiento"),
    ]
    for patron, destino in reglas:
        if re.search(patron, texto):
            encontrado = buscar_categoria_existente(destino, categorias)
            if encontrado:
                return encontrado
    # Países explícitos solo si ya existe su carpeta.
    aliases_pais = {
        "bolivia": "Bolivia", "brasil": "Brasil", "brazil": "Brasil",
        "chile": "CHILE", "venezuela": "Venezuela", "el salvador": "El Salvador",
        "guatemala": "Guatemala", "honduras": "Honduras", "costa rica": "Costa Rica",
        "mexico": "México", "colombia": "Colombia", "ecuador": "Ecuador",
        "peru": "Perú", "argentina": "Argentina", "paraguay": "Paraguay",
        "republica dominicana": "República Dominicana", "espana": "España",
    }
    for alias, destino in aliases_pais.items():
        if re.search(rf"\b{re.escape(alias)}\b", texto):
            encontrado = buscar_categoria_existente(destino, categorias)
            if encontrado:
                return encontrado
    return None  # Nunca recrear General; lo no clasificable debe bloquearse.


def blindar_categoria_general(lineas):
    """Reclasifica General por temática o país; falla cerrado si no hay evidencia."""
    categorias = categorias_de_lineas(lineas)
    pais_por_sufijo = {
        "cl": "CHILE", "ar": "Argentina", "pe": "Perú", "bo": "Bolivia",
        "br": "Brasil", "co": "Colombia", "ec": "Ecuador", "ve": "Venezuela",
        "mx": "México", "py": "Paraguay", "uy": "Uruguay", "cr": "Costa Rica",
        "sv": "El Salvador", "hn": "Honduras", "gt": "Guatemala", "pa": "Panamá",
        "do": "República Dominicana", "es": "España",
    }
    tematicas = [
        (r"\b(anime|animacion)\b", "Anime"),
        (r"\b(infantil|kids|junior)\b", "Infantiles"),
        (r"\b(novela|novelas|telenovela)\b", "Novelas"),
        (r"\b(series?|drama)\b", "Series"),
        (r"\b(cine|peliculas?|movies?)\b", "Películas"),
        (r"\b(religioso|religiosos|audaz tv)\b", "Religiosos"),
        (r"\b(noticias|noticia|news)\b", "Noticieros"),
        (r"\b(deportes?|sports?|futbol)\b", "Deportes"),
        (r"\b(musica|music|radio)\b", "Música"),
        (r"\b(documentales?|cultura)\b", "Documentales"),
    ]
    salida = list(lineas)
    movidos = 0
    for i, extinf in enumerate(list(salida)):
        if not extinf.startswith("#EXTINF") or normalizar(extraer_categoria(extinf)) != "general":
            continue
        nombre = extraer_nombre(extinf)
        j = i + 1
        while j < len(salida) and salida[j].startswith("#") and not salida[j].startswith("#EXTINF"):
            j += 1
        url = salida[j].strip() if j < len(salida) else ""
        tvg_id = re.search(r'tvg-id="([^"]+)"', extinf, re.I)
        id_value = tvg_id.group(1).strip().lower() if tvg_id else ""
        audaz = (
            "cloud2.streaminglivehd.com" in url.lower()
            and re.search(r"/8264/8264/", url)
        ) or (id_value.endswith(".ve") and normalizar(nombre) == "audaz tv")
        destino = buscar_categoria_existente("Religiosos", categorias) if audaz else None
        if audaz and normalizar(nombre) == "vivo tv":
            coma = extinf.find(",")
            if coma >= 0:
                extinf = extinf[:coma + 1] + "Audaz TV (Venezuela)"
                salida[i] = extinf

        texto = normalizar(nombre)
        if not destino:
            for patron, categoria in tematicas:
                if re.search(patron, texto):
                    destino = buscar_categoria_existente(categoria, categorias)
                    if destino:
                        break

        if not destino and id_value and "." in id_value:
            categoria_pais = pais_por_sufijo.get(id_value.rsplit(".", 1)[-1])
            if categoria_pais:
                destino = buscar_categoria_existente(categoria_pais, categorias)

        if not destino:
            paises = (
                ("venezuela", "Venezuela"), ("peru", "Perú"), ("argentina", "Argentina"),
                ("ecuador", "Ecuador"), ("chile", "CHILE"), ("mexico", "México"),
                ("espana", "España"), ("bolivia", "Bolivia"), ("brasil", "Brasil"),
                ("colombia", "Colombia"), ("paraguay", "Paraguay"), ("uruguay", "Uruguay"),
                ("honduras", "Honduras"), ("guatemala", "Guatemala"), ("panama", "Panamá"),
                ("costa rica", "Costa Rica"), ("el salvador", "El Salvador"),
                ("republica dominicana", "República Dominicana"),
            )
            for pais, categoria in paises:
                if pais in texto:
                    destino = buscar_categoria_existente(categoria, categorias)
                    if destino:
                        break

        if not destino:
            raise RuntimeError(
                "GENERAL BLOQUEADO: no se pudo demostrar temática ni país para "
                f"{nombre!r} ({url}). No se crea General; requiere auditoría manual."
            )
        salida[i] = reemplazar_categoria(salida[i], destino)
        movidos += 1

    if any(
        linea.startswith("#EXTINF")
        and normalizar(extraer_categoria(linea)) == "general"
        for linea in salida
    ):
        raise RuntimeError("BLINDAJE FALLIDO: la categoría General sigue presente.")
    if movidos:
        print(f"[BLINDAJE GENERAL] {movidos} canales reclasificados; categoría General eliminada.")
    return salida


def limpiar_total_otros_y_sin_nombre(lineas):
    """
    Limpia TOTAL/OTROS definitivamente.
    - Si la misma URL existe en otra carpeta, elimina la copia TOTAL/OTROS.
    - Si TOTAL y OTROS contienen la misma URL, conserva una sola y la reclasifica.
    - Los únicos se reclasifican.
    - Nunca deja ni crea TOTAL/OTROS.
    """
    categorias = categorias_de_lineas(lineas)
    bloques = []
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            i += 1
            continue
        inicio = i
        extinf = lineas[i]
        categoria = extraer_categoria(extinf)
        nombre = extraer_nombre(extinf)
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1
        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            bloques.append({"start":inicio,"end":j+1,"extinf":extinf,"categoria":categoria,"nombre":nombre,"url":lineas[j].strip()})
            i=j+1
        else:
            i=j

    categorias_por_url = defaultdict(set)
    for b in bloques:
        if b["categoria"]:
            categorias_por_url[b["url"]].add(normalizar(b["categoria"]))

    eliminar = set()
    reemplazos = {}
    sin_nombre_eliminados = 0
    duplicados_eliminados = 0
    movidos = defaultdict(int)
    especial_vistos = set()

    for idx,b in enumerate(bloques):
        cat=normalizar(b["categoria"])
        if not b["categoria"]:
            eliminar.add(idx); sin_nombre_eliminados += 1; continue
        if cat not in {"total","otros"}:
            continue

        otras={x for x in categorias_por_url[b["url"]] if x not in {"total","otros"}}
        if otras:
            eliminar.add(idx); duplicados_eliminados += 1; continue

        # Si TOTAL y OTROS comparten URL, conservar solo la primera aparición.
        if b["url"] in especial_vistos:
            eliminar.add(idx); duplicados_eliminados += 1; continue
        especial_vistos.add(b["url"])

        destino=destino_especial_total_otros(b["nombre"],b["categoria"],categorias)
        if destino and normalizar(destino) not in {"total","otros"}:
            reemplazos[idx]=destino; movidos[destino]+=1
        else:
            raise RuntimeError(
                "CLASIFICACIÓN BLOQUEADA: canal heredado de TOTAL/OTROS sin "
                f"temática ni país verificable: {b['nombre']!r} ({b['url']})."
            )

    salida=[]; bloque_idx=0; i=0
    while i<len(lineas):
        if bloque_idx<len(bloques) and i==bloques[bloque_idx]["start"]:
            b=bloques[bloque_idx]; idx=bloque_idx; bloque_idx+=1
            if idx in eliminar:
                i=b["end"]; continue
            if idx in reemplazos:
                salida.append(reemplazar_categoria(b["extinf"],reemplazos[idx]))
                i=b["start"]+1; continue
            salida.extend(lineas[b["start"]:b["end"]]); i=b["end"]; continue
        salida.append(lineas[i]); i+=1

    return salida,{
        "sin_nombre_eliminados":sin_nombre_eliminados,
        "total_otros_duplicados_eliminados":duplicados_eliminados,
        "total_otros_movidos":sum(movidos.values()),
        "movidos_por_categoria":dict(movidos),
    }

def obtener_respuesta_fuente(session, url, timeout=30):
    """Descarga M3U.CL con variantes HTTP normales; no elude controles de acceso."""
    from urllib.parse import urlparse

    host = (urlparse(url).hostname or "").lower()
    if host != "m3u.cl" and not host.endswith(".m3u.cl"):
        respuesta = session.get(url, timeout=timeout)
        respuesta.raise_for_status()
        return respuesta

    variantes = [
        {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36",
         "Accept": "text/plain, application/vnd.apple.mpegurl, application/x-mpegURL, */*"},
        {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36",
         "Accept": "text/plain, application/vnd.apple.mpegurl, application/x-mpegURL, */*",
         "Referer": "https://m3u.cl/"},
        {"User-Agent": "IPTV-Chile-Source-Audit/1.0", "Accept": "*/*", "Referer": "https://m3u.cl/"},
    ]
    ultimo_error = None
    for headers in variantes:
        try:
            respuesta = session.get(url, timeout=timeout, headers=headers)
            respuesta.raise_for_status()
            if not respuesta.text.lstrip("\ufeff \r\n").startswith("#EXTM3U"):
                raise ValueError("M3U.CL respondió sin cabecera #EXTM3U")
            return respuesta
        except Exception as exc:
            ultimo_error = exc

    # M3U.CL publica la lista LATAM en su página, pero el archivo estático
    # puede faltar en su servidor. En ese caso se reconstruye desde los datos
    # públicos de esa misma página; nunca se sustituye por otra fuente.
    if urlparse(url).path.lower() == "/lista/latam.m3u":
        try:
            from m3ucl_html_fallback import LATAM_PAGE, build_latam_m3u

            pagina = session.get(LATAM_PAGE, timeout=timeout, headers=variantes[1])
            pagina.raise_for_status()
            contenido = build_latam_m3u(pagina.text)
            respuesta = requests.Response()
            respuesta.status_code = 200
            respuesta.url = getattr(pagina, "url", LATAM_PAGE)
            respuesta.encoding = "utf-8"
            respuesta._content = contenido
            return respuesta
        except Exception as fallback_error:
            ultimo_error = RuntimeError(
                f"endpoint M3U y fallback HTML oficial fallaron: {fallback_error}"
            )
    raise RuntimeError(f"M3U.CL no entregó una playlist válida tras {len(variantes)} variantes HTTP: {ultimo_error}")


def debe_omitir_identidad_pluto(fuente, identidad, ids_pluto_fuentes):
    """Omit duplicate IDs from regional catalogs, but keep distinct URLs from the curated alternative source."""
    return bool(
        identidad
        and identidad in ids_pluto_fuentes
        and fuente != FUENTE_PLUTO_COMPETENCIA
    )


def agregar_bloque(canal, destino, urls_globales, bloques):
    url = canal["url"].strip()
    if url in urls_globales:
        return False
    bloques.append({
        "categoria": destino,
        "bloque": construir_bloque(canal, destino),
    })
    urls_globales.add(url)
    return True

def sincronizar_enlaces_existentes(lineas, canales_destinados):
    return _sincronizar_enlaces_existentes(
        lineas,
        canales_destinados,
        normalizar=normalizar,
        normalizar_nombre=normalizar_nombre_canal,
        extraer_nombre=extraer_nombre,
        extraer_categoria=extraer_categoria,
        reemplazar_categoria=reemplazar_categoria,
        url_es_valida=url_es_valida,
    )


def insertar_bloques(lineas, bloques):
    if not bloques:
        return lineas
    resultado = list(lineas)
    agrupados = {}
    for item in bloques:
        clave = normalizar(item["categoria"])
        agrupados.setdefault(clave, {
            "categoria": item["categoria"],
            "bloques": [],
        })
        agrupados[clave]["bloques"].append(item["bloque"])

    posiciones = []
    for datos in agrupados.values():
        rango = encontrar_rango_categoria(resultado, datos["categoria"])
        if rango:
            posiciones.append((rango[1] + 1, datos["bloques"]))
        else:
            # Regla estricta: las fuentes complementan; nunca crean carpetas.
            # Si la categoría no existe en la principal, se omiten esos bloques.
            continue

    for posicion, bloques_cat in sorted(posiciones, key=lambda x: x[0], reverse=True):
        insertar = []
        for bloque in bloques_cat:
            insertar.extend(bloque)
        resultado[posicion:posicion] = insertar
    return resultado


def reubicar_bloques_pluto_sin_reordenar_principal(lineas):
    """
    Consolida físicamente los bloques Pluto en su carpeta destino.

    IMPORTANTE:
      - Solo se mueven bloques cuyo URL es Pluto.
      - Todo bloque no-Pluto conserva su orden relativo exacto.
      - Dentro de cada carpeta, los Pluto conservan su orden relativo.
      - No se aplica ningún orden global de carpetas.
      - No se cambian URLs, nombres, logos ni metadatos.
    """
    prefijo = []
    bloques = []
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            i += 1
            continue

        inicio = i
        extinf = lineas[i]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1

        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            bloque = lineas[inicio:j + 1]
            url_bloque = lineas[j].strip()
            identidad = extraer_pluto_id(url_bloque)
            if not identidad:
                m_identidad = re.search(r'tvg-id="([a-f0-9]{20,})"', extinf, re.I)
                identidad = m_identidad.group(1).lower() if m_identidad else ""
            bloques.append({
                "lineas": bloque,
                "categoria": extraer_categoria(extinf),
                "url": url_bloque,
                "id": identidad,
                "after": [],
                "original": len(bloques),
            })
            i = j + 1
        else:
            prefijo.extend(lineas[inicio:j])
            i = j

    pluto = [b for b in bloques if es_url_pluto(b["url"])]

    # Algunas alternativas MX usan CDN que no contiene "pluto" en la URL.
    # Si su nombre/ID corresponde a un canal base Pluto, se consideran parte
    # del mismo bloque para que no queden separadas en no_pluto.
    ids_base_pluto = {
        b["id"] for b in pluto if b.get("id")
    }
    nombres_base_pluto = {
        (normalizar(b["categoria"]), normalizar(extraer_nombre(b["lineas"][0])))
        for b in pluto
        if not re.search(r"\(OPCIÓN\s+\d+\)$", extraer_nombre(b["lineas"][0]), re.I)
    }
    for bloque in bloques:
        nombre = extraer_nombre(bloque["lineas"][0])
        m_opcion = re.search(r"\s*\(OPCIÓN\s+\d+\)$", nombre, re.I)
        if not m_opcion or bloque in pluto:
            continue
        nombre_base = re.sub(r"\s*\(OPCIÓN\s+\d+\)$", "", nombre, flags=re.I).strip()
        coincide_base = (
            (bloque.get("id") and bloque["id"] in ids_base_pluto)
            or (normalizar(bloque["categoria"]), normalizar(nombre_base)) in nombres_base_pluto
        )
        if coincide_base:
            pluto.append(bloque)

    if not pluto:
        return lineas, 0, {}

    no_pluto = [b for b in bloques if b not in pluto]

    # Agrupa cada OPCIÓN junto a su canal base usando el ID Pluto compartido.
    # Así el siguiente ciclo de actualización no separa las alternativas.
    pluto_principales = []
    for bloque in pluto:
        nombre = extraer_nombre(bloque["lineas"][0])
        es_opcion = bool(re.search(r"\(OPCIÓN\s+\d+\)$", nombre, re.I))
        if es_opcion:
            nombre_base = re.sub(r"\s*\(OPCIÓN\s+\d+\)$", "", nombre, flags=re.I).strip()
            base = next((
                candidato for candidato in pluto
                if candidato is not bloque
                and not re.search(r"\(OPCIÓN\s+\d+\)$", extraer_nombre(candidato["lineas"][0]), re.I)
                and normalizar(candidato["categoria"]) == normalizar(bloque["categoria"])
                and (
                    (bloque.get("id") and candidato.get("id") == bloque.get("id"))
                    or normalizar(extraer_nombre(candidato["lineas"][0])) == normalizar(nombre_base)
                )
            ), None)
            if base is not None:
                base["after"].append(bloque)
                continue
        pluto_principales.append(bloque)

    # Pluto por categoría, manteniendo exactamente el orden original.
    por_categoria = defaultdict(list)
    primera_original = {}
    for b in pluto_principales:
        clave = normalizar(b["categoria"])
        por_categoria[clave].append(b)
        primera_original.setdefault(clave, b["original"])

    # Posición de inserción: después del último bloque NO-Pluto de la
    # categoría. Si la categoría solo contiene Pluto, se conserva la
    # posición aproximada del primer Pluto que había en ella.
    inserciones = []
    for clave, pluto_bloques in por_categoria.items():
        indices_no_pluto = [
            idx for idx, b in enumerate(no_pluto)
            if normalizar(b["categoria"]) == clave
        ]

        if indices_no_pluto:
            posicion = indices_no_pluto[-1] + 1
        else:
            posicion = sum(
                1 for b in no_pluto
                if b["original"] < primera_original[clave]
            )

        inserciones.append((
            posicion,
            primera_original[clave],
            pluto_bloques,
        ))

    # Insertar de atrás hacia adelante para no alterar las posiciones
    # calculadas. En una misma posición se conserva el orden original
    # entre categorías Pluto.
    inserciones.sort(key=lambda x: (x[0], x[1]), reverse=True)
    resultado = list(no_pluto)
    movidos = 0
    por_categoria_movidos = defaultdict(int)

    posiciones_originales = {
        id(b): idx for idx, b in enumerate(bloques)
    }

    for posicion, _, pluto_bloques in inserciones:
        for offset, b in enumerate(pluto_bloques):
            resultado.insert(posicion + offset, b)
            if posiciones_originales[id(b)] != posicion + offset:
                movidos += 1
                por_categoria_movidos[b["categoria"]] += 1

    salida = list(prefijo)
    for b in resultado:
        salida.extend(b["lineas"])
        for alternativa in b.get("after", []):
            salida.extend(alternativa["lineas"])

    return salida, movidos, dict(por_categoria_movidos)

# Catálogo amplio de carpetas-país: todas se ordenan al final aunque aún
# no exista una fuente dedicada en PAIS_POR_FUENTE.
PAISES_ORDEN_FINAL = {
    "afganistan", "albania", "alemania", "andorra", "angola",
    "antigua y barbuda", "arabia saudita", "argelia", "argentina",
    "armenia", "australia", "austria", "azerbaiyan", "bahamas",
    "banglades", "barbados", "barein", "belgica", "belice", "benin",
    "bielorrusia", "birmania", "bolivia", "bosnia y herzegovina",
    "botsuana", "brasil", "brazil", "brunei", "bulgaria", "burkina faso",
    "burundi", "butan", "cabo verde", "camboya", "camerun", "canada",
    "catar", "chad", "chipre", "chile", "china", "colombia", "comoras",
    "corea del norte", "corea del sur", "costa de marfil", "costa rica",
    "croacia", "cuba", "dinamarca", "dominica", "ecuador", "egipto",
    "el salvador", "emiratos arabes unidos", "eritrea", "eslovaquia",
    "eslovenia", "espana", "spain", "estados unidos", "estonia",
    "esuatini", "etiopia", "filipinas", "finlandia", "fiyi", "francia",
    "gabon", "gambia", "georgia", "ghana", "granada", "grecia",
    "guatemala", "guinea", "guinea ecuatorial", "guinea-bisau", "guyana",
    "haiti", "honduras", "hungria", "india", "indonesia", "irak",
    "iran", "irlanda", "islandia", "islas marshall", "islas salomon",
    "israel", "italia", "jamaica", "japon", "jordania", "kazajistan",
    "kenia", "kirguistan", "kiribati", "kuwait", "laos", "lesoto",
    "letonia", "libano", "liberia", "libia", "liechtenstein", "lituania",
    "luxemburgo", "madagascar", "malasia", "malaui", "maldivas", "mali",
    "malta", "marruecos", "mauricio", "mauritania", "mexico", "micronesia",
    "moldavia", "monaco", "mongolia", "montenegro", "mozambique", "namibia",
    "nauru", "nepal", "nicaragua", "niger", "nigeria", "noruega",
    "nueva zelanda", "oman", "paises bajos", "pakistan", "palaos",
    "palestina", "panama", "papua nueva guinea", "paraguay", "peru",
    "polonia", "portugal", "puerto rico", "reino unido", "republica centroafricana",
    "republica checa", "republica democratica del congo",
    "republica dominicana", "ruanda", "rumania", "rusia", "samoa",
    "san cristobal y nieves", "san marino", "san vicente y las granadinas",
    "santa lucia", "santo tome y principe", "senegal", "serbia",
    "seychelles", "sierra leona", "singapur", "siria", "somalia",
    "sri lanka", "sudafrica", "sudan", "sudan del sur", "suecia",
    "suiza", "surinam", "tailandia", "taiwan", "tanzania", "tayikistan",
    "timor oriental", "togo", "tonga", "trinidad y tobago", "tunez",
    "turkmenistan", "turquia", "tuvalu", "ucrania", "uganda", "uruguay",
    "uzbekistan", "vanuatu", "vaticano", "venezuela", "vietnam", "yemen",
    "yibuti", "zambia", "zimbabue",
}
ORDEN_PAISES_SOLICITADO = [
    "espana", "argentina", "peru", "bolivia", "venezuela", "ecuador",
    "costa rica", "colombia", "mexico", "brasil", "republica dominicana",
    "paraguay", "honduras", "guatemala", "el salvador", "panama", "uruguay",
]
ORDEN_PAISES_INDICE = {pais: indice for indice, pais in enumerate(ORDEN_PAISES_SOLICITADO)}
ALIASES_PAISES_ORDEN = {"spain": "espana", "brazil": "brasil"}

def indice_orden_pais(categoria):
    clave = normalizar(categoria)
    if clave.startswith("el salvador"):
        clave = "el salvador"
    clave = ALIASES_PAISES_ORDEN.get(clave, clave)
    return ORDEN_PAISES_INDICE.get(clave, len(ORDEN_PAISES_SOLICITADO))


# Alias de países: evita que "Brasil/Brazil" o "España/Spain" terminen
# en bloques físicos separados. La categoría visible queda en español.
PAISES_CANONICOS = {
    "brazil": "brasil",
    "spain": "espana",
}

# Alias físicos que nunca deben volver a generar carpetas separadas.
CATEGORIAS_CANONICAS = {
    "el salvador - tcs": "el salvador",
    "documentales y cultura": "documentales",
}


def limpiar_pluto_categorias_canonicas(lineas, session, identidades_protegidas=None):
    """Alinea categorías canónicas sin borrar señales históricas protegidas."""
    try:
        r = session.get(FUENTE_PLUTO_CANONICA, timeout=30)
        r.raise_for_status()
        fuente = parsear_m3u(r.text)
    except Exception as e:
        print(f"  -> AVISO: no se pudo consultar Pluto LATAM para la limpieza canónica: {e}")
        return lineas, 0, 0

    identidades_protegidas = set(identidades_protegidas or ())
    canonicos = {}
    for canal in fuente:
        cat = normalizar(canal.get("categoria", ""))
        if cat not in PLUTO_CATEGORIAS_CANONICAS:
            continue
        identidad = identidad_pluto(canal.get("extinf", ""), canal.get("url", ""))
        if identidad:
            canonicos.setdefault(identidad, canal.get("categoria", ""))

    # La fuente curada amplía Competencia sin importar catálogos completos de otros mercados.
    # Si falla, se conserva la maestra sin borrar canales.
    if FUENTE_PLUTO_COMPETENCIA:
        try:
            r_curada = session.get(FUENTE_PLUTO_COMPETENCIA, timeout=30)
            r_curada.raise_for_status()
            for canal in parsear_m3u(r_curada.text):
                cat = normalizar(canal.get("categoria", ""))
                if cat not in PLUTO_CATEGORIAS_CANONICAS:
                    continue
                identidad = identidad_pluto(canal.get("extinf", ""), canal.get("url", ""))
                if identidad:
                    canonicos.setdefault(identidad, canal.get("categoria", ""))
        except Exception as e:
            print(f"  -> AVISO: no se pudo cargar Competencia curada; no se eliminan canales: {e}")
            return lineas, 0, 0

    if not canonicos:
        return lineas, 0, 0

    salida = []
    eliminados = 0
    movidos = 0
    preservados_sin_catalogo = 0
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            salida.append(lineas[i])
            i += 1
            continue

        extinf = lineas[i]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1

        if j >= len(lineas) or not url_es_valida(lineas[j].strip()):
            salida.extend(lineas[i:j])
            i = j
            continue

        bloque = list(lineas[i:j + 1])
        cat = normalizar(extraer_categoria(extinf))

        if cat in PLUTO_CATEGORIAS_CANONICAS and es_url_pluto(lineas[j].strip()):
            identidad = identidad_pluto(extinf, lineas[j].strip())
            destino = canonicos.get(identidad)
            if not destino:
                if identidad in identidades_protegidas:
                    # Una fuente canónica incompleta no puede borrar una entrada
                    # que ya estaba publicada en la maestra de referencia.
                    preservados_sin_catalogo += 1
                    salida.extend(bloque)
                else:
                    # Las altas nuevas no autorizadas siguen sujetas a la
                    # limpieza canónica; no se relaja el filtro general.
                    eliminados += 1
                i = j + 1
                continue
            if normalizar(extraer_categoria(extinf)) != normalizar(destino):
                bloque[0] = reemplazar_categoria(extinf, destino)
                movidos += 1

        salida.extend(bloque)
        i = j + 1

    if preservados_sin_catalogo:
        print(
            "[PLUTO CANÓNICO] Señales históricas conservadas por ausencia "
            f"en el catálogo actual: {preservados_sin_catalogo}."
        )
    return salida, eliminados, movidos



def obtener_ids_pluto_canonicos(session):
    """Obtiene IDs canónicos de Retro/Paranormal desde LATAM y Competencia curada."""
    ids = set()
    try:
        r = session.get(FUENTE_PLUTO_CANONICA, timeout=30)
        r.raise_for_status()
        for canal in parsear_m3u(r.text):
            if normalizar(canal.get("categoria", "")) not in PLUTO_CATEGORIAS_CANONICAS:
                continue
            identidad = identidad_pluto(canal.get("extinf", ""), canal.get("url", ""))
            if identidad:
                ids.add(identidad)
    except Exception as e:
        print(f"  -> AVISO: no se pudo cargar el catálogo canónico Pluto LATAM: {e}")
    if FUENTE_PLUTO_COMPETENCIA:
        try:
            r_curada = session.get(FUENTE_PLUTO_COMPETENCIA, timeout=30)
            r_curada.raise_for_status()
            for canal in parsear_m3u(r_curada.text):
                if normalizar(canal.get("categoria", "")) not in PLUTO_CATEGORIAS_CANONICAS:
                    continue
                identidad = identidad_pluto(canal.get("extinf", ""), canal.get("url", ""))
                if identidad:
                    ids.add(identidad)
        except Exception as e:
            print(f"  -> AVISO: no se pudo cargar el catálogo curado de Competencia: {e}")
    return ids


def limpiar_extinf_huerfanos(lineas):
    """Elimina EXTINF sin URL causado por bloques consecutivos mal formados."""
    salida = []
    i = 0
    eliminados = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            salida.append(lineas[i])
            i += 1
            continue
        inicio = i
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1
        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            salida.extend(lineas[inicio:j + 1])
            i = j + 1
        else:
            eliminados += 1
            i = inicio + 1
    return salida, eliminados


def limpiar_duplicados_globales_y_carpetas_especiales(lineas):
    """
    Auditoría final de integridad:
      - elimina URLs exactas repetidas;
      - Telemundo Noticias y Sky Sports tienen prioridad si una misma URL
        aparece también en otra carpeta;
      - NO reclasifica canales por nombre (CNN, Women's Sports Network, etc.).
    """
    bloques = []
    prefijo = []
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            i += 1
            continue

        inicio = i
        extinf = lineas[i]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1

        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            bloques.append({
                "lineas": lineas[inicio:j + 1],
                "extinf": extinf,
                "categoria": extraer_categoria(extinf),
                "nombre": extraer_nombre(extinf),
                "url": lineas[j].strip(),
                "orden": len(bloques),
            })
            i = j + 1
        else:
            prefijo.extend(lineas[inicio:j])
            i = j

    # Carpetas especiales: solo conservan sus señales propias.
    bloques_filtrados = []
    for b in bloques:
        cat = normalizar(b["categoria"])
        nombre = normalizar(b["nombre"])

        if cat == "telemundo noticias":
            if not (
                nombre.startswith("telemundo noticias")
                or nombre == "telemundo live stream schedule"
            ):
                continue

        if cat == "sky sports":
            if not nombre.startswith("sky sports"):
                continue

        if cat in CATEGORIAS_PAIS_NO_AUTORIZADAS:
            continue

        bloques_filtrados.append(b)

    bloques = bloques_filtrados

    preferidos = {}
    for b in bloques:
        cat = normalizar(b["categoria"])
        if cat in {"telemundo noticias", "sky sports"}:
            preferidos.setdefault(b["url"], b)

    vistos = set()
    duplicados = 0
    salida = list(prefijo)

    for b in bloques:
        if b["url"] in preferidos and preferidos[b["url"]] is not b:
            duplicados += 1
            continue
        if b["url"] in vistos:
            duplicados += 1
            continue
        vistos.add(b["url"])
        salida.extend(b["lineas"])

    return salida, duplicados, {}


def ordenar_y_normalizar_carpetas(lineas):
    """
    Ordena y normaliza las carpetas de la principal sin cambiar URLs.

    Reglas:
      - CHILE queda primero.
      - INFANTIL e INFANTILES se unifican en INFANTILES.
      - TEEN se unifica en INFANTILES.
      - NOTICIAS se unifica en INFORMATIVOS.
      - Las carpetas de países, incluido El Salvador - TCS, quedan al final.
      - Dentro de cada carpeta se conserva el orden actual de sus canales.
    """
    bloques = []
    prefijo = []
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            i += 1
            continue

        inicio = i
        extinf = lineas[i]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1

        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            bloques.append({
                "extinf": extinf,
                "nombre": extraer_nombre(extinf),
                "categoria": extraer_categoria(extinf),
                "lineas": lineas[inicio:j + 1],
                "orden": len(bloques),
            })
            i = j + 1
        else:
            prefijo.extend(lineas[inicio:j])
            i = j

    # UNIFICACIÓN FIJA: El Salvador TCS + El Salvador -> EL Salvador.
    # Solo actúa si al menos una variante ya existe; nunca crea una carpeta
    # desde cero.
    el_salvador_variantes = {
        normalizar("el salvador"),
        normalizar("el salvador - tcs"),
        normalizar("el salvador tcs"),
    }
    el_salvador_habilitado = any(
        normalizar(b["categoria"]) in el_salvador_variantes
        for b in bloques
    )
    if el_salvador_habilitado:
        for b in bloques:
            if normalizar(b["categoria"]) in el_salvador_variantes:
                b["categoria"] = "EL Salvador"
                b["extinf"] = reemplazar_categoria(b["extinf"], "EL Salvador")
                b["lineas"][0] = b["extinf"]

    categorias = []
    grupos = {}
    cambios = {
        "infantil_a_infantiles": 0,
        "teen_a_infantiles": 0,
        "noticias_a_informativos": 0,
    }

    # Determinar primero las categorías canónicas existentes.
    cat_infantiles = next(
        (b["categoria"] for b in bloques
         if normalizar(b["categoria"]) == "infantiles"),
        None,
    )
    cat_informativos = next(
        (b["categoria"] for b in bloques
         if normalizar(b["categoria"]) in {"noticieros", "informativos"}),
        None,
    )

    for b in bloques:
        cat_norm = normalizar(b["categoria"])
        destino = b["categoria"]

        if cat_norm in {"infantil", "infantiles", "teen"} and cat_infantiles:
            destino = cat_infantiles
            if cat_norm == "infantil":
                cambios["infantil_a_infantiles"] += 1
            elif cat_norm == "teen":
                cambios["teen_a_infantiles"] += 1

        elif cat_norm == "noticias" and cat_informativos:
            destino = cat_informativos
            cambios["noticias_a_informativos"] += 1

        elif cat_norm == "documentales":
            destino_doc = buscar_categoria_existente("Documentales", [x["categoria"] for x in bloques])
            if destino_doc:
                destino = destino_doc

        if destino != b["categoria"]:
            b["extinf"] = reemplazar_categoria(b["extinf"], destino)
            b["lineas"][0] = b["extinf"]
            b["categoria"] = destino

        clave = normalizar(destino)
        # Unificar alias de categorías antes de crear el grupo físico.
        clave_canonica = CATEGORIAS_CANONICAS.get(clave, clave)
        clave_canonica = PAISES_CANONICOS.get(clave_canonica, clave_canonica)
        if clave_canonica != clave:
            nombres_canonicos = {
                "el salvador": "El Salvador",
                "documentales y cultura": "Documentales",
                "brasil": "Brasil",
                "espana": "España",
            }
            destino_canonico = nombres_canonicos.get(clave_canonica, destino)
            existente_canonico = buscar_categoria_existente(destino_canonico, [x["categoria"] for x in bloques])
            if existente_canonico:
                destino_canonico = existente_canonico
                b["extinf"] = reemplazar_categoria(b["extinf"], destino_canonico)
                b["lineas"][0] = b["extinf"]
                b["categoria"] = destino_canonico
                destino = destino_canonico
                clave = clave_canonica

        if clave not in grupos:
            grupos[clave] = {
                "categoria": destino,
                "bloques": [],
                "primera_orden": b["orden"],
            }
            categorias.append(clave)
        grupos[clave]["bloques"].append(b)

    # Orden maestro ACTUAL. Se obtuvo de la última estructura correcta
    # antes de la reorganización accidental. NO usar la lista antigua como
    # plantilla de carpetas: solo sirve para auditar dónde pertenece cada canal.
    ORDEN_MAESTRO_ACTUAL = [
        "chile",
        "anime",
        "competencia",
        "infantiles",
        "entretenimiento",
        "peliculas",
        "entretenimiento premium",
        "peliculas premium",
        "documentales",
        "doramas",
        "comedia",
        "south park",
        "noticieros",
        "deportes",
        "musica",
        "reality",
        "retro",
        "series",
        "novelas",
        "cine",
        "cultura",
        "curiosidad",
        "fashion",
        "investigacion",
        "estilo de vida",
        "zona paranormal",
        "lg channels",
        "dsports",
        "espn",
        "fifa+",
        "fox",
        "fox sports",
        "movistar deportes",
        "sky sports",
        "sony channels",
        "tigo sports / fox",
        "win sports",
        "canela tv",
        "rakuten tv",
        "run:time tv",
        "freetv",
        "religiosos",
    ]
    orden_indice = {cat: i for i, cat in enumerate(ORDEN_MAESTRO_ACTUAL)}

    # Los países van al final en el orden editorial explícito; otros países
    # reconocidos se mantienen después, conservando su orden de primera aparición.
    def prioridad(cat_key, primera_orden):
        if cat_key in orden_indice:
            return (10, orden_indice[cat_key])
        clave_pais = "el salvador" if cat_key.startswith("el salvador") else ALIASES_PAISES_ORDEN.get(cat_key, cat_key)
        if clave_pais in ORDEN_PAISES_INDICE:
            return (100, ORDEN_PAISES_INDICE[clave_pais])
        if cat_key in PAISES_ORDEN_FINAL:
            return (101, primera_orden)
        return (50, primera_orden)

    grupos_ordenados = sorted(
        grupos.values(),
        key=lambda g: prioridad(normalizar(g["categoria"]), g["primera_orden"]),
    )

    salida = list(prefijo)
    for grupo in grupos_ordenados:
        for b in grupo["bloques"]:
            salida.extend(b["lineas"])

    return salida, cambios


def consolidar_bloques_por_categoria(lineas):
    """Fusión final determinista: una sola sección física por categoría."""
    prefijo = []
    grupos = {}
    orden = []
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not grupos:
                prefijo.append(lineas[i])
            i += 1
            continue

        inicio = i
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1

        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            bloque = lineas[inicio:j + 1]
            categoria = extraer_categoria(lineas[i])
            clave = normalizar(categoria)
            if clave not in grupos:
                grupos[clave] = {"categoria": categoria, "bloques": []}
                orden.append(clave)
            grupos[clave]["bloques"].append(bloque)
            i = j + 1
        else:
            i = j

    salida = list(prefijo)
    for clave in orden:
        for bloque in grupos[clave]["bloques"]:
            salida.extend(bloque)

    return salida, len(orden)


def extraer_bloques_no_pluto_por_url(lineas):
    """Captura el estado inicial no-Pluto para impedir pérdidas accidentales."""
    resultado = {}
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            i += 1
            continue
        inicio = i
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1
        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            bloque = lineas[inicio:j + 1]
            url = lineas[j].strip()
            if not es_url_pluto(url):
                resultado.setdefault(url, bloque)
        i = j + 1 if j < len(lineas) and url_es_valida(lineas[j].strip()) else j
    return resultado


def restaurar_no_pluto_existente(lineas, iniciales):
    """
    Restaura canales históricos que desaparecieron por una limpieza accidental.

    Una URL antigua no se restaura si la misma identidad sigue publicada con
    una URL nueva. Así la autorrenovación de enlaces no vuelve a introducir
    streams obsoletos como duplicados.
    """
    # Compatibilidad: algunos callers históricos y pruebas entregan la M3U
    # completa; el orquestador nuevo entrega el índice URL -> bloque.
    # Normalizar aquí evita AttributeError y mantiene una sola ruta de restauración.
    if isinstance(iniciales, (list, tuple)):
        iniciales = extraer_bloques_no_pluto_por_url(iniciales)
    elif not isinstance(iniciales, dict):
        raise TypeError(
            "iniciales debe ser una M3U (lista de líneas) o un mapa URL -> bloque"
        )

    urls_actuales = mapa_urls_principal(lineas)
    categorias = categorias_de_lineas(lineas)
    bloques_por_categoria = defaultdict(list)
    ids_actuales = set()
    nombres_actuales = defaultdict(set)

    # Índice de identidades ya presentes en la salida actual.
    for bloque_actual in extraer_bloques_no_pluto_por_url(lineas).values():
        extinf_actual = bloque_actual[0]
        match_actual = re.search(r'tvg-id="([^"]+)"', extinf_actual, re.I)
        id_actual = normalizar(match_actual.group(1)) if match_actual and match_actual.group(1).strip() else ""
        nombre_actual = normalizar_nombre_canal(extraer_nombre(extinf_actual))
        categoria_actual = normalizar(extraer_categoria(extinf_actual))
        if id_actual:
            ids_actuales.add(id_actual)
        if nombre_actual:
            nombres_actuales[(categoria_actual, nombre_actual)].add(id_actual)

    restaurados = 0
    for url, bloque in iniciales.items():
        if url in urls_actuales:
            continue

        extinf = bloque[0]
        match = re.search(r'tvg-id="([^"]+)"', extinf, re.I)
        id_anterior = normalizar(match.group(1)) if match and match.group(1).strip() else ""
        nombre_anterior = normalizar_nombre_canal(extraer_nombre(extinf))
        categoria_anterior = normalizar(extraer_categoria(extinf))

        # Una URL primaria antigua no se resucita si el ID sigue presente.
        # Las alternativas explícitas [Opc.N] sí se conservan como opciones independientes.
        es_alternativa = bool(re.search(
            r"\[\s*(?:opc(?:i[oó]n)?\.?|option)\s*\d+\s*\]|\(\s*(?:opci[oó]n|option)\s*\d+\s*\)",
            extinf,
            re.I,
        ))
        if id_anterior and id_anterior in ids_actuales and not es_alternativa:
            continue

        # Sin ID estable, solo se acepta una coincidencia inequívoca por
        # nombre+categoría y cuando una de las dos versiones carece de ID.
        candidatos = nombres_actuales.get((categoria_anterior, nombre_anterior), set())
        if nombre_anterior and len(candidatos) == 1:
            id_actual = next(iter(candidatos))
            if not id_anterior or not id_actual:
                continue

        categoria_original = extraer_categoria(extinf)
        categoria_normalizada = normalizar(categoria_original)
        # Estas categorías se eliminan mediante reglas explícitas del proyecto;
        # la protección de no-regresión no debe resucitarlas.
        if (
            not categoria_normalizada
            or categoria_normalizada in {"total", "otros", "telemundo noticias", "sky sports"}
            or categoria_normalizada in CATEGORIAS_PAIS_NO_AUTORIZADAS
        ):
            continue

        destino = buscar_categoria_existente(categoria_original, categorias)

        # Si la carpeta histórica ya no existe, conservar el canal en su
        # categoría original al final de la M3U en vez de eliminarlo.
        if not destino:
            aliases = {
                "chile": "CHILE",
                "infantil": "INFANTILES",
                "teen": "INFANTILES",
                "noticias": "NOTICIEROS",
                "informativos": "NOTICIEROS",
                "tecnologia": "ENTRETENIMIENTO",
            }
            destino = buscar_categoria_existente(
                aliases.get(normalizar(categoria_original), categoria_original),
                categorias,
            ) or categoria_original

        if not destino:
            continue

        bloque_restaurado = list(bloque)
        bloque_restaurado[0] = reemplazar_categoria(extinf, destino)
        bloques_por_categoria[destino].append(bloque_restaurado)
        urls_actuales.add(url)
        restaurados += 1

    for categoria, bloques in bloques_por_categoria.items():
        rango = encontrar_rango_categoria(lineas, categoria)
        insertar = []
        for bloque in bloques:
            insertar.extend(bloque)
        if not rango:
            # La carpeta original ya no existe en el catálogo actual: reactivar
            # el group-title histórico al final de la playlist.
            lineas.extend(insertar)
            categorias.add(normalizar(categoria))
            continue
        # rango[1] apunta al último EXTINF, no al final del bloque.
        # Avanzar hasta la URL para no insertar metadatos entre EXTINF y stream.
        posicion = rango[1] + 1
        while posicion < len(lineas) and lineas[posicion].startswith("#") and not lineas[posicion].startswith("#EXTINF"):
            posicion += 1
        if posicion < len(lineas) and url_es_valida(lineas[posicion].strip()):
            posicion += 1
        lineas[posicion:posicion] = insertar

    return lineas, restaurados


def firma_orden_canales(lineas):
    """Orden de primera aparición por tvg-id o por grupo/nombre cuando falta."""
    orden = []
    vistos = set()
    for linea in lineas:
        if not linea.startswith("#EXTINF"):
            continue
        match = re.search(r'tvg-id="([^"]+)"', linea, re.I)
        channel_id = tvg_id_valido(match.group(1)) if match and match.group(1).strip() else ""
        if channel_id:
            clave = "id:" + channel_id
        else:
            clave = "name:" + normalizar(extraer_categoria(linea)) + ":" + normalizar_nombre_canal(extraer_nombre(linea))
        if clave != "name::" and clave not in vistos:
            vistos.add(clave)
            orden.append(clave)
    return orden


def restaurar_orden_original_por_categoria(lineas, lineas_anteriores, categorias_reordenables=None, ids_pluto=None):
    """Restaura el orden previo de canales existentes y deja los nuevos al final.

    La principal puede fusionar carpetas o reubicar canales durante la
    normalización. Este paso conserva el orden relativo de todas las URLs que
    ya estaban publicadas, agrega los canales nuevos después y mantiene Pluto
    al final de cada categoría según su regla específica.
    """
    categorias_especiales = {
        normalizar(x) for x in (categorias_reordenables or set())
    }
    ids_pluto = {str(x).strip().lower().removeprefix("id:") for x in (ids_pluto or set())}

    def extraer_bloques(contenido):
        prefijo = []
        bloques = []
        i = 0
        while i < len(contenido):
            if not contenido[i].startswith("#EXTINF"):
                if not bloques:
                    prefijo.append(contenido[i])
                i += 1
                continue
            inicio = i
            j = i + 1
            while j < len(contenido) and contenido[j].startswith("#") and not contenido[j].startswith("#EXTINF"):
                j += 1
            if j < len(contenido) and url_es_valida(contenido[j].strip()):
                extinf = contenido[inicio]
                bloques.append({
                    "categoria": normalizar(extraer_categoria(extinf)),
                    "url": contenido[j].strip(),
                    "lineas": contenido[inicio:j + 1],
                    "orden_actual": len(bloques),
                    "tvg_id": (
                        tvg_id_valido(re.search(r'tvg-id="([^"]+)"', extinf, re.I).group(1))
                        if re.search(r'tvg-id="([^"]+)"', extinf, re.I)
                        else ""
                    ),
                })
                i = j + 1
            else:
                i = j
        return prefijo, bloques

    _, anteriores = extraer_bloques(lineas_anteriores)
    prefijo, actuales = extraer_bloques(lineas)
    if not actuales:
        return lineas

    def categoria_canonica(categoria):
        key = normalizar(categoria)
        key = normalizar(CATEGORIAS_CANONICAS.get(key, key))
        key = normalizar(PAISES_CANONICOS.get(key, key))
        return key

    # Si una fuente entrega varias señales con IDs distintos bajo el mismo
    # nombre (p. ej. Canal Capital | CO, IDs 115 y 495), no deben heredar
    # todas la posición de un único alias histórico sin ID. Cada ID conserva
    # su posición propia; el fallback por nombre queda reservado al caso
    # inequívoco de una sola señal actual con ID (p. ej. C y G TV).
    ids_actuales_por_nombre = defaultdict(set)
    for bloque_actual in actuales:
        extinf_actual = bloque_actual["lineas"][0]
        id_actual, nombre_actual = (
            tvg_id_valido(re.search(r'tvg-id="([^"]+)"', extinf_actual, re.I).group(1))
            if re.search(r'tvg-id="([^"]+)"', extinf_actual, re.I)
            else "",
            normalizar_nombre_canal(extraer_nombre(extinf_actual)),
        )
        if id_actual and nombre_actual:
            ids_actuales_por_nombre[
                (categoria_canonica(extraer_categoria(extinf_actual)), nombre_actual)
            ].add(id_actual)

    def identidad(extinf):
        match = re.search(r'tvg-id="([^"]+)"', extinf, re.I)
        channel_id = tvg_id_valido(match.group(1)) if match and match.group(1).strip() else ""
        nombre = normalizar_nombre_canal(extraer_nombre(extinf))
        return channel_id, nombre

    # Índices separados por ID y nombre. El nombre solo sirve de fallback
    # cuando una de las dos versiones carece de tvg-id; dos IDs distintos
    # nunca heredan el orden por compartir una etiqueta.
    orden_por_categoria_id = defaultdict(list)
    orden_por_categoria_nombre = defaultdict(list)
    orden_por_categoria_url = defaultdict(list)
    identidad_anterior = []
    opciones_sin_base = defaultdict(list)
    categorias_con_base = set()

    def registrar_rango_original(categoria_original, channel_id, nombre, index, item):
        if channel_id:
            orden_por_categoria_id[(categoria_original, channel_id)].append(index)
        if nombre:
            orden_por_categoria_nombre[(categoria_original, nombre)].append(index)
        url_original = (item.get("url") or "").strip()
        if url_original:
            orden_por_categoria_url[(categoria_original, url_original)].append(index)

    for index, item in enumerate(anteriores):
        extinf = item["lineas"][0]
        categoria_original = categoria_canonica(extraer_categoria(extinf))
        channel_id, nombre = identidad(extinf)
        identidad_anterior.append((categoria_original, channel_id, nombre, index))
        nombre_original = extraer_nombre(extinf)
        es_alternativa_original = (
            bool(re.search(
                r"(?:\[\s*(?:opc(?:ion)?\.?|option)\s*\d+\s*\]|"
                r"\(\s*(?:opc(?:ion)?\.?|option)\s*\d+\s*\))$",
                nombre_original,
                re.I,
            ))
            and not bool(re.match(
                r"^cartoonito\s+hd\s*\(\s*opc\.?\s*\d+\s*\)$",
                nombre_original,
                re.I,
            ))
        )
        clave_nombre = (categoria_original, nombre)
        if es_alternativa_original:
            opciones_sin_base[clave_nombre].append((index, channel_id, item))
            continue
        categorias_con_base.add(clave_nombre)
        registrar_rango_original(categoria_original, channel_id, nombre, index, item)

    # Si la maestra histórica solo tenía alternativas y no un canal base,
    # la primera opción actúa como ancla de posición. Si sí existía base, las
    # alternativas nunca adelantan el grupo respecto de ese canal principal.
    for clave_nombre, opciones in opciones_sin_base.items():
        if clave_nombre in categorias_con_base or not opciones:
            continue
        index, channel_id, item = min(opciones, key=lambda value: value[0])
        registrar_rango_original(clave_nombre[0], channel_id, clave_nombre[1], index, item)

    grupos = {}
    orden_grupos = []
    for bloque in actuales:
        categoria = bloque["categoria"]
        if categoria not in grupos:
            grupos[categoria] = []
            orden_grupos.append(categoria)
        grupos[categoria].append(bloque)

    salida = list(prefijo)
    for categoria in orden_grupos:
        bloques = grupos[categoria]
        if categoria in categorias_especiales:
            ordenados = bloques
        else:
            es_bloque_pluto = lambda b: (
                es_url_pluto(b["url"])
                or (b.get("tvg_id") and b["tvg_id"] in ids_pluto)
                or (extraer_pluto_id(b["url"]) in ids_pluto)
            )
            pluto = [b for b in bloques if es_bloque_pluto(b)]
            normales = [b for b in bloques if not es_bloque_pluto(b)]
            for bloque in normales:
                extinf = bloque["lineas"][0]
                categoria_actual = categoria_canonica(extraer_categoria(extinf))
                channel_id, nombre = identidad(extinf)
                # La URL exacta es la identidad más fuerte para conservar posición:
                # el proveedor puede cambiar tvg-id o corregir el nombre visible.
                url_candidates = orden_por_categoria_url.get(
                    (categoria_actual, bloque["url"].strip()),
                    [],
                ) if bloque.get("url") else []
                ranks = url_candidates if len(url_candidates) == 1 else []
                if not ranks:
                    ranks = (
                        list(orden_por_categoria_id.get((categoria_actual, channel_id), []))
                        if channel_id else []
                    )
                if ranks:
                    # Un tvg-id puede ser reasignado por una fuente aunque solo
                    # exista una aparición histórica. El ID por sí solo no basta:
                    # exige que también coincida el nombre normalizado.
                    coincidencias_id_nombre = [
                        idx for idx in ranks
                        if identidad_anterior[idx][2] == nombre
                    ]
                    ranks = (
                        [min(coincidencias_id_nombre)]
                        if coincidencias_id_nombre
                        else []
                    )
                if nombre:
                    candidates = orden_por_categoria_nombre.get((categoria_actual, nombre), [])
                    sin_id = [
                        idx for idx in candidates
                        if not identidad_anterior[idx][1]
                    ]
                    if channel_id and sin_id:
                        # Solo asociar por nombre si hay una única señal actual
                        # con ID para ese nombre. Varias IDs bajo el mismo nombre
                        # son opciones independientes (p. ej. Canal Capital 115/495)
                        # y deben conservar sus posiciones históricas propias.
                        ids_actuales = ids_actuales_por_nombre.get(
                            (categoria_actual, nombre), set()
                        )
                        if len(ids_actuales) <= 1:
                            ranks = [min([*ranks, *sin_id])] if ranks else [min(sin_id)]
                    elif not channel_id and len(candidates) == 1:
                        # Sin ID en ambas versiones, el nombre solo es seguro
                        # cuando existe una única coincidencia histórica.
                        # Si hay homónimos, una señal nueva no hereda posiciones.
                        ranks = candidates
                # Cuando hay homónimos/variantes sin ID (p. ej. Golden HD/SD),
                # la URL exacta es una identidad inequívoca y conserva el orden
                # histórico sin confundir canales que comparten nombre base.
                if not ranks and bloque.get("url"):
                    url_candidates = orden_por_categoria_url.get(
                        (categoria_actual, bloque["url"].strip()),
                        [],
                    )
                    if len(url_candidates) == 1:
                        ranks = url_candidates
                bloque["orden_original"] = min(ranks) if ranks else None
            existentes = [b for b in normales if b["orden_original"] is not None]
            nuevos = [b for b in normales if b["orden_original"] is None]
            existentes.sort(key=lambda b: b["orden_original"])
            # Mantener el orden actual entre los canales nuevos y entre los Pluto.
            ordenados = existentes + nuevos + pluto
        for bloque in ordenados:
            salida.extend(bloque["lineas"])

    return salida




def clave_familia_canal(nombre):
    """Identifica familias conocidas sin fusionar canales por prefijos genéricos."""
    texto = normalizar(nombre)
    anterior = None
    while texto != anterior:
        anterior = texto
        # Acepta OPCIÓN 3 con o sin corchetes y también cuando la resolución
        # aparece después: "Monster Jam [OPCIÓN 3] (720p)".
        texto = re.sub(
            r"\s*(?:\[|\()?\s*(?:opc(?:ion)?|option)\.?\s*\d+\s*(?:\]|\))?\s*$",
            "",
            texto,
        )
        texto = re.sub(r"\s+(?:hd|sd|fhd|uhd|4k|1080p|720p|576p|geo)$", "", texto)
        texto = re.sub(r"\s*\|\s*(?:cl|co|do|chile)$", "", texto)
    # "Wipeout" y "Wipe Out" son variantes del mismo programa.
    if texto.replace(" ", "") == "wipeout":
        return "familia:wipe out"
    if not texto:
        return ""

    # Fox Sports 2 y sus señales regionales son una sola familia editorial.
    # Evita que la señal genérica se trate como una familia nueva y desplace
    # las variantes históricas USA/Chile/México/Sur al validar o reagrupar.
    if re.fullmatch(r"fox sports 2(?:\s*\((?:usa|chile|mexico|sur)\))?", texto):
        return "familia:fox sports 2"

    # Franquicias y marcas cuya relación es explícita. No usar "TV", "Canal",
    # "Radio" o "Cine" como clave común: son términos genéricos.
    if texto.startswith("el chavo"):
        return "familia:el chavo"
    if texto.startswith("chespirito"):
        return "familia:chespirito"
    if texto == "tve" or texto.startswith("tve "):
        return "familia:tve"
    if texto == "comedy central" or texto.startswith("comedy central "):
        return "familia:comedy central"
    if texto.startswith("los simpson"):
        return "familia:los simpson"
    if texto.startswith(("dragon ball", "dragonball")):
        return "familia:dragon ball"
    if texto.startswith("naruto"):
        return "familia:naruto"
    if texto.startswith(("super campeones", "capitan tsubasa")):
        return "familia:super campeones"
    if texto.startswith(("caballeros del zodiaco", "saint seiya")):
        return "familia:caballeros del zodiaco"

    # Franquicias infantiles: las continuaciones y variantes de nombre se
    # mantienen junto a la serie base, aunque la fuente las entregue separadas.
    if texto.startswith("rugrats"):
        return "familia:rugrats"
    if texto.startswith("bob esponja"):
        return "familia:bob esponja"
    if texto.startswith("los padrinos magicos"):
        return "familia:los padrinos magicos"
    if texto.startswith(("paw patrol", "patrulla canina")):
        return "familia:paw patrol"
    if texto.startswith("baby shark"):
        return "familia:baby shark"
    if texto.startswith("el reino infantil"):
        return "familia:el reino infantil"
    if texto.startswith("las tortugas ninja"):
        return "familia:las tortugas ninja"
    if texto.startswith("kenan y kel"):
        return "familia:kenan y kel"
    if texto.startswith(("icarly", "nickelodeon icarly")):
        return "familia:icarly"
    if texto.startswith(("nick jr", "nick jr.", "nick junior")):
        return "familia:nick jr"
    if texto.startswith(("disney jr", "disney junior")):
        return "familia:disney jr"

    if texto.startswith(("telemundo", "caracol", "univision")):
        return "familia:" + texto.split()[0]

    # El resto solo se agrupa cuando el nombre base es el mismo
    # (por ejemplo, Comedy Central y Comedy Central HD).
    return "canal:" + texto

def agrupar_familias_por_categoria(lineas, lineas_anteriores=None):
    """Agrupa familias respetando su orden histórico e inserta novedades al final del grupo."""

    def extraer_bloques(datos):
        bloques = []
        pendientes = []
        i = 0
        while i < len(datos):
            if not datos[i].startswith("#EXTINF"):
                pendientes.append(datos[i])
                i += 1
                continue

            inicio = list(pendientes)
            pendientes.clear()
            inicio.append(datos[i])
            j = i + 1
            while j < len(datos) and datos[j].startswith("#") and not datos[j].startswith("#EXTINF"):
                inicio.append(datos[j])
                j += 1

            if j < len(datos) and url_es_valida(datos[j].strip()):
                url = datos[j].strip()
                inicio.append(datos[j])
                extinf = datos[i]
                categoria = normalizar(extraer_categoria(extinf))
                nombre = extraer_nombre(extinf)
                familia = clave_familia_canal(nombre)

                m_id = re.search(r'tvg-id="([^"]+)"', extinf, re.I)
                channel_id = tvg_id_valido(m_id.group(1)) if m_id else ""
                nombre_key = normalizar_nombre_canal(nombre)
                if not familia:
                    familia = (
                        f"sin-nombre:id:{channel_id}"
                        if channel_id else f"sin-nombre:url:{url}"
                    )
                # Normalizar primero evita que variantes acentuadas de
                # "Opción" queden fuera de la identidad y se ordenen antes
                # de la señal base al insertar alternativas nuevas.
                nombre_opcion = normalizar(nombre)
                # Quitar resolución antes de leer el número de opción.
                nombre_opcion = re.sub(
                    r"\s+(?:hd|sd|fhd|uhd|4k|1080p|720p|576p)$",
                    "",
                    nombre_opcion,
                    flags=re.I,
                )
                m_opcion = re.search(
                    r"(?:\[|\()?\s*(?:opcion|opc|option)\.?\s*(\d+)\s*(?:\]|\))?\s*$",
                    nombre_opcion,
                    re.I,
                )
                numero_opcion = int(m_opcion.group(1)) if m_opcion else 1
                if channel_id:
                    identidad = ("id", channel_id, numero_opcion)
                elif nombre_key:
                    identidad = ("nombre", nombre_key, numero_opcion)
                else:
                    identidad = ("url", url)

                bloques.append({
                    "categoria": categoria,
                    "familia": familia,
                    "identidad": identidad,
                    "lineas": inicio,
                })
                i = j + 1
            else:
                pendientes.extend(inicio)
                i = j

        return bloques, pendientes

    bloques, pendientes = extraer_bloques(lineas)
    originales, _ = extraer_bloques(lineas_anteriores or [])

    familias_originales = defaultdict(list)
    identidades_originales = defaultdict(set)
    for bloque in originales:
        categoria = bloque["categoria"]
        familia = bloque["familia"]
        if familia not in familias_originales[categoria]:
            familias_originales[categoria].append(familia)
        identidades_originales[categoria].add(bloque["identidad"])

    # Consolidar cada categoría en un único bloque antes de ordenar familias.
    # Una fuente puede insertar señales de un país entre dos segmentos del
    # mismo país; procesar segmentos por separado adelanta esas altas y rompe
    # el orden histórico de familias.
    bloques_por_categoria = defaultdict(list)
    orden_categorias = []
    for bloque in bloques:
        categoria = bloque["categoria"]
        if categoria not in bloques_por_categoria:
            orden_categorias.append(categoria)
        bloques_por_categoria[categoria].append(bloque)
    segmentos = [bloques_por_categoria[categoria] for categoria in orden_categorias]

    # Estas carpetas tienen un orden específico aplicado por otras reglas;
    # el agrupador debe respetarlo en vez de restaurar su orden histórico.
    categorias_orden_intencional = {
        normalizar("Entretenimiento"),
        normalizar("Anime"),
        normalizar("Noticieros"),
        # Las carpetas premium tienen orden editorial manual por franquicias.
        # Competencia usa el orden histórico de familias de la maestra y agrega
        # las familias nuevas al final, sin reordenar opciones de una familia.
        normalizar("Entretenimiento Premium"),
        normalizar("Películas Premium"),
    }

    salida = []
    for segmento in segmentos:
        categoria = segmento[0]["categoria"]
        familias = {}
        orden_familias_actual = []
        for bloque in segmento:
            familia = bloque["familia"]
            if familia not in familias:
                familias[familia] = []
                orden_familias_actual.append(familia)
            familias[familia].append(bloque)

        # Las carpetas premium tienen orden editorial manual por franquicias.
        # Se conserva literalmente la secuencia de bloques ya ordenada en la
        # playlist: reagrupar por clave aquí movería familias completas.
        if categoria in {
            normalizar("Entretenimiento Premium"),
            normalizar("Películas Premium"),
        }:
            for bloque in segmento:
                salida.extend(bloque["lineas"])
            continue

        if categoria in categorias_orden_intencional:
            orden_familias = orden_familias_actual
        else:
            orden_historico = [
                familia for familia in familias_originales.get(categoria, [])
                if familia in familias
            ]
            conjunto_historico = set(orden_historico)
            orden_familias = orden_historico + [
                familia for familia in orden_familias_actual
                if familia not in conjunto_historico
            ]

        identidades = identidades_originales.get(categoria, set())
        for familia in orden_familias:
            grupo = familias[familia]
            if categoria in categorias_orden_intencional:
                # Anime e Informativos conservan sus reglas
                # especiales. Infantiles sí se agrupa por franquicia más abajo.
                grupo_ordenado = grupo
            else:
                # Primero las señales ya existentes, en su orden actual; después
                # las nuevas variantes, inmediatamente al final de esa familia.
                existentes = [
                    bloque for bloque in grupo
                    if bloque["identidad"] in identidades
                ]
                nuevas = [
                    bloque for bloque in grupo
                    if bloque["identidad"] not in identidades
                ]
                grupo_ordenado = existentes + nuevas

            # En Infantiles, la familia conserva la posición de su primera
            # aparición. Dentro de Rugrats, la serie original precede a
            # Rugrats Crecidos, independientemente del orden de entrada.
            if categoria == normalizar("Infantiles"):
                def prioridad_infantil(bloque):
                    extinf = next(
                        (linea for linea in bloque["lineas"] if linea.startswith("#EXTINF")),
                        "",
                    )
                    nombre = normalizar(extraer_nombre(extinf))
                    if nombre.startswith("rugrats crecidos"):
                        return 1
                    if nombre.startswith("rugrats"):
                        return 0
                    return 0
                grupo_ordenado = sorted(grupo_ordenado, key=prioridad_infantil)

            for bloque in grupo_ordenado:
                salida.extend(bloque["lineas"])

    salida.extend(pendientes)
    return salida

def validar_orden_canales(
    lineas_anteriores,
    lineas_nuevas,
    categorias_reordenables=None,
    ids_pluto_omitidos=None,
):
    """Protege el orden relativo de canales normales dentro de cada categoría."""
    categorias_omitidas = {
        normalizar(categoria) for categoria in (categorias_reordenables or set())
    }
    ids_pluto_omitidos = {str(x).strip().lower().removeprefix("id:") for x in (ids_pluto_omitidos or set())}
    avatar_id = "id:6759ee82bd523200083b4f0f"

    # Alias de identidad compartidos entre ambas versiones: si una versión
    # carece de tvg-id y la otra lo añade, el nombre puede mantener la identidad.
    ids_por_nombre = defaultdict(set)
    nombres_por_id = defaultdict(set)
    for contenido in (lineas_anteriores, lineas_nuevas):
        for extinf in contenido:
            if not extinf.startswith("#EXTINF"):
                continue
            match_id = re.search(r'tvg-id="([^"]+)"', extinf, re.I)
            channel_id = tvg_id_valido(match_id.group(1)) if match_id else ""
            nombre = normalizar_nombre_canal(extraer_nombre(extinf))
            if channel_id and nombre:
                ids_por_nombre[nombre].add(channel_id)
                nombres_por_id[channel_id].add(nombre)

    def firmas_por_categoria(lineas):
        resultado = {}
        vistos = {}
        index = 0
        while index < len(lineas):
            linea = lineas[index]
            if not linea.startswith("#EXTINF"):
                index += 1
                continue

            extinf = linea
            j = index + 1
            while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
                j += 1
            url = lineas[j].strip() if j < len(lineas) and url_es_valida(lineas[j].strip()) else ""

            # La restauración coloca Pluto al final de cada categoría por regla
            # propia. No comparar su posición con canales normales, incluso si
            # el ID de la variante externa no quedó incluido en la lista de IDs
            # Pluto protegidos.
            if url and es_url_pluto(url):
                index = j + 1
                continue

            categoria = normalizar(extraer_categoria(extinf))
            nombre_raw = extraer_nombre(extinf)
            nombre = normalizar_nombre_canal(nombre_raw)
            # Avatar cambia deliberadamente desde Anime a Infantiles; hay dos variantes.
            if nombre.startswith("avatar: la leyenda de aang"):
                index = j + 1 if url else index + 1
                continue
            # Detectar la marca de opción sobre el nombre original: la clave
            # normalizada ya elimina [Opc.N], por lo que comprobarla después
            # hacía que la primera alternativa se tomara como canal principal.
            if (
                re.search(
                    r"(?:\[\s*(?:opc(?:ion)?\.?|option)\s*\d+\s*\]|"
                    r"\(\s*(?:opc(?:ion)?\.?|option)\s*\d+\s*\))$",
                    nombre_raw,
                    re.I,
                )
                and not re.match(
                    r"^cartoonito\s+hd\s*\(\s*opc\.?\s*\d+\s*\)$",
                    nombre_raw,
                    re.I,
                )
            ):
                index = j + 1 if url else index + 1
                continue
            match = re.search(r'tvg-id="([^"]+)"', extinf, re.I)
            channel_id = tvg_id_valido(match.group(1)) if match and match.group(1).strip() else ""
            if (
                (channel_id and channel_id in ids_pluto_omitidos)
                or (not channel_id and not nombre)
                or (channel_id == avatar_id.removeprefix("id:"))
            ):
                index = j + 1 if url else index + 1
                continue
            familia = clave_familia_canal(nombre_raw)
            # La auditoría compara el orden de familias, no el orden interno
            # de sus señales: agrupar variantes no debe generar un falso fallo.
            orden_key = familia or nombre or ("id:" + channel_id if channel_id else "")
            vistos_categoria = vistos.setdefault(categoria, set())
            if orden_key not in vistos_categoria:
                vistos_categoria.add(orden_key)
                resultado.setdefault(categoria, []).append({
                    "id": "",
                    "name": orden_key,
                    "key": "family:" + orden_key,
                })
            index = j + 1 if url else index + 1
        return resultado

    anterior = firmas_por_categoria(lineas_anteriores)
    actual = firmas_por_categoria(lineas_nuevas)
    for categoria in set(anterior) | set(actual):
        if categoria in categorias_omitidas:
            continue
        # El usuario define manualmente el orden de franquicias de estas dos
        # carpetas; un cambio deliberado allí no es una regresión de sync.
        if categoria in {
            normalizar("Entretenimiento Premium"),
            normalizar("Películas Premium"),
        }:
            continue
        old_items = anterior.get(categoria, [])
        new_items = actual.get(categoria, [])

        # Única excepción solicitada: History y History 2 pueden adelantarse
        # al inicio de Documentales. Se excluyen de la comparación
        # posicional, pero el resto de familias sigue protegido.
        if categoria == normalizar("Documentales"):
            old_items = [
                item for item in old_items
                if not (
                    item["name"].split(":", 1)[-1].startswith("history")
                    or re.match(r"^h\s*2(?:\b|$)", item["name"].split(":", 1)[-1])
                )
            ]
            new_items = [
                item for item in new_items
                if not (
                    item["name"].split(":", 1)[-1].startswith("history")
                    or re.match(r"^h\s*2(?:\b|$)", item["name"].split(":", 1)[-1])
                )
            ]
        pairs = []
        used_old = set()
        used_new = set()

        # Primera pasada: coincidencia exacta por tvg-id.
        old_by_id = defaultdict(list)
        new_by_id = defaultdict(list)
        for i, item in enumerate(old_items):
            if item["id"]:
                old_by_id[item["id"]].append(i)
        for i, item in enumerate(new_items):
            if item["id"]:
                new_by_id[item["id"]].append(i)
        for channel_id in set(old_by_id) & set(new_by_id):
            if len(old_by_id[channel_id]) == 1 and len(new_by_id[channel_id]) == 1:
                oi, ni = old_by_id[channel_id][0], new_by_id[channel_id][0]
                # Un tvg-id puede ser reasignado a otro canal. La identidad
                # exacta exige que también coincida el nombre normalizado;
                # si no coincide, la entrada nueva no hereda el orden anterior.
                if old_items[oi]["name"] != new_items[ni]["name"]:
                    continue
                pairs.append((oi, ni))
                used_old.add(oi)
                used_new.add(ni)

        # Fallback por nombre solo si es inequívoco y al menos una versión
        # carece de ID. Dos IDs distintos con el mismo nombre no se mezclan.
        old_by_name = defaultdict(list)
        new_by_name = defaultdict(list)
        for i, item in enumerate(old_items):
            if i not in used_old and item["name"]:
                old_by_name[item["name"]].append(i)
        for i, item in enumerate(new_items):
            if i not in used_new and item["name"]:
                new_by_name[item["name"]].append(i)
        for name in set(old_by_name) & set(new_by_name):
            old_candidates = old_by_name[name]
            new_candidates = new_by_name[name]
            if len(old_candidates) != 1 or len(new_candidates) != 1:
                continue
            oi, ni = old_candidates[0], new_candidates[0]
            if old_items[oi]["id"] and new_items[ni]["id"]:
                continue
            pairs.append((oi, ni))
            used_old.add(oi)
            used_new.add(ni)

        old_order = [oi for oi, _ in sorted(pairs, key=lambda pair: pair[0])]
        new_order = [oi for oi, _ in sorted(pairs, key=lambda pair: pair[1])]
        if old_order != new_order:
            position = next(
                (
                    index for index, (before_index, after_index)
                    in enumerate(zip(old_order, new_order))
                    if before_index != after_index
                ),
                min(len(old_order), len(new_order)),
            )
            before_keys = [old_items[i]["key"] for i in old_order[position:position + 4]]
            after_keys = [old_items[i]["key"] for i in new_order[position:position + 4]]
            raise RuntimeError(
                "ORDEN BLOQUEADO: la actualización reordenó canales dentro de "
                f"la categoría '{categoria}'. Primera diferencia en posición {position}: "
                f"antes={before_keys}; después={after_keys}."
            )


def aplicar_reconexion_por_canal(lineas):
    """Añade directivas opcionales de reconexión a cada entrada no-Pluto.

    Son comentarios M3U/EXTVLCOPT: reproductores compatibles pueden usarlos
    para reabrir la conexión ante cortes transitorios. No cambia URLs, no
    mezcla canales y no se aplica a Pluto porque Pluto ya tiene su proxy propio.
    """
    salida = []
    agregados = 0
    i = 0
    while i < len(lineas):
        linea = lineas[i]
        if not linea.startswith("#EXTINF"):
            salida.append(linea)
            i += 1
            continue
        salida.append(linea)
        bloque = []
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            bloque.append(lineas[j])
            j += 1
        es_pluto = any(es_url_pluto(x.strip()) for x in bloque if url_es_valida(x.strip()))
        if not es_pluto:
            tiene_reconexion = False
            tiene_cache = False
            bloque_normalizado = []
            cache_pattern = re.compile(r"^#EXTVLCOPT:network-caching=\d+$", re.I)
            for opcion in bloque:
                valor = opcion.strip()
                if valor.lower() == "#extvlcopt:http-reconnect=true":
                    if not tiene_reconexion:
                        bloque_normalizado.append("#EXTVLCOPT:http-reconnect=true")
                        tiene_reconexion = True
                    continue
                if cache_pattern.fullmatch(valor):
                    if not tiene_cache:
                        bloque_normalizado.append("#EXTVLCOPT:network-caching=5000")
                        tiene_cache = True
                    continue
                bloque_normalizado.append(opcion)
            bloque = bloque_normalizado
            if not tiene_reconexion:
                salida.append("#EXTVLCOPT:http-reconnect=true")
                agregados += 1
            if not tiene_cache:
                salida.append("#EXTVLCOPT:network-caching=5000")
        salida.extend(bloque)
        i = j
    return salida, agregados




def integrar_pluto_mx(lineas, session):
    """Integra Pluto MX como alternativas sin borrar ni reordenar canales existentes."""
    try:
        respuesta_mx = session.get(FUENTE_PLUTO_ALTERNATIVAS, timeout=30)
        respuesta_mx.raise_for_status()
        contenido_mx = respuesta_mx.text or ""
        if not contenido_mx.lstrip().startswith("#EXTM3U"):
            raise ValueError("Pluto MX no devolvió una cabecera M3U válida")
        canales_mx = parsear_m3u(contenido_mx)
        if not canales_mx:
            raise ValueError("Pluto MX devolvió una lista vacía, sin canales")
        respuesta_latam = session.get(FUENTE_PLUTO_CANONICA, timeout=30)
        respuesta_latam.raise_for_status()
        canales_latam = parsear_m3u(respuesta_latam.text or "")
    except Exception as exc:
        # No escribir una M3U sin alternativas MX verificadas.
        # La deduplicación anterior puede haber retirado opciones previas;
        # si la fuente falla, se cancela la actualización completa.
        raise RuntimeError(
            f"No se pudo verificar Pluto MX/LATAM; se cancela la actualización "
            f"para conservar las alternativas existentes: {exc}"
        ) from exc

    def canal_id(canal):
        cid = extraer_pluto_id(canal.get("url", ""))
        if not cid:
            match = re.search(r'tvg-id="([a-f0-9]{20,})"', canal.get("extinf", ""), re.I)
            cid = match.group(1).lower() if match else ""
        return cid

    prefijo = []
    bloques = []
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            i += 1
            continue
        inicio = i
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            j += 1
        raw = lineas[inicio:j]
        extinf = raw[0]
        url = next((x.strip() for x in raw[1:] if url_es_valida(x.strip())), "")
        bloques.append({
            "lineas": raw,
            "extinf": extinf,
            "url": url,
            "categoria": extraer_categoria(extinf),
            "nombre": extraer_nombre(extinf),
            "id": canal_id({"extinf": extinf, "url": url}),
            "after": [],
        })
        i = j

    urls = {b["url"] for b in bloques if b["url"]}
    categorias = categorias_de_lineas(lineas)
    latam_por_id = {canal_id(c): c for c in canales_latam if canal_id(c)}
    agregadas = 0
    sin_coincidencia = 0
    bases_nuevas = 0

    def agregar_base(canal, destino):
        nonlocal bases_nuevas
        destino_existente = buscar_categoria_existente(destino, categorias)
        if not destino_existente:
            return None
        extinf = canal.get("extinf", "")
        if re.search(r'group-title="[^"]*"', extinf, re.I):
            extinf = re.sub(
                r'group-title="[^"]*"',
                f'group-title="{destino_existente}"',
                extinf,
                count=1,
                flags=re.I,
            )
        else:
            extinf = extinf.replace(",", f' group-title="{destino_existente}",', 1)
        cid = canal_id(canal)
        if cid:
            if re.search(r'tvg-id="[^"]*"', extinf, re.I):
                extinf = re.sub(r'tvg-id="[^"]*"', f'tvg-id="{cid}"', extinf, count=1, flags=re.I)
            else:
                extinf = re.sub(
                    r"^(#EXTINF:\s*[^,\s]+)(.*)$",
                    lambda match: f'{match.group(1)} tvg-id="{cid}"{match.group(2)}',
                    extinf,
                    count=1,
                    flags=re.I,
                )
        bloque = [extinf]
        bloque.extend(canal.get("extras", []))
        bloque.append(canal.get("url", "").strip())
        nuevo = {
            "lineas": bloque,
            "extinf": extinf,
            "url": canal.get("url", "").strip(),
            "categoria": destino_existente,
            "nombre": extraer_nombre(extinf),
            "id": cid,
            "after": [],
        }
        indices = [
            idx for idx, b in enumerate(bloques)
            if normalizar(b["categoria"]) == normalizar(destino_existente)
        ]
        if not indices:
            return None
        bloques.insert(indices[-1] + 1, nuevo)
        urls.add(nuevo["url"])
        bases_nuevas += 1
        return nuevo

    def agregar_alternativa(base, canal, numero):
        nonlocal agregadas
        cid = canal_id(canal)
        nombre_base = re.sub(
            r"\s*(?:\[\s*opc(?:ión)?\s*\d+\s*\]|\(\s*opci[oó]n\s*\d+\s*\))\s*$",
            "",
            base["nombre"],
            flags=re.I,
        ).strip()
        extinf = re.sub(r",(.*)$", f",{nombre_base} (OPCIÓN {numero})", base["extinf"], count=1)

        # La alternativa MX debe heredar el logo del mismo ID en el catálogo
        # canónico LATAM, no un logo que el feed MX pueda asociar erróneamente.
        # Esto protege la identidad visual histórica de Pluto y evita cruces.
        canonico_logo = latam_por_id.get(cid) if cid else None
        if canonico_logo:
            match_logo = re.search(
                r'tvg-logo="([^"]+)"',
                canonico_logo.get("extinf", ""),
                re.I,
            )
            logo_canonico = match_logo.group(1).strip() if match_logo else ""
            if logo_canonico and url_es_valida(logo_canonico):
                if re.search(r'tvg-logo="[^"]*"', extinf, re.I):
                    extinf = re.sub(
                        r'tvg-logo="[^"]*"',
                        f'tvg-logo="{logo_canonico}"',
                        extinf,
                        count=1,
                        flags=re.I,
                    )
                else:
                    extinf = re.sub(
                        r"^(#EXTINF:\s*[^,]+)",
                        lambda m: f'{m.group(1)} tvg-logo="{logo_canonico}"',
                        extinf,
                        count=1,
                        flags=re.I,
                    )
                if re.search(r'(?<![\w-])logo="[^"]*"', extinf, re.I):
                    extinf = re.sub(
                        r'(?<![\w-])logo="[^"]*"',
                        f'logo="{logo_canonico}"',
                        extinf,
                        count=1,
                        flags=re.I,
                    )

        if cid:
            if re.search(r'tvg-id="[^"]*"', extinf, re.I):
                extinf = re.sub(r'tvg-id="[^"]*"', f'tvg-id="{cid}"', extinf, count=1, flags=re.I)
            else:
                extinf = re.sub(
                    r"^(#EXTINF:\s*[^,\s]+)(.*)$",
                    lambda match: f'{match.group(1)} tvg-id="{cid}"{match.group(2)}',
                    extinf,
                    count=1,
                    flags=re.I,
                )
        bloque = [extinf]
        bloque.extend(canal.get("extras", []))
        bloque.append(canal.get("url", "").strip())
        base["after"].append(bloque)
        urls.add(canal.get("url", "").strip())
        agregadas += 1

    for canal in canales_mx:
        url = (canal.get("url") or "").strip()
        if not url or url in urls:
            continue
        cid = canal_id(canal)
        nombre = normalizar(canal.get("nombre", ""))
        base = next((b for b in bloques if cid and b["id"] == cid), None)

        if base is None and cid and cid in latam_por_id:
            canonico = latam_por_id[cid]
            # Primero reutilizar una base existente por la identidad canónica
            # del catálogo LATAM. No crear otra base si la maestra ya contiene
            # el canal con un tvg-id distinto o sin ID (caso Los Pitufos).
            clave_canonica = normalizar_nombre_canal(canonico.get("nombre", ""))
            bases_canonicas = [
                b for b in bloques
                if clave_canonica
                and normalizar_nombre_canal(b["nombre"]) == clave_canonica
            ]
            if len(bases_canonicas) == 1:
                base = bases_canonicas[0]
            elif not bases_canonicas:
                categoria = canonico.get("categoria", "")
                if normalizar(categoria) == "documentales":
                    categoria = "Documentales"
                base = agregar_base(canonico, categoria)

        # Si el feed MX no incluye ID, o el catálogo LATAM no lo relaciona,
        # se permite emparejar por nombre únicamente con una base inequívoca.
        if base is None and nombre:
            nombre_clave = normalizar_nombre_canal(nombre)
            coincidencias_nombre = [
                b for b in bloques
                if nombre_clave
                and normalizar_nombre_canal(b["nombre"]) == nombre_clave
            ]
            exactas_nombre = [
                b for b in coincidencias_nombre
                if normalizar(b["nombre"]) == normalizar(nombre)
            ]
            if len(exactas_nombre) == 1:
                base = exactas_nombre[0]
            elif not exactas_nombre and len(coincidencias_nombre) == 1:
                base = coincidencias_nombre[0]

        if base is None and "cazador de homicidas" in nombre:
            base = next((b for b in bloques if normalizar(b["nombre"]) == "cazador de homicidas"), None)
        if base is None and "claro sports" in nombre:
            base = next((b for b in bloques if "claro sports" in normalizar(b["nombre"])), None)

        if base is not None:
            existentes = sum(1 for b in bloques if cid and b["id"] == cid)
            numero = max(2, existentes + len(base["after"]) + 1)
            agregar_alternativa(base, canal, numero)
            continue

        if "mi obsesion favorita" in nombre:
            destino = "Estilo De Vida"
        elif "cazador de homicidas" in nombre:
            destino = "Investigación"
        elif "claro sports" in nombre:
            destino = "Deportes"
        else:
            sin_coincidencia += 1
            continue

        nuevo = agregar_base(canal, destino)
        if nuevo is None:
            sin_coincidencia += 1
            continue
        if "mi obsesion favorita" not in nombre:
            nuevo["nombre"] = nuevo["nombre"] + " (OPCIÓN 2)"
            nuevo["lineas"][0] = re.sub(r",(.*)$", f",{nuevo['nombre']}", nuevo["extinf"], count=1)
            nuevo["extinf"] = nuevo["lineas"][0]

    salida = list(prefijo)
    for bloque in bloques:
        salida.extend(bloque["lineas"])
        for alternativa in bloque["after"]:
            salida.extend(alternativa)
    return salida, {
        "fuente_ok": True,
        "agregadas": agregadas,
        "bases_nuevas": bases_nuevas,
        "sin_coincidencia": sin_coincidencia,
    }


def cargar_ids_pluto_es_anime(session):
    """Carga identidades Pluto ES de Anime; si la fuente falla, aborta antes de publicar."""
    ids_pluto_es_anime = set(PLUTO_ES_ANIME_IDS_HISTORICOS)
    try:
        respuesta_es = session.get(FUENTES_PLUTO[1], timeout=30)
        respuesta_es.raise_for_status()
        contenido_es = respuesta_es.text or ""
        if "#EXTM3U" not in contenido_es:
            raise ValueError("la respuesta no contiene una cabecera M3U válida")

        canales_es = parsear_m3u(contenido_es)
        canales_anime = [
            canal for canal in canales_es
            if normalizar(canal.get("categoria", "")) == "anime"
        ]
        if not canales_anime:
            raise ValueError("el catálogo Pluto ES no contiene canales de Anime verificables")

        ids_obtenidos_fuente = set()
        canales_sin_identidad = []
        for canal_es in canales_anime:
            identidad_es = extraer_pluto_id(canal_es.get("url", ""))
            if not identidad_es:
                m_es = re.search(
                    r'tvg-id="([a-f0-9]{20,})"',
                    canal_es.get("extinf", ""),
                    re.I,
                )
                identidad_es = m_es.group(1).lower() if m_es else ""
            if identidad_es:
                ids_obtenidos_fuente.add(identidad_es)
            else:
                canales_sin_identidad.append(canal_es.get("nombre") or extraer_nombre(canal_es.get("extinf", "")))

        if canales_sin_identidad:
            muestra = ", ".join(canales_sin_identidad[:5])
            raise ValueError(
                f"el catálogo Pluto ES contiene canales Anime sin identidad verificable: {muestra}"
            )
        ids_pluto_es_anime.update(ids_obtenidos_fuente)
    except Exception as exc:
        raise RuntimeError(
            "No se pudo validar la identidad de Pluto ES; se cancela la actualización "
            "para evitar publicar Anime sin aplicar la exclusión."
        ) from exc

    return ids_pluto_es_anime


def aplicar_ajustes_referencia(lineas, ids_pluto_es_anime=None):
    """Aplica reglas explícitas de Anime, Infantiles y canales de referencia."""
    ids_pluto_es_anime = {str(x).lower() for x in (ids_pluto_es_anime or set())}
    prefijo, bloques, avatar = [], [], []
    prioritarios = {"popeye": [], "los pitufos": [], "heidi": []}
    eliminados_pluto_es_anime = eliminados_pitufos_es = 0
    categorias_existentes = categorias_de_lineas(lineas)
    movidos_espana_desde_anime = 0
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            i += 1
            continue
        inicio = i
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            j += 1
        bloque = list(lineas[inicio:j])
        categoria = normalizar(extraer_categoria(bloque[0]))
        nombre = extraer_nombre(bloque[0])
        url_bloque = next((x.strip() for x in bloque[1:] if url_es_valida(x.strip())), "")
        identidad = extraer_pluto_id(url_bloque)
        if not identidad:
            match_id = re.search(r'tvg-id="([a-f0-9]{20,})"', bloque[0], re.I)
            identidad = match_id.group(1).lower() if match_id else ""
        tvg_name_match = re.search(r'tvg-name="([^"]*)"', bloque[0], re.I)
        nombre_completo = normalizar((tvg_name_match.group(1) if tvg_name_match else "") + " " + nombre)
        url_es = any(marker in url_bloque.lower() for marker in (
            "country=es", "marketingregion=es", "preferredlanguage=es-es"
        ))

        # Restaurar las dos señales históricas de Bob Esponja España.
        if "bob esponja" in nombre_completo and url_es and "5f1aca0b4e448e00075e7c5e" in url_bloque.lower():
            destino_espana = buscar_categoria_existente("España", categorias_existentes)
            if destino_espana:
                bloque[0] = reemplazar_categoria(bloque[0], destino_espana)
                prefijo_extinf, separador, _ = bloque[0].partition(",")
                bloque[0] = prefijo_extinf + separador + "Bob Esponja [Opción 2]"
                categoria = normalizar(destino_espana)
        elif normalizar(nombre) == "bob esponja (720p)":
            destino_espana = buscar_categoria_existente("España", categorias_existentes)
            if destino_espana:
                bloque[0] = reemplazar_categoria(bloque[0], destino_espana)
                prefijo_extinf, separador, _ = bloque[0].partition(",")
                if re.search(r'\btvg-id="[^"]*"', prefijo_extinf, re.I):
                    prefijo_extinf = re.sub(r'\btvg-id="[^"]*"', 'tvg-id="BobEsponja.de@ES"', prefijo_extinf, count=1, flags=re.I)
                else:
                    prefijo_extinf += ' tvg-id="BobEsponja.de@ES"'
                bloque[0] = prefijo_extinf + separador + "Bob Esponja (720p)"
                categoria = normalizar(destino_espana)

        categoria_forzada = categoria_forzada_por_nombre(nombre)
        if categoria_forzada:
            destino_forzado = buscar_categoria_existente(categoria_forzada, categorias_existentes)
            if destino_forzado:
                bloque[0] = reemplazar_categoria(bloque[0], destino_forzado)
                categoria = normalizar(destino_forzado)

        es_pitufos = "los pitufos" in nombre_completo
        if es_pitufos and (
            url_es or bool(re.search(r"\b(?:pluto\s*es|espanol|espana)\b", nombre_completo))
        ):
            eliminados_pitufos_es += 1
            i = j
            continue

        # "Español" en el título no basta para clasificar una entrada como
        # Pluto ES: LATAM/MX también puede publicar audio o títulos en español.
        # Exigir región ES para esos marcadores evita borrar la variante válida
        # cuando comparte identidad con el catálogo español.
        etiqueta_pluto_es = (
            "[pluto es]" in nombre_completo or "pluto es" in nombre_completo
        )
        etiqueta_espanola = "espanol" in nombre_completo or "espana" in nombre_completo
        es_pluto_es = (
            etiqueta_pluto_es
            or (etiqueta_espanola and url_es)
            or bool(identidad and identidad in ids_pluto_es_anime and url_es)
        )
        if categoria == "anime" and es_pluto_es:
            eliminados_pluto_es_anime += 1
            i = j
            continue

        country_match = re.search(r'tvg-country="([^"]*)"', bloque[0], re.I)
        country_value = normalizar(country_match.group(1)) if country_match else ""
        es_canal_de_espana = (
            bool(re.search(r"\b(?:espana|españa|spain)\b", nombre_completo))
            or country_value in {"es", "espana", "spain"}
        )
        if categoria == "anime" and es_canal_de_espana:
            destino_espana = buscar_categoria_existente("España", categorias_existentes)
            if destino_espana:
                bloque[0] = reemplazar_categoria(bloque[0], destino_espana)
                categoria = normalizar(destino_espana)
                movidos_espana_desde_anime += 1

        if "delmi" in nombre_completo and (
            "v2" in nombre_completo or "version 2" in nombre_completo or nombre_completo.endswith(" 2")
        ):
            bloque[0] = reemplazar_categoria(bloque[0], "Anime")
            bloque[0] = re.sub(r",.*$", ",Delmi TV 2", bloque[0])
            bloques.append(bloque)
            i = j
            continue

        nombre_sin_opcion = re.sub(
            r"\s*(?:\[\s*(?:opc(?:i[oó]n)?\.?|option)\s*\d+\s*\]|\(\s*(?:opci[oó]n|option)\s*\d+\s*\))\s*$",
            "",
            nombre,
            flags=re.I,
        ).strip()
        nombre_kid = normalizar(nombre_sin_opcion)
        kid_key = next((key for key in prioritarios if nombre_kid.startswith(key)), None)
        if kid_key:
            bloque[0] = reemplazar_categoria(bloque[0], "Infantiles")
            prioritarios[kid_key].append(bloque)
        elif normalizar(nombre).startswith("avatar: la leyenda de aang"):
            if categoria != "infantiles":
                bloque[0] = reemplazar_categoria(bloque[0], "Infantiles")
            avatar.append(bloque)
        else:
            bloques.append(bloque)
        i = j

    if avatar:
        posicion = next((
            idx for idx, bloque in enumerate(bloques)
            if bloque[0].startswith("#EXTINF")
            and normalizar(extraer_categoria(bloque[0])) == "infantiles"
            and "baby shark" in normalizar(extraer_nombre(bloque[0]))
        ), None)
        if posicion is None:
            posiciones = [
                idx for idx, bloque in enumerate(bloques)
                if bloque[0].startswith("#EXTINF")
                and normalizar(extraer_categoria(bloque[0])) == "infantiles"
            ]
            if not posiciones:
                raise RuntimeError("No existe Infantiles para ubicar Avatar.")
            posicion = posiciones[-1] + 1
        bloques[posicion:posicion] = avatar

    grupos_prioritarios = [
        bloque for clave in ("popeye", "los pitufos", "heidi") for bloque in prioritarios[clave]
    ]
    if grupos_prioritarios:
        primera_infantil = next((
            idx for idx, bloque in enumerate(bloques)
            if bloque and bloque[0].startswith("#EXTINF")
            and normalizar(extraer_categoria(bloque[0])) in {"infantil", "infantiles"}
        ), len(bloques))
        bloques[primera_infantil:primera_infantil] = grupos_prioritarios

    xumo_url = "https://d4whmvwm0rdvi.cloudfront.net/10007/99951318/hls/master.m3u8?ads.xumo_channelId=99951318&ads.asnw=169843&ads.afid=405342864&ads.sfid=19647852&ads.csid=xumo_web_NBCUAmericanNinjaWarrior_ssai_cro&ads._fw_is_lat=0&ads._fw_us_privacy=&ads._fw_coppa=0&ads._fw_did=a5090924-15b1-4b7f-b6cd-2f06e2ba51e1&ads._fw_vcid2=512116:a5090924-15b1-4b7f-b6cd-2f06e2ba51e1&ads._fw_app_bundle=web.xumo.com&ads._fw_app_store_url=&ads._fw_content_category=&ads._fw_content_genre=&ads._fw_content_language=en&ads._fw_content_rating=&ads._fw_deviceMake=GitHubAction&ads._fw_device_model=PythonScript&ads._fw_deviceType=3-Connected_TV&ads.appVersion=1.0.0&ads.appName=XumoPlay&ads.xumo_contentId=4063&ads.xumo_contentName=NBCUAmericanNinjaWarrior&ads.xumo_providerId=4063&ads.xumo_providerName=NBCUAmericanNinjaWarrior&ads.channelId=99951318"
    xumo_logo = "https://raw.githubusercontent.com/RoqueDJ/iptv-svg/main/1792421696158.png"
    xumo_presente = any(any(linea.strip() == xumo_url for linea in bloque) for bloque in bloques)
    xumo_agregado = 0
    if not xumo_presente:
        posiciones = [
            idx for idx, bloque in enumerate(bloques)
            if bloque[0].startswith("#EXTINF")
            and normalizar(extraer_categoria(bloque[0])) == "competencia"
        ]
        if not posiciones:
            print("  -> AVISO: no existe Competencia en esta M3U de prueba; American Ninja Warrior se omite sin crear categoría.")
        else:
            nuevo = [
                f'#EXTINF:-1 tvg-logo="{xumo_logo}" group-title="Competencia",American Ninja Warrior',
                "#EXTVLCOPT:http-reconnect=true",
                "#EXTVLCOPT:network-caching=5000",
                xumo_url,
            ]
            bloques.insert(posiciones[-1] + 1, nuevo)
            xumo_agregado = 1

    salida = list(prefijo)
    for bloque in bloques:
        salida.extend(bloque)
    print(
        f"Ajustes referencia: Pluto ES Anime retirados={eliminados_pluto_es_anime}; "
        f"Los Pitufos ES retirados={eliminados_pitufos_es}; Avatar movidos={len(avatar)}; "
        f"American Ninja Warrior agregado={xumo_agregado}."
    )
    return salida



def agrupar_alternativas_por_identidad(lineas):
    """Agrupa URLs del mismo canal en la misma categoría y conserva todas las opciones."""
    bloques, prefijo = [], []
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            else:
                bloques[-1]["lineas"].append(lineas[i])
            i += 1
            continue
        inicio = i
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            j += 1
        raw = list(lineas[inicio:j])
        extinf = raw[0]
        url = next((x.strip() for x in raw[1:] if url_es_valida(x.strip())), "")
        display = extraer_nombre(extinf)
        display_base = re.sub(
            r"\s*(?:\[\s*(?:opc(?:i[oó]n)?\.?|option)\s*\d+\s*\]|\(\s*(?:opci[oó]n|option)\s*\d+\s*\))\s*$",
            "", display, flags=re.I,
        ).strip()
        display_base = re.sub(
            r"\s*(?:\[\s*(?:pluto(?:\s*tv)?(?:\s*(?:latam|mx|es|españa))?)\s*\]|\(\s*(?:pluto(?:\s*tv)?(?:\s*(?:latam|mx|es|españa))?)\s*\))\s*$",
            "", display_base, flags=re.I,
        ).strip()
        # HD/SD/FHD/UHD son variantes distintas y no deben fusionarse.
        canonical_base = display_base
        id_match = re.search(r'tvg-id="([^"]*)"', extinf, re.I)
        tvg_name_match = re.search(r'tvg-name="([^"]*)"', extinf, re.I)
        logo_match = re.search(r'tvg-logo="([^"]*)"', extinf, re.I)
        bloques.append({
            "lineas": raw, "url": url,
            "categoria": normalizar(extraer_categoria(extinf)),
            "nombre": normalizar_nombre_canal(canonical_base), "display": display_base,
            "id": id_match.group(1).strip() if id_match else "",
            "tvg_name": tvg_name_match.group(1).strip() if tvg_name_match else "",
            "logo": logo_match.group(1).strip() if logo_match else "",
        })
        i = j

    grupos = defaultdict(list)
    for indice, bloque in enumerate(bloques):
        if bloque["url"] and bloque["nombre"] and bloque["categoria"]:
            grupos[(bloque["categoria"], bloque["nombre"])].append(indice)

    reemplazos, omitidos = {}, set()
    for indices in grupos.values():
        if len(indices) < 2:
            continue
        ids = {bloques[idx]["id"] for idx in indices if bloques[idx]["id"]}
        if len(ids) > 1:
            continue
        grupo = [bloques[idx] for idx in indices]
        base = next((item["display"] for item in grupo if item["display"]), "")
        canonical_id = next((item["id"] for item in grupo if item["id"]), "")
        canonical_tvg = next((item["tvg_name"] for item in grupo if item["tvg_name"]), base)
        normalizados, seen_urls = [], set()
        for item in grupo:
            if item["url"] in seen_urls:
                continue
            seen_urls.add(item["url"])
            raw = list(item["lineas"])
            extinf = raw[0]
            def set_attr(texto, key, value):
                if not value:
                    return texto
                pattern = r'(?<![\w-])' + re.escape(key) + r'="[^"]*"'
                replacement = f'{key}="{value}"'
                if re.search(pattern, texto, re.I):
                    return re.sub(pattern, lambda _: replacement, texto, count=1, flags=re.I)
                comma = texto.find(",")
                return texto[:comma].rstrip() + " " + replacement + texto[comma:] if comma >= 0 else texto
            # No propagar un ID nuevo a una entrada histórica que no lo tenía:
            # el guardia de orden debe poder reconocerla por nombre.
            extinf = set_attr(extinf, "tvg-id", item["id"])
            extinf = set_attr(extinf, "tvg-name", canonical_tvg)
            # Los logos son independientes por URL/opción: nunca copiarlos ni sobrescribirlos.
            current_logo = re.search(r'tvg-logo="([^"]*)"', extinf, re.I)
            legacy_logo = re.search(r'(?<![\w-])logo="([^"]*)"', extinf, re.I)
            if (not current_logo or not current_logo.group(1).strip()) and legacy_logo and legacy_logo.group(1).strip():
                extinf = set_attr(extinf, "tvg-logo", legacy_logo.group(1).strip())
            label = base if not normalizados else f"{base} [Opción {len(normalizados) + 1}]"
            raw[0] = re.sub(r",.*$", "," + label, extinf)
            normalizados.append(raw)
        if len(normalizados) > 1:
            reemplazos[indices[0]] = normalizados
            omitidos.update(indices[1:])

    salida = list(prefijo)
    for indice, bloque in enumerate(bloques):
        if indice in omitidos:
            continue
        if indice in reemplazos:
            for item in reemplazos[indice]:
                salida.extend(item)
        else:
            salida.extend(bloque["lineas"])
    return salida




def extraer_logos_bloqueados_por_url(lineas):
    """Captura logos válidos de la principal por URL exacta; ignora conflictos."""
    candidatos = defaultdict(set)
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            i += 1
            continue
        extinf = lineas[i]
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            j += 1
        url = next((x.strip() for x in lineas[i + 1:j] if url_es_valida(x.strip())), "")
        match = re.search(r'tvg-logo="([^"]*)"', extinf, re.I)
        logo = match.group(1).strip() if match else ""
        if url and url_es_valida(logo):
            candidatos[url].add(logo)
        i = j
    # Si una misma URL ya tiene logos contradictorios, no se congela ninguno.
    return {url: next(iter(logos)) for url, logos in candidatos.items() if len(logos) == 1}


def extraer_logos_bloqueados_por_identidad(lineas):
    """Congela logos por tvg-id o, sin ID, por categoria/nombre unicos; soporta URL rotada."""
    por_id = defaultdict(set)
    por_categoria_nombre = defaultdict(set)
    por_nombre = defaultdict(set)
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            i += 1
            continue
        extinf = lineas[i]
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            j += 1
        url = next((x.strip() for x in lineas[i + 1:j] if url_es_valida(x.strip())), "")
        m_id = re.search(r'tvg-id="([^"]*)"', extinf, re.I)
        m_logo = re.search(r'tvg-logo="([^"]*)"', extinf, re.I)
        m_legacy = re.search(r'(?<![\w-])logo="([^"]*)"', extinf, re.I)
        logo = (m_logo.group(1).strip() if m_logo else "") or (m_legacy.group(1).strip() if m_legacy else "")
        if url and url_es_valida(logo):
            cid = m_id.group(1).strip().lower() if m_id else ""
            categoria = normalizar(extraer_categoria(extinf))
            nombre = normalizar_nombre_canal(extraer_nombre(extinf))
            if cid and cid not in TVG_IDS_INVALIDOS:
                por_id[cid].add(logo)
            if categoria and nombre:
                por_categoria_nombre[(categoria, nombre)].add(logo)
            if nombre:
                por_nombre[nombre].add(logo)
        i = j
    return {
        "id": {k: next(iter(v)) for k, v in por_id.items() if len(v) == 1},
        "categoria_nombre": {k: next(iter(v)) for k, v in por_categoria_nombre.items() if len(v) == 1},
        # Para cambios de categoría sin tvg-id útil, solo protege si el nombre
        # identifica inequívocamente un único logo en la playlist original.
        "nombre": {k: next(iter(v)) for k, v in por_nombre.items() if len(v) == 1},
    }


def restaurar_logos_historicos(lineas, referencia, pluto_por_id=None, pluto_por_nombre=None, logos_por_url_prioritarios=None, logos_bloqueados_por_url=None, nombres_autorizados=None, logos_autorizados_por_nombre=None, logos_bloqueados_por_identidad=None):
    """Restaura logos y protege los logos válidos de la principal por URL exacta."""
    pluto_por_id = pluto_por_id or {}
    logos_bloqueados_por_url = logos_bloqueados_por_url or {}
    logos_bloqueados_por_identidad = logos_bloqueados_por_identidad or {}
    pluto_por_nombre = pluto_por_nombre or {}
    logos_por_url_prioritarios = logos_por_url_prioritarios or {}
    nombres_autorizados = (
        {normalizar_nombre_canal(x) for x in nombres_autorizados}
        if nombres_autorizados is not None else None
    )
    logos_autorizados_por_nombre = {
        normalizar_nombre_canal(nombre): logo
        for nombre, logo in (logos_autorizados_por_nombre or {}).items()
    }

    def bloques(datos):
        resultado = []
        i = 0
        while i < len(datos):
            if not datos[i].startswith("#EXTINF"):
                i += 1
                continue
            j = i + 1
            while j < len(datos) and not datos[j].startswith("#EXTINF"):
                j += 1
            extinf = datos[i]
            url = next((x.strip() for x in datos[i + 1:j] if url_es_valida(x.strip())), "")
            m_id = re.search(r'tvg-id="([^"]*)"', extinf, re.I)
            m_logo = re.search(r'tvg-logo="([^"]*)"', extinf, re.I)
            m_legacy = re.search(r'(?<![\w-])logo="([^"]*)"', extinf, re.I)
            logo = (m_logo.group(1).strip() if m_logo else "") or (
                m_legacy.group(1).strip() if m_legacy else ""
            )
            resultado.append({
                "index": i,
                "url": url,
                "id": m_id.group(1).strip().lower() if m_id else "",
                "category": normalizar(extraer_categoria(extinf)),
                "name": normalizar_nombre_canal(extraer_nombre(extinf)),
                "logo": logo,
            })
            i = j
        return resultado

    def poner_logo(extinf, logo):
        if not logo or not url_es_valida(logo):
            return extinf
        patron = r'(?<![\w-])tvg-logo="[^"]*"'
        reemplazo = f'tvg-logo="{logo}"'
        if re.search(patron, extinf, re.I):
            salida_extinf = re.sub(patron, lambda _: reemplazo, extinf, count=1, flags=re.I)
        else:
            coma = extinf.find(",")
            salida_extinf = (
                extinf[:coma].rstrip() + " " + reemplazo + extinf[coma:]
                if coma >= 0 else extinf
            )
        # Mantener sincronizados los dos atributos que usan los reproductores.
        patron_legacy = r'(?<![\w-])logo="[^"]*"'
        reemplazo_legacy = f'logo="{logo}"'
        if re.search(patron_legacy, salida_extinf, re.I):
            salida_extinf = re.sub(
                patron_legacy, lambda _: reemplazo_legacy,
                salida_extinf, count=1, flags=re.I
            )
        return salida_extinf

    anteriores = bloques(referencia)
    por_id, por_url, por_nombre, por_nombre_global = (
        defaultdict(set), defaultdict(set), defaultdict(set), defaultdict(set)
    )
    pluto_nombre_normalizado = {
        normalizar_nombre_canal(canal.get("nombre") or clave): canal
        for clave, canal in pluto_por_nombre.items()
    }
    for item in anteriores:
        if not item["logo"] or not url_es_valida(item["logo"]):
            continue
        if item["id"]:
            por_id[item["id"]].add(item["logo"])
        if item["url"]:
            por_url[item["url"]].add(item["logo"])
        if item["category"] and item["name"]:
            por_nombre[(item["category"], item["name"])].add(item["logo"])
        if item["name"]:
            por_nombre_global[item["name"]].add(item["logo"])

    restaurados_anteriores = 0
    restaurados_pluto = 0
    protegidos = 0
    pendientes = 0
    salida = list(lineas)
    for item in bloques(salida):
        # En la maestra solo se permite restaurar/cambiar los logos que el
        # usuario autorizó expresamente. El resto queda intocable aunque falte.
        extinf = salida[item["index"]]
        actual = re.search(r'tvg-logo="([^"]*)"', extinf, re.I)
        logo_autorizado = logos_autorizados_por_nombre.get(item["name"], "")
        if logo_autorizado and url_es_valida(logo_autorizado):
            logo_actual = actual.group(1).strip() if actual else ""
            if logo_actual != logo_autorizado:
                salida[item["index"]] = poner_logo(extinf, logo_autorizado)
                protegidos += 1
            continue

        # Canales no autorizados: jamás se les asigna un logo nuevo. Se restaura
        # únicamente el logo que ya tenían en la maestra de entrada, usando
        # identidad estable para soportar renovaciones/cambios de URL.
        if nombres_autorizados is not None and item["name"] not in nombres_autorizados:
            logo_bloqueado = logos_bloqueados_por_url.get(item["url"], "") if item["url"] else ""
            if not logo_bloqueado and item["id"]:
                logo_bloqueado = logos_bloqueados_por_identidad.get("id", {}).get(item["id"], "")
            if not logo_bloqueado and item["category"] and item["name"]:
                logo_bloqueado = logos_bloqueados_por_identidad.get("categoria_nombre", {}).get((item["category"], item["name"]), "")
            if not logo_bloqueado and item["name"]:
                logo_bloqueado = logos_bloqueados_por_identidad.get("nombre", {}).get(item["name"], "")
            logo_actual = actual.group(1).strip() if actual else ""
            if logo_bloqueado and url_es_valida(logo_bloqueado) and logo_actual != logo_bloqueado:
                salida[item["index"]] = poner_logo(extinf, logo_bloqueado)
                protegidos += 1
            continue

        logo_bloqueado = logos_bloqueados_por_url.get(item["url"], "") if item["url"] else ""
        if logo_bloqueado and url_es_valida(logo_bloqueado):
            logo_actual = actual.group(1).strip() if actual else ""
            if logo_actual != logo_bloqueado:
                salida[item["index"]] = poner_logo(extinf, logo_bloqueado)
                protegidos += 1
            continue
        if actual and actual.group(1).strip() and url_es_valida(actual.group(1).strip()):
            continue

        # La playlist anterior tiene prioridad solo con coincidencia exacta de URL.
        logo = logos_por_url_prioritarios.get(item["url"], "") if item["url"] else ""
        legado = re.search(r'(?<![\w-])logo="([^"]*)"', extinf, re.I)
        if not logo:
            logo = legado.group(1).strip() if legado else ""
        if not logo and item["url"] and len(por_url.get(item["url"], set())) == 1:
            logo = next(iter(por_url[item["url"]]))
        if not logo and item["id"] and len(por_id.get(item["id"], set())) == 1:
            logo = next(iter(por_id[item["id"]]))
        if not logo and item["category"] and item["name"]:
            candidatos = por_nombre.get((item["category"], item["name"]), set())
            if len(candidatos) == 1:
                logo = next(iter(candidatos))
        if not logo and item["name"]:
            candidatos = por_nombre_global.get(item["name"], set())
            if len(candidatos) == 1:
                logo = next(iter(candidatos))
        if not logo and item["name"] == "deltatv50hd":
            logo = "https://imgur.com/Z1K1tyl.jpg"
        if logo:
            restaurados_anteriores += 1
        else:
            canal = pluto_por_id.get(item["id"]) if item["id"] else None
            if canal is None and item["name"]:
                canal = pluto_nombre_normalizado.get(item["name"])
            if canal:
                m_logo = re.search(r'tvg-logo="([^"]+)"', canal.get("extinf", ""), re.I)
                if m_logo and url_es_valida(m_logo.group(1).strip()):
                    logo = m_logo.group(1).strip()
                    restaurados_pluto += 1
        if logo:
            salida[item["index"]] = poner_logo(extinf, logo)
        else:
            pendientes += 1

    print(
        "  -> Logos restaurados: "
        f"lista anterior={restaurados_anteriores}; Pluto={restaurados_pluto}; "
        f"sin referencia verificable={pendientes}."
    )
    return salida, {
        "lista_anterior": restaurados_anteriores,
        "pluto": restaurados_pluto,
        "protegidos": protegidos,
        "sin_referencia": pendientes,
    }

def clave_orden_anime(nombre, indice=0):
    """Clave canónica: franquicia alfabética, saga en orden narrativo y opciones juntas."""
    nombre = (nombre or "").strip()
    match = re.search(
        r"\s*(?:\[\s*(?:opci[oó]n|opc)\s*\.?\s*(\d+)\s*\]|"
        r"\(\s*(?:opci[oó]n|opc)\s*\.?\s*(\d+)\s*\))$",
        nombre,
        re.I,
    )
    opcion = int(match.group(1) or match.group(2)) if match else 1
    base = nombre[:match.start()].strip() if match else nombre
    canon = normalizar(base)
    familia, saga, alias = canon, 0, 0

    if canon.startswith("dragon ball"):
        familia = "dragon ball"
        if "pelicul" in canon or "movie" in canon:
            saga = 4
        elif "dragon ball / dragon ball z" in canon:
            saga = 0.5
        elif re.search(r"\bgt\b", canon):
            saga = 3
        elif re.search(r"\bsuper\b", canon):
            saga = 2
        elif re.search(r"\bz\b", canon):
            saga = 1
    elif canon.startswith("naruto") or canon.startswith("boruto"):
        familia = "naruto"
        if "pelicul" in canon or "movie" in canon:
            saga = 3
        elif canon.startswith("boruto"):
            saga = 2
        elif "shippuden" in canon:
            saga = 1
    elif "super campeones" in canon or "captain tsubasa" in canon:
        familia = "super campeones"
        alias = 0 if "super campeones" in canon else 1
    elif "caballeros del zodiaco" in canon or "saint seiya" in canon:
        familia = "caballeros del zodiaco"

    return (familia, saga, alias, opcion, canon, indice)


def ordenar_anime_alfabeticamente(lineas):
    """Ordena Anime por franquicia y saga; mantiene opciones contiguas."""
    prefijo, bloques = [], []
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            else:
                bloques[-1]["lineas"].append(lineas[i])
            i += 1
            continue
        inicio = i
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            j += 1
        raw = list(lineas[inicio:j])
        bloques.append({
            "lineas": raw,
            "anime": normalizar(extraer_categoria(raw[0])) == "anime",
            "clave": clave_orden_anime(extraer_nombre(raw[0]), len(bloques)),
        })
        i = j

    anime = sorted(
        (bloque for bloque in bloques if bloque["anime"]),
        key=lambda bloque: bloque["clave"],
    )
    siguiente = iter(anime)
    salida = list(prefijo)
    for bloque in bloques:
        elegido = next(siguiente) if bloque["anime"] else bloque
        salida.extend(elegido["lineas"])
    return salida

def ordenar_musica(lineas):
    """Ordena Música por bloques MTV -> TotalMusic -> Vevo y conserva el resto."""
    indices = [i for i, line in enumerate(lineas) if line.startswith("#EXTINF")]
    if not indices:
        return list(lineas)

    prefijo = list(lineas[:indices[0]])
    bloques = []
    for position, start in enumerate(indices):
        end = indices[position + 1] if position + 1 < len(indices) else len(lineas)
        bloque = list(lineas[start:end])
        extinf = bloque[0]
        categoria = normalizar(extraer_categoria(extinf))
        nombre = normalizar(extraer_nombre(extinf))
        if categoria == normalizar("Música"):
            if nombre == "mtv" or nombre.startswith("mtv "):
                prioridad = 0
            elif nombre.startswith(("totalmusic", "total music")):
                prioridad = 1
            elif nombre.startswith("vevo"):
                prioridad = 2
            else:
                prioridad = 3
        else:
            prioridad = None
        bloques.append({
            "categoria": categoria,
            "prioridad": prioridad,
            "nombre": nombre,
            "lineas": bloque,
        })

    indices_musica = [
        index for index, bloque in enumerate(bloques)
        if bloque["categoria"] == normalizar("Música")
    ]
    if len(indices_musica) < 2:
        return list(lineas)

    musica = [bloques[index] for index in indices_musica]
    # El sort es estable: conserva el orden original dentro de cada prioridad.
    musica.sort(key=lambda bloque: bloque["prioridad"])

    salida = list(prefijo)
    insertado = False
    for bloque in bloques:
        if bloque["categoria"] == normalizar("Música"):
            if not insertado:
                for item in musica:
                    salida.extend(item["lineas"])
                insertado = True
            continue
        salida.extend(bloque["lineas"])
    return salida


def mover_paises_al_final(lineas):
    """Deja CHILE primero y todas las carpetas-país al final.

    Los países se reconocen por el catálogo maestro y por PAIS_POR_FUENTE,
    así una nueva fuente-país queda protegida sin tener que tocar esta función.
    No reclasifica canales ni altera el orden interno de sus bloques.
    """
    prefijo, bloques = [], []
    categorias_pais = set(PAISES_ORDEN_FINAL)
    categorias_pais.update(normalizar(valor) for valor in CATEGORIAS_PAIS.values())
    categorias_pais.update(
        normalizar(valor)
        for valor in PAIS_POR_FUENTE.values()
        if normalizar(valor) not in {"religiosos", "musica", "latam"}
    )
    # CHILE es una carpeta prioritaria, no una carpeta-país del bloque final.
    categorias_pais.discard("chile")

    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            else:
                bloques[-1]["lineas"].append(lineas[i])
            i += 1
            continue

        inicio = i
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            j += 1
        raw = lineas[inicio:j]
        categoria = normalizar(extraer_categoria(raw[0]))
        es_chile = categoria == "chile"
        es_pais = categoria in categorias_pais or categoria.startswith("el salvador")
        bloques.append({"lineas": raw, "pais": es_pais, "chile": es_chile})
        i = j

    chile = [bloque for bloque in bloques if bloque["chile"]]
    normales = [bloque for bloque in bloques if not bloque["chile"] and not bloque["pais"]]
    paises = [bloque for bloque in bloques if bloque["pais"]]
    paises.sort(key=lambda bloque: indice_orden_pais(extraer_categoria(bloque["lineas"][0])))
    salida = list(prefijo)
    for bloque in chile + normales + paises:
        salida.extend(bloque["lineas"])
    return salida
def ordenar_informativos(lineas):
    """Prioriza los canales informativos acordados y deja las señales regionales al final."""
    prefijo, bloques = [], []
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            else:
                bloques[-1]["lineas"].append(lineas[i])
            i += 1
            continue
        inicio = i
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            j += 1
        raw = lineas[inicio:j]
        categoria = normalizar(extraer_categoria(raw[0]))
        nombre = extraer_nombre(raw[0])
        es_informativo = categoria in {"noticieros", "informativos"}
        bloques.append({
            "lineas": raw,
            "informativo": es_informativo,
            "prioridad": indice_prioridad_informativos(nombre) if es_informativo else None,
            "regional": es_regional_informativos(nombre) if es_informativo else False,
            "orden": len(bloques),
        })
        i = j

    informativos = [bloque for bloque in bloques if bloque["informativo"]]
    if not informativos:
        return list(lineas)
    prioritarios = sorted(
        (bloque for bloque in informativos if bloque["prioridad"] is not None),
        key=lambda bloque: (bloque["prioridad"], bloque["orden"]),
    )
    otros = [
        bloque for bloque in informativos
        if bloque["prioridad"] is None and not bloque["regional"]
    ]
    regionales = [bloque for bloque in informativos if bloque["regional"]]

    # Orden estable de señales regionales conocidas; las demás conservan
    # su orden relativo de origen.
    def prioridad_regional(bloque):
        nombre = normalizar(extraer_nombre(bloque["lineas"][0]))
        if re.match(r"^telesur english\s*\|\s*ve\b", nombre):
            return (0, bloque["orden"])
        if re.match(r"^telemundo noticias (?:california|florida|noreste|texas)\b", nombre):
            return (1, bloque["orden"])
        if re.match(r"^canal 33 tijuana\b", nombre):
            return (2, bloque["orden"])
        if re.match(r"^telesur\s*\|\s*ve\b", nombre):
            return (3, bloque["orden"])
        if re.match(r"^telesur costa rica\b", nombre):
            return (4, bloque["orden"])
        return (5, bloque["orden"])

    regionales.sort(key=prioridad_regional)
    ordenados = iter(prioritarios + otros + regionales)

    salida = list(prefijo)
    for bloque in bloques:
        elegido = next(ordenados) if bloque["informativo"] else bloque
        salida.extend(elegido["lineas"])
    return salida



def reordenar_canales_especiales(lineas):
    """Fija posiciones de CHILE y de WEST/Zoom después de todas las fusiones."""
    prefijo, bloques = [], []
    actual = None
    for linea in lineas:
        if linea.startswith("#EXTINF"):
            if actual is not None:
                bloques.append(actual)
            actual = [linea]
        elif actual is None:
            prefijo.append(linea)
        else:
            actual.append(linea)
    if actual is not None:
        bloques.append(actual)

    def categoria_bloque(bloque):
        return normalizar(extraer_categoria(bloque[0]))

    def clave_bloque(bloque):
        nombre = normalizar(extraer_nombre(bloque[0]))
        nombre = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", nombre)
        return " ".join(nombre.split()).strip()

    # CHILE: Solo TV → Zona Latina → Vía X → TV+.
    zona = [b for b in bloques if categoria_bloque(b) == "chile" and clave_bloque(b).startswith("zona latina")]
    viax = [b for b in bloques if categoria_bloque(b) == "chile" and clave_bloque(b).startswith("via x")]
    tvplus = [b for b in bloques if categoria_bloque(b) == "chile" and re.match(r"^tv\s*\+", clave_bloque(b)) and "pet" not in clave_bloque(b)]
    if zona and viax:
        mover = zona + viax + tvplus
        ids = {id(b) for b in mover}
        restantes = [b for b in bloques if id(b) not in ids]
        anclas = [i for i, b in enumerate(restantes) if categoria_bloque(b) == "chile" and clave_bloque(b).startswith("solo tv")]
        if anclas:
            restantes[anclas[-1] + 1:anclas[-1] + 1] = mover
            bloques = restantes

    # Agrupar base y alternativas en CHILE, Noticieros y Música.
    for categoria_objetivo, prefijo_familia in (("chile", "zona latina"), ("musica", "chocolatefm")):
        def coincide(b):
            key = clave_bloque(b)
            if categoria_bloque(b) != categoria_objetivo:
                return False
            return key.startswith(prefijo_familia) if prefijo_familia != "chocolatefm" else key.replace(" ", "").startswith("chocolatefm")
        familia = [b for b in bloques if coincide(b)]
        if len(familia) > 1:
            ids = {id(b) for b in familia}
            restantes = [b for b in bloques if id(b) not in ids]
            anclas = [i for i, b in enumerate(restantes) if categoria_bloque(b) == categoria_objetivo]
            if anclas:
                base = [b for b in familia if "opcion" not in normalizar(extraer_nombre(b[0]))]
                alternativas = [b for b in familia if "opcion" in normalizar(extraer_nombre(b[0]))]
                restantes[anclas[-1] + 1:anclas[-1] + 1] = base + alternativas
                bloques = restantes

    # Reaplicar el orden de CHILE después de agrupar alternativas de Zona Latina.
    zona = [b for b in bloques if categoria_bloque(b) == "chile" and clave_bloque(b).startswith("zona latina")]
    viax = [b for b in bloques if categoria_bloque(b) == "chile" and clave_bloque(b).startswith("via x")]
    tvplus = [b for b in bloques if categoria_bloque(b) == "chile" and re.match(r"^tv\s*\+", clave_bloque(b)) and "pet" not in clave_bloque(b)]
    if zona and viax:
        mover = zona + viax + tvplus
        ids = {id(b) for b in mover}
        restantes = [b for b in bloques if id(b) not in ids]
        anclas = [i for i, b in enumerate(restantes) if categoria_bloque(b) == "chile" and clave_bloque(b).startswith("solo tv")]
        if anclas:
            restantes[anclas[-1] + 1:anclas[-1] + 1] = mover
            bloques = restantes

    # Pauta TV es prioridad nacional: agrupar sus alternativas sin enviarlas
    # detrás de las señales regionales.
    pauta = [b for b in bloques if categoria_bloque(b) == "noticieros" and clave_bloque(b).startswith("pauta")]
    if len(pauta) > 1:
        ids = {id(b) for b in pauta}
        indices = [i for i, b in enumerate(bloques) if id(b) in ids]
        primera = min(indices)
        base = [b for b in pauta if "opcion" not in normalizar(extraer_nombre(b[0]))]
        alternativas = [b for b in pauta if "opcion" in normalizar(extraer_nombre(b[0]))]
        restantes = [b for b in bloques if id(b) not in ids]
        restantes[primera:primera] = base + alternativas
        bloques = restantes

    salida = list(prefijo)
    for bloque in bloques:
        salida.extend(bloque)

    # Aplicar la misma regla antes de la validación inicial y al final del
    # orquestador: WEST 1080p y WEST TV deben preceder a toda la familia Zoom.
    # Cine Western no se considera una señal WEST.
    salida, _ = ordenar_zoom_despues_de_west(salida)
    return salida


def extraer_nombre(linea):
    """Obtiene el nombre del canal desde una línea EXTINF normalizada."""
    linea = normalizar_extinf_linea(linea)
    return linea.split(",", 1)[1].strip() if "," in linea else ""


def parsear_m3u(texto):
    """Parsea entradas M3U y conserva directivas asociadas a cada canal."""
    resultado = []
    actual = None
    for linea in str(texto or "").splitlines():
        linea = linea.strip()
        if not linea:
            continue
        if linea.upper().startswith("#EXTINF"):
            if actual and actual.get("url"):
                resultado.append(actual)
            linea = normalizar_extinf_linea(linea)
            actual = {
                "extinf": linea,
                "nombre": extraer_nombre(linea),
                "categoria": extraer_categoria(linea),
                "extras": [],
            }
        elif linea.startswith("#") and actual:
            actual["extras"].append(linea)
        elif not linea.startswith("#") and url_es_valida(linea) and actual:
            actual["url"] = linea
            resultado.append(actual)
            actual = None
    return resultado


def main():
    print("=" * 72)
    print("        ALIMENTADOR / COMPLEMENTADOR DE LA PRINCIPAL")
    print("=" * 72)

    if not PRINCIPAL.exists():
        print(f"ERROR: no existe: {PRINCIPAL}")
        raise SystemExit(1)

    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0"})

    lineas = PRINCIPAL.read_text(
        encoding="utf-8",
        errors="replace",
    ).splitlines()
    # Reparación temprana: recuperar cualquier entrada protegida que una
    # ejecución anterior haya dejado en Reality, país u otra carpeta.
    lineas, competencia_reparados_inicio = forzar_categoria_competencia_protegida(lineas)
    if competencia_reparados_inicio:
        print(
            "[BLINDAJE COMPETENCIA] "
            f"{competencia_reparados_inicio} entradas corregidas al iniciar."
        )
    lineas_iniciales = list(lineas)

    total_inicial = sum(1 for x in lineas if x.startswith("#EXTINF"))

    bloques_no_pluto_iniciales = extraer_bloques_no_pluto_por_url(lineas)

    # 1) Pluto: sustituir automáticamente cualquier enlace de terceros
    # por nuestra URL vigente. Solo se elimina un Pluto tercero cuando no
    # existe reemplazo propio; los canales no-Pluto no se tocan.
    lineas, pluto_reemplazo = reemplazar_pluto_tercero_por_propio(
        lineas,
        session,
    )
    pluto_errores = pluto_reemplazo.get("errores_catalogo", 0)

    # 2) Pluto: sincronizar las carpetas de los canales que YA estaban
    # en la principal con la categoría declarada por nuestras fuentes.
    # Solo cambia group-title; no elimina ni cambia URLs.
    (
        lineas,
        pluto_reubicados,
        pluto_reubicados_errores,
        pluto_reubicados_por_categoria,
    ) = reclasificar_pluto_existente(lineas, session)

    # 3) Pluto: las fuentes permitidas son LATAM, ES, MX y Competencia curada.
    # No se consulta ninguna playlist regional Pluto eliminada.
    pluto_brasil_movidos = 0
    pluto_brasil_errores = 0

    # 4) Pluto: una sola entrada por channel ID en toda la principal.
    # Conserva la primera aparición y elimina copias regionales del mismo
    # canal, aunque tengan URLs Pluto distintas.
    lineas, pluto_duplicados_existentes = deduplicar_pluto_existente(lineas)

    # 5) Pluto: Retro/Paranormal usan LATAM; Competencia usa LATAM + fuente curada global.
    (
        lineas,
        pluto_canonicos_eliminados,
        pluto_canonicos_movidos,
    ) = limpiar_pluto_categorias_canonicas(
        lineas,
        session,
        identidades_protegidas={
            identidad_pluto(canal.get("extinf", ""), canal.get("url", ""))
            for canal in parsear_m3u("\n".join(lineas))
            if es_url_pluto(canal.get("url", ""))
        },
    )

    # 6) Limpieza de TOTAL, OTROS y categoría vacía.
    lineas, limpieza = limpiar_total_otros_y_sin_nombre(lineas)

    categorias = categorias_de_lineas(lineas)
    categorias_iniciales_normalizadas = {normalizar(x) for x in categorias}
    urls_globales = mapa_urls_principal(lineas)

    # Pluto sí se deduplica por identidad/channel ID entre nuestras fuentes:
    # LATAM tiene prioridad; ES y MX solo complementan IDs que aún no existen.
    # Para fuentes normales, agregar_bloque() evita repetir la URL exacta.
    pluto_ids_canonicos = obtener_ids_pluto_canonicos(session)

    ids_pluto_fuentes = set()
    aliases_pluto_fuentes = defaultdict(set)
    urls_pluto_fuentes_por_id = defaultdict(set)
    canales_pluto_fuentes_por_id = defaultdict(list)
    urls_pluto_fuentes = set()

    bloques_nuevos = []
    agregados_normales = 0
    agregados_pluto = 0
    omitidos_duplicados = 0
    errores = pluto_errores

    # --------------------------------------------------------
    # FUENTES COLABORADORAS
    # --------------------------------------------------------
    referencias_canales_logo = []
    for i, fuente in enumerate(FUENTES, 1):
        print(f"\n[FUENTE {i}/{len(FUENTES)}] {fuente}")
        try:
            r = obtener_respuesta_fuente(session, fuente, timeout=30)
            canales = parsear_m3u(r.text)
            referencias_canales_logo.extend(canales)
            if fuente_es_iptvsv := es_fuente_iptvsv(fuente):
                # Primero sincronizar group-title de las URLs que ya existen.
                # Validar antes de esta reconciliación bloqueaba toda la fuente
                # precisamente cuando IPTV-SV traía una categoría actualizada.
                lineas, iptvsv_reclasificados, iptvsv_conflictos = reclasificar_iptvsv_existente(
                    lineas,
                    canales,
                    categorias,
                )
                if iptvsv_reclasificados:
                    print(f"  -> IPTVSV URLs existentes reclasificadas: {iptvsv_reclasificados}")
                if iptvsv_conflictos:
                    print(f"  -> IPTVSV conflictos de categoría por URL: {iptvsv_conflictos}")
                iptvsv_auditoria = validar_integridad_iptvsv(
                    lineas,
                    canales,
                    categorias,
                )
                print(
                    "  -> IPTVSV integridad: "
                    f"{iptvsv_auditoria['urls_fuente']} URLs fuente, "
                    f"{iptvsv_auditoria['conflictos_fuente']} conflictos de URL, "
                    f"{iptvsv_auditoria['errores_categoria']} categorías incorrectas."
                )
            pais_fuente = next(
                (pais for clave, pais in PAIS_POR_FUENTE.items()
                 if clave.lower() in fuente.lower()),
                None,
            )
            nuevos = 0
            omitidos_regla_especial = 0
            canales_destinados = []
            for canal in canales:
                if canal_excluido_pluto_es(fuente, canal):
                    omitidos_regla_especial += 1
                    continue
                if fuente_es_iptvsv:
                    destino = determinar_destino_iptvsv(
                        canal.get("categoria", ""),
                        canal.get("nombre", ""),
                        categorias,
                    )
                    if destino is None:
                        omitidos_regla_especial += 1
                        continue
                else:
                    destino = determinar_destino(
                        canal.get("categoria", ""),
                        canal.get("nombre", ""),
                        pais_fuente,
                        categorias,
                    )

                if not destino and normalizar(canal.get("categoria", "")) in {"total", "otros"}:
                    destino = destino_especial_total_otros(
                        canal.get("nombre", ""),
                        canal.get("categoria", ""),
                        categorias,
                    )
                if not destino or normalizar(destino) in {"total", "otros"}:
                    continue
                canales_destinados.append((canal, destino))

            lineas, sincronizacion = sincronizar_enlaces_existentes(lineas, canales_destinados)
            urls_globales = mapa_urls_principal(lineas)
            # Las fuentes previas del mismo ciclo aún pueden tener bloques
            # pendientes de insertar; no perder sus URLs al recalcular el mapa.
            urls_globales.update(
                item["bloque"][-1].strip()
                for item in bloques_nuevos
                if item.get("bloque") and url_es_valida(item["bloque"][-1].strip())
            )
            if any(sincronizacion.values()):
                print(
                    "  -> sincronización de canales existentes: "
                    f"{sincronizacion['urls_actualizadas']} URLs, "
                    f"{sincronizacion['nombres_actualizados']} nombres, "
                    f"{sincronizacion['categorias_actualizadas']} categorías."
                )

            for canal, destino in canales_destinados:
                if agregar_bloque(canal, destino, urls_globales, bloques_nuevos):
                    agregados_normales += 1
                    nuevos += 1
                else:
                    omitidos_duplicados += 1
            print(f"  -> nuevos: {nuevos}")
            if fuente_es_iptvsv and omitidos_regla_especial:
                print(f"  -> IPTVSV omitidos por regla especial (país genérico): {omitidos_regla_especial}")
        except Exception as e:
            errores += 1
            print(f"  -> ERROR: {e}")

    # --------------------------------------------------------
    # FUENTE COMPLEMENTARIA DE UN SOLO CANAL: FEAR FACTOR (no importar el resto del catálogo).
    if FUENTE_FEAR_FACTOR:
        print(f"\n[CANAL ÚNICO] Fear Factor <- {FUENTE_FEAR_FACTOR}")
        try:
            respuesta = session.get(FUENTE_FEAR_FACTOR, timeout=30)
            respuesta.raise_for_status()
            canal = seleccionar_canal_fear_factor(parsear_m3u(respuesta.text))
            if canal:
                referencias_canales_logo.append(canal)
            if not canal:
                raise RuntimeError("No existe bloque reproducible con nombre exacto Fear Factor.")
            logo = re.search(r'tvg-logo="([^"]+)"', canal.get("extinf", ""), re.I)
            if not logo or not url_es_valida(logo.group(1)):
                raise RuntimeError("Fear Factor no trae logo HTTP(S) válido.")
            destino = buscar_categoria_existente("Competencia", categorias)
            if not destino:
                raise RuntimeError("La categoría Competencia no existe; no se crean categorías nuevas.")
            url_fear = canal["url"].strip()
            logo_fear = logo.group(1).strip()
            existente = False
            for indice_url, linea_url in enumerate(lineas):
                if linea_url.strip() != url_fear:
                    continue
                indice_extinf = indice_url - 1
                while indice_extinf >= 0 and not lineas[indice_extinf].startswith("#EXTINF"):
                    indice_extinf -= 1
                if indice_extinf < 0:
                    continue
                extinf = lineas[indice_extinf]
                logo_existente = re.search(r'tvg-logo="([^"]*)"', extinf, re.I)
                if not logo_existente:
                    logo_existente = re.search(r'(?<![\w-])logo="([^"]*)"', extinf, re.I)
                # Fear Factor conserva cualquier logo que ya tenga la maestra.
                # La fuente solo completa el atributo cuando realmente falta.
                if not logo_existente or not url_es_valida(logo_existente.group(1)):
                    coma = extinf.find(",")
                    extinf = (
                        extinf[:coma].rstrip() + " tvg-logo=\"" + logo_fear + "\"" + extinf[coma:]
                        if coma >= 0 else extinf
                    )
                extinf = reemplazar_categoria(extinf, destino)
                if "," in extinf:
                    extinf = extinf.rsplit(",", 1)[0] + ",Fear Factor"
                lineas[indice_extinf] = extinf
                existente = True
            if existente:
                print("  -> Fear Factor existente actualizado: Competencia + logo oficial de la fuente.")
            else:
                urls = mapa_urls_principal(lineas)
                urls.update(item["bloque"][-1].strip() for item in bloques_nuevos
                            if item.get("bloque") and url_es_valida(item["bloque"][-1].strip()))
                if agregar_bloque(canal, destino, urls, bloques_nuevos):
                    agregados_normales += 1
                    print("  -> Fear Factor agregado a Competencia con URL y logo fuente.")
                else:
                    print("  -> Fear Factor omitido: URL ya presente en un bloque pendiente.")
        except Exception as error_fear:
            errores += 1
            print(f"  -> ERROR Fear Factor: {error_fear}")
    # --------------------------------------------------------

    # PLUTO: proceso independiente.
    # --------------------------------------------------------
    print("\n" + "=" * 72)
    print("PLUTO — SOLO FUENTES PROPIAS")
    print("=" * 72)

    fuentes_pluto_importacion = ordenar_fuentes_pluto()
    for i, fuente in enumerate(fuentes_pluto_importacion, 1):
        print(f"\n[PLUTO {i}/{len(fuentes_pluto_importacion)}] {fuente}")
        try:
            r = session.get(fuente, timeout=30)
            r.raise_for_status()
            canales = parsear_m3u(r.text)
            referencias_canales_logo.extend(canales)
            nuevos = 0
            sin_categoria = 0

            for canal in canales:
                # Pluto ES no debe reinsertar Anime ni la variante regional
                # no funcional de Los Pitufos, ni siquiera en la reparación final.
                if canal_excluido_pluto_es(fuente, canal):
                    continue

                destino = determinar_destino_pluto(
                    canal.get("categoria", ""),
                    canal.get("nombre", ""),
                    categorias,
                )

                if not destino:
                    # No crear carpetas genéricas Pluto TV ni categorías vacías.
                    sin_categoria += 1
                    continue

                url_pluto_fuente = canal.get("url", "").strip()
                if url_pluto_fuente:
                    urls_pluto_fuentes.add(url_pluto_fuente)

                identidad = identidad_pluto(canal.get("extinf", ""), url_pluto_fuente)
                if identidad:
                    urls_pluto_fuentes_por_id[identidad].add(canal.get("url", "").strip())
                    canales_pluto_fuentes_por_id[identidad].append(canal)

                            # Pluto se deduplica por channel ID global: LATAM gana y
                # ES/MX solo aportan IDs todavía ausentes.
                if (
                    identidad
                    and normalizar(destino) in PLUTO_CATEGORIAS_CANONICAS
                    and pluto_ids_canonicos
                    and identidad not in pluto_ids_canonicos
                ):
                    omitidos_duplicados += 1
                    continue

                if debe_omitir_identidad_pluto(fuente, identidad, ids_pluto_fuentes):
                    omitidos_duplicados += 1
                    continue

                # Solo los IDs que realmente aceptamos entran en la cobertura
                # obligatoria. Copias regionales/JWT del mismo ID no se exigen.
                if identidad:
                    ids_pluto_fuentes.add(identidad)
                    aliases_pluto_fuentes[identidad].update(
                        identidades_pluto(canal.get("extinf", ""), url_pluto_fuente)
                    )

                if agregar_bloque(canal, destino, urls_globales, bloques_nuevos):
                    agregados_pluto += 1
                    nuevos += 1
                else:
                    omitidos_duplicados += 1

            print(f"  -> nuevos: {nuevos}")
            if sin_categoria:
                print(f"  -> sin categoría: {sin_categoria}")
        except Exception as e:
            errores += 1
            print(f"  -> ERROR: {e}")

    # 6) Insertar primero los canales nuevos dentro de sus carpetas existentes.
    # Regla estricta: las fuentes nunca crean categorías nuevas.
    lineas = insertar_bloques(lineas, bloques_nuevos)

    # Reaplicar categorías después de insertar las fuentes propias: así la
    # fuente curada puede mover a Competencia canales que ya existían en ES.
    (
        lineas,
        pluto_reubicados_post_import,
        pluto_reubicados_post_import_errores,
        pluto_reubicados_post_import_por_categoria,
    ) = reclasificar_pluto_existente(lineas, session)
    pluto_reubicados += pluto_reubicados_post_import
    pluto_reubicados_errores += pluto_reubicados_post_import_errores

    # 7) Consolidar Pluto sin perder alternativas; la renovación anterior
    # ya aplicó prioridad LATAM > ES > MX.
    lineas, pluto_prioridad_eliminados = deduplicar_pluto_por_prioridad(
        lineas,
        canales_pluto_fuentes_por_id,
    )

    # 8) Consolidar físicamente SOLO Pluto. Esto elimina bloques Pluto
    # intercalados entre categorías ajenas sin mover ningún bloque no-Pluto.
    (
        lineas,
        pluto_movidos_fisicamente,
        pluto_movidos_fisicamente_por_categoria,
    ) = reubicar_bloques_pluto_sin_reordenar_principal(lineas)

    # 9) Limpieza de seguridad: nunca conservar EXTINF sin URL.
    lineas, extinf_huerfanos_eliminados = limpiar_extinf_huerfanos(lineas)

    # 10) Auditoría/normalización FINAL: consolida las carpetas y aplica
    # exclusivamente el orden maestro ACTUAL. La lista antigua no se usa
    # para volver a imponer un orden histórico.
    lineas, cambios_orden = ordenar_y_normalizar_carpetas(lineas)

    # 11) Auditoría final: exact-URL dedupe y limpieza de carpetas especiales.
    (
        lineas,
        duplicados_limpieza_final,
        movimientos_especiales,
    ) = limpiar_duplicados_globales_y_carpetas_especiales(lineas)

    # La limpieza puede vaciar bloques o mover canales, por lo que se vuelve
    # a aplicar el orden maestro una sola vez, sin tocar el orden interno.
    lineas, cambios_orden_final = ordenar_y_normalizar_carpetas(lineas)
    for clave, valor in cambios_orden_final.items():
        if isinstance(valor, int):
            cambios_orden[clave] = cambios_orden.get(clave, 0) + valor

    orden_carpetas = cambios_orden

    # 12) Validación final de URLs duplicadas globales.
    vistos = set()
    duplicados_finales = 0
    for linea in lineas:
        u = linea.strip()
        if url_es_valida(u):
            if u in vistos:
                duplicados_finales += 1
            vistos.add(u)

    # Consolidar de nuevo las categorías después de los ajustes previos.
    # La restauración de canales no-Pluto se ejecuta más abajo, al final.
    lineas, cambios_orden_post_restauracion = ordenar_y_normalizar_carpetas(lineas)
    if cambios_orden_post_restauracion:
        print("Orden final tras autorreparación aplicado.")

    # 14) Consolidación física definitiva: una sola sección por categoría.
    lineas, categorias_fisicas = consolidar_bloques_por_categoria(lineas)
    print(f"Consolidación física final: {categorias_fisicas} categorías.")

    # 15) VALIDACIÓN BLOQUEANTE ANTES DE ESCRIBIR LA PRINCIPAL.
    # Si falla, el workflow se detiene y NO publica una lista incompleta.
    categorias_finales = []
    bloques_finales = []
    categoria_actual = None
    for linea_final in lineas:
        if not linea_final.startswith("#EXTINF"):
            continue
        cat_final = extraer_categoria(linea_final)
        if cat_final != categoria_actual:
            bloques_finales.append(cat_final)
            categoria_actual = cat_final
        categorias_finales.append(normalizar(cat_final))

    prohibidas = {"pluto tv", "total", "otros"}
    categorias_finales_normalizadas = {normalizar(x) for x in categorias_finales}
    alias_permitidos = {
        "el salvador": "el salvador - tcs",
        "documentales y cultura": "documentales",
    }
    categorias_nuevas = {
        cat for cat in categorias_finales_normalizadas
        if cat not in categorias_iniciales_normalizadas
        and alias_permitidos.get(cat) not in categorias_iniciales_normalizadas
        and cat != normalizar("el salvador")
    }
    if categorias_nuevas:
        raise RuntimeError(
            "VALIDACION DE CATEGORIAS FALLIDA: se crearon carpetas nuevas: "
            + ", ".join(sorted(categorias_nuevas))
        )
    presentes_prohibidas = sorted(set(categorias_finales) & prohibidas)
    if presentes_prohibidas:
        raise RuntimeError(
            "VALIDACION DE CARPETAS FALLIDA: siguen presentes "
            + ", ".join(presentes_prohibidas)
        )

    repetidas_bloques = [
        cat for cat in set(bloques_finales)
        if bloques_finales.count(cat) > 1
    ]
    if repetidas_bloques:
        raise RuntimeError(
            "VALIDACION DE BLOQUES FALLIDA: categorías físicas repetidas: "
            + ", ".join(sorted(repetidas_bloques))
        )

    if not lineas or not any(x.startswith("#EXTINF") for x in lineas):
        raise RuntimeError("VALIDACION FALLIDA: la principal quedó sin canales.")

    # Validar después del reordenamiento editorial final: antes se validaba
    # el orden previo y el propio script reordenaba WEST/Zoom recién después.
    lineas = reordenar_canales_especiales(lineas)
    lineas, orden_entretenimiento_stats = ordenar_entretenimiento(lineas)
    print("[EDITORIAL] Entretenimiento restaurado:", orden_entretenimiento_stats)

    # Al mover Pluto TV Motor a Deportes, la categoría puede aparecer antes
    # por la posición de la fuente importada. Reaplicar el orden global de
    # carpetas sin alterar el orden interno de los canales.
    try:
        from scripts.blindajes_principal import ordenar_categorias_definitivo
    except ImportError:
        from blindajes_principal import ordenar_categorias_definitivo
    lineas = ordenar_categorias_definitivo(lineas)

    texto_final = "\n".join(lineas)
    errores_estructura = validate_groups(extract_groups(texto_final)) + validate_special_placements(texto_final)
    if errores_estructura:
        raise RuntimeError("La lista no supera la validación editorial: " + " | ".join(errores_estructura))
    if not texto_final.endswith("\n"):
        texto_final += "\n"

    total_final = sum(1 for x in lineas if x.startswith("#EXTINF"))

    # 17) BLOQUEO DE SEGURIDAD: ninguna señal Pluto presente en las fuentes propias
    # puede desaparecer silenciosamente por una deduplicación por ID.
    ids_pluto_finales = set()
    for i_final, linea_final in enumerate(lineas):
        if linea_final.startswith("#EXTINF"):
            j_final = i_final + 1
            while j_final < len(lineas) and lineas[j_final].startswith("#"):
                j_final += 1
            if j_final < len(lineas) and url_es_valida(lineas[j_final].strip()):
                identidad_final = identidad_pluto(linea_final, lineas[j_final].strip())
                if identidad_final:
                    ids_pluto_finales.add(identidad_final)

    urls_finales = {
        linea_final.strip()
        for linea_final in lineas
        if url_es_valida(linea_final.strip())
    }

    # AUTORREPARACIÓN PLUTO: si una identidad fuente desapareció durante
    # alguna limpieza posterior, reinsertar una representación válida de la
    # misma fuente antes de declarar la principal incompleta.
    ids_pluto_finales_pre = set()
    for i_pre, linea_pre in enumerate(lineas):
        if linea_pre.startswith("#EXTINF"):
            j_pre = i_pre + 1
            while j_pre < len(lineas) and lineas[j_pre].startswith("#"):
                j_pre += 1
            if j_pre < len(lineas) and url_es_valida(lineas[j_pre].strip()):
                identidad_pre = identidad_pluto(linea_pre, lineas[j_pre].strip())
                if identidad_pre:
                    ids_pluto_finales_pre.add(identidad_pre)

    reparados_pluto = 0
    for identidad, canales_fuente in canales_pluto_fuentes_por_id.items():
        if identidad in ids_pluto_finales_pre:
            continue
        canal_fuente = next(
            (c for c in canales_fuente if c.get("url", "").strip() not in urls_finales),
            None,
        )
        if not canal_fuente:
            continue
        destino_fuente = determinar_destino_pluto(
            canal_fuente.get("categoria", ""),
            canal_fuente.get("nombre", ""),
            categorias_de_lineas(lineas),
        )
        if not destino_fuente:
            continue
        extinf_reparado = reemplazar_categoria(
            canal_fuente.get("extinf", ""),
            destino_fuente,
        )
        bloque_reparado = [extinf_reparado]
        bloque_reparado.extend(canal_fuente.get("extras", []))
        bloque_reparado.append(canal_fuente.get("url", "").strip())
        lineas.extend(bloque_reparado)
        urls_finales.add(canal_fuente.get("url", "").strip())
        reparados_pluto += 1

    if reparados_pluto:
        lineas, _ = deduplicar_pluto_existente(lineas)
        lineas, _ = ordenar_y_normalizar_carpetas(lineas)
        urls_finales = {
            linea_final.strip()
            for linea_final in lineas
            if url_es_valida(linea_final.strip())
        }

    # Repetir validación física después del autorreparo.
    categorias_finales_post = []
    bloques_finales_post = []
    categoria_actual_post = None
    for linea_post in lineas:
        if not linea_post.startswith("#EXTINF"):
            continue
        cat_post = extraer_categoria(linea_post)
        if cat_post != categoria_actual_post:
            bloques_finales_post.append(cat_post)
            categoria_actual_post = cat_post
        categorias_finales_post.append(normalizar(cat_post))

    repetidas_post = [
        cat for cat in set(bloques_finales_post)
        if bloques_finales_post.count(cat) > 1
    ]
    if repetidas_post:
        raise RuntimeError(
            "VALIDACION FINAL DE BLOQUES FALLIDA: categorías físicas repetidas: "
            + ", ".join(sorted(repetidas_post))
        )

    # Integrar Pluto MX externo después de las limpiezas para conservar alternativas.
    lineas, pluto_mx_auditoria = integrar_pluto_mx(lineas, session)
    print(
        "Pluto MX externo: "
        f"{pluto_mx_auditoria['agregadas']} agregadas; "
        f"{pluto_mx_auditoria['bases_nuevas']} bases nuevas; "
        f"{pluto_mx_auditoria['sin_coincidencia']} sin coincidencia."
    )

    # La identidad de Pluto ES es obligatoria para esta limpieza. Si no se puede
    # verificar el catálogo, se aborta antes de escribir la lista principal.
    ids_pluto_es_anime = cargar_ids_pluto_es_anime(session)

    # Las reglas de referencia se aplican después de restaurar
    # los canales existentes, para que ninguna reconciliación posterior los deshaga.

    # Restaurar al FINAL de todas las limpiezas y ajustes. Antes se hacía
    # demasiado pronto: las correcciones de referencia y otras normalizaciones
    # posteriores podían volver a retirar los canales recién recuperados.
    # Las categorías eliminadas explícitamente se excluyen dentro del restaurador.
    lineas, no_pluto_restaurados = restaurar_no_pluto_existente(
        lineas,
        bloques_no_pluto_iniciales,
    )
    if no_pluto_restaurados:
        print(f"Autorreparación final: {no_pluto_restaurados} canales no-Pluto restaurados.")

    # Restaurar primero el orden de los canales que ya estaban publicados.
    # Los nuevos se anexan; las carpetas especiales y Pluto conservan sus reglas.
    ids_pluto_orden_protegidos = (
        set(ids_pluto_fuentes)
        | set(pluto_ids_canonicos)
        | obtener_ids_pluto_existentes(lineas_iniciales)
    )
    lineas = restaurar_orden_original_por_categoria(
        lineas,
        lineas_iniciales,
        categorias_reordenables={"Entretenimiento"},
        ids_pluto=ids_pluto_orden_protegidos,
    )

    # Aplicar al FINAL las reglas solicitadas: la restauración histórica puede
    # volver a colocar canales infantiles en su categoría/posición anterior.
    lineas = aplicar_ajustes_referencia(lineas, ids_pluto_es_anime)

    lineas = agrupar_alternativas_por_identidad(lineas)
    total_final = sum(1 for x in lineas if x.startswith("#EXTINF"))

    # ÚLTIMA barrera Pluto: las correcciones posteriores pueden retirar una
    # entrada ya reparada. Restaurar después de TODAS las transformaciones.
    aliases_pluto_salida = set()
    for i_final, extinf_final in enumerate(lineas):
        if not extinf_final.startswith("#EXTINF"):
            continue
        j_final = i_final + 1
        while j_final < len(lineas) and lineas[j_final].startswith("#"):
            j_final += 1
        if j_final < len(lineas) and url_es_valida(lineas[j_final].strip()):
            aliases_pluto_salida.update(
                identidades_pluto(extinf_final, lineas[j_final].strip())
            )

    pluto_reinsertados_finales = []
    for identidad in sorted(ids_pluto_fuentes):
        aliases_fuente = aliases_pluto_fuentes.get(identidad, {identidad})
        if aliases_fuente & aliases_pluto_salida:
            continue
        candidatos = canales_pluto_fuentes_por_id.get(identidad, [])
        canal_fuente = next(
            (c for c in candidatos if (c.get("url") or "").strip()),
            None,
        )
        if not canal_fuente:
            raise RuntimeError(
                f"PLUTO BLOQUEADO: no existe bloque fuente para restaurar {identidad}."
            )
        destino = determinar_destino_pluto(
            canal_fuente.get("categoria", ""),
            canal_fuente.get("nombre", ""),
            categorias_de_lineas(lineas),
        )
        if not destino:
            raise RuntimeError(
                f"PLUTO BLOQUEADO: {identidad} no tiene una categoría existente válida "
                f"(fuente: {canal_fuente.get('categoria', '')!r})."
            )
        pluto_reinsertados_finales.append({
            "categoria": destino,
            "bloque": construir_bloque(canal_fuente, destino),
        })
        aliases_pluto_salida.update(identidades_pluto(
            canal_fuente.get("extinf", ""),
            canal_fuente.get("url", ""),
        ))

    if pluto_reinsertados_finales:
        # Insertar después del ÚLTIMO bloque completo de cada categoría.
        # encontrar_rango_categoria devuelve índices EXTINF; insertar justo
        # después de ese índice partiría el bloque anterior y corrompería la M3U.
        posiciones_por_categoria = {}
        i_pos = 0
        while i_pos < len(lineas):
            if not lineas[i_pos].startswith("#EXTINF"):
                i_pos += 1
                continue
            j_pos = i_pos + 1
            while j_pos < len(lineas) and lineas[j_pos].startswith("#") and not lineas[j_pos].startswith("#EXTINF"):
                j_pos += 1
            if j_pos < len(lineas) and url_es_valida(lineas[j_pos].strip()):
                clave_categoria = normalizar(extraer_categoria(lineas[i_pos]))
                posiciones_por_categoria[clave_categoria] = j_pos + 1
                i_pos = j_pos + 1
            else:
                i_pos = j_pos

        agrupados_pluto = defaultdict(list)
        for item in pluto_reinsertados_finales:
            agrupados_pluto.setdefault(normalizar(item["categoria"]), []).append(item["bloque"])

        inserciones = []
        for clave_categoria, bloques_categoria in agrupados_pluto.items():
            posicion = posiciones_por_categoria.get(clave_categoria)
            if posicion is None:
                raise RuntimeError(
                    f"PLUTO BLOQUEADO: no se encontró el cierre de la categoría {clave_categoria!r}."
                )
            bloque_conjunto = []
            for bloque in bloques_categoria:
                bloque_conjunto.extend(bloque)
            inserciones.append((posicion, bloque_conjunto))

        for posicion, contenido_insertar in sorted(inserciones, reverse=True):
            lineas[posicion:posicion] = contenido_insertar

        print(
            "Autorreparación Pluto final: "
            f"{len(pluto_reinsertados_finales)} canales reinsertados tras la última normalización."
        )

    # Consolidar alternativas ANTES de la restauración definitiva.
    # El agrupador conserva la primera aparición del bloque y podía adelantar
    # una identidad reasignada después de haber restaurado el orden histórico.
    lineas = agrupar_alternativas_por_identidad(lineas)

    # La última operación estructural debe ser restaurar el orden histórico:
    # así ninguna consolidación posterior puede mover un canal existente.
    lineas = restaurar_orden_original_por_categoria(
        lineas,
        lineas_iniciales,
        categorias_reordenables={
            "Entretenimiento",
            "Infantiles",
        },
        ids_pluto=ids_pluto_orden_protegidos,
    )
    lineas = blindar_categoria_general(lineas)

    # Restauración final de Pluto MX: la restauración histórica puede retirar
    # una URL externa aunque la alternativa se hubiera agregado antes.
    # La integración es idempotente (omite URLs ya presentes) y se ejecuta
    # después de la última restauración estructural.
    lineas, pluto_mx_final = integrar_pluto_mx(lineas, session)
    print(
        "Blindaje final Pluto MX: "
        f"{pluto_mx_final['agregadas']} alternativas recuperadas; "
        f"{pluto_mx_final['sin_coincidencia']} sin coincidencia."
    )

    # Prioridad informativa explícita: canales nacionales primero y señales
    # regionales al final, sin cambiar el orden de las demás categorías.
    lineas = ordenar_informativos(lineas)

    # Las variantes no-Pluto pueden compartir tvg-id con una URL Pluto.
    # Añadir los IDs observados en la salida final al conjunto protegido para
    # que una alternativa regional no se confunda con un canal normal reordenado.
    ids_pluto_orden_protegidos.update(obtener_ids_pluto_existentes(lineas))

    # Aplicar las directivas de reconexión a la representación final.
    lineas, reconexiones_agregadas = aplicar_reconexion_por_canal(lineas)
    # Reutilizar también los logos verificados que llegan en las fuentes Pluto propias.
    # Solo se aceptan identidades/nombres con un único logo candidato, para no cruzar marcas.
    logos_pluto_por_id = defaultdict(set)
    logos_pluto_por_nombre = defaultdict(set)
    canal_pluto_por_id = {}
    canal_pluto_por_nombre = {}
    for candidatos in canales_pluto_fuentes_por_id.values():
        for canal_pluto in candidatos:
            extinf_pluto = canal_pluto.get("extinf", "")
            match_id = re.search(r'tvg-id="([^"]+)"', extinf_pluto, re.I)
            match_logo = re.search(r'tvg-logo="([^"]+)"', extinf_pluto, re.I)
            logo_pluto = match_logo.group(1).strip() if match_logo else ""
            if not url_es_valida(logo_pluto):
                continue
            nombre_pluto = normalizar_nombre_canal(
                canal_pluto.get("nombre") or extraer_nombre(extinf_pluto)
            )
            if match_id:
                id_pluto = match_id.group(1).strip().lower()
                logos_pluto_por_id[id_pluto].add(logo_pluto)
                canal_pluto_por_id[id_pluto] = canal_pluto
            if nombre_pluto:
                logos_pluto_por_nombre[nombre_pluto].add(logo_pluto)
                canal_pluto_por_nombre[nombre_pluto] = canal_pluto

    pluto_por_id = {
        ident: canal_pluto_por_id[ident]
        for ident, logos in logos_pluto_por_id.items()
        if len(logos) == 1
    }
    pluto_por_nombre = {
        nombre: canal_pluto_por_nombre[nombre]
        for nombre, logos in logos_pluto_por_nombre.items()
        if len(logos) == 1
    }
    # Referencias de logos: lista de entrada + copia histórica GOD en solo lectura.
    # GOD nunca se escribe ni se modifica; solo sirve para recuperar metadatos ausentes.
    referencias_logos = list(lineas_iniciales)
    logos_historicos = {}
    archivo_referencias = BASE / "scripts" / "logo_references.json"
    if archivo_referencias.is_file():
        try:
            datos_referencias = json.loads(
                archivo_referencias.read_text(encoding="utf-8")
            )
            logos_historicos = {
                url: logo
                for url, logo in datos_referencias.get("logos", {}).items()
                if url_es_valida(url) and url_es_valida(logo)
            }
            print(f"Referencias históricas exactas de logo cargadas: {len(logos_historicos)}")
        except (OSError, ValueError, TypeError) as error_referencias:
            print(f"ADVERTENCIA: no se pudieron cargar referencias históricas de logos: {error_referencias}")
    for canal_ref in referencias_canales_logo:
        extinf_ref = str(canal_ref.get("extinf") or "").strip()
        url_ref = str(canal_ref.get("url") or "").strip()
        if extinf_ref.startswith("#EXTINF") and url_es_valida(url_ref):
            referencias_logos.extend((extinf_ref, url_ref))
    ruta_god = BASE / "IPTV-CHILE-MAESTRA_GOD.m3u"
    lineas_god = []
    if ruta_god.is_file():
        lineas_god = ruta_god.read_text(
            encoding="utf-8-sig", errors="replace"
        ).splitlines()
        referencias_logos.extend(lineas_god)
    # La identidad histórica de GOD tiene prioridad sobre la maestra de entrada:
    # si la maestra ya recibió un logo incorrecto, no debe convertirlo en referencia.
    logos_identidad_bloqueados = extraer_logos_bloqueados_por_identidad(lineas_iniciales)
    logos_identidad_bloqueados.update(
        extraer_logos_bloqueados_por_identidad(lineas_god)
    )
    lineas, logos_restaurados = restaurar_logos_historicos(
        lineas, referencias_logos, pluto_por_id, pluto_por_nombre, logos_historicos,
        logos_bloqueados_por_url=extraer_logos_bloqueados_por_url(lineas_iniciales),
        logos_bloqueados_por_identidad=logos_identidad_bloqueados,
        nombres_autorizados=NOMBRES_LOGOS_AUTORIZADOS_PRINCIPAL,
        logos_autorizados_por_nombre=LOGOS_AUTORIZADOS_PRINCIPAL,
    )
    # Ordenar Anime por franquicia/saga al final para que ninguna etapa posterior lo desordene.
    lineas = ordenar_anime_alfabeticamente(lineas)
    lineas = reordenar_canales_especiales(lineas)
    print(f"Restauración de logos desde la lista de entrada: {logos_restaurados}")
    validar_orden_canales(
        lineas_iniciales,
        lineas,
        # Anime puede recibir altas nuevas desde las fuentes. Su orden final
        # se restaura contra la maestra en el orquestador, después de sincronizar.
        categorias_reordenables={
            "Entretenimiento",
            "Infantiles",
            "Anime",
            # Informativos se ordena deliberadamente al final: nacionales/prioritarios
            # primero y señales regionales después. Su orden se valida con la prueba
            # específica de prioridad de Informativos, no con la protección histórica.
            "Noticieros",
            # España recibe canales reclasificados desde Anime; la restauración
            # conserva el orden de URLs, pero su validación por nombre es ambigua.
            "España",
            "CHILE",
            "Música",
        },
        ids_pluto_omitidos=ids_pluto_orden_protegidos,
    )
    print(f"Reconexión/caché aplicados en salida final: {reconexiones_agregadas}")

    # Reparación y barrera final antes de escribir: ninguna etapa de
    # ordenación, importación o reclasificación puede dejar estos canales fuera.
    lineas, competencia_reparados_final = forzar_categoria_competencia_protegida(lineas)
    if competencia_reparados_final:
        print(
            "[BLINDAJE COMPETENCIA] "
            f"{competencia_reparados_final} entradas corregidas al finalizar."
        )
    validar_categoria_competencia_protegida(lineas)

    texto_final = "\n".join(lineas)
    if not texto_final.endswith("\n"):
        texto_final += "\n"

    # Validación final después del autorreparo: una representación por ID
    # aceptado es suficiente; no se exige conservar cada JWT regional.
    aliases_pluto_finales_actualizados = set()
    for i_post, linea_post in enumerate(lineas):
        if not linea_post.startswith("#EXTINF"):
            continue
        j_post = i_post + 1
        while j_post < len(lineas) and lineas[j_post].startswith("#"):
            j_post += 1
        if j_post < len(lineas) and url_es_valida(lineas[j_post].strip()):
            aliases_pluto_finales_actualizados.update(
                identidades_pluto(linea_post, lineas[j_post].strip())
            )

    ids_pluto_ausentes = calcular_ids_pluto_faltantes(
        ids_pluto_fuentes,
        aliases_pluto_fuentes,
        aliases_pluto_finales_actualizados,
    )
    if ids_pluto_ausentes:
        detalle_ids = {
            identidad: sorted(aliases_pluto_fuentes.get(identidad, {identidad}))
            for identidad in sorted(ids_pluto_ausentes)
        }
        raise RuntimeError(
            "VALIDACION PLUTO FALLIDA: faltan "
            f"{len(ids_pluto_ausentes)} IDs de las fuentes propias "
            "después del autorreparo. "
            f"Identidades no encontradas y aliases: {detalle_ids}"
        )

    # Escritura segura: solo publicar en disco después de superar todas las
    # validaciones bloqueantes, evitando dejar una principal parcial al fallar.
    PRINCIPAL.write_text(
        texto_final,
        encoding="utf-8",
        newline="\n",
    )

    print("\n" + "=" * 72)
    print("RESUMEN")
    print("=" * 72)
    print(f"Canales iniciales:                 {total_inicial}")
    print(f"Pluto terceros reemplazados:         {pluto_reemplazo["reemplazados"]}")
    print(f"Pluto terceros sin reemplazo:        {pluto_reemplazo["eliminados_sin_reemplazo"]}")
    print(f"Pluto ya propios conservados:        {pluto_reemplazo["ya_propios"]}")
    print(f"Pluto reubicados por categoría:        {pluto_reubicados}")
    print(f"Errores sincronizando carpetas Pluto:   {pluto_reubicados_errores}")
    print(f"Pluto duplicados por URL exacta:       {pluto_duplicados_existentes}")
    print(f"Pluto canónicos eliminados (no LATAM):  {pluto_canonicos_eliminados}")
    print(f"Pluto canónicos movidos de carpeta:     {pluto_canonicos_movidos}")
    print(f"Pluto bloques reubicados físicamente: {pluto_movidos_fisicamente}")
    print(f"Pluto Brasil movidos a carpeta Brasil: {pluto_brasil_movidos}")
    print(f"Errores al revisar Pluto Brasil:       {pluto_brasil_errores}")
    print(f"Sin categoría eliminados:           {limpieza['sin_nombre_eliminados']}")
    print(f"TOTAL/OTROS duplicados eliminados:  {limpieza['total_otros_duplicados_eliminados']}")
    print(f"TOTAL/OTROS reclasificados:          {limpieza['total_otros_movidos']}")
    print(f"Canales colaborador agregados:      {agregados_normales}")
    print(f"Canales Pluto propios agregados:    {agregados_pluto}")
    print(f"Duplicados omitidos al agregar:     {omitidos_duplicados}")
    print(f"Duplicados exactos eliminados en auditoría final: {duplicados_limpieza_final}")
    print(f"Duplicados Pluto por prioridad LATAM>ES>MX eliminados: {pluto_prioridad_eliminados}")
    print(f"Duplicados finales detectados:      {duplicados_finales}")
    print(f"Fuentes con error:                  {errores}")
    print(f"Canales finales:                    {total_final}")
    print(f"Infantil -> INFANTILES:              {orden_carpetas['infantil_a_infantiles']}")
    print(f"Teen -> INFANTILES:                  {orden_carpetas['teen_a_infantiles']}")
    print(f"Noticias -> INFORMATIVOS:             {orden_carpetas['noticias_a_informativos']}")
    if movimientos_especiales:
        print("\nCARPETAS ESPECIALES corregidas:")
        for cat, cantidad in sorted(movimientos_especiales.items()):
            print(f"  - {cat}: {cantidad} canales")

    if pluto_movidos_fisicamente_por_categoria:
        print("\nPLUTO reubicados físicamente por carpeta:")
        for cat, cantidad in sorted(pluto_movidos_fisicamente_por_categoria.items()):
            print(f"  - {cat}: {cantidad} canales")

    if limpieza["movidos_por_categoria"]:
        print("\nTOTAL/OTROS movidos por categoría:")
        for cat, cantidad in sorted(limpieza["movidos_por_categoria"].items()):
            print(f"  - {cat}: {cantidad}")

    print("\nREGLAS ACTIVAS:")
    print("  - La principal conserva su orden existente.")
    print("  - IPTVSV.m3u usa reglas propias y NO hereda ninguna regla de Pluto.")
    print("  - IPTVSV: no crea/alimenta carpetas-país genéricas; se respetan solo excepciones explícitas.")
    print("  - Dedupe global por URL para fuentes normales.")
    print("  - Pluto: dedupe por URL exacta; URLs distintas del mismo canal se conservan como opciones.")
    print("  - Auditoría final: una URL exacta solo puede quedar una vez en toda la principal.")
    print("  - Telemundo Noticias conserva solo señales Telemundo; Sky Sports solo señales Sky Sports.")
    print("  - Pluto: las carpetas existentes se sincronizan con la categoría de la fuente propia.")
    if pluto_reubicados_por_categoria:
        for cat, cantidad in sorted(pluto_reubicados_por_categoria.items()):
            print(f"      * {cat}: {cantidad} canales reubicados")
    print("  - Pluto: una sola entrada por channel ID global; mismo nombre con ID distinto se conserva.")
    print("  - No se eliminan canales existentes salvo limpieza explícita:")
    print("      * Pluto antiguo")
    print("      * categoría sin nombre")
    print("      * duplicados dentro de TOTAL/OTROS")
    print("  - TOTAL/OTROS únicos se reclasifican cuando es posible.")
    print("  - Ninguna fuente puede crear categorías nuevas.")
    print("  - Pluto antiguo se elimina antes de cargar Pluto propio.")
    print("  - Pluto propio usa exclusivamente FUENTES_PLUTO.")
    print("  - CHILE de fuentes normales -> CHILE.")
    print("  - LATAM.m3u NO crea carpeta LATAM: sus canales se redistribuyen por país/temática; los no clasificables se omiten.")
    print("=" * 72)


def reemplazar_categoria(extinf, destino):
    if re.search(r'group-title="[^"]*"', extinf, re.I):
        return re.sub(
            r'group-title="[^"]*"',
            f'group-title="{destino}"',
            extinf,
            count=1,
            flags=re.I,
        )
    # Conserva la duración EXTINF existente e inserta group-title después de ella.
    return re.sub(
        r"^(#EXTINF:\s*[^,\s]+)(.*)$",
        lambda match: f'{match.group(1)} group-title="{destino}"{match.group(2)}',
        extinf,
        count=1,
        flags=re.I,
    )

def buscar_categoria_existente(nombre, categorias):
    objetivo = normalizar(nombre)
    if not objetivo:
        return None
    for categoria in categorias:
        if normalizar(categoria) == objetivo:
            return categoria
    return None

def encontrar_categoria_tematica(texto, categorias):
    texto = normalizar(texto)
    reglas = [
        ("ANIME", [r"\banime\b", r"\benergeek\s+fan\b"]),
        ("INFANTILES", [r"\b(infantil|infantiles|kids|kid|teen|nick)\b"]),
        ("DEPORTES", [r"\b(deporte|deportes|sport|sports|futbol|football)\b"]),
        ("MUSICA", [r"\b(musica|music)\b"]),
        ("CINE", [r"\b(cine|peliculas|pelicula|movies|movie|films?)\b"]),
        ("SERIES", [r"\b(series|serie)\b"]),
        ("ENTRETENIMIENTO", [r"\b(entretenimiento|entertainment|reto|reality|realities|concurso|concursos|programa|programas)\b"]),
        ("COMEDIA", [r"\b(comedia|comedy)\b"]),
        ("RELIGIOSOS", [r"\b(religioso|religiosos|religion)\b"]),
        ("DOCUMENTALES", [r"\b(documental|documentales|documentary)\b"]),
        ("NOTICIEROS", [
            r"\b(noticias|noticia|informativos|news|tn|todo noticias)\b",
            r"\brtve\b.*\b(24\s*horas|24h)\b",
            r"\b(24\s*horas|24h)\b.*\brtve\b",
        ]),

    ]
    for candidato, patrones in reglas:
        if any(re.search(p, texto) for p in patrones):
            destino = buscar_categoria_existente(candidato, categorias)
            if destino:
                return destino
    return None

PAISES_GENERICO_IPTVSV = {
    "peru", "bolivia", "argentina", "brasil", "colombia", "ecuador",
    "venezuela", "paraguay", "mexico", "espana", "costa rica",
    "republica dominicana", "chile", "el salvador", "el salvador - tcs", "guatemala", "honduras",
    "nicaragua", "panama", "cuba", "puerto rico", "uruguay"
}


def es_fuente_iptvsv(fuente):
    return fuente == FUENTE_IPTVSV


def es_categoria_pais_generica_iptvsv(categoria):
    c = normalizar(categoria)
    return c in PAISES_GENERICO_IPTVSV or bool(re.match(r"^(el )?(salvador|guatemala|honduras|nicaragua|panama|cuba|puerto rico|uruguay)$", c))


INFORMATIVOS_PRIORITARIOS = [
    r"^cnn chile(?:\b|$)",
    r"^24 horas tvn(?:\b|$)",
    r"^meganoticias(?:\b|$)",
    r"^tn(?:\s|$)",
    r"^n\+\s*mexico(?:\b|$)",
    r"^noticias caracol(?:\b|$)",
    r"^rcn noticias(?:\b|$)",
    r"^telesur$",
    r"^cnn en espanol(?:\b|$)",
    r"^bbc news mundo(?:\b|$)",
    r"^dw espanol(?:\b|$)",
    r"^france 24 espanol(?:\b|$)",
    r"^euronews espanol(?:\b|$)",
    r"^rtve canal 24 horas(?:\b|$)",
    r"^cgtn espanol(?:\b|$)",
    r"^telemundo noticias ahora(?:\b|$)",
    r"^pauta(?: tv)?(?:\b|$)",
]


def indice_prioridad_informativos(nombre):
    nombre = normalizar(nombre)
    for indice, patron in enumerate(INFORMATIVOS_PRIORITARIOS):
        if re.search(patron, nombre, re.I):
            return indice
    return None


def es_canal_prioritario_informativos(nombre):
    return indice_prioridad_informativos(nombre) is not None


REGIONALES_INFORMATIVOS = (
    "monterrey", "guadalajara", "tijuana", "culiacan", "los mochis",
    "mazatlan", "ciudad obregon", "neuquen", "andalucia", "santo domingo",
    "loja", "quito", "pichincha", "santiago", "la paz", "copiapo",
    "atacama", "antofagasta", "vina del mar", "valparaiso", "rancagua",
    "o'higgins", "constitucion", "maule", "concepcion", "bio bio",
    "coyhaique", "aysen", "misiones", "resistencia", "chaco", "santa fe",
    "san luis", "buenos aires", "la plata", "santa clara del mar",
    "tres arroyos", "puan", "punta arenas", "magallanes", "fuengirola",
    "malaga", "ciudad real", "castilla-la mancha", "chiclayo",
    "lambayeque", "la costa", "nuble", "linares", "california",
    "florida", "noreste", "texas",
)


def es_regional_informativos(nombre):
    if es_canal_prioritario_informativos(nombre):
        return False
    nombre = normalizar(nombre)
    if (
        re.match(r"^telesur(?:\s+english)?\s*\|\s*ve\b", nombre)
        or re.match(r"^telesur costa rica\b", nombre)
    ):
        return True
    if re.match(r"^telemundo noticias (california|florida|noreste|texas)\b", nombre):
        return True
    if any(ubicacion in nombre for ubicacion in REGIONALES_INFORMATIVOS):
        return True

    paises = {
        "argentina", "bolivia", "brasil", "chile", "colombia", "costa rica",
        "cuba", "ecuador", "el salvador", "espana", "estados unidos",
        "guatemala", "honduras", "mexico", "nicaragua", "panama", "paraguay",
        "peru", "puerto rico", "republica dominicana", "uruguay", "venezuela",
    }
    for ubicacion in re.findall(r"\(([^)]*)\)", nombre):
        if "nacional" in ubicacion or "internacional" in ubicacion:
            continue
        partes = [
            parte.strip()
            for parte in re.split(r"\s*[-/]\s*", ubicacion)
            if parte.strip()
        ]
        if len(partes) >= 2:
            if any(parte in paises for parte in partes) and any(parte not in paises for parte in partes):
                return True
            if all(parte not in paises for parte in partes):
                return True
    return False


def determinar_destino_iptvsv(categoria, nombre, categorias):
    """Conserva la carpeta de origen salvo prioridades informativas y alias explícitos."""
    categoria = (categoria or "").strip()
    if not categoria:
        return None

    categoria_norm = normalizar(categoria)
    if categoria_norm == "telemundo noticias" or es_canal_prioritario_informativos(nombre):
        return buscar_categoria_existente("Noticieros", categorias)

    tema = encontrar_categoria_tematica(nombre, categorias)
    if tema and normalizar(tema) in {"noticieros", "informativos"}:
        return tema

    aliases = {
        "chile": "CHILE",
        "el salvador": "EL Salvador",
        "el salvador - tcs": "EL Salvador",
        "el salvador local": "EL Salvador",
        "tv chichicasteca": "Guatemala",
        "cine / peliculas": "Películas",
        "cine / peliculas premium": "Películas Premium",
        "documentales y cultura": "Documentales",
        "doramas / asia": "Doramas",
        "entretenimiento / cine / series": "Entretenimiento",
        "documentales": "Documentales",
        "infantil": "Infantiles",
        "teen": "Infantiles",
        "noticias": "Noticieros",
        "informativos": "Noticieros",
        "tecnologia": "Entretenimiento",
    }
    if categoria_norm == "tv mas importantes de cada pais":
        return buscar_categoria_existente("TV MÁS IMPORTANTES DE CADA PAÍS", categorias)
    return buscar_categoria_existente(aliases.get(categoria_norm, categoria), categorias)
def validar_integridad_iptvsv(lineas, canales, categorias):
    """Barrera bloqueante para impedir que IPTVSV vuelva a perder categorías.

    Reglas:
      - La URL es la identidad del canal para deduplicación.
      - Si una URL de IPTVSV ya existe, su categoría debe coincidir con la
        categoría de origen, salvo alias canónicos explícitos.
      - Una categoría IPTVSV no-país no puede desaparecer de la principal
        mientras la fuente siga aportando canales de esa categoría.
      - Si la misma URL aparece en IPTVSV con categorías distintas, se detiene
        la actualización en lugar de elegir una categoría arbitrariamente.
      - Las categorías-país genéricas siguen excluidas por regla del proyecto.
    """
    urls_conflictivas_cuarentena = {
        "https://183.giatvcdn.com/giatvplayout7/giatv-209474/playlist.m3u8":
            "IPTVSV repite la misma URL como Delmi (Anime) y Laika Channel (ES) (Infantiles)",
    }
    canales_antes_cuarentena = len(canales)
    canales[:] = [
        canal for canal in canales
        if (canal.get("url") or "").strip() not in urls_conflictivas_cuarentena
    ]
    urls_cuarentena = canales_antes_cuarentena - len(canales)
    if urls_cuarentena:
        print("[IPTVSV][CUARENTENA] Se omiten registros con categoría ambigua; se preservan los canales actuales.")

    por_url = defaultdict(set)
    for canal in canales:
        url = (canal.get("url") or "").strip()
        categoria = (canal.get("categoria") or "").strip()
        if url and categoria:
            por_url[url].add(categoria)

    conflictos_fuente = {
        url: sorted(cats)
        for url, cats in por_url.items()
        if len({normalizar(c) for c in cats}) > 1
    }
    if conflictos_fuente:
        muestra = list(conflictos_fuente.items())[:10]
        raise RuntimeError(
            "IPTVSV BLOQUEADO: una misma URL trae categorías distintas en la fuente: "
            + "; ".join(f"{u} => {cats}" for u, cats in muestra)
        )

    # Construir mapa URL -> categorías actuales de la principal.
    actual_por_url = defaultdict(set)
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            i += 1
            continue
        extinf = lineas[i]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1
        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            actual_por_url[lineas[j].strip()].add(extraer_categoria(extinf))
            i = j + 1
        else:
            i = j

    errores = []
    categorias_faltantes = set()
    for categoria in sorted({c.get("categoria", "").strip() for c in canales if c.get("categoria", "").strip()}):
        if es_categoria_pais_generica_iptvsv(categoria):
            continue
        destino = determinar_destino_iptvsv(categoria, "", categorias)
        if not destino:
            categorias_faltantes.add(categoria)

    if categorias_faltantes:
        raise RuntimeError(
            "IPTVSV BLOQUEADO: faltan en la principal categorías de origen "
            "no-país que la fuente sigue usando: "
            + ", ".join(sorted(categorias_faltantes))
        )

    for canal in canales:
        url = (canal.get("url") or "").strip()
        categoria = (canal.get("categoria") or "").strip()
        if not url or not categoria or es_categoria_pais_generica_iptvsv(categoria):
            continue
        destino = determinar_destino_iptvsv(categoria, canal.get("nombre", ""), categorias)
        if not destino:
            continue
        actuales = actual_por_url.get(url, set())
        if not actuales:
            continue
        if any(normalizar(actual) != normalizar(destino) for actual in actuales):
            errores.append(
                f"{url} :: fuente='{categoria}' :: principal={sorted(actuales)} :: esperado='{destino}'"
            )

    if errores:
        muestra = errores[:20]
        raise RuntimeError(
            "IPTVSV BLOQUEADO: se detectaron canales existentes en una "
            "categoría distinta de la fuente. "
            + " | ".join(muestra)
        )

    return {
        "urls_fuente": len(por_url),
        "categorias_faltantes": len(categorias_faltantes),
        "conflictos_fuente": len(conflictos_fuente),
        "urls_cuarentena": urls_cuarentena,
        "errores_categoria": len(errores),
    }


def reclasificar_iptvsv_existente(lineas, canales, categorias):
    """Hace que la categoría declarada por IPTV-SV mande también para URLs ya existentes.

    No duplica enlaces. Solo cambia group-title de una URL que ya estaba en la
    principal. Telemundo Noticias y Sky Sports permanecen protegidos porque
    esas carpetas fueron definidas como canónicas para sus enlaces.
    """
    destino_por_url = {}
    conflictos = 0

    for canal in canales:
        url = (canal.get("url") or "").strip()
        if not url:
            continue
        destino = determinar_destino_iptvsv(
            canal.get("categoria", ""),
            canal.get("nombre", ""),
            categorias,
        )
        if not destino:
            continue
        anterior = destino_por_url.get(url)
        if anterior and normalizar(anterior) != normalizar(destino):
            conflictos += 1
            continue
        destino_por_url[url] = destino

    salida = []
    movidos = 0
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            salida.append(lineas[i])
            i += 1
            continue

        extinf = lineas[i]
        bloque = [extinf]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            bloque.append(lineas[j])
            j += 1

        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            url = lineas[j].strip()
            bloque.append(url)
            j += 1

            destino = destino_por_url.get(url)
            actual = extraer_categoria(extinf)
            if destino and normalizar(actual) != normalizar(destino):
                bloque[0] = reemplazar_categoria(extinf, destino)
                movidos += 1

        salida.extend(bloque)
        i = j

    return salida, movidos, conflictos

# Identidades editoriales protegidas. Esta lista es la única fuente de verdad
# para los clasificadores del alimentador y la sincronización incremental.
CLAVES_CANALES_COMPETENCIA_PROTEGIDOS = (
    "americanninjawarrior",
    "ninjawarrior",
    "plutotvcompetencias",
    "wipeout",
    "survivormexico",
    "desafiosuperhumanos",
    "americangladiators",
    "sharktankmexico",
    "minutoparaganar",
    "escapeperfecto",
    "monsterjam",
    "wwenxt",
    "dogelcazarrecompensas",
    "masterchef",
    "hellskitchen",
    "robotwars",
    "fearfactor",
)


def es_canal_competencia_protegido(nombre):
    """Reconoce franquicias de Competencia sin absorber señales regionales de Brasil."""
    nombre_clave = re.sub(r"[^a-z0-9]+", "", normalizar(nombre or ""))
    # MasterChef Brasil Profissionais y Mais MasterChef Brasil son señales
    # regionales brasileñas: su carpeta Brasil se conserva, no se reclasifican.
    if "masterchef" in nombre_clave and ("brasil" in nombre_clave or "brazil" in nombre_clave):
        return False
    return bool(nombre_clave) and any(
        clave in nombre_clave for clave in CLAVES_CANALES_COMPETENCIA_PROTEGIDOS
    )


def forzar_categoria_competencia_protegida(lineas):
    """Corrige group-title de todas las entradas protegidas sin tocar URL/logo."""
    salida = list(lineas)
    movidos = 0
    for indice, extinf in enumerate(salida):
        if not extinf.startswith("#EXTINF"):
            continue
        if es_canal_competencia_protegido(extraer_nombre(extinf)):
            if normalizar(extraer_categoria(extinf)) != "competencia":
                salida[indice] = reemplazar_categoria(extinf, "Competencia")
                movidos += 1
    return salida, movidos


def validar_categoria_competencia_protegida(lineas):
    """Falla cerrado si un canal editorial protegido sale de Competencia."""
    errores = []
    for indice, extinf in enumerate(lineas):
        if not extinf.startswith("#EXTINF"):
            continue
        nombre = extraer_nombre(extinf)
        if es_canal_competencia_protegido(nombre):
            categoria = extraer_categoria(extinf)
            if normalizar(categoria) != "competencia":
                errores.append((indice + 1, nombre, categoria))
    if errores:
        detalle = "; ".join(
            f"línea {linea}: {nombre!r} quedó en {categoria or '[sin categoría]'}"
            for linea, nombre, categoria in errores
        )
        raise RuntimeError(
            "BLINDAJE COMPETENCIA FALLIDO: canales protegidos fuera de Competencia: "
            + detalle
        )
    return True


def categoria_forzada_por_nombre(nombre):
    """Categorías editoriales fijas para canales que no deben cambiar de carpeta."""
    nombre_norm = normalizar(nombre or "")
    if es_canal_competencia_protegido(nombre):
        return "Competencia"
    if nombre_norm.startswith("pauta"):
        return "Noticieros"
    if re.match(r"^chocolate\s*fm\b", nombre_norm):
        return "Música"
    if "zoom tecnologico" in nombre_norm:
        return "Entretenimiento"
    if nombre_norm.startswith("cine western") or re.match(r"^west(?:\b|\s|\()", nombre_norm):
        return "Entretenimiento"
    return None


def determinar_destino(categoria, nombre, pais_fuente, categorias):
    texto = normalizar(f"{categoria or ''} {nombre or ''}")
    categoria_norm = normalizar(categoria or "")
    categoria_forzada = categoria_forzada_por_nombre(nombre)
    if categoria_forzada:
        destino_forzado = buscar_categoria_existente(categoria_forzada, categorias)
        if destino_forzado:
            return destino_forzado
    if categoria_norm == "informativos":
        return buscar_categoria_existente("Noticieros", categorias)
    if categoria_norm == "tecnologia":
        return buscar_categoria_existente("Entretenimiento", categorias)

    if pais_fuente == "religiosos":
        return buscar_categoria_existente("RELIGIOSOS", categorias)

    if pais_fuente == "musica":
        return buscar_categoria_existente("MÚSICA", categorias)

    # Excepción explícita: Pluto España no debe entrar en Anime.
    if pais_fuente == "espana" and re.search(r"\banime\b", texto):
        return buscar_categoria_existente("España", categorias)

    # La temática comprobable prevalece sobre el país: noticias a Informativos,
    # novelas a Novelas, deportes a Deportes, etc. País solo es fallback.
    if es_canal_prioritario_informativos(nombre):
        destino = buscar_categoria_existente("Noticieros", categorias)
        if destino:
            return destino

    destino_tematico = encontrar_categoria_tematica(texto, categorias)
    if destino_tematico and normalizar(destino_tematico) != "general":
        return destino_tematico

    # LATAM/Chile y los demás países solo se usan cuando no hay temática clara.
    if pais_fuente == "chile":
        return buscar_categoria_existente("CHILE", categorias)

    if pais_fuente in CATEGORIAS_PAIS:
        destino = buscar_categoria_existente(CATEGORIAS_PAIS[pais_fuente], categorias)
        if destino:
            return destino

    aliases = {
        "peru": ["peru"],
        "bolivia": ["bolivia"],
        "argentina": ["argentina"],
        "brasil": ["brasil", "brazil"],
        "colombia": ["colombia"],
        "ecuador": ["ecuador"],
        "venezuela": ["venezuela"],
        "paraguay": ["paraguay"],
        "mexico": ["mexico"],
        "espana": ["espana", "spain"],
        "costa rica": ["costa rica"],
        "republica dominicana": ["republica dominicana", "dominican republic"],
        "chile": ["chile"],
    }
    for pais, nombres in aliases.items():
        if any(normalizar(alias) in texto for alias in nombres):
            # Chile usa CHILE como destino, pero no se agrega al mapa general
            # de países: esa colección también controla el orden final y CHILE
            # debe permanecer siempre en la primera posición.
            categoria_destino = "CHILE" if pais == "chile" else CATEGORIAS_PAIS[pais]
            destino = buscar_categoria_existente(categoria_destino, categorias)
            if destino:
                return destino

    return None


def canal_excluido_pluto_es(fuente, canal):
    """Aplica exclusiones regionales explícitas sin borrar versiones LATAM."""
    categoria = normalizar(canal.get("categoria", ""))
    extinf = canal.get("extinf", "")
    tvg_name = re.search(r'tvg-name="([^"]*)"', extinf, re.I)
    nombre = normalizar(
        (tvg_name.group(1) if tvg_name else "") + " " +
        (canal.get("nombre") or extraer_nombre(extinf))
    )
    fuente_es = "pluto_es.m3u" in (fuente or "").lower()
    variante_espana = bool(re.search(r"\b(?:españa|spain)\b", nombre))
    pitufo_es = (
        ("pitufo tv" in nombre or "los pitufos" in nombre)
        and bool(re.search(r"\b(?:es|españa|spain)\b", nombre))
    )
    if categoria == "anime" and variante_espana:
        return True
    if pitufo_es:
        return True
    if fuente_es and (categoria == "anime" or "los pitufos" in nombre):
        return True
    return False


def determinar_destino_pluto(categoria, nombre, categorias):
    """
    Decide dónde va un canal Pluto respetando primero la carpeta declarada
    por Pluto y luego la temática de esa carpeta.

    Excepción fija: Pluto TV Brazil es contenido en portugués y va
    exclusivamente a la carpeta-país Brasil, nunca a una carpeta temática
    de la lista en español.

    Prioridad:
      1) Si la carpeta de Pluto coincide con una carpeta existente, usarla.
      2) Si la carpeta/nombre indica una temática (ANIME, INFANTILES, CINE,
         etc.), usar la carpeta temática existente.
      3) Si no hay coincidencia, el llamador conserva la categoría original
         de Pluto y la agrega al final.

    La deduplicación se hace globalmente por URL, por lo que:
      - tres Pokémon Pluto con tres URLs distintas => entran los 3;
      - la misma URL repetida en otra lista => entra solo 1.
    """
    categoria = (categoria or "").strip()
    nombre = (nombre or "").strip()
    texto = normalizar(f"{categoria} {nombre}")
    categoria_norm = normalizar(categoria)
    categoria_forzada = categoria_forzada_por_nombre(nombre)
    if categoria_forzada:
        return buscar_categoria_existente(categoria_forzada, categorias)
    if categoria_norm == "informativos":
        return buscar_categoria_existente("Noticieros", categorias)
    if categoria_norm == "tecnologia":
        return buscar_categoria_existente("Entretenimiento", categorias)

    # Pluto TV Brazil: exclusivamente carpeta-país Brasil.
    if re.search(r"\b(pluto\s*tv\s*)?(brazil|brasil)\b", texto):
        destino_brasil = buscar_categoria_existente("Brasil", categorias)
        return destino_brasil

    # NUNCA crear ni respetar una carpeta genérica "Pluto TV".
    # Se clasifica por nombre/tema y, si no hay destino seguro, se omite
    # para evitar que vuelva a aparecer esa carpeta.
    if normalizar(categoria) == "pluto tv":
        destino_especial = destino_especial_total_otros(nombre, categoria, categorias)
        if destino_especial and normalizar(destino_especial) != "pluto tv":
            return destino_especial
        return None

    exacta = buscar_categoria_existente(categoria, categorias)
    if exacta:
        return exacta

    destino_tematico = encontrar_categoria_tematica(
        f"{categoria} {nombre}",
        categorias,
    )
    return destino_tematico if destino_tematico else None

def construir_bloque(canal, destino):
    bloque = [
        reemplazar_categoria(canal["extinf"], destino),
    ]
    bloque.extend(canal.get("extras", []))
    bloque.append(canal["url"].strip())
    return bloque

def encontrar_rango_categoria(lineas, categoria):
    objetivo = normalizar(categoria)
    inicio = fin = None
    for i, linea in enumerate(lineas):
        if not linea.startswith("#EXTINF"):
            continue
        cat = normalizar(extraer_categoria(linea))
        if cat == objetivo:
            if inicio is None:
                inicio = i
            fin = i
        elif inicio is not None:
            break
    return (inicio, fin) if inicio is not None else None

def categorias_de_lineas(lineas):
    categorias = []
    for linea in lineas:
        if linea.startswith("#EXTINF"):
            cat = extraer_categoria(linea)
            if cat and not any(normalizar(cat) == normalizar(x) for x in categorias):
                categorias.append(cat)
    return categorias

def mapa_urls_principal(lineas):
    urls = set()
    for linea in lineas:
        if url_es_valida(linea.strip()):
            urls.add(linea.strip())
    return urls

def identidad_pluto(extinf, url):
    """
    Identidad estable de un canal Pluto:
      1) tvg-id, cuando existe;
      2) channel ID embebido en la URL;
      3) sin ID, no se fuerza deduplicación por nombre.
    Esto permite conservar canales con el mismo nombre pero IDs Pluto
    realmente distintos, y eliminar copias regionales del mismo canal.
    """
    m_id = re.search(r'tvg-id="([^"]+)"', extinf or "", re.I)
    if m_id and m_id.group(1).strip():
        return "id:" + m_id.group(1).strip().lower()
    cid = extraer_pluto_id(url)
    return "id:" + cid if cid else ""

def reclasificar_pluto_existente(lineas, session):
    """
    Revisa TODOS los Pluto que ya están en la principal y sincroniza su
    carpeta con la categoría declarada por nuestras listas Pluto propias.

    Esto corrige el caso en que un canal Pluto ya existía en la principal
    bajo una carpeta genérica (por ejemplo RETRO/COMPETENCIA/otra) pero la
    fuente oficial propia lo declara en una carpeta temática concreta.

    No cambia URL, nombre, logo ni otros metadatos: solo group-title.
    No elimina canales.
    """
    categorias_fuente = {}
    errores = 0

    # Pluto LATAM es la referencia temática principal. Las listas regionales
    # complementan, pero nunca deben sobrescribir una categoría ya declarada
    # por LATAM. Brasil se corrige después con su regla específica.
    fuentes_pluto_ordenadas = ordenar_fuentes_pluto()

    for fuente in fuentes_pluto_ordenadas:
        try:
            r = session.get(fuente, timeout=30)
            r.raise_for_status()
            for canal in parsear_m3u(r.text):
                identidad = identidad_pluto(
                    canal.get("extinf", ""),
                    canal.get("url", ""),
                )
                categoria = (canal.get("categoria") or "").strip()
                if identidad and categoria:
                    # LATAM conserva prioridad general; la fuente curada puede
                    # imponer la carpeta explícita de sus canales seleccionados.
                    if fuente == FUENTE_PLUTO_COMPETENCIA:
                        categorias_fuente[identidad] = categoria
                    else:
                        categorias_fuente.setdefault(identidad, categoria)
        except Exception as e:
            errores += 1
            print(f"  -> No se pudo consultar Pluto para sincronizar carpetas: {fuente} :: {e}")

    categorias_actuales = categorias_de_lineas(lineas)
    salida = []
    movidos = 0
    por_categoria = defaultdict(int)
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            salida.append(lineas[i])
            i += 1
            continue

        extinf = lineas[i]
        bloque = [extinf]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            bloque.append(lineas[j])
            j += 1

        if j >= len(lineas) or not url_es_valida(lineas[j].strip()):
            salida.extend(bloque)
            i = j
            continue

        url = lineas[j].strip()
        bloque.append(url)
        j += 1

        if not es_url_pluto(url):
            salida.extend(bloque)
            i = j
            continue

        identidad = identidad_pluto(extinf, url)
        categoria_fuente = categorias_fuente.get(identidad)
        if not categoria_fuente:
            salida.extend(bloque)
            i = j
            continue

        nombre_canal = extraer_nombre(extinf)
        categoria_forzada = categoria_forzada_por_nombre(nombre_canal)
        destino = (
            buscar_categoria_existente(categoria_forzada, categorias_actuales)
            if categoria_forzada
            else buscar_categoria_existente(categoria_fuente, categorias_actuales)
        )
        if not destino:
            salida.extend(bloque)
            i = j
            continue

        categoria_actual = extraer_categoria(extinf)
        if normalizar(categoria_actual) != normalizar(destino):
            bloque[0] = reemplazar_categoria(extinf, destino)
            movidos += 1
            por_categoria[destino] += 1
            if not any(normalizar(c) == normalizar(destino) for c in categorias_actuales):
                categorias_actuales.append(destino)

        salida.extend(bloque)
        i = j

    return salida, movidos, errores, dict(por_categoria)


def deduplicar_pluto_existente(lineas):
    """
    Elimina solo copias Pluto con el MISMO enlace de acceso.
    No deduplica por channel ID: dos regiones pueden compartir ID pero
    entregar URLs de acceso distintas y ambas deben conservarse.
    """
    salida = []
    urls_vistos = set()
    eliminados = 0
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            salida.append(lineas[i])
            i += 1
            continue

        extinf = lineas[i]
        bloque = [extinf]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            bloque.append(lineas[j])
            j += 1

        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            url = lineas[j].strip()
            bloque.append(url)
            j += 1

            if es_url_pluto(url):
                # Una misma señal puede estar autorizada en carpetas distintas
                # (por ejemplo, WWE NXT en Competencia y Deportes). Solo se
                # elimina una repetición dentro de la misma categoría.
                clave = (url, normalizar(extraer_categoria(extinf)))
                if clave in urls_vistos:
                    eliminados += 1
                    i = j
                    continue
                urls_vistos.add(clave)

        salida.extend(bloque)
        i = j

    return salida, eliminados

def auditar_urls_pluto(lineas, ahora=None):
    """Cuenta el inventario Pluto y su estado JWT sin exponer tokens."""
    from collections import Counter

    ahora = time.time() if ahora is None else ahora
    urls = []
    total_pluto = con_jwt = sin_jwt = expirados = renovar = invalidos = 0
    por_region = defaultdict(int)
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            i += 1
            continue
        extinf = lineas[i]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1
        if j >= len(lineas):
            i = j
            continue
        # Si falta la URL de este bloque, no saltarse el siguiente #EXTINF.
        if lineas[j].startswith("#EXTINF"):
            i = j
            continue
        url = lineas[j].strip()
        if not url_es_valida(url):
            i = j + 1
            continue
        # La identidad duplicada se evalúa dentro de cada carpeta. Una
        # URL compartida entre categorías distintas puede ser intencional.
        urls.append((url, normalizar(extraer_categoria(extinf))))
        if es_url_pluto(url):
            total_pluto += 1
            country = re.search(r"(?:[?&])country=([A-Za-z]{2})", url, re.I)
            por_region[(country.group(1).upper() if country else "SIN_COUNTRY")] += 1
            jwt = re.search(r"(?:[?&])jwt=([^&]+)", url, re.I)
            if not jwt:
                sin_jwt += 1
            else:
                con_jwt += 1
                token_parts = jwt.group(1).split(".")
                try:
                    if len(token_parts) != 3:
                        raise ValueError("JWT incompleto")
                    payload = token_parts[1]
                    payload += "=" * ((4 - len(payload) % 4) % 4)
                    data = json.loads(base64.urlsafe_b64decode(payload.encode("ascii")).decode("utf-8"))
                    exp = data.get("exp")
                    if isinstance(exp, str) and exp.isdigit():
                        exp = int(exp)
                    if not isinstance(exp, (int, float)):
                        raise ValueError("JWT sin exp")
                    if exp <= ahora:
                        expirados += 1
                    elif exp <= ahora + 5 * 60 * 60:
                        renovar += 1
                except Exception:
                    invalidos += 1
        i = j + 1

    duplicados = sum(count - 1 for count in Counter(urls).values() if count > 1)
    return {
        "pluto_total": total_pluto,
        "pluto_con_jwt": con_jwt,
        "pluto_sin_jwt": sin_jwt,
        "jwt_expirados": expirados,
        "jwt_por_vencer_5h": renovar,
        "jwt_no_decodificables": invalidos,
        "urls_exactas_duplicadas": duplicados,
        "pluto_por_country": dict(sorted(por_region.items())),
    }


def deduplicar_urls_exactas(lineas):
    """Elimina URL exactas repetidas dentro de una misma categoría.

    Conserva una URL compartida entre carpetas diferentes cuando la
    clasificación es intencional. Mantiene íntegro el primer bloque de cada
    combinación URL/categoría, incluidos sus metadatos y opciones.
    """
    salida = []
    urls_vistas = set()
    eliminados = 0
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            salida.append(lineas[i])
            i += 1
            continue

        bloque = [lineas[i]]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            bloque.append(lineas[j])
            j += 1

        url = lineas[j].strip() if j < len(lineas) and url_es_valida(lineas[j].strip()) else ""
        if url:
            bloque.append(lineas[j])
            j += 1
            clave = (url, normalizar(extraer_categoria(bloque[0])))
            if clave in urls_vistas:
                eliminados += 1
                i = j
                continue
            urls_vistas.add(clave)

        salida.extend(bloque)
        i = j

    return salida, eliminados


def deduplicar_pluto_por_prioridad(lineas, canales_por_id):
    """
    Consolida bloques del mismo channel ID sin perder URLs alternativas.
    La renovación LATAM > ES > MX ya se aplica antes; aquí se conserva un
    bloque principal y cada URL distinta como opción consecutiva.
    """
    patron_opcion = r"(?:\[\s*(?:opci[oó]n|opc|option)\s*\d+\s*\]|\(\s*(?:opci[oó]n|opc|option)\s*\d+\s*\)|\s+(?:opci[oó]n|opc|option)\s*\d+)\s*$"

    def es_opcion(extinf):
        return bool(re.search(patron_opcion, extraer_nombre(extinf), re.I))

    def quitar_sufijo_opcion(extinf):
        coma = extinf.find(",")
        if coma < 0:
            return extinf
        nombre = re.sub(patron_opcion, "", extinf[coma + 1:], flags=re.I).rstrip()
        return extinf[:coma + 1] + nombre

    def etiquetar_opcion(extinf, numero):
        return quitar_sufijo_opcion(extinf) + f" (OPCIÓN {numero})"

    bloques = []
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            bloques.append((lineas[i:i+1], "", "", False))
            i += 1
            continue

        inicio = i
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1
        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            j += 1

        bloque = lineas[inicio:j]
        url = ""
        if j > inicio + 1 and url_es_valida(bloque[-1].strip()):
            url = bloque[-1].strip()
        identidad = identidad_pluto(bloque[0], url) if url and es_url_pluto(url) else ""
        bloques.append((bloque, identidad, url, bool(identidad)))
        i = j

    grupos = defaultdict(list)
    for idx, (bloque, identidad, url, es_pluto_id) in enumerate(bloques):
        if es_pluto_id:
            grupos[identidad].append((idx, url, es_opcion(bloque[0]), bloque))

    emitir_en = {}
    eliminar = set()
    eliminados = 0

    for identidad, items in grupos.items():
        if len(items) <= 1:
            continue

        # La primera señal sin sufijo es la base; si solo hay opciones,
        # se promueve la primera para no dejar una familia sin canal principal.
        primarios = [item for item in items if not item[2]]
        principal = primarios[0] if primarios else items[0]
        primer_indice = items[0][0]
        bloque_principal = list(principal[3])
        if es_opcion(bloque_principal[0]):
            bloque_principal[0] = quitar_sufijo_opcion(bloque_principal[0])

        url_principal = principal[1]
        urls_vistas = {url_principal}
        opciones = []
        siguiente_opcion = 2

        for item in items:
            if item[0] == principal[0]:
                continue
            _, url, _, bloque = item
            if not url or url in urls_vistas:
                eliminados += 1
                continue

            # Normalizar todas las alternativas al formato que reconocen
            # los pasos de reubicación y agrupación: (OPCIÓN n).
            bloque_opcion = list(bloque)
            bloque_opcion[0] = etiquetar_opcion(bloque_opcion[0], siguiente_opcion)
            siguiente_opcion += 1
            opciones.append(bloque_opcion)
            urls_vistas.add(url)

        emitir_en[primer_indice] = [bloque_principal, *opciones]
        for idx, _, _, _ in items:
            if idx != primer_indice:
                eliminar.add(idx)

    salida = []
    for idx, (bloque, identidad, url, es_pluto_id) in enumerate(bloques):
        if idx in eliminar:
            continue
        if idx in emitir_en:
            for bloque_emitir in emitir_en[idx]:
                salida.extend(bloque_emitir)
        else:
            salida.extend(bloque)

    return salida, eliminados

def mover_pluto_brasil_a_brasil(lineas, session):
    """Compatibilidad histórica: ya no consulta ni crea una fuente Pluto BR."""
    return lineas, 0, 0

def extraer_pluto_id(url):
    """Obtiene el channel ID de URLs Pluto directas y jmp2.uk/plu-ID."""
    valor = url or ""
    m = re.search(r"/channel[s]?/([a-f0-9]{20,})", valor, re.I)
    if not m:
        m = re.search(r"/plu-([a-f0-9]{20,})", valor, re.I)
    return m.group(1).lower() if m else ""


def identidades_pluto(extinf, url):
    """Devuelve todas las identidades disponibles, no solo la preferida.

    En algunas M3U el tvg-id es un alias EPG y no coincide con el channel ID
    de la URL Pluto. Ambos identificadores deben poder reconocer la misma
    entrada al comprobar cobertura tras la normalización.
    """
    identidades = set()
    match = re.search(r'tvg-id="([^"]+)"', extinf or "", re.I)
    if match and match.group(1).strip():
        identidades.add("id:" + match.group(1).strip().lower())
    channel_id = extraer_pluto_id(url)
    if channel_id:
        identidades.add("id:" + channel_id)
    return identidades


def calcular_ids_pluto_faltantes(ids_requeridos, aliases_fuente, aliases_finales):
    """Exige que cada ID fuente sobreviva por al menos uno de sus alias."""
    return {
        identidad
        for identidad in ids_requeridos
        if not (aliases_fuente.get(identidad, {identidad}) & aliases_finales)
    }


def es_url_pluto(url):
    """Detecta URLs de streaming Pluto sin considerar el dominio."""
    u = (url or "").lower()
    return (
        "pluto.tv" in u
        or ("stitcher" in u and "pluto" in u)
        or ("pluto" in u and ("/channel/" in u or "/channels/" in u))
        or "jmp2.uk/plu-" in u
    )


def obtener_ids_pluto_existentes(lineas):
    """Identifica todos los IDs Pluto ya presentes para excluirlos del guardia de orden normal.

    El reubicador Pluto mueve deliberadamente los bloques Pluto al final de su
    categoría. Esos movimientos no deben confundirse con una reordenación de
    canales normales; el orden relativo de canales no-Pluto sigue protegido.
    """
    ids = set()
    for index, linea in enumerate(lineas):
        if not linea.startswith("#EXTINF"):
            continue
        j = index + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1
        if j >= len(lineas):
            continue
        url = lineas[j].strip()
        if not es_url_pluto(url):
            continue
        # El ID de URL y tvg-id pueden ser distintos en fuentes externas.
        # Excluir ambos evita que una reubicación Pluto parezca reordenar un
        # canal normal cuando su tvg-id no coincide con el channel ID.
        channel_id = extraer_pluto_id(url)
        if channel_id:
            ids.add(channel_id)
        match = re.search(r'tvg-id="([^"]+)"', linea, re.I)
        tvg_id = match.group(1).strip().lower() if match else ""
        if tvg_id:
            ids.add(tvg_id)
    return ids


def cargar_catalogo_pluto_propio(session):
    """Carga LATAM/ES/MX y catálogos regionales extra solo para renovar tokens."""
    por_id = {}
    por_nombre = {}
    por_region = defaultdict(dict)
    errores = 0
    fuentes_ok = 0

    for fuente in FUENTES_PLUTO_CATALOGO:
        try:
            r = session.get(fuente, timeout=30)
            r.raise_for_status()
            canales = parsear_m3u(r.text)
            minimo = PLUTO_CATALOGO_MINIMOS.get(fuente, 1)
            if len(canales) < minimo:
                errores += 1
                print(
                    f"  -> Catálogo Pluto incompleto ({len(canales)}/{minimo}); "
                    f"se protege la maestra: {fuente}"
                )
                continue
            fuentes_ok += 1

            if fuente == FUENTE_PLUTO_ALTERNATIVAS:
                region = "mx"
            else:
                m_region = re.search(r"pluto_([a-z]+)\.m3u$", fuente)
                region = m_region.group(1) if m_region else "all"

            for canal in canales:
                url = canal["url"].strip()
                if not url:
                    continue
                nombre = normalizar(canal.get("nombre", ""))
                m_id = re.search(r'tvg-id="([^"]+)"', canal["extinf"], re.I)
                tvg_id = m_id.group(1).strip().lower() if m_id else ""
                url_id = extraer_pluto_id(url)

                # Guardar ambas identidades: algunos tvg-id son alias EPG y
                # no coinciden con el channel ID real incluido en la URL.
                ids = []
                if tvg_id:
                    ids.append(tvg_id)
                if url_id and url_id not in ids:
                    ids.append(url_id)

                # El parámetro country del JWT indica el mercado de entrega,
                # no necesariamente el nombre de la playlist regional. LATAM
                # publica señales con country=MX y country=CL; registrar esos
                # alias permite reconocer huérfanos expirados solo cuando el
                # catálogo que cubre ese mercado se descargó completo.
                regiones_cubiertas = {region}
                country_match = re.search(r"(?:[?&])country=([A-Za-z]{2})", url, re.I)
                if country_match:
                    regiones_cubiertas.add(country_match.group(1).lower())
                for cid in ids:
                    # LATAM aparece primero y gana en el catálogo global.
                    por_id.setdefault(cid, canal)
                    for region_alias in regiones_cubiertas:
                        por_region[region_alias].setdefault(cid, canal)
                if nombre:
                    por_nombre.setdefault(nombre, canal)
        except Exception as e:
            errores += 1
            print(f"  -> No se pudo cargar Pluto propio: {fuente} :: {e}")

    catalogo_completo = (
        errores == 0
        and fuentes_ok == len(FUENTES_PLUTO_CATALOGO)
        and bool(por_id)
    )
    return por_id, por_nombre, por_region, errores, catalogo_completo


def jwt_expirado_en_url(url, ahora=None):
    """Devuelve True solo cuando el JWT de la URL se puede leer y ya venció."""
    m = re.search(r"(?:[?&])jwt=([^&]+)", url or "", re.I)
    if not m:
        return False
    partes = m.group(1).split(".")
    if len(partes) < 2:
        return False
    payload = partes[1]
    payload += "=" * ((4 - len(payload) % 4) % 4)
    try:
        datos = json.loads(base64.urlsafe_b64decode(payload.encode("ascii")).decode("utf-8"))
        exp = datos.get("exp")
        if isinstance(exp, str) and exp.isdigit():
            exp = int(exp)
        return isinstance(exp, (int, float)) and exp <= (ahora or time.time())
    except Exception:
        return False

def jwt_necesita_renovacion_en_url(url, margen_segundos=5 * 60 * 60, ahora=None):
    """True si el JWT vence ahora o dentro del margen preventivo configurado."""
    m = re.search(r"(?:[?&])jwt=([^&]+)", url or "", re.I)
    if not m:
        return False
    partes = m.group(1).split(".")
    if len(partes) < 2:
        return False
    payload = partes[1]
    payload += "=" * ((4 - len(payload) % 4) % 4)
    try:
        datos = json.loads(base64.urlsafe_b64decode(payload.encode("ascii")).decode("utf-8"))
        exp = datos.get("exp")
        if isinstance(exp, str) and exp.isdigit():
            exp = int(exp)
        if not isinstance(exp, (int, float)):
            return False
        return exp <= (ahora if ahora is not None else time.time()) + max(0, margen_segundos)
    except Exception:
        return False


def reemplazar_pluto_tercero_por_propio(lineas, session):
    """
    Renueva TODAS las URLs Pluto con JWT en cada ejecución, aunque el token
    actual todavía tenga vigencia. Prioridad LATAM > ES > MX.
    Si no se obtiene un JWT nuevo y vigente para cualquier señal tokenizada,
    aborta la actualización completa: no publica tokens antiguos ni elimina
    canales por ausencia temporal en el catálogo.
    Todo lo que no sea Pluto se conserva exactamente.
    """
    por_id, por_nombre, por_region, errores_catalogo, catalogo_completo = (
        cargar_catalogo_pluto_propio(session)
    )
    propias = {canal["url"].strip() for canal in por_id.values()}
    salida = []
    reemplazados = 0
    expirados_eliminados = 0
    conservados_sin_reemplazo = 0
    ya_propios = 0
    sin_jwt_conservados = 0
    no_pluto = 0

    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            salida.append(lineas[i])
            i += 1
            continue

        extinf = lineas[i]
        nombre = extraer_nombre(extinf)
        bloque = [extinf]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            bloque.append(lineas[j])
            j += 1

        if j >= len(lineas) or not url_es_valida(lineas[j].strip()):
            salida.extend(bloque)
            i = j
            continue

        url = lineas[j].strip()
        bloque.append(url)
        j += 1

        if not es_url_pluto(url):
            salida.extend(bloque)
            no_pluto += 1
            i = j
            continue

        # Las alternativas MX externas (por ejemplo jmp2.uk/plu-...)
        # no contienen JWT y son enlaces estables de reconexión. No deben
        # reemplazarse por LATAM: se conservan como opciones independientes.
        if not re.search(r"(?:[?&])jwt=", url, re.I):
            salida.extend(bloque)
            sin_jwt_conservados += 1
            i = j
            continue

        # Rotación obligatoria en CADA Action: no se conserva ningún JWT,
        # aunque todavía esté vigente. Se exige una URL recién obtenida del
        # catálogo actual para evitar cortes y no depender de su expiración.

        m_id = re.search(r'tvg-id="([^"]+)"', extinf, re.I)
        tvg_id = m_id.group(1).strip().lower() if m_id else ""
        url_id = extraer_pluto_id(url)
        ids = []
        if tvg_id:
            ids.append(tvg_id)
        if url_id and url_id not in ids:
            ids.append(url_id)

        country = re.search(r'(?:[?&])country=([A-Za-z]{2})', url, re.I)
        region = country.group(1).lower() if country else ""

        # La prioridad real es LATAM > ES > MX, no el parámetro country
        # del JWT. Pluto LATAM suele emitir URLs con country=MX incluso para
        # canales agregados desde Chile o Argentina; consultar primero por
        # región convertía esas señales a la variante MX y podía degradar la
        # reproducción respecto de la lista LATAM independiente.
        reemplazo = None
        for cid in ids:
            reemplazo = por_id.get(cid)
            if reemplazo is not None:
                break
        if reemplazo is None and region in por_region:
            for cid in ids:
                reemplazo = por_region[region].get(cid)
                if reemplazo is not None:
                    break
        if reemplazo is None:
            reemplazo = por_nombre.get(normalizar(nombre))

        if reemplazo is not None and jwt_necesita_renovacion_en_url(reemplazo["url"].strip()):
            reemplazo = None

        if reemplazo is None:
            # Regla fail-closed global: ninguna Action conserva JWT antiguos,
            # ni siquiera si aún no vencen. Tampoco se elimina el canal.
            # Se cancela la publicación completa y permanece intacta la última
            # M3U válida hasta recuperar un token nuevo para esa identidad.
            raise RuntimeError(
                "Renovación Pluto bloqueada: "
                f"{nombre!r} ({region or 'mercado sin country'}) no tiene "
                "un token nuevo y vigente en el catálogo actual. "
                "Se conserva el canal y se aborta la publicación completa."
            )

        salida.extend(bloque[:-1])
        salida.append(reemplazo["url"].strip())
        reemplazados += 1
        i = j

    return salida, {
        "reemplazados": reemplazados,
        "eliminados_sin_reemplazo": expirados_eliminados,
        "expirados_eliminados": expirados_eliminados,
        "conservados_sin_reemplazo": conservados_sin_reemplazo,
        "ya_propios": ya_propios,
        "sin_jwt_conservados": sin_jwt_conservados,
        "no_pluto": no_pluto,
        "errores_catalogo": errores_catalogo,
        "catalogo_completo": catalogo_completo,
    }

def limpiar_pluto_antiguo(lineas, session):
    """
    Elimina SOLO entradas de la principal que coincidan con una entrada
    conocida de las fuentes Pluto antiguas.

    La coincidencia usa URL + nombre normalizado. Esto evita borrar por
    accidente un canal no-Pluto que comparta una URL con una fuente antigua.
    Las fuentes propias se cargan después, por lo que sus URLs pueden entrar
    de nuevo como reemplazo estable.
    """
    firmas_antiguas = defaultdict(set)
    errores = 0
    fuentes_ok = 0

    for fuente in FUENTES_PLUTO_ANTIGUAS:
        try:
            r = session.get(fuente, timeout=30)
            r.raise_for_status()
            canales = parsear_m3u(r.text)
            fuentes_ok += 1
            for canal in canales:
                url = canal["url"].strip()
                nombre = normalizar(canal.get("nombre", ""))
                if url and nombre:
                    firmas_antiguas[url].add(nombre)
        except Exception as e:
            errores += 1
            print(f"  -> No se pudo consultar Pluto antiguo: {fuente} :: {e}")

    if not firmas_antiguas:
        print("  -> No se obtuvo ninguna firma de Pluto antiguo; no se elimina nada.")
        return lineas, 0, errores

    salida = []
    eliminados = 0
    i = 0

    while i < len(lineas):
        if lineas[i].startswith("#EXTINF"):
            extinf = lineas[i]
            nombre = normalizar_nombre_canal(extraer_nombre(extinf))
            bloque = [extinf]
            j = i + 1

            while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
                bloque.append(lineas[j])
                j += 1

            if j < len(lineas) and url_es_valida(lineas[j].strip()):
                url = lineas[j].strip()
                bloque.append(url)
                j += 1

                if nombre in firmas_antiguas.get(url, set()):
                    eliminados += 1
                    i = j
                    continue

                salida.extend(bloque)
                i = j
                continue

        salida.append(lineas[i])
        i += 1

    print(
        f"  -> Fuentes Pluto antiguas consultadas correctamente: "
        f"{fuentes_ok}/{len(FUENTES_PLUTO_ANTIGUAS)}"
    )
    return salida, eliminados, errores

def destino_especial_total_otros(nombre, categoria, categorias):
    """Clasifica entradas heredadas de TOTAL/OTROS y evita recrear esas carpetas."""
    categoria_forzada = categoria_forzada_por_nombre(nombre)
    if categoria_forzada:
        return buscar_categoria_existente(categoria_forzada, categorias)
    texto = normalizar(f"{categoria or ''} {nombre or ''}")
    # Una marca explícita de país tiene prioridad sobre la temática.
    if re.search(r"\b(españa|espana|spain)\b", texto):
        destino_es = buscar_categoria_existente("España", categorias)
        if destino_es:
            return destino_es
    reglas = [
        (r"\b(anime|animacion|anime station|anime zone)\b", "Anime"),
        (r"\b(infantil|kids|kid|junior|nick jr|rugrats|bob esponja|babyfirst|chiquilines|dreiko)\b", "Infantiles"),
        (r"\b(novela|novelas)\b", "Novelas"),
        (r"\b(series?|csi|drama)\b", "Series"),
        (r"\b(cine|pelicula|peliculas|horrorfy|fmtv)\b", "Películas"),
        (r"\b(reality|masterchef|survivor|hell.?s kitchen)\b", "Reality"),
        (r"\b(deporte|deportes|sport|sports|velocidad|motorvision|futbol)\b", "Deportes"),
        (r"\b(retro|clasica|clasico)\b", "Retro"),
        (r"\b(paranormal|misterio|misterios|extraterrestre)\b", "Zona Paranormal"),
        (r"\b(investiga|investigacion|cops|forense)\b", "Investigación"),
        (r"\b(documental|documentales|cultural|culturales|saber mas|rt doc)\b", "Documentales"),
        (r"\b(quiz|curiosidad|curioso|vida real)\b", "Curiosidad"),
        (r"\b(estilo de vida|paisajes|encantador de perros|autos|cocinando|viajes)\b", "Estilo De Vida"),
        (r"\b(musica|music|musical)\b", "Música"),
        (r"\b(comedia|humor)\b", "Comedia"),
        (r"\b(south park)\b", "South Park"),
        (r"\b(religioso|religiosos|supreme master|ad venir)\b", "Religiosos"),
        (r"\b(noticias|noticia|news|aljazeera|dw |france 24|rt |hispantv|palestine|kan 11|tv5 monde|tvge)\b", "Noticieros"),
        (r"\b(fashiontv|fashion)\b", "Fashion"),
        (r"\b(platzi|cloudflare)\b", "Entretenimiento"),
    ]
    for patron, destino in reglas:
        if re.search(patron, texto):
            encontrado = buscar_categoria_existente(destino, categorias)
            if encontrado:
                return encontrado
    # Países explícitos solo si ya existe su carpeta.
    aliases_pais = {
        "bolivia": "Bolivia", "brasil": "Brasil", "brazil": "Brasil",
        "chile": "CHILE", "venezuela": "Venezuela", "el salvador": "El Salvador",
        "guatemala": "Guatemala", "honduras": "Honduras", "costa rica": "Costa Rica",
        "mexico": "México", "colombia": "Colombia", "ecuador": "Ecuador",
        "peru": "Perú", "argentina": "Argentina", "paraguay": "Paraguay",
        "republica dominicana": "República Dominicana", "espana": "España",
    }
    for alias, destino in aliases_pais.items():
        if re.search(rf"\b{re.escape(alias)}\b", texto):
            encontrado = buscar_categoria_existente(destino, categorias)
            if encontrado:
                return encontrado
    return None  # Nunca recrear General; lo no clasificable debe bloquearse.


def blindar_categoria_general(lineas):
    """Reclasifica General por temática o país; falla cerrado si no hay evidencia."""
    categorias = categorias_de_lineas(lineas)
    pais_por_sufijo = {
        "cl": "CHILE", "ar": "Argentina", "pe": "Perú", "bo": "Bolivia",
        "br": "Brasil", "co": "Colombia", "ec": "Ecuador", "ve": "Venezuela",
        "mx": "México", "py": "Paraguay", "uy": "Uruguay", "cr": "Costa Rica",
        "sv": "El Salvador", "hn": "Honduras", "gt": "Guatemala", "pa": "Panamá",
        "do": "República Dominicana", "es": "España",
    }
    tematicas = [
        (r"\b(anime|animacion)\b", "Anime"),
        (r"\b(infantil|kids|junior)\b", "Infantiles"),
        (r"\b(novela|novelas|telenovela)\b", "Novelas"),
        (r"\b(series?|drama)\b", "Series"),
        (r"\b(cine|peliculas?|movies?)\b", "Películas"),
        (r"\b(religioso|religiosos|audaz tv)\b", "Religiosos"),
        (r"\b(noticias|noticia|news)\b", "Noticieros"),
        (r"\b(deportes?|sports?|futbol)\b", "Deportes"),
        (r"\b(musica|music|radio)\b", "Música"),
        (r"\b(documentales?|cultura)\b", "Documentales"),
    ]
    salida = list(lineas)
    movidos = 0
    for i, extinf in enumerate(list(salida)):
        if not extinf.startswith("#EXTINF") or normalizar(extraer_categoria(extinf)) != "general":
            continue
        nombre = extraer_nombre(extinf)
        j = i + 1
        while j < len(salida) and salida[j].startswith("#") and not salida[j].startswith("#EXTINF"):
            j += 1
        url = salida[j].strip() if j < len(salida) else ""
        tvg_id = re.search(r'tvg-id="([^"]+)"', extinf, re.I)
        id_value = tvg_id.group(1).strip().lower() if tvg_id else ""
        audaz = (
            "cloud2.streaminglivehd.com" in url.lower()
            and re.search(r"/8264/8264/", url)
        ) or (id_value.endswith(".ve") and normalizar(nombre) == "audaz tv")
        destino = buscar_categoria_existente("Religiosos", categorias) if audaz else None
        if audaz and normalizar(nombre) == "vivo tv":
            coma = extinf.find(",")
            if coma >= 0:
                extinf = extinf[:coma + 1] + "Audaz TV (Venezuela)"
                salida[i] = extinf

        texto = normalizar(nombre)
        if not destino:
            for patron, categoria in tematicas:
                if re.search(patron, texto):
                    destino = buscar_categoria_existente(categoria, categorias)
                    if destino:
                        break

        if not destino and id_value and "." in id_value:
            categoria_pais = pais_por_sufijo.get(id_value.rsplit(".", 1)[-1])
            if categoria_pais:
                destino = buscar_categoria_existente(categoria_pais, categorias)

        if not destino:
            paises = (
                ("venezuela", "Venezuela"), ("peru", "Perú"), ("argentina", "Argentina"),
                ("ecuador", "Ecuador"), ("chile", "CHILE"), ("mexico", "México"),
                ("espana", "España"), ("bolivia", "Bolivia"), ("brasil", "Brasil"),
                ("colombia", "Colombia"), ("paraguay", "Paraguay"), ("uruguay", "Uruguay"),
                ("honduras", "Honduras"), ("guatemala", "Guatemala"), ("panama", "Panamá"),
                ("costa rica", "Costa Rica"), ("el salvador", "El Salvador"),
                ("republica dominicana", "República Dominicana"),
            )
            for pais, categoria in paises:
                if pais in texto:
                    destino = buscar_categoria_existente(categoria, categorias)
                    if destino:
                        break

        if not destino:
            raise RuntimeError(
                "GENERAL BLOQUEADO: no se pudo demostrar temática ni país para "
                f"{nombre!r} ({url}). No se crea General; requiere auditoría manual."
            )
        salida[i] = reemplazar_categoria(salida[i], destino)
        movidos += 1

    if any(
        linea.startswith("#EXTINF")
        and normalizar(extraer_categoria(linea)) == "general"
        for linea in salida
    ):
        raise RuntimeError("BLINDAJE FALLIDO: la categoría General sigue presente.")
    if movidos:
        print(f"[BLINDAJE GENERAL] {movidos} canales reclasificados; categoría General eliminada.")
    return salida


def limpiar_total_otros_y_sin_nombre(lineas):
    """
    Limpia TOTAL/OTROS definitivamente.
    - Si la misma URL existe en otra carpeta, elimina la copia TOTAL/OTROS.
    - Si TOTAL y OTROS contienen la misma URL, conserva una sola y la reclasifica.
    - Los únicos se reclasifican.
    - Nunca deja ni crea TOTAL/OTROS.
    """
    categorias = categorias_de_lineas(lineas)
    bloques = []
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            i += 1
            continue
        inicio = i
        extinf = lineas[i]
        categoria = extraer_categoria(extinf)
        nombre = extraer_nombre(extinf)
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1
        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            bloques.append({"start":inicio,"end":j+1,"extinf":extinf,"categoria":categoria,"nombre":nombre,"url":lineas[j].strip()})
            i=j+1
        else:
            i=j

    categorias_por_url = defaultdict(set)
    for b in bloques:
        if b["categoria"]:
            categorias_por_url[b["url"]].add(normalizar(b["categoria"]))

    eliminar = set()
    reemplazos = {}
    sin_nombre_eliminados = 0
    duplicados_eliminados = 0
    movidos = defaultdict(int)
    especial_vistos = set()

    for idx,b in enumerate(bloques):
        cat=normalizar(b["categoria"])
        if not b["categoria"]:
            eliminar.add(idx); sin_nombre_eliminados += 1; continue
        if cat not in {"total","otros"}:
            continue

        otras={x for x in categorias_por_url[b["url"]] if x not in {"total","otros"}}
        if otras:
            eliminar.add(idx); duplicados_eliminados += 1; continue

        # Si TOTAL y OTROS comparten URL, conservar solo la primera aparición.
        if b["url"] in especial_vistos:
            eliminar.add(idx); duplicados_eliminados += 1; continue
        especial_vistos.add(b["url"])

        destino=destino_especial_total_otros(b["nombre"],b["categoria"],categorias)
        if destino and normalizar(destino) not in {"total","otros"}:
            reemplazos[idx]=destino; movidos[destino]+=1
        else:
            raise RuntimeError(
                "CLASIFICACIÓN BLOQUEADA: canal heredado de TOTAL/OTROS sin "
                f"temática ni país verificable: {b['nombre']!r} ({b['url']})."
            )

    salida=[]; bloque_idx=0; i=0
    while i<len(lineas):
        if bloque_idx<len(bloques) and i==bloques[bloque_idx]["start"]:
            b=bloques[bloque_idx]; idx=bloque_idx; bloque_idx+=1
            if idx in eliminar:
                i=b["end"]; continue
            if idx in reemplazos:
                salida.append(reemplazar_categoria(b["extinf"],reemplazos[idx]))
                i=b["start"]+1; continue
            salida.extend(lineas[b["start"]:b["end"]]); i=b["end"]; continue
        salida.append(lineas[i]); i+=1

    return salida,{
        "sin_nombre_eliminados":sin_nombre_eliminados,
        "total_otros_duplicados_eliminados":duplicados_eliminados,
        "total_otros_movidos":sum(movidos.values()),
        "movidos_por_categoria":dict(movidos),
    }

def obtener_respuesta_fuente(session, url, timeout=30):
    """Descarga M3U.CL con variantes HTTP normales; no elude controles de acceso."""
    from urllib.parse import urlparse

    host = (urlparse(url).hostname or "").lower()
    if host != "m3u.cl" and not host.endswith(".m3u.cl"):
        respuesta = session.get(url, timeout=timeout)
        respuesta.raise_for_status()
        return respuesta

    variantes = [
        {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36",
         "Accept": "text/plain, application/vnd.apple.mpegurl, application/x-mpegURL, */*"},
        {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36",
         "Accept": "text/plain, application/vnd.apple.mpegurl, application/x-mpegURL, */*",
         "Referer": "https://m3u.cl/"},
        {"User-Agent": "IPTV-Chile-Source-Audit/1.0", "Accept": "*/*", "Referer": "https://m3u.cl/"},
    ]
    ultimo_error = None
    for headers in variantes:
        try:
            respuesta = session.get(url, timeout=timeout, headers=headers)
            respuesta.raise_for_status()
            if not respuesta.text.lstrip("\ufeff \r\n").startswith("#EXTM3U"):
                raise ValueError("M3U.CL respondió sin cabecera #EXTM3U")
            return respuesta
        except Exception as exc:
            ultimo_error = exc

    # M3U.CL publica la lista LATAM en su página, pero el archivo estático
    # puede faltar en su servidor. En ese caso se reconstruye desde los datos
    # públicos de esa misma página; nunca se sustituye por otra fuente.
    if urlparse(url).path.lower() == "/lista/latam.m3u":
        try:
            from m3ucl_html_fallback import LATAM_PAGE, build_latam_m3u

            pagina = session.get(LATAM_PAGE, timeout=timeout, headers=variantes[1])
            pagina.raise_for_status()
            contenido = build_latam_m3u(pagina.text)
            respuesta = requests.Response()
            respuesta.status_code = 200
            respuesta.url = getattr(pagina, "url", LATAM_PAGE)
            respuesta.encoding = "utf-8"
            respuesta._content = contenido
            return respuesta
        except Exception as fallback_error:
            ultimo_error = RuntimeError(
                f"endpoint M3U y fallback HTML oficial fallaron: {fallback_error}"
            )
    raise RuntimeError(f"M3U.CL no entregó una playlist válida tras {len(variantes)} variantes HTTP: {ultimo_error}")


def debe_omitir_identidad_pluto(fuente, identidad, ids_pluto_fuentes):
    """Omit duplicate IDs from regional catalogs, but keep distinct URLs from the curated alternative source."""
    return bool(
        identidad
        and identidad in ids_pluto_fuentes
        and fuente != FUENTE_PLUTO_COMPETENCIA
    )


def agregar_bloque(canal, destino, urls_globales, bloques):
    url = canal["url"].strip()
    if url in urls_globales:
        return False
    bloques.append({
        "categoria": destino,
        "bloque": construir_bloque(canal, destino),
    })
    urls_globales.add(url)
    return True

def sincronizar_enlaces_existentes(lineas, canales_destinados):
    return _sincronizar_enlaces_existentes(
        lineas,
        canales_destinados,
        normalizar=normalizar,
        normalizar_nombre=normalizar_nombre_canal,
        extraer_nombre=extraer_nombre,
        extraer_categoria=extraer_categoria,
        reemplazar_categoria=reemplazar_categoria,
        url_es_valida=url_es_valida,
    )


def insertar_bloques(lineas, bloques):
    if not bloques:
        return lineas
    resultado = list(lineas)
    agrupados = {}
    for item in bloques:
        clave = normalizar(item["categoria"])
        agrupados.setdefault(clave, {
            "categoria": item["categoria"],
            "bloques": [],
        })
        agrupados[clave]["bloques"].append(item["bloque"])

    posiciones = []
    for datos in agrupados.values():
        rango = encontrar_rango_categoria(resultado, datos["categoria"])
        if rango:
            posiciones.append((rango[1] + 1, datos["bloques"]))
        else:
            # Regla estricta: las fuentes complementan; nunca crean carpetas.
            # Si la categoría no existe en la principal, se omiten esos bloques.
            continue

    for posicion, bloques_cat in sorted(posiciones, key=lambda x: x[0], reverse=True):
        insertar = []
        for bloque in bloques_cat:
            insertar.extend(bloque)
        resultado[posicion:posicion] = insertar
    return resultado


def reubicar_bloques_pluto_sin_reordenar_principal(lineas):
    """
    Consolida físicamente los bloques Pluto en su carpeta destino.

    IMPORTANTE:
      - Solo se mueven bloques cuyo URL es Pluto.
      - Todo bloque no-Pluto conserva su orden relativo exacto.
      - Dentro de cada carpeta, los Pluto conservan su orden relativo.
      - No se aplica ningún orden global de carpetas.
      - No se cambian URLs, nombres, logos ni metadatos.
    """
    prefijo = []
    bloques = []
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            i += 1
            continue

        inicio = i
        extinf = lineas[i]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1

        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            bloque = lineas[inicio:j + 1]
            url_bloque = lineas[j].strip()
            identidad = extraer_pluto_id(url_bloque)
            if not identidad:
                m_identidad = re.search(r'tvg-id="([a-f0-9]{20,})"', extinf, re.I)
                identidad = m_identidad.group(1).lower() if m_identidad else ""
            bloques.append({
                "lineas": bloque,
                "categoria": extraer_categoria(extinf),
                "url": url_bloque,
                "id": identidad,
                "after": [],
                "original": len(bloques),
            })
            i = j + 1
        else:
            prefijo.extend(lineas[inicio:j])
            i = j

    pluto = [b for b in bloques if es_url_pluto(b["url"])]

    # Algunas alternativas MX usan CDN que no contiene "pluto" en la URL.
    # Si su nombre/ID corresponde a un canal base Pluto, se consideran parte
    # del mismo bloque para que no queden separadas en no_pluto.
    ids_base_pluto = {
        b["id"] for b in pluto if b.get("id")
    }
    nombres_base_pluto = {
        (normalizar(b["categoria"]), normalizar(extraer_nombre(b["lineas"][0])))
        for b in pluto
        if not re.search(r"\(OPCIÓN\s+\d+\)$", extraer_nombre(b["lineas"][0]), re.I)
    }
    for bloque in bloques:
        nombre = extraer_nombre(bloque["lineas"][0])
        m_opcion = re.search(r"\s*\(OPCIÓN\s+\d+\)$", nombre, re.I)
        if not m_opcion or bloque in pluto:
            continue
        nombre_base = re.sub(r"\s*\(OPCIÓN\s+\d+\)$", "", nombre, flags=re.I).strip()
        coincide_base = (
            (bloque.get("id") and bloque["id"] in ids_base_pluto)
            or (normalizar(bloque["categoria"]), normalizar(nombre_base)) in nombres_base_pluto
        )
        if coincide_base:
            pluto.append(bloque)

    if not pluto:
        return lineas, 0, {}

    no_pluto = [b for b in bloques if b not in pluto]

    # Agrupa cada OPCIÓN junto a su canal base usando el ID Pluto compartido.
    # Así el siguiente ciclo de actualización no separa las alternativas.
    pluto_principales = []
    for bloque in pluto:
        nombre = extraer_nombre(bloque["lineas"][0])
        es_opcion = bool(re.search(r"\(OPCIÓN\s+\d+\)$", nombre, re.I))
        if es_opcion:
            nombre_base = re.sub(r"\s*\(OPCIÓN\s+\d+\)$", "", nombre, flags=re.I).strip()
            base = next((
                candidato for candidato in pluto
                if candidato is not bloque
                and not re.search(r"\(OPCIÓN\s+\d+\)$", extraer_nombre(candidato["lineas"][0]), re.I)
                and normalizar(candidato["categoria"]) == normalizar(bloque["categoria"])
                and (
                    (bloque.get("id") and candidato.get("id") == bloque.get("id"))
                    or normalizar(extraer_nombre(candidato["lineas"][0])) == normalizar(nombre_base)
                )
            ), None)
            if base is not None:
                base["after"].append(bloque)
                continue
        pluto_principales.append(bloque)

    # Pluto por categoría, manteniendo exactamente el orden original.
    por_categoria = defaultdict(list)
    primera_original = {}
    for b in pluto_principales:
        clave = normalizar(b["categoria"])
        por_categoria[clave].append(b)
        primera_original.setdefault(clave, b["original"])

    # Posición de inserción: después del último bloque NO-Pluto de la
    # categoría. Si la categoría solo contiene Pluto, se conserva la
    # posición aproximada del primer Pluto que había en ella.
    inserciones = []
    for clave, pluto_bloques in por_categoria.items():
        indices_no_pluto = [
            idx for idx, b in enumerate(no_pluto)
            if normalizar(b["categoria"]) == clave
        ]

        if indices_no_pluto:
            posicion = indices_no_pluto[-1] + 1
        else:
            posicion = sum(
                1 for b in no_pluto
                if b["original"] < primera_original[clave]
            )

        inserciones.append((
            posicion,
            primera_original[clave],
            pluto_bloques,
        ))

    # Insertar de atrás hacia adelante para no alterar las posiciones
    # calculadas. En una misma posición se conserva el orden original
    # entre categorías Pluto.
    inserciones.sort(key=lambda x: (x[0], x[1]), reverse=True)
    resultado = list(no_pluto)
    movidos = 0
    por_categoria_movidos = defaultdict(int)

    posiciones_originales = {
        id(b): idx for idx, b in enumerate(bloques)
    }

    for posicion, _, pluto_bloques in inserciones:
        for offset, b in enumerate(pluto_bloques):
            resultado.insert(posicion + offset, b)
            if posiciones_originales[id(b)] != posicion + offset:
                movidos += 1
                por_categoria_movidos[b["categoria"]] += 1

    salida = list(prefijo)
    for b in resultado:
        salida.extend(b["lineas"])
        for alternativa in b.get("after", []):
            salida.extend(alternativa["lineas"])

    return salida, movidos, dict(por_categoria_movidos)

# Catálogo amplio de carpetas-país: todas se ordenan al final aunque aún
# no exista una fuente dedicada en PAIS_POR_FUENTE.
PAISES_ORDEN_FINAL = {
    "afganistan", "albania", "alemania", "andorra", "angola",
    "antigua y barbuda", "arabia saudita", "argelia", "argentina",
    "armenia", "australia", "austria", "azerbaiyan", "bahamas",
    "banglades", "barbados", "barein", "belgica", "belice", "benin",
    "bielorrusia", "birmania", "bolivia", "bosnia y herzegovina",
    "botsuana", "brasil", "brazil", "brunei", "bulgaria", "burkina faso",
    "burundi", "butan", "cabo verde", "camboya", "camerun", "canada",
    "catar", "chad", "chipre", "chile", "china", "colombia", "comoras",
    "corea del norte", "corea del sur", "costa de marfil", "costa rica",
    "croacia", "cuba", "dinamarca", "dominica", "ecuador", "egipto",
    "el salvador", "emiratos arabes unidos", "eritrea", "eslovaquia",
    "eslovenia", "espana", "spain", "estados unidos", "estonia",
    "esuatini", "etiopia", "filipinas", "finlandia", "fiyi", "francia",
    "gabon", "gambia", "georgia", "ghana", "granada", "grecia",
    "guatemala", "guinea", "guinea ecuatorial", "guinea-bisau", "guyana",
    "haiti", "honduras", "hungria", "india", "indonesia", "irak",
    "iran", "irlanda", "islandia", "islas marshall", "islas salomon",
    "israel", "italia", "jamaica", "japon", "jordania", "kazajistan",
    "kenia", "kirguistan", "kiribati", "kuwait", "laos", "lesoto",
    "letonia", "libano", "liberia", "libia", "liechtenstein", "lituania",
    "luxemburgo", "madagascar", "malasia", "malaui", "maldivas", "mali",
    "malta", "marruecos", "mauricio", "mauritania", "mexico", "micronesia",
    "moldavia", "monaco", "mongolia", "montenegro", "mozambique", "namibia",
    "nauru", "nepal", "nicaragua", "niger", "nigeria", "noruega",
    "nueva zelanda", "oman", "paises bajos", "pakistan", "palaos",
    "palestina", "panama", "papua nueva guinea", "paraguay", "peru",
    "polonia", "portugal", "puerto rico", "reino unido", "republica centroafricana",
    "republica checa", "republica democratica del congo",
    "republica dominicana", "ruanda", "rumania", "rusia", "samoa",
    "san cristobal y nieves", "san marino", "san vicente y las granadinas",
    "santa lucia", "santo tome y principe", "senegal", "serbia",
    "seychelles", "sierra leona", "singapur", "siria", "somalia",
    "sri lanka", "sudafrica", "sudan", "sudan del sur", "suecia",
    "suiza", "surinam", "tailandia", "taiwan", "tanzania", "tayikistan",
    "timor oriental", "togo", "tonga", "trinidad y tobago", "tunez",
    "turkmenistan", "turquia", "tuvalu", "ucrania", "uganda", "uruguay",
    "uzbekistan", "vanuatu", "vaticano", "venezuela", "vietnam", "yemen",
    "yibuti", "zambia", "zimbabue",
}
ORDEN_PAISES_SOLICITADO = [
    "espana", "argentina", "peru", "bolivia", "venezuela", "ecuador",
    "costa rica", "colombia", "mexico", "brasil", "republica dominicana",
    "paraguay", "honduras", "guatemala", "el salvador", "panama", "uruguay",
]
ORDEN_PAISES_INDICE = {pais: indice for indice, pais in enumerate(ORDEN_PAISES_SOLICITADO)}
ALIASES_PAISES_ORDEN = {"spain": "espana", "brazil": "brasil"}

def indice_orden_pais(categoria):
    clave = normalizar(categoria)
    if clave.startswith("el salvador"):
        clave = "el salvador"
    clave = ALIASES_PAISES_ORDEN.get(clave, clave)
    return ORDEN_PAISES_INDICE.get(clave, len(ORDEN_PAISES_SOLICITADO))


# Alias de países: evita que "Brasil/Brazil" o "España/Spain" terminen
# en bloques físicos separados. La categoría visible queda en español.
PAISES_CANONICOS = {
    "brazil": "brasil",
    "spain": "espana",
}

# Alias físicos que nunca deben volver a generar carpetas separadas.
CATEGORIAS_CANONICAS = {
    "el salvador - tcs": "el salvador",
    "documentales y cultura": "documentales",
}


def limpiar_pluto_categorias_canonicas(lineas, session, identidades_protegidas=None):
    """Alinea categorías canónicas sin borrar señales históricas protegidas."""
    try:
        r = session.get(FUENTE_PLUTO_CANONICA, timeout=30)
        r.raise_for_status()
        fuente = parsear_m3u(r.text)
    except Exception as e:
        print(f"  -> AVISO: no se pudo consultar Pluto LATAM para la limpieza canónica: {e}")
        return lineas, 0, 0

    identidades_protegidas = set(identidades_protegidas or ())
    canonicos = {}
    for canal in fuente:
        cat = normalizar(canal.get("categoria", ""))
        if cat not in PLUTO_CATEGORIAS_CANONICAS:
            continue
        identidad = identidad_pluto(canal.get("extinf", ""), canal.get("url", ""))
        if identidad:
            canonicos.setdefault(identidad, canal.get("categoria", ""))

    # La fuente curada amplía Competencia sin importar catálogos completos de otros mercados.
    # Si falla, se conserva la maestra sin borrar canales.
    if FUENTE_PLUTO_COMPETENCIA:
        try:
            r_curada = session.get(FUENTE_PLUTO_COMPETENCIA, timeout=30)
            r_curada.raise_for_status()
            for canal in parsear_m3u(r_curada.text):
                cat = normalizar(canal.get("categoria", ""))
                if cat not in PLUTO_CATEGORIAS_CANONICAS:
                    continue
                identidad = identidad_pluto(canal.get("extinf", ""), canal.get("url", ""))
                if identidad:
                    canonicos.setdefault(identidad, canal.get("categoria", ""))
        except Exception as e:
            print(f"  -> AVISO: no se pudo cargar Competencia curada; no se eliminan canales: {e}")
            return lineas, 0, 0

    if not canonicos:
        return lineas, 0, 0

    salida = []
    eliminados = 0
    movidos = 0
    preservados_sin_catalogo = 0
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            salida.append(lineas[i])
            i += 1
            continue

        extinf = lineas[i]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1

        if j >= len(lineas) or not url_es_valida(lineas[j].strip()):
            salida.extend(lineas[i:j])
            i = j
            continue

        bloque = list(lineas[i:j + 1])
        cat = normalizar(extraer_categoria(extinf))

        if cat in PLUTO_CATEGORIAS_CANONICAS and es_url_pluto(lineas[j].strip()):
            identidad = identidad_pluto(extinf, lineas[j].strip())
            destino = canonicos.get(identidad)
            if not destino:
                if identidad in identidades_protegidas:
                    # Una fuente canónica incompleta no puede borrar una entrada
                    # que ya estaba publicada en la maestra de referencia.
                    preservados_sin_catalogo += 1
                    salida.extend(bloque)
                else:
                    # Las altas nuevas no autorizadas siguen sujetas a la
                    # limpieza canónica; no se relaja el filtro general.
                    eliminados += 1
                i = j + 1
                continue
            if normalizar(extraer_categoria(extinf)) != normalizar(destino):
                bloque[0] = reemplazar_categoria(extinf, destino)
                movidos += 1

        salida.extend(bloque)
        i = j + 1

    if preservados_sin_catalogo:
        print(
            "[PLUTO CANÓNICO] Señales históricas conservadas por ausencia "
            f"en el catálogo actual: {preservados_sin_catalogo}."
        )
    return salida, eliminados, movidos



def obtener_ids_pluto_canonicos(session):
    """Obtiene IDs canónicos de Retro/Paranormal desde LATAM y Competencia curada."""
    ids = set()
    try:
        r = session.get(FUENTE_PLUTO_CANONICA, timeout=30)
        r.raise_for_status()
        for canal in parsear_m3u(r.text):
            if normalizar(canal.get("categoria", "")) not in PLUTO_CATEGORIAS_CANONICAS:
                continue
            identidad = identidad_pluto(canal.get("extinf", ""), canal.get("url", ""))
            if identidad:
                ids.add(identidad)
    except Exception as e:
        print(f"  -> AVISO: no se pudo cargar el catálogo canónico Pluto LATAM: {e}")
    if FUENTE_PLUTO_COMPETENCIA:
        try:
            r_curada = session.get(FUENTE_PLUTO_COMPETENCIA, timeout=30)
            r_curada.raise_for_status()
            for canal in parsear_m3u(r_curada.text):
                if normalizar(canal.get("categoria", "")) not in PLUTO_CATEGORIAS_CANONICAS:
                    continue
                identidad = identidad_pluto(canal.get("extinf", ""), canal.get("url", ""))
                if identidad:
                    ids.add(identidad)
        except Exception as e:
            print(f"  -> AVISO: no se pudo cargar el catálogo curado de Competencia: {e}")
    return ids


def limpiar_extinf_huerfanos(lineas):
    """Elimina EXTINF sin URL causado por bloques consecutivos mal formados."""
    salida = []
    i = 0
    eliminados = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            salida.append(lineas[i])
            i += 1
            continue
        inicio = i
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1
        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            salida.extend(lineas[inicio:j + 1])
            i = j + 1
        else:
            eliminados += 1
            i = inicio + 1
    return salida, eliminados


def limpiar_duplicados_globales_y_carpetas_especiales(lineas):
    """
    Auditoría final de integridad:
      - elimina URLs exactas repetidas;
      - Telemundo Noticias y Sky Sports tienen prioridad si una misma URL
        aparece también en otra carpeta;
      - NO reclasifica canales por nombre (CNN, Women's Sports Network, etc.).
    """
    bloques = []
    prefijo = []
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            i += 1
            continue

        inicio = i
        extinf = lineas[i]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1

        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            bloques.append({
                "lineas": lineas[inicio:j + 1],
                "extinf": extinf,
                "categoria": extraer_categoria(extinf),
                "nombre": extraer_nombre(extinf),
                "url": lineas[j].strip(),
                "orden": len(bloques),
            })
            i = j + 1
        else:
            prefijo.extend(lineas[inicio:j])
            i = j

    # Carpetas especiales: solo conservan sus señales propias.
    bloques_filtrados = []
    for b in bloques:
        cat = normalizar(b["categoria"])
        nombre = normalizar(b["nombre"])

        if cat == "telemundo noticias":
            if not (
                nombre.startswith("telemundo noticias")
                or nombre == "telemundo live stream schedule"
            ):
                continue

        if cat == "sky sports":
            if not nombre.startswith("sky sports"):
                continue

        if cat in CATEGORIAS_PAIS_NO_AUTORIZADAS:
            continue

        bloques_filtrados.append(b)

    bloques = bloques_filtrados

    preferidos = {}
    for b in bloques:
        cat = normalizar(b["categoria"])
        if cat in {"telemundo noticias", "sky sports"}:
            preferidos.setdefault(b["url"], b)

    vistos = set()
    duplicados = 0
    salida = list(prefijo)

    for b in bloques:
        if b["url"] in preferidos and preferidos[b["url"]] is not b:
            duplicados += 1
            continue
        if b["url"] in vistos:
            duplicados += 1
            continue
        vistos.add(b["url"])
        salida.extend(b["lineas"])

    return salida, duplicados, {}


def ordenar_y_normalizar_carpetas(lineas):
    """
    Ordena y normaliza las carpetas de la principal sin cambiar URLs.

    Reglas:
      - CHILE queda primero.
      - INFANTIL e INFANTILES se unifican en INFANTILES.
      - TEEN se unifica en INFANTILES.
      - NOTICIAS se unifica en INFORMATIVOS.
      - Las carpetas de países, incluido El Salvador - TCS, quedan al final.
      - Dentro de cada carpeta se conserva el orden actual de sus canales.
    """
    bloques = []
    prefijo = []
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            i += 1
            continue

        inicio = i
        extinf = lineas[i]
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1

        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            bloques.append({
                "extinf": extinf,
                "nombre": extraer_nombre(extinf),
                "categoria": extraer_categoria(extinf),
                "lineas": lineas[inicio:j + 1],
                "orden": len(bloques),
            })
            i = j + 1
        else:
            prefijo.extend(lineas[inicio:j])
            i = j

    # UNIFICACIÓN FIJA: El Salvador TCS + El Salvador -> EL Salvador.
    # Solo actúa si al menos una variante ya existe; nunca crea una carpeta
    # desde cero.
    el_salvador_variantes = {
        normalizar("el salvador"),
        normalizar("el salvador - tcs"),
        normalizar("el salvador tcs"),
    }
    el_salvador_habilitado = any(
        normalizar(b["categoria"]) in el_salvador_variantes
        for b in bloques
    )
    if el_salvador_habilitado:
        for b in bloques:
            if normalizar(b["categoria"]) in el_salvador_variantes:
                b["categoria"] = "EL Salvador"
                b["extinf"] = reemplazar_categoria(b["extinf"], "EL Salvador")
                b["lineas"][0] = b["extinf"]

    categorias = []
    grupos = {}
    cambios = {
        "infantil_a_infantiles": 0,
        "teen_a_infantiles": 0,
        "noticias_a_informativos": 0,
    }

    # Determinar primero las categorías canónicas existentes.
    cat_infantiles = next(
        (b["categoria"] for b in bloques
         if normalizar(b["categoria"]) == "infantiles"),
        None,
    )
    cat_informativos = next(
        (b["categoria"] for b in bloques
         if normalizar(b["categoria"]) in {"noticieros", "informativos"}),
        None,
    )

    for b in bloques:
        cat_norm = normalizar(b["categoria"])
        destino = b["categoria"]

        if cat_norm in {"infantil", "infantiles", "teen"} and cat_infantiles:
            destino = cat_infantiles
            if cat_norm == "infantil":
                cambios["infantil_a_infantiles"] += 1
            elif cat_norm == "teen":
                cambios["teen_a_infantiles"] += 1

        elif cat_norm == "noticias" and cat_informativos:
            destino = cat_informativos
            cambios["noticias_a_informativos"] += 1

        elif cat_norm == "documentales":
            destino_doc = buscar_categoria_existente("Documentales", [x["categoria"] for x in bloques])
            if destino_doc:
                destino = destino_doc

        if destino != b["categoria"]:
            b["extinf"] = reemplazar_categoria(b["extinf"], destino)
            b["lineas"][0] = b["extinf"]
            b["categoria"] = destino

        clave = normalizar(destino)
        # Unificar alias de categorías antes de crear el grupo físico.
        clave_canonica = CATEGORIAS_CANONICAS.get(clave, clave)
        clave_canonica = PAISES_CANONICOS.get(clave_canonica, clave_canonica)
        if clave_canonica != clave:
            nombres_canonicos = {
                "el salvador": "El Salvador",
                "documentales y cultura": "Documentales",
                "brasil": "Brasil",
                "espana": "España",
            }
            destino_canonico = nombres_canonicos.get(clave_canonica, destino)
            existente_canonico = buscar_categoria_existente(destino_canonico, [x["categoria"] for x in bloques])
            if existente_canonico:
                destino_canonico = existente_canonico
                b["extinf"] = reemplazar_categoria(b["extinf"], destino_canonico)
                b["lineas"][0] = b["extinf"]
                b["categoria"] = destino_canonico
                destino = destino_canonico
                clave = clave_canonica

        if clave not in grupos:
            grupos[clave] = {
                "categoria": destino,
                "bloques": [],
                "primera_orden": b["orden"],
            }
            categorias.append(clave)
        grupos[clave]["bloques"].append(b)

    # Orden maestro ACTUAL. Se obtuvo de la última estructura correcta
    # antes de la reorganización accidental. NO usar la lista antigua como
    # plantilla de carpetas: solo sirve para auditar dónde pertenece cada canal.
    ORDEN_MAESTRO_ACTUAL = [
        "chile",
        "anime",
        "competencia",
        "infantiles",
        "entretenimiento",
        "peliculas",
        "entretenimiento premium",
        "peliculas premium",
        "documentales",
        "doramas",
        "comedia",
        "south park",
        "noticieros",
        "deportes",
        "musica",
        "reality",
        "retro",
        "series",
        "novelas",
        "cine",
        "cultura",
        "curiosidad",
        "fashion",
        "investigacion",
        "estilo de vida",
        "zona paranormal",
        "lg channels",
        "dsports",
        "espn",
        "fifa+",
        "fox",
        "fox sports",
        "movistar deportes",
        "sky sports",
        "sony channels",
        "tigo sports / fox",
        "win sports",
        "canela tv",
        "rakuten tv",
        "run:time tv",
        "freetv",
        "religiosos",
    ]
    orden_indice = {cat: i for i, cat in enumerate(ORDEN_MAESTRO_ACTUAL)}

    # Los países van al final en el orden editorial explícito; otros países
    # reconocidos se mantienen después, conservando su orden de primera aparición.
    def prioridad(cat_key, primera_orden):
        if cat_key in orden_indice:
            return (10, orden_indice[cat_key])
        clave_pais = "el salvador" if cat_key.startswith("el salvador") else ALIASES_PAISES_ORDEN.get(cat_key, cat_key)
        if clave_pais in ORDEN_PAISES_INDICE:
            return (100, ORDEN_PAISES_INDICE[clave_pais])
        if cat_key in PAISES_ORDEN_FINAL:
            return (101, primera_orden)
        return (50, primera_orden)

    grupos_ordenados = sorted(
        grupos.values(),
        key=lambda g: prioridad(normalizar(g["categoria"]), g["primera_orden"]),
    )

    salida = list(prefijo)
    for grupo in grupos_ordenados:
        for b in grupo["bloques"]:
            salida.extend(b["lineas"])

    return salida, cambios


def consolidar_bloques_por_categoria(lineas):
    """Fusión final determinista: una sola sección física por categoría."""
    prefijo = []
    grupos = {}
    orden = []
    i = 0

    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not grupos:
                prefijo.append(lineas[i])
            i += 1
            continue

        inicio = i
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1

        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            bloque = lineas[inicio:j + 1]
            categoria = extraer_categoria(lineas[i])
            clave = normalizar(categoria)
            if clave not in grupos:
                grupos[clave] = {"categoria": categoria, "bloques": []}
                orden.append(clave)
            grupos[clave]["bloques"].append(bloque)
            i = j + 1
        else:
            i = j

    salida = list(prefijo)
    for clave in orden:
        for bloque in grupos[clave]["bloques"]:
            salida.extend(bloque)

    return salida, len(orden)


def extraer_bloques_no_pluto_por_url(lineas):
    """Captura el estado inicial no-Pluto para impedir pérdidas accidentales."""
    resultado = {}
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            i += 1
            continue
        inicio = i
        j = i + 1
        while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
            j += 1
        if j < len(lineas) and url_es_valida(lineas[j].strip()):
            bloque = lineas[inicio:j + 1]
            url = lineas[j].strip()
            if not es_url_pluto(url):
                resultado.setdefault(url, bloque)
        i = j + 1 if j < len(lineas) and url_es_valida(lineas[j].strip()) else j
    return resultado


def restaurar_no_pluto_existente(lineas, iniciales):
    """
    Restaura canales históricos que desaparecieron por una limpieza accidental.

    Una URL antigua no se restaura si la misma identidad sigue publicada con
    una URL nueva. Así la autorrenovación de enlaces no vuelve a introducir
    streams obsoletos como duplicados.
    """
    # Compatibilidad: algunos callers históricos y pruebas entregan la M3U
    # completa; el orquestador nuevo entrega el índice URL -> bloque.
    # Normalizar aquí evita AttributeError y mantiene una sola ruta de restauración.
    if isinstance(iniciales, (list, tuple)):
        iniciales = extraer_bloques_no_pluto_por_url(iniciales)
    elif not isinstance(iniciales, dict):
        raise TypeError(
            "iniciales debe ser una M3U (lista de líneas) o un mapa URL -> bloque"
        )

    urls_actuales = mapa_urls_principal(lineas)
    categorias = categorias_de_lineas(lineas)
    bloques_por_categoria = defaultdict(list)
    ids_actuales = set()
    nombres_actuales = defaultdict(set)

    # Índice de identidades ya presentes en la salida actual.
    for bloque_actual in extraer_bloques_no_pluto_por_url(lineas).values():
        extinf_actual = bloque_actual[0]
        match_actual = re.search(r'tvg-id="([^"]+)"', extinf_actual, re.I)
        id_actual = normalizar(match_actual.group(1)) if match_actual and match_actual.group(1).strip() else ""
        nombre_actual = normalizar_nombre_canal(extraer_nombre(extinf_actual))
        categoria_actual = normalizar(extraer_categoria(extinf_actual))
        if id_actual:
            ids_actuales.add(id_actual)
        if nombre_actual:
            nombres_actuales[(categoria_actual, nombre_actual)].add(id_actual)

    restaurados = 0
    for url, bloque in iniciales.items():
        if url in urls_actuales:
            continue

        extinf = bloque[0]
        match = re.search(r'tvg-id="([^"]+)"', extinf, re.I)
        id_anterior = normalizar(match.group(1)) if match and match.group(1).strip() else ""
        nombre_anterior = normalizar_nombre_canal(extraer_nombre(extinf))
        categoria_anterior = normalizar(extraer_categoria(extinf))

        # Una URL primaria antigua no se resucita si el ID sigue presente.
        # Las alternativas explícitas [Opc.N] sí se conservan como opciones independientes.
        es_alternativa = bool(re.search(
            r"\[\s*(?:opc(?:i[oó]n)?\.?|option)\s*\d+\s*\]|\(\s*(?:opci[oó]n|option)\s*\d+\s*\)",
            extinf,
            re.I,
        ))
        if id_anterior and id_anterior in ids_actuales and not es_alternativa:
            continue

        # Sin ID estable, solo se acepta una coincidencia inequívoca por
        # nombre+categoría y cuando una de las dos versiones carece de ID.
        candidatos = nombres_actuales.get((categoria_anterior, nombre_anterior), set())
        if nombre_anterior and len(candidatos) == 1:
            id_actual = next(iter(candidatos))
            if not id_anterior or not id_actual:
                continue

        categoria_original = extraer_categoria(extinf)
        categoria_normalizada = normalizar(categoria_original)
        # Estas categorías se eliminan mediante reglas explícitas del proyecto;
        # la protección de no-regresión no debe resucitarlas.
        if (
            not categoria_normalizada
            or categoria_normalizada in {"total", "otros", "telemundo noticias", "sky sports"}
            or categoria_normalizada in CATEGORIAS_PAIS_NO_AUTORIZADAS
        ):
            continue

        destino = buscar_categoria_existente(categoria_original, categorias)

        # Si la carpeta histórica ya no existe, conservar el canal en su
        # categoría original al final de la M3U en vez de eliminarlo.
        if not destino:
            aliases = {
                "chile": "CHILE",
                "infantil": "INFANTILES",
                "teen": "INFANTILES",
                "noticias": "NOTICIEROS",
                "informativos": "NOTICIEROS",
                "tecnologia": "ENTRETENIMIENTO",
            }
            destino = buscar_categoria_existente(
                aliases.get(normalizar(categoria_original), categoria_original),
                categorias,
            ) or categoria_original

        if not destino:
            continue

        bloque_restaurado = list(bloque)
        bloque_restaurado[0] = reemplazar_categoria(extinf, destino)
        bloques_por_categoria[destino].append(bloque_restaurado)
        urls_actuales.add(url)
        restaurados += 1

    for categoria, bloques in bloques_por_categoria.items():
        rango = encontrar_rango_categoria(lineas, categoria)
        insertar = []
        for bloque in bloques:
            insertar.extend(bloque)
        if not rango:
            # La carpeta original ya no existe en el catálogo actual: reactivar
            # el group-title histórico al final de la playlist.
            lineas.extend(insertar)
            categorias.add(normalizar(categoria))
            continue
        # rango[1] apunta al último EXTINF, no al final del bloque.
        # Avanzar hasta la URL para no insertar metadatos entre EXTINF y stream.
        posicion = rango[1] + 1
        while posicion < len(lineas) and lineas[posicion].startswith("#") and not lineas[posicion].startswith("#EXTINF"):
            posicion += 1
        if posicion < len(lineas) and url_es_valida(lineas[posicion].strip()):
            posicion += 1
        lineas[posicion:posicion] = insertar

    return lineas, restaurados


def firma_orden_canales(lineas):
    """Orden de primera aparición por tvg-id o por grupo/nombre cuando falta."""
    orden = []
    vistos = set()
    for linea in lineas:
        if not linea.startswith("#EXTINF"):
            continue
        match = re.search(r'tvg-id="([^"]+)"', linea, re.I)
        channel_id = tvg_id_valido(match.group(1)) if match and match.group(1).strip() else ""
        if channel_id:
            clave = "id:" + channel_id
        else:
            clave = "name:" + normalizar(extraer_categoria(linea)) + ":" + normalizar_nombre_canal(extraer_nombre(linea))
        if clave != "name::" and clave not in vistos:
            vistos.add(clave)
            orden.append(clave)
    return orden


def restaurar_orden_original_por_categoria(lineas, lineas_anteriores, categorias_reordenables=None, ids_pluto=None):
    """Restaura el orden previo de canales existentes y deja los nuevos al final.

    La principal puede fusionar carpetas o reubicar canales durante la
    normalización. Este paso conserva el orden relativo de todas las URLs que
    ya estaban publicadas, agrega los canales nuevos después y mantiene Pluto
    al final de cada categoría según su regla específica.
    """
    categorias_especiales = {
        normalizar(x) for x in (categorias_reordenables or set())
    }
    ids_pluto = {str(x).strip().lower().removeprefix("id:") for x in (ids_pluto or set())}

    def extraer_bloques(contenido):
        prefijo = []
        bloques = []
        i = 0
        while i < len(contenido):
            if not contenido[i].startswith("#EXTINF"):
                if not bloques:
                    prefijo.append(contenido[i])
                i += 1
                continue
            inicio = i
            j = i + 1
            while j < len(contenido) and contenido[j].startswith("#") and not contenido[j].startswith("#EXTINF"):
                j += 1
            if j < len(contenido) and url_es_valida(contenido[j].strip()):
                extinf = contenido[inicio]
                bloques.append({
                    "categoria": normalizar(extraer_categoria(extinf)),
                    "url": contenido[j].strip(),
                    "lineas": contenido[inicio:j + 1],
                    "orden_actual": len(bloques),
                    "tvg_id": (
                        tvg_id_valido(re.search(r'tvg-id="([^"]+)"', extinf, re.I).group(1))
                        if re.search(r'tvg-id="([^"]+)"', extinf, re.I)
                        else ""
                    ),
                })
                i = j + 1
            else:
                i = j
        return prefijo, bloques

    _, anteriores = extraer_bloques(lineas_anteriores)
    prefijo, actuales = extraer_bloques(lineas)
    if not actuales:
        return lineas

    def categoria_canonica(categoria):
        key = normalizar(categoria)
        key = normalizar(CATEGORIAS_CANONICAS.get(key, key))
        key = normalizar(PAISES_CANONICOS.get(key, key))
        return key

    # Si una fuente entrega varias señales con IDs distintos bajo el mismo
    # nombre (p. ej. Canal Capital | CO, IDs 115 y 495), no deben heredar
    # todas la posición de un único alias histórico sin ID. Cada ID conserva
    # su posición propia; el fallback por nombre queda reservado al caso
    # inequívoco de una sola señal actual con ID (p. ej. C y G TV).
    ids_actuales_por_nombre = defaultdict(set)
    for bloque_actual in actuales:
        extinf_actual = bloque_actual["lineas"][0]
        id_actual, nombre_actual = (
            tvg_id_valido(re.search(r'tvg-id="([^"]+)"', extinf_actual, re.I).group(1))
            if re.search(r'tvg-id="([^"]+)"', extinf_actual, re.I)
            else "",
            normalizar_nombre_canal(extraer_nombre(extinf_actual)),
        )
        if id_actual and nombre_actual:
            ids_actuales_por_nombre[
                (categoria_canonica(extraer_categoria(extinf_actual)), nombre_actual)
            ].add(id_actual)

    def identidad(extinf):
        match = re.search(r'tvg-id="([^"]+)"', extinf, re.I)
        channel_id = tvg_id_valido(match.group(1)) if match and match.group(1).strip() else ""
        nombre = normalizar_nombre_canal(extraer_nombre(extinf))
        return channel_id, nombre

    # Índices separados por ID y nombre. El nombre solo sirve de fallback
    # cuando una de las dos versiones carece de tvg-id; dos IDs distintos
    # nunca heredan el orden por compartir una etiqueta.
    orden_por_categoria_id = defaultdict(list)
    orden_por_categoria_nombre = defaultdict(list)
    orden_por_categoria_url = defaultdict(list)
    identidad_anterior = []
    opciones_sin_base = defaultdict(list)
    categorias_con_base = set()

    def registrar_rango_original(categoria_original, channel_id, nombre, index, item):
        if channel_id:
            orden_por_categoria_id[(categoria_original, channel_id)].append(index)
        if nombre:
            orden_por_categoria_nombre[(categoria_original, nombre)].append(index)
        url_original = (item.get("url") or "").strip()
        if url_original:
            orden_por_categoria_url[(categoria_original, url_original)].append(index)

    for index, item in enumerate(anteriores):
        extinf = item["lineas"][0]
        categoria_original = categoria_canonica(extraer_categoria(extinf))
        channel_id, nombre = identidad(extinf)
        identidad_anterior.append((categoria_original, channel_id, nombre, index))
        nombre_original = extraer_nombre(extinf)
        es_alternativa_original = (
            bool(re.search(
                r"(?:\[\s*(?:opc(?:ion)?\.?|option)\s*\d+\s*\]|"
                r"\(\s*(?:opc(?:ion)?\.?|option)\s*\d+\s*\))$",
                nombre_original,
                re.I,
            ))
            and not bool(re.match(
                r"^cartoonito\s+hd\s*\(\s*opc\.?\s*\d+\s*\)$",
                nombre_original,
                re.I,
            ))
        )
        clave_nombre = (categoria_original, nombre)
        if es_alternativa_original:
            opciones_sin_base[clave_nombre].append((index, channel_id, item))
            continue
        categorias_con_base.add(clave_nombre)
        registrar_rango_original(categoria_original, channel_id, nombre, index, item)

    # Si la maestra histórica solo tenía alternativas y no un canal base,
    # la primera opción actúa como ancla de posición. Si sí existía base, las
    # alternativas nunca adelantan el grupo respecto de ese canal principal.
    for clave_nombre, opciones in opciones_sin_base.items():
        if clave_nombre in categorias_con_base or not opciones:
            continue
        index, channel_id, item = min(opciones, key=lambda value: value[0])
        registrar_rango_original(clave_nombre[0], channel_id, clave_nombre[1], index, item)

    grupos = {}
    orden_grupos = []
    for bloque in actuales:
        categoria = bloque["categoria"]
        if categoria not in grupos:
            grupos[categoria] = []
            orden_grupos.append(categoria)
        grupos[categoria].append(bloque)

    salida = list(prefijo)
    for categoria in orden_grupos:
        bloques = grupos[categoria]
        if categoria in categorias_especiales:
            ordenados = bloques
        else:
            es_bloque_pluto = lambda b: (
                es_url_pluto(b["url"])
                or (b.get("tvg_id") and b["tvg_id"] in ids_pluto)
                or (extraer_pluto_id(b["url"]) in ids_pluto)
            )
            pluto = [b for b in bloques if es_bloque_pluto(b)]
            normales = [b for b in bloques if not es_bloque_pluto(b)]
            for bloque in normales:
                extinf = bloque["lineas"][0]
                categoria_actual = categoria_canonica(extraer_categoria(extinf))
                channel_id, nombre = identidad(extinf)
                # La URL exacta es la identidad más fuerte para conservar posición:
                # el proveedor puede cambiar tvg-id o corregir el nombre visible.
                url_candidates = orden_por_categoria_url.get(
                    (categoria_actual, bloque["url"].strip()),
                    [],
                ) if bloque.get("url") else []
                ranks = url_candidates if len(url_candidates) == 1 else []
                if not ranks:
                    ranks = (
                        list(orden_por_categoria_id.get((categoria_actual, channel_id), []))
                        if channel_id else []
                    )
                if ranks:
                    # Un tvg-id puede ser reasignado por una fuente aunque solo
                    # exista una aparición histórica. El ID por sí solo no basta:
                    # exige que también coincida el nombre normalizado.
                    coincidencias_id_nombre = [
                        idx for idx in ranks
                        if identidad_anterior[idx][2] == nombre
                    ]
                    ranks = (
                        [min(coincidencias_id_nombre)]
                        if coincidencias_id_nombre
                        else []
                    )
                if nombre:
                    candidates = orden_por_categoria_nombre.get((categoria_actual, nombre), [])
                    sin_id = [
                        idx for idx in candidates
                        if not identidad_anterior[idx][1]
                    ]
                    if channel_id and sin_id:
                        # Solo asociar por nombre si hay una única señal actual
                        # con ID para ese nombre. Varias IDs bajo el mismo nombre
                        # son opciones independientes (p. ej. Canal Capital 115/495)
                        # y deben conservar sus posiciones históricas propias.
                        ids_actuales = ids_actuales_por_nombre.get(
                            (categoria_actual, nombre), set()
                        )
                        if len(ids_actuales) <= 1:
                            ranks = [min([*ranks, *sin_id])] if ranks else [min(sin_id)]
                    elif not channel_id and len(candidates) == 1:
                        # Sin ID en ambas versiones, el nombre solo es seguro
                        # cuando existe una única coincidencia histórica.
                        # Si hay homónimos, una señal nueva no hereda posiciones.
                        ranks = candidates
                # Cuando hay homónimos/variantes sin ID (p. ej. Golden HD/SD),
                # la URL exacta es una identidad inequívoca y conserva el orden
                # histórico sin confundir canales que comparten nombre base.
                if not ranks and bloque.get("url"):
                    url_candidates = orden_por_categoria_url.get(
                        (categoria_actual, bloque["url"].strip()),
                        [],
                    )
                    if len(url_candidates) == 1:
                        ranks = url_candidates
                bloque["orden_original"] = min(ranks) if ranks else None
            existentes = [b for b in normales if b["orden_original"] is not None]
            nuevos = [b for b in normales if b["orden_original"] is None]
            existentes.sort(key=lambda b: b["orden_original"])
            # Mantener el orden actual entre los canales nuevos y entre los Pluto.
            ordenados = existentes + nuevos + pluto
        for bloque in ordenados:
            salida.extend(bloque["lineas"])

    return salida




def clave_familia_canal(nombre):
    """Identifica familias conocidas sin fusionar canales por prefijos genéricos."""
    texto = normalizar(nombre)
    anterior = None
    while texto != anterior:
        anterior = texto
        # Acepta OPCIÓN 3 con o sin corchetes y también cuando la resolución
        # aparece después: "Monster Jam [OPCIÓN 3] (720p)".
        texto = re.sub(
            r"\s*(?:\[|\()?\s*(?:opc(?:ion)?|option)\.?\s*\d+\s*(?:\]|\))?\s*$",
            "",
            texto,
        )
        texto = re.sub(r"\s+(?:hd|sd|fhd|uhd|4k|1080p|720p|576p|geo)$", "", texto)
        texto = re.sub(r"\s*\|\s*(?:cl|co|do|chile)$", "", texto)
    # "Wipeout" y "Wipe Out" son variantes del mismo programa.
    if texto.replace(" ", "") == "wipeout":
        return "familia:wipe out"
    if not texto:
        return ""

    # Fox Sports 2 y sus señales regionales son una sola familia editorial.
    # Evita que la señal genérica se trate como una familia nueva y desplace
    # las variantes históricas USA/Chile/México/Sur al validar o reagrupar.
    if re.fullmatch(r"fox sports 2(?:\s*\((?:usa|chile|mexico|sur)\))?", texto):
        return "familia:fox sports 2"

    # Franquicias y marcas cuya relación es explícita. No usar "TV", "Canal",
    # "Radio" o "Cine" como clave común: son términos genéricos.
    if texto.startswith("el chavo"):
        return "familia:el chavo"
    if texto.startswith("chespirito"):
        return "familia:chespirito"
    if texto == "tve" or texto.startswith("tve "):
        return "familia:tve"
    if texto == "comedy central" or texto.startswith("comedy central "):
        return "familia:comedy central"
    if texto.startswith("los simpson"):
        return "familia:los simpson"
    if texto.startswith(("dragon ball", "dragonball")):
        return "familia:dragon ball"
    if texto.startswith("naruto"):
        return "familia:naruto"
    if texto.startswith(("super campeones", "capitan tsubasa")):
        return "familia:super campeones"
    if texto.startswith(("caballeros del zodiaco", "saint seiya")):
        return "familia:caballeros del zodiaco"

    # Franquicias infantiles: las continuaciones y variantes de nombre se
    # mantienen junto a la serie base, aunque la fuente las entregue separadas.
    if texto.startswith("rugrats"):
        return "familia:rugrats"
    if texto.startswith("bob esponja"):
        return "familia:bob esponja"
    if texto.startswith("los padrinos magicos"):
        return "familia:los padrinos magicos"
    if texto.startswith(("paw patrol", "patrulla canina")):
        return "familia:paw patrol"
    if texto.startswith("baby shark"):
        return "familia:baby shark"
    if texto.startswith("el reino infantil"):
        return "familia:el reino infantil"
    if texto.startswith("las tortugas ninja"):
        return "familia:las tortugas ninja"
    if texto.startswith("kenan y kel"):
        return "familia:kenan y kel"
    if texto.startswith(("icarly", "nickelodeon icarly")):
        return "familia:icarly"
    if texto.startswith(("nick jr", "nick jr.", "nick junior")):
        return "familia:nick jr"
    if texto.startswith(("disney jr", "disney junior")):
        return "familia:disney jr"

    if texto.startswith(("telemundo", "caracol", "univision")):
        return "familia:" + texto.split()[0]

    # El resto solo se agrupa cuando el nombre base es el mismo
    # (por ejemplo, Comedy Central y Comedy Central HD).
    return "canal:" + texto

def agrupar_familias_por_categoria(lineas, lineas_anteriores=None):
    """Agrupa familias respetando su orden histórico e inserta novedades al final del grupo."""

    def extraer_bloques(datos):
        bloques = []
        pendientes = []
        i = 0
        while i < len(datos):
            if not datos[i].startswith("#EXTINF"):
                pendientes.append(datos[i])
                i += 1
                continue

            inicio = list(pendientes)
            pendientes.clear()
            inicio.append(datos[i])
            j = i + 1
            while j < len(datos) and datos[j].startswith("#") and not datos[j].startswith("#EXTINF"):
                inicio.append(datos[j])
                j += 1

            if j < len(datos) and url_es_valida(datos[j].strip()):
                url = datos[j].strip()
                inicio.append(datos[j])
                extinf = datos[i]
                categoria = normalizar(extraer_categoria(extinf))
                nombre = extraer_nombre(extinf)
                familia = clave_familia_canal(nombre)

                m_id = re.search(r'tvg-id="([^"]+)"', extinf, re.I)
                channel_id = tvg_id_valido(m_id.group(1)) if m_id else ""
                nombre_key = normalizar_nombre_canal(nombre)
                if not familia:
                    familia = (
                        f"sin-nombre:id:{channel_id}"
                        if channel_id else f"sin-nombre:url:{url}"
                    )
                # Normalizar primero evita que variantes acentuadas de
                # "Opción" queden fuera de la identidad y se ordenen antes
                # de la señal base al insertar alternativas nuevas.
                nombre_opcion = normalizar(nombre)
                # Quitar resolución antes de leer el número de opción.
                nombre_opcion = re.sub(
                    r"\s+(?:hd|sd|fhd|uhd|4k|1080p|720p|576p)$",
                    "",
                    nombre_opcion,
                    flags=re.I,
                )
                m_opcion = re.search(
                    r"(?:\[|\()?\s*(?:opcion|opc|option)\.?\s*(\d+)\s*(?:\]|\))?\s*$",
                    nombre_opcion,
                    re.I,
                )
                numero_opcion = int(m_opcion.group(1)) if m_opcion else 1
                if channel_id:
                    identidad = ("id", channel_id, numero_opcion)
                elif nombre_key:
                    identidad = ("nombre", nombre_key, numero_opcion)
                else:
                    identidad = ("url", url)

                bloques.append({
                    "categoria": categoria,
                    "familia": familia,
                    "identidad": identidad,
                    "lineas": inicio,
                })
                i = j + 1
            else:
                pendientes.extend(inicio)
                i = j

        return bloques, pendientes

    bloques, pendientes = extraer_bloques(lineas)
    originales, _ = extraer_bloques(lineas_anteriores or [])

    familias_originales = defaultdict(list)
    identidades_originales = defaultdict(set)
    for bloque in originales:
        categoria = bloque["categoria"]
        familia = bloque["familia"]
        if familia not in familias_originales[categoria]:
            familias_originales[categoria].append(familia)
        identidades_originales[categoria].add(bloque["identidad"])

    # Consolidar cada categoría en un único bloque antes de ordenar familias.
    # Una fuente puede insertar señales de un país entre dos segmentos del
    # mismo país; procesar segmentos por separado adelanta esas altas y rompe
    # el orden histórico de familias.
    bloques_por_categoria = defaultdict(list)
    orden_categorias = []
    for bloque in bloques:
        categoria = bloque["categoria"]
        if categoria not in bloques_por_categoria:
            orden_categorias.append(categoria)
        bloques_por_categoria[categoria].append(bloque)
    segmentos = [bloques_por_categoria[categoria] for categoria in orden_categorias]

    # Estas carpetas tienen un orden específico aplicado por otras reglas;
    # el agrupador debe respetarlo en vez de restaurar su orden histórico.
    categorias_orden_intencional = {
        normalizar("Entretenimiento"),
        normalizar("Anime"),
        normalizar("Noticieros"),
        # Las carpetas premium tienen orden editorial manual por franquicias.
        # Competencia usa el orden histórico de familias de la maestra y agrega
        # las familias nuevas al final, sin reordenar opciones de una familia.
        normalizar("Entretenimiento Premium"),
        normalizar("Películas Premium"),
    }

    salida = []
    for segmento in segmentos:
        categoria = segmento[0]["categoria"]
        familias = {}
        orden_familias_actual = []
        for bloque in segmento:
            familia = bloque["familia"]
            if familia not in familias:
                familias[familia] = []
                orden_familias_actual.append(familia)
            familias[familia].append(bloque)

        # Las carpetas premium tienen orden editorial manual por franquicias.
        # Se conserva literalmente la secuencia de bloques ya ordenada en la
        # playlist: reagrupar por clave aquí movería familias completas.
        if categoria in {
            normalizar("Entretenimiento Premium"),
            normalizar("Películas Premium"),
        }:
            for bloque in segmento:
                salida.extend(bloque["lineas"])
            continue

        if categoria in categorias_orden_intencional:
            orden_familias = orden_familias_actual
        else:
            orden_historico = [
                familia for familia in familias_originales.get(categoria, [])
                if familia in familias
            ]
            conjunto_historico = set(orden_historico)
            orden_familias = orden_historico + [
                familia for familia in orden_familias_actual
                if familia not in conjunto_historico
            ]

        identidades = identidades_originales.get(categoria, set())
        for familia in orden_familias:
            grupo = familias[familia]
            if categoria in categorias_orden_intencional:
                # Anime e Informativos conservan sus reglas
                # especiales. Infantiles sí se agrupa por franquicia más abajo.
                grupo_ordenado = grupo
            else:
                # Primero las señales ya existentes, en su orden actual; después
                # las nuevas variantes, inmediatamente al final de esa familia.
                existentes = [
                    bloque for bloque in grupo
                    if bloque["identidad"] in identidades
                ]
                nuevas = [
                    bloque for bloque in grupo
                    if bloque["identidad"] not in identidades
                ]
                grupo_ordenado = existentes + nuevas

            # En Infantiles, la familia conserva la posición de su primera
            # aparición. Dentro de Rugrats, la serie original precede a
            # Rugrats Crecidos, independientemente del orden de entrada.
            if categoria == normalizar("Infantiles"):
                def prioridad_infantil(bloque):
                    extinf = next(
                        (linea for linea in bloque["lineas"] if linea.startswith("#EXTINF")),
                        "",
                    )
                    nombre = normalizar(extraer_nombre(extinf))
                    if nombre.startswith("rugrats crecidos"):
                        return 1
                    if nombre.startswith("rugrats"):
                        return 0
                    return 0
                grupo_ordenado = sorted(grupo_ordenado, key=prioridad_infantil)

            for bloque in grupo_ordenado:
                salida.extend(bloque["lineas"])

    salida.extend(pendientes)
    return salida

def validar_orden_canales(
    lineas_anteriores,
    lineas_nuevas,
    categorias_reordenables=None,
    ids_pluto_omitidos=None,
):
    """Protege el orden relativo de canales normales dentro de cada categoría."""
    categorias_omitidas = {
        normalizar(categoria) for categoria in (categorias_reordenables or set())
    }
    ids_pluto_omitidos = {str(x).strip().lower().removeprefix("id:") for x in (ids_pluto_omitidos or set())}
    avatar_id = "id:6759ee82bd523200083b4f0f"

    # Alias de identidad compartidos entre ambas versiones: si una versión
    # carece de tvg-id y la otra lo añade, el nombre puede mantener la identidad.
    ids_por_nombre = defaultdict(set)
    nombres_por_id = defaultdict(set)
    for contenido in (lineas_anteriores, lineas_nuevas):
        for extinf in contenido:
            if not extinf.startswith("#EXTINF"):
                continue
            match_id = re.search(r'tvg-id="([^"]+)"', extinf, re.I)
            channel_id = tvg_id_valido(match_id.group(1)) if match_id else ""
            nombre = normalizar_nombre_canal(extraer_nombre(extinf))
            if channel_id and nombre:
                ids_por_nombre[nombre].add(channel_id)
                nombres_por_id[channel_id].add(nombre)

    def firmas_por_categoria(lineas):
        resultado = {}
        vistos = {}
        index = 0
        while index < len(lineas):
            linea = lineas[index]
            if not linea.startswith("#EXTINF"):
                index += 1
                continue

            extinf = linea
            j = index + 1
            while j < len(lineas) and lineas[j].startswith("#") and not lineas[j].startswith("#EXTINF"):
                j += 1
            url = lineas[j].strip() if j < len(lineas) and url_es_valida(lineas[j].strip()) else ""

            # La restauración coloca Pluto al final de cada categoría por regla
            # propia. No comparar su posición con canales normales, incluso si
            # el ID de la variante externa no quedó incluido en la lista de IDs
            # Pluto protegidos.
            if url and es_url_pluto(url):
                index = j + 1
                continue

            categoria = normalizar(extraer_categoria(extinf))
            nombre_raw = extraer_nombre(extinf)
            nombre = normalizar_nombre_canal(nombre_raw)
            # Avatar cambia deliberadamente desde Anime a Infantiles; hay dos variantes.
            if nombre.startswith("avatar: la leyenda de aang"):
                index = j + 1 if url else index + 1
                continue
            # Detectar la marca de opción sobre el nombre original: la clave
            # normalizada ya elimina [Opc.N], por lo que comprobarla después
            # hacía que la primera alternativa se tomara como canal principal.
            if (
                re.search(
                    r"(?:\[\s*(?:opc(?:ion)?\.?|option)\s*\d+\s*\]|"
                    r"\(\s*(?:opc(?:ion)?\.?|option)\s*\d+\s*\))$",
                    nombre_raw,
                    re.I,
                )
                and not re.match(
                    r"^cartoonito\s+hd\s*\(\s*opc\.?\s*\d+\s*\)$",
                    nombre_raw,
                    re.I,
                )
            ):
                index = j + 1 if url else index + 1
                continue
            match = re.search(r'tvg-id="([^"]+)"', extinf, re.I)
            channel_id = tvg_id_valido(match.group(1)) if match and match.group(1).strip() else ""
            if (
                (channel_id and channel_id in ids_pluto_omitidos)
                or (not channel_id and not nombre)
                or (channel_id == avatar_id.removeprefix("id:"))
            ):
                index = j + 1 if url else index + 1
                continue
            familia = clave_familia_canal(nombre_raw)
            # La auditoría compara el orden de familias, no el orden interno
            # de sus señales: agrupar variantes no debe generar un falso fallo.
            orden_key = familia or nombre or ("id:" + channel_id if channel_id else "")
            vistos_categoria = vistos.setdefault(categoria, set())
            if orden_key not in vistos_categoria:
                vistos_categoria.add(orden_key)
                resultado.setdefault(categoria, []).append({
                    "id": "",
                    "name": orden_key,
                    "key": "family:" + orden_key,
                })
            index = j + 1 if url else index + 1
        return resultado

    anterior = firmas_por_categoria(lineas_anteriores)
    actual = firmas_por_categoria(lineas_nuevas)
    for categoria in set(anterior) | set(actual):
        if categoria in categorias_omitidas:
            continue
        # El usuario define manualmente el orden de franquicias de estas dos
        # carpetas; un cambio deliberado allí no es una regresión de sync.
        if categoria in {
            normalizar("Entretenimiento Premium"),
            normalizar("Películas Premium"),
        }:
            continue
        old_items = anterior.get(categoria, [])
        new_items = actual.get(categoria, [])

        # Única excepción solicitada: History y History 2 pueden adelantarse
        # al inicio de Documentales. Se excluyen de la comparación
        # posicional, pero el resto de familias sigue protegido.
        if categoria == normalizar("Documentales"):
            old_items = [
                item for item in old_items
                if not (
                    item["name"].split(":", 1)[-1].startswith("history")
                    or re.match(r"^h\s*2(?:\b|$)", item["name"].split(":", 1)[-1])
                )
            ]
            new_items = [
                item for item in new_items
                if not (
                    item["name"].split(":", 1)[-1].startswith("history")
                    or re.match(r"^h\s*2(?:\b|$)", item["name"].split(":", 1)[-1])
                )
            ]
        pairs = []
        used_old = set()
        used_new = set()

        # Primera pasada: coincidencia exacta por tvg-id.
        old_by_id = defaultdict(list)
        new_by_id = defaultdict(list)
        for i, item in enumerate(old_items):
            if item["id"]:
                old_by_id[item["id"]].append(i)
        for i, item in enumerate(new_items):
            if item["id"]:
                new_by_id[item["id"]].append(i)
        for channel_id in set(old_by_id) & set(new_by_id):
            if len(old_by_id[channel_id]) == 1 and len(new_by_id[channel_id]) == 1:
                oi, ni = old_by_id[channel_id][0], new_by_id[channel_id][0]
                # Un tvg-id puede ser reasignado a otro canal. La identidad
                # exacta exige que también coincida el nombre normalizado;
                # si no coincide, la entrada nueva no hereda el orden anterior.
                if old_items[oi]["name"] != new_items[ni]["name"]:
                    continue
                pairs.append((oi, ni))
                used_old.add(oi)
                used_new.add(ni)

        # Fallback por nombre solo si es inequívoco y al menos una versión
        # carece de ID. Dos IDs distintos con el mismo nombre no se mezclan.
        old_by_name = defaultdict(list)
        new_by_name = defaultdict(list)
        for i, item in enumerate(old_items):
            if i not in used_old and item["name"]:
                old_by_name[item["name"]].append(i)
        for i, item in enumerate(new_items):
            if i not in used_new and item["name"]:
                new_by_name[item["name"]].append(i)
        for name in set(old_by_name) & set(new_by_name):
            old_candidates = old_by_name[name]
            new_candidates = new_by_name[name]
            if len(old_candidates) != 1 or len(new_candidates) != 1:
                continue
            oi, ni = old_candidates[0], new_candidates[0]
            if old_items[oi]["id"] and new_items[ni]["id"]:
                continue
            pairs.append((oi, ni))
            used_old.add(oi)
            used_new.add(ni)

        old_order = [oi for oi, _ in sorted(pairs, key=lambda pair: pair[0])]
        new_order = [oi for oi, _ in sorted(pairs, key=lambda pair: pair[1])]
        if old_order != new_order:
            position = next(
                (
                    index for index, (before_index, after_index)
                    in enumerate(zip(old_order, new_order))
                    if before_index != after_index
                ),
                min(len(old_order), len(new_order)),
            )
            before_keys = [old_items[i]["key"] for i in old_order[position:position + 4]]
            after_keys = [old_items[i]["key"] for i in new_order[position:position + 4]]
            raise RuntimeError(
                "ORDEN BLOQUEADO: la actualización reordenó canales dentro de "
                f"la categoría '{categoria}'. Primera diferencia en posición {position}: "
                f"antes={before_keys}; después={after_keys}."
            )


def aplicar_reconexion_por_canal(lineas):
    """Añade directivas opcionales de reconexión a cada entrada no-Pluto.

    Son comentarios M3U/EXTVLCOPT: reproductores compatibles pueden usarlos
    para reabrir la conexión ante cortes transitorios. No cambia URLs, no
    mezcla canales y no se aplica a Pluto porque Pluto ya tiene su proxy propio.
    """
    salida = []
    agregados = 0
    i = 0
    while i < len(lineas):
        linea = lineas[i]
        if not linea.startswith("#EXTINF"):
            salida.append(linea)
            i += 1
            continue
        salida.append(linea)
        bloque = []
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            bloque.append(lineas[j])
            j += 1
        es_pluto = any(es_url_pluto(x.strip()) for x in bloque if url_es_valida(x.strip()))
        if not es_pluto:
            tiene_reconexion = False
            tiene_cache = False
            bloque_normalizado = []
            cache_pattern = re.compile(r"^#EXTVLCOPT:network-caching=\d+$", re.I)
            for opcion in bloque:
                valor = opcion.strip()
                if valor.lower() == "#extvlcopt:http-reconnect=true":
                    if not tiene_reconexion:
                        bloque_normalizado.append("#EXTVLCOPT:http-reconnect=true")
                        tiene_reconexion = True
                    continue
                if cache_pattern.fullmatch(valor):
                    if not tiene_cache:
                        bloque_normalizado.append("#EXTVLCOPT:network-caching=5000")
                        tiene_cache = True
                    continue
                bloque_normalizado.append(opcion)
            bloque = bloque_normalizado
            if not tiene_reconexion:
                salida.append("#EXTVLCOPT:http-reconnect=true")
                agregados += 1
            if not tiene_cache:
                salida.append("#EXTVLCOPT:network-caching=5000")
        salida.extend(bloque)
        i = j
    return salida, agregados




def integrar_pluto_mx(lineas, session):
    """Integra Pluto MX como alternativas sin borrar ni reordenar canales existentes."""
    try:
        respuesta_mx = session.get(FUENTE_PLUTO_ALTERNATIVAS, timeout=30)
        respuesta_mx.raise_for_status()
        contenido_mx = respuesta_mx.text or ""
        if not contenido_mx.lstrip().startswith("#EXTM3U"):
            raise ValueError("Pluto MX no devolvió una cabecera M3U válida")
        canales_mx = parsear_m3u(contenido_mx)
        if not canales_mx:
            raise ValueError("Pluto MX devolvió una lista vacía, sin canales")
        respuesta_latam = session.get(FUENTE_PLUTO_CANONICA, timeout=30)
        respuesta_latam.raise_for_status()
        canales_latam = parsear_m3u(respuesta_latam.text or "")
    except Exception as exc:
        # No escribir una M3U sin alternativas MX verificadas.
        # La deduplicación anterior puede haber retirado opciones previas;
        # si la fuente falla, se cancela la actualización completa.
        raise RuntimeError(
            f"No se pudo verificar Pluto MX/LATAM; se cancela la actualización "
            f"para conservar las alternativas existentes: {exc}"
        ) from exc

    def canal_id(canal):
        cid = extraer_pluto_id(canal.get("url", ""))
        if not cid:
            match = re.search(r'tvg-id="([a-f0-9]{20,})"', canal.get("extinf", ""), re.I)
            cid = match.group(1).lower() if match else ""
        return cid

    prefijo = []
    bloques = []
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            i += 1
            continue
        inicio = i
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            j += 1
        raw = lineas[inicio:j]
        extinf = raw[0]
        url = next((x.strip() for x in raw[1:] if url_es_valida(x.strip())), "")
        bloques.append({
            "lineas": raw,
            "extinf": extinf,
            "url": url,
            "categoria": extraer_categoria(extinf),
            "nombre": extraer_nombre(extinf),
            "id": canal_id({"extinf": extinf, "url": url}),
            "after": [],
        })
        i = j

    urls = {b["url"] for b in bloques if b["url"]}
    categorias = categorias_de_lineas(lineas)
    latam_por_id = {canal_id(c): c for c in canales_latam if canal_id(c)}
    agregadas = 0
    sin_coincidencia = 0
    bases_nuevas = 0

    def agregar_base(canal, destino):
        nonlocal bases_nuevas
        destino_existente = buscar_categoria_existente(destino, categorias)
        if not destino_existente:
            return None
        extinf = canal.get("extinf", "")
        if re.search(r'group-title="[^"]*"', extinf, re.I):
            extinf = re.sub(
                r'group-title="[^"]*"',
                f'group-title="{destino_existente}"',
                extinf,
                count=1,
                flags=re.I,
            )
        else:
            extinf = extinf.replace(",", f' group-title="{destino_existente}",', 1)
        cid = canal_id(canal)
        if cid:
            if re.search(r'tvg-id="[^"]*"', extinf, re.I):
                extinf = re.sub(r'tvg-id="[^"]*"', f'tvg-id="{cid}"', extinf, count=1, flags=re.I)
            else:
                extinf = re.sub(
                    r"^(#EXTINF:\s*[^,\s]+)(.*)$",
                    lambda match: f'{match.group(1)} tvg-id="{cid}"{match.group(2)}',
                    extinf,
                    count=1,
                    flags=re.I,
                )
        bloque = [extinf]
        bloque.extend(canal.get("extras", []))
        bloque.append(canal.get("url", "").strip())
        nuevo = {
            "lineas": bloque,
            "extinf": extinf,
            "url": canal.get("url", "").strip(),
            "categoria": destino_existente,
            "nombre": extraer_nombre(extinf),
            "id": cid,
            "after": [],
        }
        indices = [
            idx for idx, b in enumerate(bloques)
            if normalizar(b["categoria"]) == normalizar(destino_existente)
        ]
        if not indices:
            return None
        bloques.insert(indices[-1] + 1, nuevo)
        urls.add(nuevo["url"])
        bases_nuevas += 1
        return nuevo

    def agregar_alternativa(base, canal, numero):
        nonlocal agregadas
        cid = canal_id(canal)
        nombre_base = re.sub(
            r"\s*(?:\[\s*opc(?:ión)?\s*\d+\s*\]|\(\s*opci[oó]n\s*\d+\s*\))\s*$",
            "",
            base["nombre"],
            flags=re.I,
        ).strip()
        extinf = re.sub(r",(.*)$", f",{nombre_base} (OPCIÓN {numero})", base["extinf"], count=1)

        # La alternativa MX debe heredar el logo del mismo ID en el catálogo
        # canónico LATAM, no un logo que el feed MX pueda asociar erróneamente.
        # Esto protege la identidad visual histórica de Pluto y evita cruces.
        canonico_logo = latam_por_id.get(cid) if cid else None
        if canonico_logo:
            match_logo = re.search(
                r'tvg-logo="([^"]+)"',
                canonico_logo.get("extinf", ""),
                re.I,
            )
            logo_canonico = match_logo.group(1).strip() if match_logo else ""
            if logo_canonico and url_es_valida(logo_canonico):
                if re.search(r'tvg-logo="[^"]*"', extinf, re.I):
                    extinf = re.sub(
                        r'tvg-logo="[^"]*"',
                        f'tvg-logo="{logo_canonico}"',
                        extinf,
                        count=1,
                        flags=re.I,
                    )
                else:
                    extinf = re.sub(
                        r"^(#EXTINF:\s*[^,]+)",
                        lambda m: f'{m.group(1)} tvg-logo="{logo_canonico}"',
                        extinf,
                        count=1,
                        flags=re.I,
                    )
                if re.search(r'(?<![\w-])logo="[^"]*"', extinf, re.I):
                    extinf = re.sub(
                        r'(?<![\w-])logo="[^"]*"',
                        f'logo="{logo_canonico}"',
                        extinf,
                        count=1,
                        flags=re.I,
                    )

        if cid:
            if re.search(r'tvg-id="[^"]*"', extinf, re.I):
                extinf = re.sub(r'tvg-id="[^"]*"', f'tvg-id="{cid}"', extinf, count=1, flags=re.I)
            else:
                extinf = re.sub(
                    r"^(#EXTINF:\s*[^,\s]+)(.*)$",
                    lambda match: f'{match.group(1)} tvg-id="{cid}"{match.group(2)}',
                    extinf,
                    count=1,
                    flags=re.I,
                )
        bloque = [extinf]
        bloque.extend(canal.get("extras", []))
        bloque.append(canal.get("url", "").strip())
        base["after"].append(bloque)
        urls.add(canal.get("url", "").strip())
        agregadas += 1

    for canal in canales_mx:
        url = (canal.get("url") or "").strip()
        if not url or url in urls:
            continue
        cid = canal_id(canal)
        nombre = normalizar(canal.get("nombre", ""))
        base = next((b for b in bloques if cid and b["id"] == cid), None)

        if base is None and cid and cid in latam_por_id:
            canonico = latam_por_id[cid]
            # Primero reutilizar una base existente por la identidad canónica
            # del catálogo LATAM. No crear otra base si la maestra ya contiene
            # el canal con un tvg-id distinto o sin ID (caso Los Pitufos).
            clave_canonica = normalizar_nombre_canal(canonico.get("nombre", ""))
            bases_canonicas = [
                b for b in bloques
                if clave_canonica
                and normalizar_nombre_canal(b["nombre"]) == clave_canonica
            ]
            if len(bases_canonicas) == 1:
                base = bases_canonicas[0]
            elif not bases_canonicas:
                categoria = canonico.get("categoria", "")
                if normalizar(categoria) == "documentales":
                    categoria = "Documentales"
                base = agregar_base(canonico, categoria)

        # Si el feed MX no incluye ID, o el catálogo LATAM no lo relaciona,
        # se permite emparejar por nombre únicamente con una base inequívoca.
        if base is None and nombre:
            nombre_clave = normalizar_nombre_canal(nombre)
            coincidencias_nombre = [
                b for b in bloques
                if nombre_clave
                and normalizar_nombre_canal(b["nombre"]) == nombre_clave
            ]
            exactas_nombre = [
                b for b in coincidencias_nombre
                if normalizar(b["nombre"]) == normalizar(nombre)
            ]
            if len(exactas_nombre) == 1:
                base = exactas_nombre[0]
            elif not exactas_nombre and len(coincidencias_nombre) == 1:
                base = coincidencias_nombre[0]

        if base is None and "cazador de homicidas" in nombre:
            base = next((b for b in bloques if normalizar(b["nombre"]) == "cazador de homicidas"), None)
        if base is None and "claro sports" in nombre:
            base = next((b for b in bloques if "claro sports" in normalizar(b["nombre"])), None)

        if base is not None:
            existentes = sum(1 for b in bloques if cid and b["id"] == cid)
            numero = max(2, existentes + len(base["after"]) + 1)
            agregar_alternativa(base, canal, numero)
            continue

        if "mi obsesion favorita" in nombre:
            destino = "Estilo De Vida"
        elif "cazador de homicidas" in nombre:
            destino = "Investigación"
        elif "claro sports" in nombre:
            destino = "Deportes"
        else:
            sin_coincidencia += 1
            continue

        nuevo = agregar_base(canal, destino)
        if nuevo is None:
            sin_coincidencia += 1
            continue
        if "mi obsesion favorita" not in nombre:
            nuevo["nombre"] = nuevo["nombre"] + " (OPCIÓN 2)"
            nuevo["lineas"][0] = re.sub(r",(.*)$", f",{nuevo['nombre']}", nuevo["extinf"], count=1)
            nuevo["extinf"] = nuevo["lineas"][0]

    salida = list(prefijo)
    for bloque in bloques:
        salida.extend(bloque["lineas"])
        for alternativa in bloque["after"]:
            salida.extend(alternativa)
    return salida, {
        "fuente_ok": True,
        "agregadas": agregadas,
        "bases_nuevas": bases_nuevas,
        "sin_coincidencia": sin_coincidencia,
    }


def cargar_ids_pluto_es_anime(session):
    """Carga identidades Pluto ES de Anime; si la fuente falla, aborta antes de publicar."""
    ids_pluto_es_anime = set(PLUTO_ES_ANIME_IDS_HISTORICOS)
    try:
        respuesta_es = session.get(FUENTES_PLUTO[1], timeout=30)
        respuesta_es.raise_for_status()
        contenido_es = respuesta_es.text or ""
        if "#EXTM3U" not in contenido_es:
            raise ValueError("la respuesta no contiene una cabecera M3U válida")

        canales_es = parsear_m3u(contenido_es)
        canales_anime = [
            canal for canal in canales_es
            if normalizar(canal.get("categoria", "")) == "anime"
        ]
        if not canales_anime:
            raise ValueError("el catálogo Pluto ES no contiene canales de Anime verificables")

        ids_obtenidos_fuente = set()
        canales_sin_identidad = []
        for canal_es in canales_anime:
            identidad_es = extraer_pluto_id(canal_es.get("url", ""))
            if not identidad_es:
                m_es = re.search(
                    r'tvg-id="([a-f0-9]{20,})"',
                    canal_es.get("extinf", ""),
                    re.I,
                )
                identidad_es = m_es.group(1).lower() if m_es else ""
            if identidad_es:
                ids_obtenidos_fuente.add(identidad_es)
            else:
                canales_sin_identidad.append(canal_es.get("nombre") or extraer_nombre(canal_es.get("extinf", "")))

        if canales_sin_identidad:
            muestra = ", ".join(canales_sin_identidad[:5])
            raise ValueError(
                f"el catálogo Pluto ES contiene canales Anime sin identidad verificable: {muestra}"
            )
        ids_pluto_es_anime.update(ids_obtenidos_fuente)
    except Exception as exc:
        raise RuntimeError(
            "No se pudo validar la identidad de Pluto ES; se cancela la actualización "
            "para evitar publicar Anime sin aplicar la exclusión."
        ) from exc

    return ids_pluto_es_anime


def aplicar_ajustes_referencia(lineas, ids_pluto_es_anime=None):
    """Aplica reglas explícitas de Anime, Infantiles y canales de referencia."""
    ids_pluto_es_anime = {str(x).lower() for x in (ids_pluto_es_anime or set())}
    prefijo, bloques, avatar = [], [], []
    prioritarios = {"popeye": [], "los pitufos": [], "heidi": []}
    eliminados_pluto_es_anime = eliminados_pitufos_es = 0
    categorias_existentes = categorias_de_lineas(lineas)
    movidos_espana_desde_anime = 0
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            i += 1
            continue
        inicio = i
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            j += 1
        bloque = list(lineas[inicio:j])
        categoria = normalizar(extraer_categoria(bloque[0]))
        nombre = extraer_nombre(bloque[0])
        url_bloque = next((x.strip() for x in bloque[1:] if url_es_valida(x.strip())), "")
        identidad = extraer_pluto_id(url_bloque)
        if not identidad:
            match_id = re.search(r'tvg-id="([a-f0-9]{20,})"', bloque[0], re.I)
            identidad = match_id.group(1).lower() if match_id else ""
        tvg_name_match = re.search(r'tvg-name="([^"]*)"', bloque[0], re.I)
        nombre_completo = normalizar((tvg_name_match.group(1) if tvg_name_match else "") + " " + nombre)
        url_es = any(marker in url_bloque.lower() for marker in (
            "country=es", "marketingregion=es", "preferredlanguage=es-es"
        ))

        # Restaurar las dos señales históricas de Bob Esponja España.
        if "bob esponja" in nombre_completo and url_es and "5f1aca0b4e448e00075e7c5e" in url_bloque.lower():
            destino_espana = buscar_categoria_existente("España", categorias_existentes)
            if destino_espana:
                bloque[0] = reemplazar_categoria(bloque[0], destino_espana)
                prefijo_extinf, separador, _ = bloque[0].partition(",")
                bloque[0] = prefijo_extinf + separador + "Bob Esponja [Opción 2]"
                categoria = normalizar(destino_espana)
        elif normalizar(nombre) == "bob esponja (720p)":
            destino_espana = buscar_categoria_existente("España", categorias_existentes)
            if destino_espana:
                bloque[0] = reemplazar_categoria(bloque[0], destino_espana)
                prefijo_extinf, separador, _ = bloque[0].partition(",")
                if re.search(r'\btvg-id="[^"]*"', prefijo_extinf, re.I):
                    prefijo_extinf = re.sub(r'\btvg-id="[^"]*"', 'tvg-id="BobEsponja.de@ES"', prefijo_extinf, count=1, flags=re.I)
                else:
                    prefijo_extinf += ' tvg-id="BobEsponja.de@ES"'
                bloque[0] = prefijo_extinf + separador + "Bob Esponja (720p)"
                categoria = normalizar(destino_espana)

        categoria_forzada = categoria_forzada_por_nombre(nombre)
        if categoria_forzada:
            destino_forzado = buscar_categoria_existente(categoria_forzada, categorias_existentes)
            if destino_forzado:
                bloque[0] = reemplazar_categoria(bloque[0], destino_forzado)
                categoria = normalizar(destino_forzado)

        es_pitufos = "los pitufos" in nombre_completo
        if es_pitufos and (
            url_es or bool(re.search(r"\b(?:pluto\s*es|espanol|espana)\b", nombre_completo))
        ):
            eliminados_pitufos_es += 1
            i = j
            continue

        # "Español" en el título no basta para clasificar una entrada como
        # Pluto ES: LATAM/MX también puede publicar audio o títulos en español.
        # Exigir región ES para esos marcadores evita borrar la variante válida
        # cuando comparte identidad con el catálogo español.
        etiqueta_pluto_es = (
            "[pluto es]" in nombre_completo or "pluto es" in nombre_completo
        )
        etiqueta_espanola = "espanol" in nombre_completo or "espana" in nombre_completo
        es_pluto_es = (
            etiqueta_pluto_es
            or (etiqueta_espanola and url_es)
            or bool(identidad and identidad in ids_pluto_es_anime and url_es)
        )
        if categoria == "anime" and es_pluto_es:
            eliminados_pluto_es_anime += 1
            i = j
            continue

        country_match = re.search(r'tvg-country="([^"]*)"', bloque[0], re.I)
        country_value = normalizar(country_match.group(1)) if country_match else ""
        es_canal_de_espana = (
            bool(re.search(r"\b(?:espana|españa|spain)\b", nombre_completo))
            or country_value in {"es", "espana", "spain"}
        )
        if categoria == "anime" and es_canal_de_espana:
            destino_espana = buscar_categoria_existente("España", categorias_existentes)
            if destino_espana:
                bloque[0] = reemplazar_categoria(bloque[0], destino_espana)
                categoria = normalizar(destino_espana)
                movidos_espana_desde_anime += 1

        if "delmi" in nombre_completo and (
            "v2" in nombre_completo or "version 2" in nombre_completo or nombre_completo.endswith(" 2")
        ):
            bloque[0] = reemplazar_categoria(bloque[0], "Anime")
            bloque[0] = re.sub(r",.*$", ",Delmi TV 2", bloque[0])
            bloques.append(bloque)
            i = j
            continue

        nombre_sin_opcion = re.sub(
            r"\s*(?:\[\s*(?:opc(?:i[oó]n)?\.?|option)\s*\d+\s*\]|\(\s*(?:opci[oó]n|option)\s*\d+\s*\))\s*$",
            "",
            nombre,
            flags=re.I,
        ).strip()
        nombre_kid = normalizar(nombre_sin_opcion)
        kid_key = next((key for key in prioritarios if nombre_kid.startswith(key)), None)
        if kid_key:
            bloque[0] = reemplazar_categoria(bloque[0], "Infantiles")
            prioritarios[kid_key].append(bloque)
        elif normalizar(nombre).startswith("avatar: la leyenda de aang"):
            if categoria != "infantiles":
                bloque[0] = reemplazar_categoria(bloque[0], "Infantiles")
            avatar.append(bloque)
        else:
            bloques.append(bloque)
        i = j

    if avatar:
        posicion = next((
            idx for idx, bloque in enumerate(bloques)
            if bloque[0].startswith("#EXTINF")
            and normalizar(extraer_categoria(bloque[0])) == "infantiles"
            and "baby shark" in normalizar(extraer_nombre(bloque[0]))
        ), None)
        if posicion is None:
            posiciones = [
                idx for idx, bloque in enumerate(bloques)
                if bloque[0].startswith("#EXTINF")
                and normalizar(extraer_categoria(bloque[0])) == "infantiles"
            ]
            if not posiciones:
                raise RuntimeError("No existe Infantiles para ubicar Avatar.")
            posicion = posiciones[-1] + 1
        bloques[posicion:posicion] = avatar

    grupos_prioritarios = [
        bloque for clave in ("popeye", "los pitufos", "heidi") for bloque in prioritarios[clave]
    ]
    if grupos_prioritarios:
        primera_infantil = next((
            idx for idx, bloque in enumerate(bloques)
            if bloque and bloque[0].startswith("#EXTINF")
            and normalizar(extraer_categoria(bloque[0])) in {"infantil", "infantiles"}
        ), len(bloques))
        bloques[primera_infantil:primera_infantil] = grupos_prioritarios

    xumo_url = "https://d4whmvwm0rdvi.cloudfront.net/10007/99951318/hls/master.m3u8?ads.xumo_channelId=99951318&ads.asnw=169843&ads.afid=405342864&ads.sfid=19647852&ads.csid=xumo_web_NBCUAmericanNinjaWarrior_ssai_cro&ads._fw_is_lat=0&ads._fw_us_privacy=&ads._fw_coppa=0&ads._fw_did=a5090924-15b1-4b7f-b6cd-2f06e2ba51e1&ads._fw_vcid2=512116:a5090924-15b1-4b7f-b6cd-2f06e2ba51e1&ads._fw_app_bundle=web.xumo.com&ads._fw_app_store_url=&ads._fw_content_category=&ads._fw_content_genre=&ads._fw_content_language=en&ads._fw_content_rating=&ads._fw_deviceMake=GitHubAction&ads._fw_device_model=PythonScript&ads._fw_deviceType=3-Connected_TV&ads.appVersion=1.0.0&ads.appName=XumoPlay&ads.xumo_contentId=4063&ads.xumo_contentName=NBCUAmericanNinjaWarrior&ads.xumo_providerId=4063&ads.xumo_providerName=NBCUAmericanNinjaWarrior&ads.channelId=99951318"
    xumo_logo = "https://raw.githubusercontent.com/RoqueDJ/iptv-svg/main/1792421696158.png"
    xumo_presente = any(any(linea.strip() == xumo_url for linea in bloque) for bloque in bloques)
    xumo_agregado = 0
    if not xumo_presente:
        posiciones = [
            idx for idx, bloque in enumerate(bloques)
            if bloque[0].startswith("#EXTINF")
            and normalizar(extraer_categoria(bloque[0])) == "competencia"
        ]
        if not posiciones:
            print("  -> AVISO: no existe Competencia en esta M3U de prueba; American Ninja Warrior se omite sin crear categoría.")
        else:
            nuevo = [
                f'#EXTINF:-1 tvg-logo="{xumo_logo}" group-title="Competencia",American Ninja Warrior',
                "#EXTVLCOPT:http-reconnect=true",
                "#EXTVLCOPT:network-caching=5000",
                xumo_url,
            ]
            bloques.insert(posiciones[-1] + 1, nuevo)
            xumo_agregado = 1

    salida = list(prefijo)
    for bloque in bloques:
        salida.extend(bloque)
    print(
        f"Ajustes referencia: Pluto ES Anime retirados={eliminados_pluto_es_anime}; "
        f"Los Pitufos ES retirados={eliminados_pitufos_es}; Avatar movidos={len(avatar)}; "
        f"American Ninja Warrior agregado={xumo_agregado}."
    )
    return salida



def agrupar_alternativas_por_identidad(lineas):
    """Agrupa URLs del mismo canal en la misma categoría y conserva todas las opciones."""
    bloques, prefijo = [], []
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            else:
                bloques[-1]["lineas"].append(lineas[i])
            i += 1
            continue
        inicio = i
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            j += 1
        raw = list(lineas[inicio:j])
        extinf = raw[0]
        url = next((x.strip() for x in raw[1:] if url_es_valida(x.strip())), "")
        display = extraer_nombre(extinf)
        display_base = re.sub(
            r"\s*(?:\[\s*(?:opc(?:i[oó]n)?\.?|option)\s*\d+\s*\]|\(\s*(?:opci[oó]n|option)\s*\d+\s*\))\s*$",
            "", display, flags=re.I,
        ).strip()
        display_base = re.sub(
            r"\s*(?:\[\s*(?:pluto(?:\s*tv)?(?:\s*(?:latam|mx|es|españa))?)\s*\]|\(\s*(?:pluto(?:\s*tv)?(?:\s*(?:latam|mx|es|españa))?)\s*\))\s*$",
            "", display_base, flags=re.I,
        ).strip()
        # HD/SD/FHD/UHD son variantes distintas y no deben fusionarse.
        canonical_base = display_base
        id_match = re.search(r'tvg-id="([^"]*)"', extinf, re.I)
        tvg_name_match = re.search(r'tvg-name="([^"]*)"', extinf, re.I)
        logo_match = re.search(r'tvg-logo="([^"]*)"', extinf, re.I)
        bloques.append({
            "lineas": raw, "url": url,
            "categoria": normalizar(extraer_categoria(extinf)),
            "nombre": normalizar_nombre_canal(canonical_base), "display": display_base,
            "id": id_match.group(1).strip() if id_match else "",
            "tvg_name": tvg_name_match.group(1).strip() if tvg_name_match else "",
            "logo": logo_match.group(1).strip() if logo_match else "",
        })
        i = j

    grupos = defaultdict(list)
    for indice, bloque in enumerate(bloques):
        if bloque["url"] and bloque["nombre"] and bloque["categoria"]:
            grupos[(bloque["categoria"], bloque["nombre"])].append(indice)

    reemplazos, omitidos = {}, set()
    for indices in grupos.values():
        if len(indices) < 2:
            continue
        ids = {bloques[idx]["id"] for idx in indices if bloques[idx]["id"]}
        if len(ids) > 1:
            continue
        grupo = [bloques[idx] for idx in indices]
        base = next((item["display"] for item in grupo if item["display"]), "")
        canonical_id = next((item["id"] for item in grupo if item["id"]), "")
        canonical_tvg = next((item["tvg_name"] for item in grupo if item["tvg_name"]), base)
        normalizados, seen_urls = [], set()
        for item in grupo:
            if item["url"] in seen_urls:
                continue
            seen_urls.add(item["url"])
            raw = list(item["lineas"])
            extinf = raw[0]
            def set_attr(texto, key, value):
                if not value:
                    return texto
                pattern = r'(?<![\w-])' + re.escape(key) + r'="[^"]*"'
                replacement = f'{key}="{value}"'
                if re.search(pattern, texto, re.I):
                    return re.sub(pattern, lambda _: replacement, texto, count=1, flags=re.I)
                comma = texto.find(",")
                return texto[:comma].rstrip() + " " + replacement + texto[comma:] if comma >= 0 else texto
            # No propagar un ID nuevo a una entrada histórica que no lo tenía:
            # el guardia de orden debe poder reconocerla por nombre.
            extinf = set_attr(extinf, "tvg-id", item["id"])
            extinf = set_attr(extinf, "tvg-name", canonical_tvg)
            # Los logos son independientes por URL/opción: nunca copiarlos ni sobrescribirlos.
            current_logo = re.search(r'tvg-logo="([^"]*)"', extinf, re.I)
            legacy_logo = re.search(r'(?<![\w-])logo="([^"]*)"', extinf, re.I)
            if (not current_logo or not current_logo.group(1).strip()) and legacy_logo and legacy_logo.group(1).strip():
                extinf = set_attr(extinf, "tvg-logo", legacy_logo.group(1).strip())
            label = base if not normalizados else f"{base} [Opción {len(normalizados) + 1}]"
            raw[0] = re.sub(r",.*$", "," + label, extinf)
            normalizados.append(raw)
        if len(normalizados) > 1:
            reemplazos[indices[0]] = normalizados
            omitidos.update(indices[1:])

    salida = list(prefijo)
    for indice, bloque in enumerate(bloques):
        if indice in omitidos:
            continue
        if indice in reemplazos:
            for item in reemplazos[indice]:
                salida.extend(item)
        else:
            salida.extend(bloque["lineas"])
    return salida




def extraer_logos_bloqueados_por_url(lineas):
    """Captura logos válidos de la principal por URL exacta; ignora conflictos."""
    candidatos = defaultdict(set)
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            i += 1
            continue
        extinf = lineas[i]
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            j += 1
        url = next((x.strip() for x in lineas[i + 1:j] if url_es_valida(x.strip())), "")
        match = re.search(r'tvg-logo="([^"]*)"', extinf, re.I)
        logo = match.group(1).strip() if match else ""
        if url and url_es_valida(logo):
            candidatos[url].add(logo)
        i = j
    # Si una misma URL ya tiene logos contradictorios, no se congela ninguno.
    return {url: next(iter(logos)) for url, logos in candidatos.items() if len(logos) == 1}


def extraer_logos_bloqueados_por_identidad(lineas):
    """Congela logos por tvg-id o, sin ID, por categoria/nombre unicos; soporta URL rotada."""
    por_id = defaultdict(set)
    por_categoria_nombre = defaultdict(set)
    por_nombre = defaultdict(set)
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            i += 1
            continue
        extinf = lineas[i]
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            j += 1
        url = next((x.strip() for x in lineas[i + 1:j] if url_es_valida(x.strip())), "")
        m_id = re.search(r'tvg-id="([^"]*)"', extinf, re.I)
        m_logo = re.search(r'tvg-logo="([^"]*)"', extinf, re.I)
        m_legacy = re.search(r'(?<![\w-])logo="([^"]*)"', extinf, re.I)
        logo = (m_logo.group(1).strip() if m_logo else "") or (m_legacy.group(1).strip() if m_legacy else "")
        if url and url_es_valida(logo):
            cid = m_id.group(1).strip().lower() if m_id else ""
            categoria = normalizar(extraer_categoria(extinf))
            nombre = normalizar_nombre_canal(extraer_nombre(extinf))
            if cid and cid not in TVG_IDS_INVALIDOS:
                por_id[cid].add(logo)
            if categoria and nombre:
                por_categoria_nombre[(categoria, nombre)].add(logo)
            if nombre:
                por_nombre[nombre].add(logo)
        i = j
    return {
        "id": {k: next(iter(v)) for k, v in por_id.items() if len(v) == 1},
        "categoria_nombre": {k: next(iter(v)) for k, v in por_categoria_nombre.items() if len(v) == 1},
        # Para cambios de categoría sin tvg-id útil, solo protege si el nombre
        # identifica inequívocamente un único logo en la playlist original.
        "nombre": {k: next(iter(v)) for k, v in por_nombre.items() if len(v) == 1},
    }


def restaurar_logos_historicos(lineas, referencia, pluto_por_id=None, pluto_por_nombre=None, logos_por_url_prioritarios=None, logos_bloqueados_por_url=None, nombres_autorizados=None, logos_autorizados_por_nombre=None, logos_bloqueados_por_identidad=None):
    """Restaura logos y protege los logos válidos de la principal por URL exacta."""
    pluto_por_id = pluto_por_id or {}
    logos_bloqueados_por_url = logos_bloqueados_por_url or {}
    logos_bloqueados_por_identidad = logos_bloqueados_por_identidad or {}
    pluto_por_nombre = pluto_por_nombre or {}
    logos_por_url_prioritarios = logos_por_url_prioritarios or {}
    nombres_autorizados = (
        {normalizar_nombre_canal(x) for x in nombres_autorizados}
        if nombres_autorizados is not None else None
    )
    logos_autorizados_por_nombre = {
        normalizar_nombre_canal(nombre): logo
        for nombre, logo in (logos_autorizados_por_nombre or {}).items()
    }

    def bloques(datos):
        resultado = []
        i = 0
        while i < len(datos):
            if not datos[i].startswith("#EXTINF"):
                i += 1
                continue
            j = i + 1
            while j < len(datos) and not datos[j].startswith("#EXTINF"):
                j += 1
            extinf = datos[i]
            url = next((x.strip() for x in datos[i + 1:j] if url_es_valida(x.strip())), "")
            m_id = re.search(r'tvg-id="([^"]*)"', extinf, re.I)
            m_logo = re.search(r'tvg-logo="([^"]*)"', extinf, re.I)
            m_legacy = re.search(r'(?<![\w-])logo="([^"]*)"', extinf, re.I)
            logo = (m_logo.group(1).strip() if m_logo else "") or (
                m_legacy.group(1).strip() if m_legacy else ""
            )
            resultado.append({
                "index": i,
                "url": url,
                "id": m_id.group(1).strip().lower() if m_id else "",
                "category": normalizar(extraer_categoria(extinf)),
                "name": normalizar_nombre_canal(extraer_nombre(extinf)),
                "logo": logo,
            })
            i = j
        return resultado

    def poner_logo(extinf, logo):
        if not logo or not url_es_valida(logo):
            return extinf
        patron = r'(?<![\w-])tvg-logo="[^"]*"'
        reemplazo = f'tvg-logo="{logo}"'
        if re.search(patron, extinf, re.I):
            salida_extinf = re.sub(patron, lambda _: reemplazo, extinf, count=1, flags=re.I)
        else:
            coma = extinf.find(",")
            salida_extinf = (
                extinf[:coma].rstrip() + " " + reemplazo + extinf[coma:]
                if coma >= 0 else extinf
            )
        # Mantener sincronizados los dos atributos que usan los reproductores.
        patron_legacy = r'(?<![\w-])logo="[^"]*"'
        reemplazo_legacy = f'logo="{logo}"'
        if re.search(patron_legacy, salida_extinf, re.I):
            salida_extinf = re.sub(
                patron_legacy, lambda _: reemplazo_legacy,
                salida_extinf, count=1, flags=re.I
            )
        return salida_extinf

    anteriores = bloques(referencia)
    por_id, por_url, por_nombre, por_nombre_global = (
        defaultdict(set), defaultdict(set), defaultdict(set), defaultdict(set)
    )
    pluto_nombre_normalizado = {
        normalizar_nombre_canal(canal.get("nombre") or clave): canal
        for clave, canal in pluto_por_nombre.items()
    }
    for item in anteriores:
        if not item["logo"] or not url_es_valida(item["logo"]):
            continue
        if item["id"]:
            por_id[item["id"]].add(item["logo"])
        if item["url"]:
            por_url[item["url"]].add(item["logo"])
        if item["category"] and item["name"]:
            por_nombre[(item["category"], item["name"])].add(item["logo"])
        if item["name"]:
            por_nombre_global[item["name"]].add(item["logo"])

    restaurados_anteriores = 0
    restaurados_pluto = 0
    protegidos = 0
    pendientes = 0
    salida = list(lineas)
    for item in bloques(salida):
        # En la maestra solo se permite restaurar/cambiar los logos que el
        # usuario autorizó expresamente. El resto queda intocable aunque falte.
        extinf = salida[item["index"]]
        actual = re.search(r'tvg-logo="([^"]*)"', extinf, re.I)
        logo_autorizado = logos_autorizados_por_nombre.get(item["name"], "")
        if logo_autorizado and url_es_valida(logo_autorizado):
            logo_actual = actual.group(1).strip() if actual else ""
            if logo_actual != logo_autorizado:
                salida[item["index"]] = poner_logo(extinf, logo_autorizado)
                protegidos += 1
            continue

        # Canales no autorizados: jamás se les asigna un logo nuevo. Se restaura
        # únicamente el logo que ya tenían en la maestra de entrada, usando
        # identidad estable para soportar renovaciones/cambios de URL.
        if nombres_autorizados is not None and item["name"] not in nombres_autorizados:
            logo_bloqueado = logos_bloqueados_por_url.get(item["url"], "") if item["url"] else ""
            if not logo_bloqueado and item["id"]:
                logo_bloqueado = logos_bloqueados_por_identidad.get("id", {}).get(item["id"], "")
            if not logo_bloqueado and item["category"] and item["name"]:
                logo_bloqueado = logos_bloqueados_por_identidad.get("categoria_nombre", {}).get((item["category"], item["name"]), "")
            if not logo_bloqueado and item["name"]:
                logo_bloqueado = logos_bloqueados_por_identidad.get("nombre", {}).get(item["name"], "")
            logo_actual = actual.group(1).strip() if actual else ""
            if logo_bloqueado and url_es_valida(logo_bloqueado) and logo_actual != logo_bloqueado:
                salida[item["index"]] = poner_logo(extinf, logo_bloqueado)
                protegidos += 1
            continue

        logo_bloqueado = logos_bloqueados_por_url.get(item["url"], "") if item["url"] else ""
        if logo_bloqueado and url_es_valida(logo_bloqueado):
            logo_actual = actual.group(1).strip() if actual else ""
            if logo_actual != logo_bloqueado:
                salida[item["index"]] = poner_logo(extinf, logo_bloqueado)
                protegidos += 1
            continue
        if actual and actual.group(1).strip() and url_es_valida(actual.group(1).strip()):
            continue

        # La playlist anterior tiene prioridad solo con coincidencia exacta de URL.
        logo = logos_por_url_prioritarios.get(item["url"], "") if item["url"] else ""
        legado = re.search(r'(?<![\w-])logo="([^"]*)"', extinf, re.I)
        if not logo:
            logo = legado.group(1).strip() if legado else ""
        if not logo and item["url"] and len(por_url.get(item["url"], set())) == 1:
            logo = next(iter(por_url[item["url"]]))
        if not logo and item["id"] and len(por_id.get(item["id"], set())) == 1:
            logo = next(iter(por_id[item["id"]]))
        if not logo and item["category"] and item["name"]:
            candidatos = por_nombre.get((item["category"], item["name"]), set())
            if len(candidatos) == 1:
                logo = next(iter(candidatos))
        if not logo and item["name"]:
            candidatos = por_nombre_global.get(item["name"], set())
            if len(candidatos) == 1:
                logo = next(iter(candidatos))
        if not logo and item["name"] == "deltatv50hd":
            logo = "https://imgur.com/Z1K1tyl.jpg"
        if logo:
            restaurados_anteriores += 1
        else:
            canal = pluto_por_id.get(item["id"]) if item["id"] else None
            if canal is None and item["name"]:
                canal = pluto_nombre_normalizado.get(item["name"])
            if canal:
                m_logo = re.search(r'tvg-logo="([^"]+)"', canal.get("extinf", ""), re.I)
                if m_logo and url_es_valida(m_logo.group(1).strip()):
                    logo = m_logo.group(1).strip()
                    restaurados_pluto += 1
        if logo:
            salida[item["index"]] = poner_logo(extinf, logo)
        else:
            pendientes += 1

    print(
        "  -> Logos restaurados: "
        f"lista anterior={restaurados_anteriores}; Pluto={restaurados_pluto}; "
        f"sin referencia verificable={pendientes}."
    )
    return salida, {
        "lista_anterior": restaurados_anteriores,
        "pluto": restaurados_pluto,
        "protegidos": protegidos,
        "sin_referencia": pendientes,
    }

def clave_orden_anime(nombre, indice=0):
    """Clave canónica: franquicia alfabética, saga en orden narrativo y opciones juntas."""
    nombre = (nombre or "").strip()
    match = re.search(
        r"\s*(?:\[\s*(?:opci[oó]n|opc)\s*\.?\s*(\d+)\s*\]|"
        r"\(\s*(?:opci[oó]n|opc)\s*\.?\s*(\d+)\s*\))$",
        nombre,
        re.I,
    )
    opcion = int(match.group(1) or match.group(2)) if match else 1
    base = nombre[:match.start()].strip() if match else nombre
    canon = normalizar(base)
    familia, saga, alias = canon, 0, 0

    if canon.startswith("dragon ball"):
        familia = "dragon ball"
        if "pelicul" in canon or "movie" in canon:
            saga = 4
        elif "dragon ball / dragon ball z" in canon:
            saga = 0.5
        elif re.search(r"\bgt\b", canon):
            saga = 3
        elif re.search(r"\bsuper\b", canon):
            saga = 2
        elif re.search(r"\bz\b", canon):
            saga = 1
    elif canon.startswith("naruto") or canon.startswith("boruto"):
        familia = "naruto"
        if "pelicul" in canon or "movie" in canon:
            saga = 3
        elif canon.startswith("boruto"):
            saga = 2
        elif "shippuden" in canon:
            saga = 1
    elif "super campeones" in canon or "captain tsubasa" in canon:
        familia = "super campeones"
        alias = 0 if "super campeones" in canon else 1
    elif "caballeros del zodiaco" in canon or "saint seiya" in canon:
        familia = "caballeros del zodiaco"

    return (familia, saga, alias, opcion, canon, indice)


def ordenar_anime_alfabeticamente(lineas):
    """Ordena Anime por franquicia y saga; mantiene opciones contiguas."""
    prefijo, bloques = [], []
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            else:
                bloques[-1]["lineas"].append(lineas[i])
            i += 1
            continue
        inicio = i
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            j += 1
        raw = list(lineas[inicio:j])
        bloques.append({
            "lineas": raw,
            "anime": normalizar(extraer_categoria(raw[0])) == "anime",
            "clave": clave_orden_anime(extraer_nombre(raw[0]), len(bloques)),
        })
        i = j

    anime = sorted(
        (bloque for bloque in bloques if bloque["anime"]),
        key=lambda bloque: bloque["clave"],
    )
    siguiente = iter(anime)
    salida = list(prefijo)
    for bloque in bloques:
        elegido = next(siguiente) if bloque["anime"] else bloque
        salida.extend(elegido["lineas"])
    return salida

def ordenar_musica(lineas):
    """Ordena Música por bloques MTV -> TotalMusic -> Vevo y conserva el resto."""
    indices = [i for i, line in enumerate(lineas) if line.startswith("#EXTINF")]
    if not indices:
        return list(lineas)

    prefijo = list(lineas[:indices[0]])
    bloques = []
    for position, start in enumerate(indices):
        end = indices[position + 1] if position + 1 < len(indices) else len(lineas)
        bloque = list(lineas[start:end])
        extinf = bloque[0]
        categoria = normalizar(extraer_categoria(extinf))
        nombre = normalizar(extraer_nombre(extinf))
        if categoria == normalizar("Música"):
            if nombre == "mtv" or nombre.startswith("mtv "):
                prioridad = 0
            elif nombre.startswith(("totalmusic", "total music")):
                prioridad = 1
            elif nombre.startswith("vevo"):
                prioridad = 2
            else:
                prioridad = 3
        else:
            prioridad = None
        bloques.append({
            "categoria": categoria,
            "prioridad": prioridad,
            "nombre": nombre,
            "lineas": bloque,
        })

    indices_musica = [
        index for index, bloque in enumerate(bloques)
        if bloque["categoria"] == normalizar("Música")
    ]
    if len(indices_musica) < 2:
        return list(lineas)

    musica = [bloques[index] for index in indices_musica]
    # El sort es estable: conserva el orden original dentro de cada prioridad.
    musica.sort(key=lambda bloque: bloque["prioridad"])

    salida = list(prefijo)
    insertado = False
    for bloque in bloques:
        if bloque["categoria"] == normalizar("Música"):
            if not insertado:
                for item in musica:
                    salida.extend(item["lineas"])
                insertado = True
            continue
        salida.extend(bloque["lineas"])
    return salida


def mover_paises_al_final(lineas):
    """Deja CHILE primero y todas las carpetas-país al final.

    Los países se reconocen por el catálogo maestro y por PAIS_POR_FUENTE,
    así una nueva fuente-país queda protegida sin tener que tocar esta función.
    No reclasifica canales ni altera el orden interno de sus bloques.
    """
    prefijo, bloques = [], []
    categorias_pais = set(PAISES_ORDEN_FINAL)
    categorias_pais.update(normalizar(valor) for valor in CATEGORIAS_PAIS.values())
    categorias_pais.update(
        normalizar(valor)
        for valor in PAIS_POR_FUENTE.values()
        if normalizar(valor) not in {"religiosos", "musica", "latam"}
    )
    # CHILE es una carpeta prioritaria, no una carpeta-país del bloque final.
    categorias_pais.discard("chile")

    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            else:
                bloques[-1]["lineas"].append(lineas[i])
            i += 1
            continue

        inicio = i
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            j += 1
        raw = lineas[inicio:j]
        categoria = normalizar(extraer_categoria(raw[0]))
        es_chile = categoria == "chile"
        es_pais = categoria in categorias_pais or categoria.startswith("el salvador")
        bloques.append({"lineas": raw, "pais": es_pais, "chile": es_chile})
        i = j

    chile = [bloque for bloque in bloques if bloque["chile"]]
    normales = [bloque for bloque in bloques if not bloque["chile"] and not bloque["pais"]]
    paises = [bloque for bloque in bloques if bloque["pais"]]
    paises.sort(key=lambda bloque: indice_orden_pais(extraer_categoria(bloque["lineas"][0])))
    salida = list(prefijo)
    for bloque in chile + normales + paises:
        salida.extend(bloque["lineas"])
    return salida
def ordenar_informativos(lineas):
    """Prioriza los canales informativos acordados y deja las señales regionales al final."""
    prefijo, bloques = [], []
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            if not bloques:
                prefijo.append(lineas[i])
            else:
                bloques[-1]["lineas"].append(lineas[i])
            i += 1
            continue
        inicio = i
        j = i + 1
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            j += 1
        raw = lineas[inicio:j]
        categoria = normalizar(extraer_categoria(raw[0]))
        nombre = extraer_nombre(raw[0])
        es_informativo = categoria in {"noticieros", "informativos"}
        bloques.append({
            "lineas": raw,
            "informativo": es_informativo,
            "prioridad": indice_prioridad_informativos(nombre) if es_informativo else None,
            "regional": es_regional_informativos(nombre) if es_informativo else False,
            "orden": len(bloques),
        })
        i = j

    informativos = [bloque for bloque in bloques if bloque["informativo"]]
    if not informativos:
        return list(lineas)
    prioritarios = sorted(
        (bloque for bloque in informativos if bloque["prioridad"] is not None),
        key=lambda bloque: (bloque["prioridad"], bloque["orden"]),
    )
    otros = [
        bloque for bloque in informativos
        if bloque["prioridad"] is None and not bloque["regional"]
    ]
    regionales = [bloque for bloque in informativos if bloque["regional"]]

    # Orden estable de señales regionales conocidas; las demás conservan
    # su orden relativo de origen.
    def prioridad_regional(bloque):
        nombre = normalizar(extraer_nombre(bloque["lineas"][0]))
        if re.match(r"^telesur english\s*\|\s*ve\b", nombre):
            return (0, bloque["orden"])
        if re.match(r"^telemundo noticias (?:california|florida|noreste|texas)\b", nombre):
            return (1, bloque["orden"])
        if re.match(r"^canal 33 tijuana\b", nombre):
            return (2, bloque["orden"])
        if re.match(r"^telesur\s*\|\s*ve\b", nombre):
            return (3, bloque["orden"])
        if re.match(r"^telesur costa rica\b", nombre):
            return (4, bloque["orden"])
        return (5, bloque["orden"])

    regionales.sort(key=prioridad_regional)
    ordenados = iter(prioritarios + otros + regionales)

    salida = list(prefijo)
    for bloque in bloques:
        elegido = next(ordenados) if bloque["informativo"] else bloque
        salida.extend(elegido["lineas"])
    return salida



def reordenar_canales_especiales(lineas):
    """Fija posiciones de CHILE y de WEST/Zoom después de todas las fusiones."""
    prefijo, bloques = [], []
    actual = None
    for linea in lineas:
        if linea.startswith("#EXTINF"):
            if actual is not None:
                bloques.append(actual)
            actual = [linea]
        elif actual is None:
            prefijo.append(linea)
        else:
            actual.append(linea)
    if actual is not None:
        bloques.append(actual)

    def categoria_bloque(bloque):
        return normalizar(extraer_categoria(bloque[0]))

    def clave_bloque(bloque):
        nombre = normalizar(extraer_nombre(bloque[0]))
        nombre = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", nombre)
        return " ".join(nombre.split()).strip()

    # CHILE: Solo TV → Zona Latina → Vía X → TV+.
    zona = [b for b in bloques if categoria_bloque(b) == "chile" and clave_bloque(b).startswith("zona latina")]
    viax = [b for b in bloques if categoria_bloque(b) == "chile" and clave_bloque(b).startswith("via x")]
    tvplus = [b for b in bloques if categoria_bloque(b) == "chile" and re.match(r"^tv\s*\+", clave_bloque(b)) and "pet" not in clave_bloque(b)]
    if zona and viax:
        mover = zona + viax + tvplus
        ids = {id(b) for b in mover}
        restantes = [b for b in bloques if id(b) not in ids]
        anclas = [i for i, b in enumerate(restantes) if categoria_bloque(b) == "chile" and clave_bloque(b).startswith("solo tv")]
        if anclas:
            restantes[anclas[-1] + 1:anclas[-1] + 1] = mover
            bloques = restantes

    # Agrupar base y alternativas en CHILE, Noticieros y Música.
    for categoria_objetivo, prefijo_familia in (("chile", "zona latina"), ("musica", "chocolatefm")):
        def coincide(b):
            key = clave_bloque(b)
            if categoria_bloque(b) != categoria_objetivo:
                return False
            return key.startswith(prefijo_familia) if prefijo_familia != "chocolatefm" else key.replace(" ", "").startswith("chocolatefm")
        familia = [b for b in bloques if coincide(b)]
        if len(familia) > 1:
            ids = {id(b) for b in familia}
            restantes = [b for b in bloques if id(b) not in ids]
            anclas = [i for i, b in enumerate(restantes) if categoria_bloque(b) == categoria_objetivo]
            if anclas:
                base = [b for b in familia if "opcion" not in normalizar(extraer_nombre(b[0]))]
                alternativas = [b for b in familia if "opcion" in normalizar(extraer_nombre(b[0]))]
                restantes[anclas[-1] + 1:anclas[-1] + 1] = base + alternativas
                bloques = restantes

    # Reaplicar el orden de CHILE después de agrupar alternativas de Zona Latina.
    zona = [b for b in bloques if categoria_bloque(b) == "chile" and clave_bloque(b).startswith("zona latina")]
    viax = [b for b in bloques if categoria_bloque(b) == "chile" and clave_bloque(b).startswith("via x")]
    tvplus = [b for b in bloques if categoria_bloque(b) == "chile" and re.match(r"^tv\s*\+", clave_bloque(b)) and "pet" not in clave_bloque(b)]
    if zona and viax:
        mover = zona + viax + tvplus
        ids = {id(b) for b in mover}
        restantes = [b for b in bloques if id(b) not in ids]
        anclas = [i for i, b in enumerate(restantes) if categoria_bloque(b) == "chile" and clave_bloque(b).startswith("solo tv")]
        if anclas:
            restantes[anclas[-1] + 1:anclas[-1] + 1] = mover
            bloques = restantes

    # Pauta TV es prioridad nacional: agrupar sus alternativas sin enviarlas
    # detrás de las señales regionales.
    pauta = [b for b in bloques if categoria_bloque(b) == "noticieros" and clave_bloque(b).startswith("pauta")]
    if len(pauta) > 1:
        ids = {id(b) for b in pauta}
        indices = [i for i, b in enumerate(bloques) if id(b) in ids]
        primera = min(indices)
        base = [b for b in pauta if "opcion" not in normalizar(extraer_nombre(b[0]))]
        alternativas = [b for b in pauta if "opcion" in normalizar(extraer_nombre(b[0]))]
        restantes = [b for b in bloques if id(b) not in ids]
        restantes[primera:primera] = base + alternativas
        bloques = restantes

    salida = list(prefijo)
    for bloque in bloques:
        salida.extend(bloque)

    # Aplicar la misma regla antes de la validación inicial y al final del
    # orquestador: WEST 1080p y WEST TV deben preceder a toda la familia Zoom.
    # Cine Western no se considera una señal WEST.
    salida, _ = ordenar_zoom_despues_de_west(salida)
    return salida


def extraer_nombre(linea):
    """Obtiene el nombre del canal desde una línea EXTINF normalizada."""
    linea = normalizar_extinf_linea(linea)
    return linea.split(",", 1)[1].strip() if "," in linea else ""


def parsear_m3u(texto):
    """Parsea entradas M3U y conserva directivas asociadas a cada canal."""
    resultado = []
    actual = None
    for linea in str(texto or "").splitlines():
        linea = linea.strip()
        if not linea:
            continue
        if linea.upper().startswith("#EXTINF"):
            if actual and actual.get("url"):
                resultado.append(actual)
            linea = normalizar_extinf_linea(linea)
            actual = {
                "extinf": linea,
                "nombre": extraer_nombre(linea),
                "categoria": extraer_categoria(linea),
                "extras": [],
            }
        elif linea.startswith("#") and actual:
            actual["extras"].append(linea)
        elif not linea.startswith("#") and url_es_valida(linea) and actual:
            actual["url"] = linea
            resultado.append(actual)
            actual = None
    return resultado


def main():
    print("=" * 72)
    print("        ALIMENTADOR / COMPLEMENTADOR DE LA PRINCIPAL")
    print("=" * 72)

    if not PRINCIPAL.exists():
        print(f"ERROR: no existe: {PRINCIPAL}")
        raise SystemExit(1)

    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0"})

    lineas = PRINCIPAL.read_text(
        encoding="utf-8",
        errors="replace",
    ).splitlines()
    # Reparación temprana: recuperar cualquier entrada protegida que una
    # ejecución anterior haya dejado en Reality, país u otra carpeta.
    lineas, competencia_reparados_inicio = forzar_categoria_competencia_protegida(lineas)
    if competencia_reparados_inicio:
        print(
            "[BLINDAJE COMPETENCIA] "
            f"{competencia_reparados_inicio} entradas corregidas al iniciar."
        )
    lineas_iniciales = list(lineas)

    total_inicial = sum(1 for x in lineas if x.startswith("#EXTINF"))

    bloques_no_pluto_iniciales = extraer_bloques_no_pluto_por_url(lineas)

    # 1) Pluto: sustituir automáticamente cualquier enlace de terceros
    # por nuestra URL vigente. Solo se elimina un Pluto tercero cuando no
    # existe reemplazo propio; los canales no-Pluto no se tocan.
    lineas, pluto_reemplazo = reemplazar_pluto_tercero_por_propio(
        lineas,
        session,
    )
    pluto_errores = pluto_reemplazo.get("errores_catalogo", 0)

    # 2) Pluto: sincronizar las carpetas de los canales que YA estaban
    # en la principal con la categoría declarada por nuestras fuentes.
    # Solo cambia group-title; no elimina ni cambia URLs.
    (
        lineas,
        pluto_reubicados,
        pluto_reubicados_errores,
        pluto_reubicados_por_categoria,
    ) = reclasificar_pluto_existente(lineas, session)

    # 3) Pluto: las fuentes permitidas son LATAM, ES, MX y Competencia curada.
    # No se consulta ninguna playlist regional Pluto eliminada.
    pluto_brasil_movidos = 0
    pluto_brasil_errores = 0

    # 4) Pluto: una sola entrada por channel ID en toda la principal.
    # Conserva la primera aparición y elimina copias regionales del mismo
    # canal, aunque tengan URLs Pluto distintas.
    lineas, pluto_duplicados_existentes = deduplicar_pluto_existente(lineas)

    # 5) Pluto: Retro/Paranormal usan LATAM; Competencia usa LATAM + fuente curada global.
    (
        lineas,
        pluto_canonicos_eliminados,
        pluto_canonicos_movidos,
    ) = limpiar_pluto_categorias_canonicas(
        lineas,
        session,
        identidades_protegidas={
            identidad_pluto(canal.get("extinf", ""), canal.get("url", ""))
            for canal in parsear_m3u("\n".join(lineas))
            if es_url_pluto(canal.get("url", ""))
        },
    )

    # 6) Limpieza de TOTAL, OTROS y categoría vacía.
    lineas, limpieza = limpiar_total_otros_y_sin_nombre(lineas)

    categorias = categorias_de_lineas(lineas)
    categorias_iniciales_normalizadas = {normalizar(x) for x in categorias}
    urls_globales = mapa_urls_principal(lineas)

    # Pluto sí se deduplica por identidad/channel ID entre nuestras fuentes:
    # LATAM tiene prioridad; ES y MX solo complementan IDs que aún no existen.
    # Para fuentes normales, agregar_bloque() evita repetir la URL exacta.
    pluto_ids_canonicos = obtener_ids_pluto_canonicos(session)

    ids_pluto_fuentes = set()
    aliases_pluto_fuentes = defaultdict(set)
    urls_pluto_fuentes_por_id = defaultdict(set)
    canales_pluto_fuentes_por_id = defaultdict(list)
    urls_pluto_fuentes = set()

    bloques_nuevos = []
    agregados_normales = 0
    agregados_pluto = 0
    omitidos_duplicados = 0
    errores = pluto_errores

    # --------------------------------------------------------
    # FUENTES COLABORADORAS
    # --------------------------------------------------------
    referencias_canales_logo = []
    for i, fuente in enumerate(FUENTES, 1):
        print(f"\n[FUENTE {i}/{len(FUENTES)}] {fuente}")
        try:
            r = obtener_respuesta_fuente(session, fuente, timeout=30)
            canales = parsear_m3u(r.text)
            referencias_canales_logo.extend(canales)
            if fuente_es_iptvsv := es_fuente_iptvsv(fuente):
                # Primero sincronizar group-title de las URLs que ya existen.
                # Validar antes de esta reconciliación bloqueaba toda la fuente
                # precisamente cuando IPTV-SV traía una categoría actualizada.
                lineas, iptvsv_reclasificados, iptvsv_conflictos = reclasificar_iptvsv_existente(
                    lineas,
                    canales,
                    categorias,
                )
                if iptvsv_reclasificados:
                    print(f"  -> IPTVSV URLs existentes reclasificadas: {iptvsv_reclasificados}")
                if iptvsv_conflictos:
                    print(f"  -> IPTVSV conflictos de categoría por URL: {iptvsv_conflictos}")
                iptvsv_auditoria = validar_integridad_iptvsv(
                    lineas,
                    canales,
                    categorias,
                )
                print(
                    "  -> IPTVSV integridad: "
                    f"{iptvsv_auditoria['urls_fuente']} URLs fuente, "
                    f"{iptvsv_auditoria['conflictos_fuente']} conflictos de URL, "
                    f"{iptvsv_auditoria['errores_categoria']} categorías incorrectas."
                )
            pais_fuente = next(
                (pais for clave, pais in PAIS_POR_FUENTE.items()
                 if clave.lower() in fuente.lower()),
                None,
            )
            nuevos = 0
            omitidos_regla_especial = 0
            canales_destinados = []
            for canal in canales:
                if canal_excluido_pluto_es(fuente, canal):
                    omitidos_regla_especial += 1
                    continue
                if fuente_es_iptvsv:
                    destino = determinar_destino_iptvsv(
                        canal.get("categoria", ""),
                        canal.get("nombre", ""),
                        categorias,
                    )
                    if destino is None:
                        omitidos_regla_especial += 1
                        continue
                else:
                    destino = determinar_destino(
                        canal.get("categoria", ""),
                        canal.get("nombre", ""),
                        pais_fuente,
                        categorias,
                    )

                if not destino and normalizar(canal.get("categoria", "")) in {"total", "otros"}:
                    destino = destino_especial_total_otros(
                        canal.get("nombre", ""),
                        canal.get("categoria", ""),
                        categorias,
                    )
                if not destino or normalizar(destino) in {"total", "otros"}:
                    continue
                canales_destinados.append((canal, destino))

            lineas, sincronizacion = sincronizar_enlaces_existentes(lineas, canales_destinados)
            urls_globales = mapa_urls_principal(lineas)
            # Las fuentes previas del mismo ciclo aún pueden tener bloques
            # pendientes de insertar; no perder sus URLs al recalcular el mapa.
            urls_globales.update(
                item["bloque"][-1].strip()
                for item in bloques_nuevos
                if item.get("bloque") and url_es_valida(item["bloque"][-1].strip())
            )
            if any(sincronizacion.values()):
                print(
                    "  -> sincronización de canales existentes: "
                    f"{sincronizacion['urls_actualizadas']} URLs, "
                    f"{sincronizacion['nombres_actualizados']} nombres, "
                    f"{sincronizacion['categorias_actualizadas']} categorías."
                )

            for canal, destino in canales_destinados:
                if agregar_bloque(canal, destino, urls_globales, bloques_nuevos):
                    agregados_normales += 1
                    nuevos += 1
                else:
                    omitidos_duplicados += 1
            print(f"  -> nuevos: {nuevos}")
            if fuente_es_iptvsv and omitidos_regla_especial:
                print(f"  -> IPTVSV omitidos por regla especial (país genérico): {omitidos_regla_especial}")
        except Exception as e:
            errores += 1
            print(f"  -> ERROR: {e}")

    # --------------------------------------------------------
    # FUENTE COMPLEMENTARIA DE UN SOLO CANAL: FEAR FACTOR (no importar el resto del catálogo).
    if FUENTE_FEAR_FACTOR:
        print(f"\n[CANAL ÚNICO] Fear Factor <- {FUENTE_FEAR_FACTOR}")
        try:
            respuesta = session.get(FUENTE_FEAR_FACTOR, timeout=30)
            respuesta.raise_for_status()
            canal = seleccionar_canal_fear_factor(parsear_m3u(respuesta.text))
            if canal:
                referencias_canales_logo.append(canal)
            if not canal:
                raise RuntimeError("No existe bloque reproducible con nombre exacto Fear Factor.")
            logo = re.search(r'tvg-logo="([^"]+)"', canal.get("extinf", ""), re.I)
            if not logo or not url_es_valida(logo.group(1)):
                raise RuntimeError("Fear Factor no trae logo HTTP(S) válido.")
            destino = buscar_categoria_existente("Competencia", categorias)
            if not destino:
                raise RuntimeError("La categoría Competencia no existe; no se crean categorías nuevas.")
            url_fear = canal["url"].strip()
            logo_fear = logo.group(1).strip()
            existente = False
            for indice_url, linea_url in enumerate(lineas):
                if linea_url.strip() != url_fear:
                    continue
                indice_extinf = indice_url - 1
                while indice_extinf >= 0 and not lineas[indice_extinf].startswith("#EXTINF"):
                    indice_extinf -= 1
                if indice_extinf < 0:
                    continue
                extinf = lineas[indice_extinf]
                logo_existente = re.search(r'tvg-logo="([^"]*)"', extinf, re.I)
                if not logo_existente:
                    logo_existente = re.search(r'(?<![\w-])logo="([^"]*)"', extinf, re.I)
                # Fear Factor conserva cualquier logo que ya tenga la maestra.
                # La fuente solo completa el atributo cuando realmente falta.
                if not logo_existente or not url_es_valida(logo_existente.group(1)):
                    coma = extinf.find(",")
                    extinf = (
                        extinf[:coma].rstrip() + " tvg-logo=\"" + logo_fear + "\"" + extinf[coma:]
                        if coma >= 0 else extinf
                    )
                extinf = reemplazar_categoria(extinf, destino)
                if "," in extinf:
                    extinf = extinf.rsplit(",", 1)[0] + ",Fear Factor"
                lineas[indice_extinf] = extinf
                existente = True
            if existente:
                print("  -> Fear Factor existente actualizado: Competencia + logo oficial de la fuente.")
            else:
                urls = mapa_urls_principal(lineas)
                urls.update(item["bloque"][-1].strip() for item in bloques_nuevos
                            if item.get("bloque") and url_es_valida(item["bloque"][-1].strip()))
                if agregar_bloque(canal, destino, urls, bloques_nuevos):
                    agregados_normales += 1
                    print("  -> Fear Factor agregado a Competencia con URL y logo fuente.")
                else:
                    print("  -> Fear Factor omitido: URL ya presente en un bloque pendiente.")
        except Exception as error_fear:
            errores += 1
            print(f"  -> ERROR Fear Factor: {error_fear}")
    # --------------------------------------------------------

    # PLUTO: proceso independiente.
    # --------------------------------------------------------
    print("\n" + "=" * 72)
    print("PLUTO — SOLO FUENTES PROPIAS")
    print("=" * 72)

    fuentes_pluto_importacion = ordenar_fuentes_pluto()
    for i, fuente in enumerate(fuentes_pluto_importacion, 1):
        print(f"\n[PLUTO {i}/{len(fuentes_pluto_importacion)}] {fuente}")
        try:
            r = session.get(fuente, timeout=30)
            r.raise_for_status()
            canales = parsear_m3u(r.text)
            referencias_canales_logo.extend(canales)
            nuevos = 0
            sin_categoria = 0

            for canal in canales:
                # Pluto ES no debe reinsertar Anime ni la variante regional
                # no funcional de Los Pitufos, ni siquiera en la reparación final.
                if canal_excluido_pluto_es(fuente, canal):
                    continue

                destino = determinar_destino_pluto(
                    canal.get("categoria", ""),
                    canal.get("nombre", ""),
                    categorias,
                )

                if not destino:
                    # No crear carpetas genéricas Pluto TV ni categorías vacías.
                    sin_categoria += 1
                    continue

                url_pluto_fuente = canal.get("url", "").strip()
                if url_pluto_fuente:
                    urls_pluto_fuentes.add(url_pluto_fuente)

                identidad = identidad_pluto(canal.get("extinf", ""), url_pluto_fuente)
                if identidad:
                    urls_pluto_fuentes_por_id[identidad].add(canal.get("url", "").strip())
                    canales_pluto_fuentes_por_id[identidad].append(canal)

                            # Pluto se deduplica por channel ID global: LATAM gana y
                # ES/MX solo aportan IDs todavía ausentes.
                if (
                    identidad
                    and normalizar(destino) in PLUTO_CATEGORIAS_CANONICAS
                    and pluto_ids_canonicos
                    and identidad not in pluto_ids_canonicos
                ):
                    omitidos_duplicados += 1
                    continue

                if debe_omitir_identidad_pluto(fuente, identidad, ids_pluto_fuentes):
                    omitidos_duplicados += 1
                    continue

                # Solo los IDs que realmente aceptamos entran en la cobertura
                # obligatoria. Copias regionales/JWT del mismo ID no se exigen.
                if identidad:
                    ids_pluto_fuentes.add(identidad)
                    aliases_pluto_fuentes[identidad].update(
                        identidades_pluto(canal.get("extinf", ""), url_pluto_fuente)
                    )

                if agregar_bloque(canal, destino, urls_globales, bloques_nuevos):
                    agregados_pluto += 1
                    nuevos += 1
                else:
                    omitidos_duplicados += 1

            print(f"  -> nuevos: {nuevos}")
            if sin_categoria:
                print(f"  -> sin categoría: {sin_categoria}")
        except Exception as e:
            errores += 1
            print(f"  -> ERROR: {e}")

    # 6) Insertar primero los canales nuevos dentro de sus carpetas existentes.
    # Regla estricta: las fuentes nunca crean categorías nuevas.
    lineas = insertar_bloques(lineas, bloques_nuevos)

    # Reaplicar categorías después de insertar las fuentes propias: así la
    # fuente curada puede mover a Competencia canales que ya existían en ES.
    (
        lineas,
        pluto_reubicados_post_import,
        pluto_reubicados_post_import_errores,
        pluto_reubicados_post_import_por_categoria,
    ) = reclasificar_pluto_existente(lineas, session)
    pluto_reubicados += pluto_reubicados_post_import
    pluto_reubicados_errores += pluto_reubicados_post_import_errores

    # 7) Consolidar Pluto sin perder alternativas; la renovación anterior
    # ya aplicó prioridad LATAM > ES > MX.
    lineas, pluto_prioridad_eliminados = deduplicar_pluto_por_prioridad(
        lineas,
        canales_pluto_fuentes_por_id,
    )

    # 8) Consolidar físicamente SOLO Pluto. Esto elimina bloques Pluto
    # intercalados entre categorías ajenas sin mover ningún bloque no-Pluto.
    (
        lineas,
        pluto_movidos_fisicamente,
        pluto_movidos_fisicamente_por_categoria,
    ) = reubicar_bloques_pluto_sin_reordenar_principal(lineas)

    # 9) Limpieza de seguridad: nunca conservar EXTINF sin URL.
    lineas, extinf_huerfanos_eliminados = limpiar_extinf_huerfanos(lineas)

    # 10) Auditoría/normalización FINAL: consolida las carpetas y aplica
    # exclusivamente el orden maestro ACTUAL. La lista antigua no se usa
    # para volver a imponer un orden histórico.
    lineas, cambios_orden = ordenar_y_normalizar_carpetas(lineas)

    # 11) Auditoría final: exact-URL dedupe y limpieza de carpetas especiales.
    (
        lineas,
        duplicados_limpieza_final,
        movimientos_especiales,
    ) = limpiar_duplicados_globales_y_carpetas_especiales(lineas)

    # La limpieza puede vaciar bloques o mover canales, por lo que se vuelve
    # a aplicar el orden maestro una sola vez, sin tocar el orden interno.
    lineas, cambios_orden_final = ordenar_y_normalizar_carpetas(lineas)
    for clave, valor in cambios_orden_final.items():
        if isinstance(valor, int):
            cambios_orden[clave] = cambios_orden.get(clave, 0) + valor

    orden_carpetas = cambios_orden

    # 12) Validación final de URLs duplicadas globales.
    vistos = set()
    duplicados_finales = 0
    for linea in lineas:
        u = linea.strip()
        if url_es_valida(u):
            if u in vistos:
                duplicados_finales += 1
            vistos.add(u)

    # Consolidar de nuevo las categorías después de los ajustes previos.
    # La restauración de canales no-Pluto se ejecuta más abajo, al final.
    lineas, cambios_orden_post_restauracion = ordenar_y_normalizar_carpetas(lineas)
    if cambios_orden_post_restauracion:
        print("Orden final tras autorreparación aplicado.")

    # 14) Consolidación física definitiva: una sola sección por categoría.
    lineas, categorias_fisicas = consolidar_bloques_por_categoria(lineas)
    print(f"Consolidación física final: {categorias_fisicas} categorías.")

    # 15) VALIDACIÓN BLOQUEANTE ANTES DE ESCRIBIR LA PRINCIPAL.
    # Si falla, el workflow se detiene y NO publica una lista incompleta.
    categorias_finales = []
    bloques_finales = []
    categoria_actual = None
    for linea_final in lineas:
        if not linea_final.startswith("#EXTINF"):
            continue
        cat_final = extraer_categoria(linea_final)
        if cat_final != categoria_actual:
            bloques_finales.append(cat_final)
            categoria_actual = cat_final
        categorias_finales.append(normalizar(cat_final))

    prohibidas = {"pluto tv", "total", "otros"}
    categorias_finales_normalizadas = {normalizar(x) for x in categorias_finales}
    alias_permitidos = {
        "el salvador": "el salvador - tcs",
        "documentales y cultura": "documentales",
    }
    categorias_nuevas = {
        cat for cat in categorias_finales_normalizadas
        if cat not in categorias_iniciales_normalizadas
        and alias_permitidos.get(cat) not in categorias_iniciales_normalizadas
        and cat != normalizar("el salvador")
    }
    if categorias_nuevas:
        raise RuntimeError(
            "VALIDACION DE CATEGORIAS FALLIDA: se crearon carpetas nuevas: "
            + ", ".join(sorted(categorias_nuevas))
        )
    presentes_prohibidas = sorted(set(categorias_finales) & prohibidas)
    if presentes_prohibidas:
        raise RuntimeError(
            "VALIDACION DE CARPETAS FALLIDA: siguen presentes "
            + ", ".join(presentes_prohibidas)
        )

    repetidas_bloques = [
        cat for cat in set(bloques_finales)
        if bloques_finales.count(cat) > 1
    ]
    if repetidas_bloques:
        raise RuntimeError(
            "VALIDACION DE BLOQUES FALLIDA: categorías físicas repetidas: "
            + ", ".join(sorted(repetidas_bloques))
        )

    if not lineas or not any(x.startswith("#EXTINF") for x in lineas):
        raise RuntimeError("VALIDACION FALLIDA: la principal quedó sin canales.")

    # Validar después del reordenamiento editorial final: antes se validaba
    # el orden previo y el propio script reordenaba WEST/Zoom recién después.
    lineas = reordenar_canales_especiales(lineas)
    lineas, orden_entretenimiento_stats = ordenar_entretenimiento(lineas)
    print("[EDITORIAL] Entretenimiento restaurado:", orden_entretenimiento_stats)

    # Al mover Pluto TV Motor a Deportes, la categoría puede aparecer antes
    # por la posición de la fuente importada. Reaplicar el orden global de
    # carpetas sin alterar el orden interno de los canales.
    try:
        from scripts.blindajes_principal import ordenar_categorias_definitivo
    except ImportError:
        from blindajes_principal import ordenar_categorias_definitivo
    lineas = ordenar_categorias_definitivo(lineas)

    texto_final = "\n".join(lineas)
    errores_estructura = validate_groups(extract_groups(texto_final)) + validate_special_placements(texto_final)
    if errores_estructura:
        raise RuntimeError("La lista no supera la validación editorial: " + " | ".join(errores_estructura))
    if not texto_final.endswith("\n"):
        texto_final += "\n"

    total_final = sum(1 for x in lineas if x.startswith("#EXTINF"))

    # 17) BLOQUEO DE SEGURIDAD: ninguna señal Pluto presente en las fuentes propias
    # puede desaparecer silenciosamente por una deduplicación por ID.
    ids_pluto_finales = set()
    for i_final, linea_final in enumerate(lineas):
        if linea_final.startswith("#EXTINF"):
            j_final = i_final + 1
            while j_final < len(lineas) and lineas[j_final].startswith("#"):
                j_final += 1
            if j_final < len(lineas) and url_es_valida(lineas[j_final].strip()):
                identidad_final = identidad_pluto(linea_final, lineas[j_final].strip())
                if identidad_final:
                    ids_pluto_finales.add(identidad_final)

    urls_finales = {
        linea_final.strip()
        for linea_final in lineas
        if url_es_valida(linea_final.strip())
    }

    # AUTORREPARACIÓN PLUTO: si una identidad fuente desapareció durante
    # alguna limpieza posterior, reinsertar una representación válida de la
    # misma fuente antes de declarar la principal incompleta.
    ids_pluto_finales_pre = set()
    for i_pre, linea_pre in enumerate(lineas):
        if linea_pre.startswith("#EXTINF"):
            j_pre = i_pre + 1
            while j_pre < len(lineas) and lineas[j_pre].startswith("#"):
                j_pre += 1
            if j_pre < len(lineas) and url_es_valida(lineas[j_pre].strip()):
                identidad_pre = identidad_pluto(linea_pre, lineas[j_pre].strip())
                if identidad_pre:
                    ids_pluto_finales_pre.add(identidad_pre)

    reparados_pluto = 0
    for identidad, canales_fuente in canales_pluto_fuentes_por_id.items():
        if identidad in ids_pluto_finales_pre:
            continue
        canal_fuente = next(
            (c for c in canales_fuente if c.get("url", "").strip() not in urls_finales),
            None,
        )
        if not canal_fuente:
            continue
        destino_fuente = determinar_destino_pluto(
            canal_fuente.get("categoria", ""),
            canal_fuente.get("nombre", ""),
            categorias_de_lineas(lineas),
        )
        if not destino_fuente:
            continue
        extinf_reparado = reemplazar_categoria(
            canal_fuente.get("extinf", ""),
            destino_fuente,
        )
        bloque_reparado = [extinf_reparado]
        bloque_reparado.extend(canal_fuente.get("extras", []))
        bloque_reparado.append(canal_fuente.get("url", "").strip())
        lineas.extend(bloque_reparado)
        urls_finales.add(canal_fuente.get("url", "").strip())
        reparados_pluto += 1

    if reparados_pluto:
        lineas, _ = deduplicar_pluto_existente(lineas)
        lineas, _ = ordenar_y_normalizar_carpetas(lineas)
        urls_finales = {
            linea_final.strip()
            for linea_final in lineas
            if url_es_valida(linea_final.strip())
        }

    # Repetir validación física después del autorreparo.
    categorias_finales_post = []
    bloques_finales_post = []
    categoria_actual_post = None
    for linea_post in lineas:
        if not linea_post.startswith("#EXTINF"):
            continue
        cat_post = extraer_categoria(linea_post)
        if cat_post != categoria_actual_post:
            bloques_finales_post.append(cat_post)
            categoria_actual_post = cat_post
        categorias_finales_post.append(normalizar(cat_post))

    repetidas_post = [
        cat for cat in set(bloques_finales_post)
        if bloques_finales_post.count(cat) > 1
    ]
    if repetidas_post:
        raise RuntimeError(
            "VALIDACION FINAL DE BLOQUES FALLIDA: categorías físicas repetidas: "
            + ", ".join(sorted(repetidas_post))
        )

    # Integrar Pluto MX externo después de las limpiezas para conservar alternativas.
    lineas, pluto_mx_auditoria = integrar_pluto_mx(lineas, session)
    print(
        "Pluto MX externo: "
        f"{pluto_mx_auditoria['agregadas']} agregadas; "
        f"{pluto_mx_auditoria['bases_nuevas']} bases nuevas; "
        f"{pluto_mx_auditoria['sin_coincidencia']} sin coincidencia."
    )

    # La identidad de Pluto ES es obligatoria para esta limpieza. Si no se puede
    # verificar el catálogo, se aborta antes de escribir la lista principal.
    ids_pluto_es_anime = cargar_ids_pluto_es_anime(session)

    # Las reglas de referencia se aplican después de restaurar
    # los canales existentes, para que ninguna reconciliación posterior los deshaga.

    # Restaurar al FINAL de todas las limpiezas y ajustes. Antes se hacía
    # demasiado pronto: las correcciones de referencia y otras normalizaciones
    # posteriores podían volver a retirar los canales recién recuperados.
    # Las categorías eliminadas explícitamente se excluyen dentro del restaurador.
    lineas, no_pluto_restaurados = restaurar_no_pluto_existente(
        lineas,
        bloques_no_pluto_iniciales,
    )
    if no_pluto_restaurados:
        print(f"Autorreparación final: {no_pluto_restaurados} canales no-Pluto restaurados.")

    # Restaurar primero el orden de los canales que ya estaban publicados.
    # Los nuevos se anexan; las carpetas especiales y Pluto conservan sus reglas.
    ids_pluto_orden_protegidos = (
        set(ids_pluto_fuentes)
        | set(pluto_ids_canonicos)
        | obtener_ids_pluto_existentes(lineas_iniciales)
    )
    lineas = restaurar_orden_original_por_categoria(
        lineas,
        lineas_iniciales,
        categorias_reordenables={"Entretenimiento"},
        ids_pluto=ids_pluto_orden_protegidos,
    )

    # Aplicar al FINAL las reglas solicitadas: la restauración histórica puede
    # volver a colocar canales infantiles en su categoría/posición anterior.
    lineas = aplicar_ajustes_referencia(lineas, ids_pluto_es_anime)

    lineas = agrupar_alternativas_por_identidad(lineas)
    total_final = sum(1 for x in lineas if x.startswith("#EXTINF"))

    # ÚLTIMA barrera Pluto: las correcciones posteriores pueden retirar una
    # entrada ya reparada. Restaurar después de TODAS las transformaciones.
    aliases_pluto_salida = set()
    for i_final, extinf_final in enumerate(lineas):
        if not extinf_final.startswith("#EXTINF"):
            continue
        j_final = i_final + 1
        while j_final < len(lineas) and lineas[j_final].startswith("#"):
            j_final += 1
        if j_final < len(lineas) and url_es_valida(lineas[j_final].strip()):
            aliases_pluto_salida.update(
                identidades_pluto(extinf_final, lineas[j_final].strip())
            )

    pluto_reinsertados_finales = []
    for identidad in sorted(ids_pluto_fuentes):
        aliases_fuente = aliases_pluto_fuentes.get(identidad, {identidad})
        if aliases_fuente & aliases_pluto_salida:
            continue
        candidatos = canales_pluto_fuentes_por_id.get(identidad, [])
        canal_fuente = next(
            (c for c in candidatos if (c.get("url") or "").strip()),
            None,
        )
        if not canal_fuente:
            raise RuntimeError(
                f"PLUTO BLOQUEADO: no existe bloque fuente para restaurar {identidad}."
            )
        destino = determinar_destino_pluto(
            canal_fuente.get("categoria", ""),
            canal_fuente.get("nombre", ""),
            categorias_de_lineas(lineas),
        )
        if not destino:
            raise RuntimeError(
                f"PLUTO BLOQUEADO: {identidad} no tiene una categoría existente válida "
                f"(fuente: {canal_fuente.get('categoria', '')!r})."
            )
        pluto_reinsertados_finales.append({
            "categoria": destino,
            "bloque": construir_bloque(canal_fuente, destino),
        })
        aliases_pluto_salida.update(identidades_pluto(
            canal_fuente.get("extinf", ""),
            canal_fuente.get("url", ""),
        ))

    if pluto_reinsertados_finales:
        # Insertar después del ÚLTIMO bloque completo de cada categoría.
        # encontrar_rango_categoria devuelve índices EXTINF; insertar justo
        # después de ese índice partiría el bloque anterior y corrompería la M3U.
        posiciones_por_categoria = {}
        i_pos = 0
        while i_pos < len(lineas):
            if not lineas[i_pos].startswith("#EXTINF"):
                i_pos += 1
                continue
            j_pos = i_pos + 1
            while j_pos < len(lineas) and lineas[j_pos].startswith("#") and not lineas[j_pos].startswith("#EXTINF"):
                j_pos += 1
            if j_pos < len(lineas) and url_es_valida(lineas[j_pos].strip()):
                clave_categoria = normalizar(extraer_categoria(lineas[i_pos]))
                posiciones_por_categoria[clave_categoria] = j_pos + 1
                i_pos = j_pos + 1
            else:
                i_pos = j_pos

        agrupados_pluto = defaultdict(list)
        for item in pluto_reinsertados_finales:
            agrupados_pluto.setdefault(normalizar(item["categoria"]), []).append(item["bloque"])

        inserciones = []
        for clave_categoria, bloques_categoria in agrupados_pluto.items():
            posicion = posiciones_por_categoria.get(clave_categoria)
            if posicion is None:
                raise RuntimeError(
                    f"PLUTO BLOQUEADO: no se encontró el cierre de la categoría {clave_categoria!r}."
                )
            bloque_conjunto = []
            for bloque in bloques_categoria:
                bloque_conjunto.extend(bloque)
            inserciones.append((posicion, bloque_conjunto))

        for posicion, contenido_insertar in sorted(inserciones, reverse=True):
            lineas[posicion:posicion] = contenido_insertar

        print(
            "Autorreparación Pluto final: "
            f"{len(pluto_reinsertados_finales)} canales reinsertados tras la última normalización."
        )

    # Consolidar alternativas ANTES de la restauración definitiva.
    # El agrupador conserva la primera aparición del bloque y podía adelantar
    # una identidad reasignada después de haber restaurado el orden histórico.
    lineas = agrupar_alternativas_por_identidad(lineas)

    # La última operación estructural debe ser restaurar el orden histórico:
    # así ninguna consolidación posterior puede mover un canal existente.
    lineas = restaurar_orden_original_por_categoria(
        lineas,
        lineas_iniciales,
        categorias_reordenables={
            "Entretenimiento",
            "Infantiles",
        },
        ids_pluto=ids_pluto_orden_protegidos,
    )
    lineas = blindar_categoria_general(lineas)

    # Restauración final de Pluto MX: la restauración histórica puede retirar
    # una URL externa aunque la alternativa se hubiera agregado antes.
    # La integración es idempotente (omite URLs ya presentes) y se ejecuta
    # después de la última restauración estructural.
    lineas, pluto_mx_final = integrar_pluto_mx(lineas, session)
    print(
        "Blindaje final Pluto MX: "
        f"{pluto_mx_final['agregadas']} alternativas recuperadas; "
        f"{pluto_mx_final['sin_coincidencia']} sin coincidencia."
    )

    # Prioridad informativa explícita: canales nacionales primero y señales
    # regionales al final, sin cambiar el orden de las demás categorías.
    lineas = ordenar_informativos(lineas)

    # Las variantes no-Pluto pueden compartir tvg-id con una URL Pluto.
    # Añadir los IDs observados en la salida final al conjunto protegido para
    # que una alternativa regional no se confunda con un canal normal reordenado.
    ids_pluto_orden_protegidos.update(obtener_ids_pluto_existentes(lineas))

    # Aplicar las directivas de reconexión a la representación final.
    lineas, reconexiones_agregadas = aplicar_reconexion_por_canal(lineas)
    # Reutilizar también los logos verificados que llegan en las fuentes Pluto propias.
    # Solo se aceptan identidades/nombres con un único logo candidato, para no cruzar marcas.
    logos_pluto_por_id = defaultdict(set)
    logos_pluto_por_nombre = defaultdict(set)
    canal_pluto_por_id = {}
    canal_pluto_por_nombre = {}
    for candidatos in canales_pluto_fuentes_por_id.values():
        for canal_pluto in candidatos:
            extinf_pluto = canal_pluto.get("extinf", "")
            match_id = re.search(r'tvg-id="([^"]+)"', extinf_pluto, re.I)
            match_logo = re.search(r'tvg-logo="([^"]+)"', extinf_pluto, re.I)
            logo_pluto = match_logo.group(1).strip() if match_logo else ""
            if not url_es_valida(logo_pluto):
                continue
            nombre_pluto = normalizar_nombre_canal(
                canal_pluto.get("nombre") or extraer_nombre(extinf_pluto)
            )
            if match_id:
                id_pluto = match_id.group(1).strip().lower()
                logos_pluto_por_id[id_pluto].add(logo_pluto)
                canal_pluto_por_id[id_pluto] = canal_pluto
            if nombre_pluto:
                logos_pluto_por_nombre[nombre_pluto].add(logo_pluto)
                canal_pluto_por_nombre[nombre_pluto] = canal_pluto

    pluto_por_id = {
        ident: canal_pluto_por_id[ident]
        for ident, logos in logos_pluto_por_id.items()
        if len(logos) == 1
    }
    pluto_por_nombre = {
        nombre: canal_pluto_por_nombre[nombre]
        for nombre, logos in logos_pluto_por_nombre.items()
        if len(logos) == 1
    }
    # Referencias de logos: lista de entrada + copia histórica GOD en solo lectura.
    # GOD nunca se escribe ni se modifica; solo sirve para recuperar metadatos ausentes.
    referencias_logos = list(lineas_iniciales)
    logos_historicos = {}
    archivo_referencias = BASE / "scripts" / "logo_references.json"
    if archivo_referencias.is_file():
        try:
            datos_referencias = json.loads(
                archivo_referencias.read_text(encoding="utf-8")
            )
            logos_historicos = {
                url: logo
                for url, logo in datos_referencias.get("logos", {}).items()
                if url_es_valida(url) and url_es_valida(logo)
            }
            print(f"Referencias históricas exactas de logo cargadas: {len(logos_historicos)}")
        except (OSError, ValueError, TypeError) as error_referencias:
            print(f"ADVERTENCIA: no se pudieron cargar referencias históricas de logos: {error_referencias}")
    for canal_ref in referencias_canales_logo:
        extinf_ref = str(canal_ref.get("extinf") or "").strip()
        url_ref = str(canal_ref.get("url") or "").strip()
        if extinf_ref.startswith("#EXTINF") and url_es_valida(url_ref):
            referencias_logos.extend((extinf_ref, url_ref))
    ruta_god = BASE / "IPTV-CHILE-MAESTRA_GOD.m3u"
    lineas_god = []
    if ruta_god.is_file():
        lineas_god = ruta_god.read_text(
            encoding="utf-8-sig", errors="replace"
        ).splitlines()
        referencias_logos.extend(lineas_god)
    # La identidad histórica de GOD tiene prioridad sobre la maestra de entrada:
    # si la maestra ya recibió un logo incorrecto, no debe convertirlo en referencia.
    logos_identidad_bloqueados = extraer_logos_bloqueados_por_identidad(lineas_iniciales)
    logos_identidad_bloqueados.update(
        extraer_logos_bloqueados_por_identidad(lineas_god)
    )
    lineas, logos_restaurados = restaurar_logos_historicos(
        lineas, referencias_logos, pluto_por_id, pluto_por_nombre, logos_historicos,
        logos_bloqueados_por_url=extraer_logos_bloqueados_por_url(lineas_iniciales),
        logos_bloqueados_por_identidad=logos_identidad_bloqueados,
        nombres_autorizados=NOMBRES_LOGOS_AUTORIZADOS_PRINCIPAL,
        logos_autorizados_por_nombre=LOGOS_AUTORIZADOS_PRINCIPAL,
    )
    # Ordenar Anime por franquicia/saga al final para que ninguna etapa posterior lo desordene.
    lineas = ordenar_anime_alfabeticamente(lineas)
    lineas = reordenar_canales_especiales(lineas)
    print(f"Restauración de logos desde la lista de entrada: {logos_restaurados}")
    validar_orden_canales(
        lineas_iniciales,
        lineas,
        # Anime puede recibir altas nuevas desde las fuentes. Su orden final
        # se restaura contra la maestra en el orquestador, después de sincronizar.
        categorias_reordenables={
            "Entretenimiento",
            "Infantiles",
            "Anime",
            # Informativos se ordena deliberadamente al final: nacionales/prioritarios
            # primero y señales regionales después. Su orden se valida con la prueba
            # específica de prioridad de Informativos, no con la protección histórica.
            "Noticieros",
            # España recibe canales reclasificados desde Anime; la restauración
            # conserva el orden de URLs, pero su validación por nombre es ambigua.
            "España",
            "CHILE",
            "Música",
        },
        ids_pluto_omitidos=ids_pluto_orden_protegidos,
    )
    print(f"Reconexión/caché aplicados en salida final: {reconexiones_agregadas}")

    # Reparación y barrera final antes de escribir: ninguna etapa de
    # ordenación, importación o reclasificación puede dejar estos canales fuera.
    lineas, competencia_reparados_final = forzar_categoria_competencia_protegida(lineas)
    if competencia_reparados_final:
        print(
            "[BLINDAJE COMPETENCIA] "
            f"{competencia_reparados_final} entradas corregidas al finalizar."
        )
    validar_categoria_competencia_protegida(lineas)

    texto_final = "\n".join(lineas)
    if not texto_final.endswith("\n"):
        texto_final += "\n"

    # Validación final después del autorreparo: una representación por ID
    # aceptado es suficiente; no se exige conservar cada JWT regional.
    aliases_pluto_finales_actualizados = set()
    for i_post, linea_post in enumerate(lineas):
        if not linea_post.startswith("#EXTINF"):
            continue
        j_post = i_post + 1
        while j_post < len(lineas) and lineas[j_post].startswith("#"):
            j_post += 1
        if j_post < len(lineas) and url_es_valida(lineas[j_post].strip()):
            aliases_pluto_finales_actualizados.update(
                identidades_pluto(linea_post, lineas[j_post].strip())
            )

    ids_pluto_ausentes = calcular_ids_pluto_faltantes(
        ids_pluto_fuentes,
        aliases_pluto_fuentes,
        aliases_pluto_finales_actualizados,
    )
    if ids_pluto_ausentes:
        detalle_ids = {
            identidad: sorted(aliases_pluto_fuentes.get(identidad, {identidad}))
            for identidad in sorted(ids_pluto_ausentes)
        }
        raise RuntimeError(
            "VALIDACION PLUTO FALLIDA: faltan "
            f"{len(ids_pluto_ausentes)} IDs de las fuentes propias "
            "después del autorreparo. "
            f"Identidades no encontradas y aliases: {detalle_ids}"
        )

    # Escritura segura: solo publicar en disco después de superar todas las
    # validaciones bloqueantes, evitando dejar una principal parcial al fallar.
    PRINCIPAL.write_text(
        texto_final,
        encoding="utf-8",
        newline="\n",
    )

    print("\n" + "=" * 72)
    print("RESUMEN")
    print("=" * 72)
    print(f"Canales iniciales:                 {total_inicial}")
    print(f"Pluto terceros reemplazados:         {pluto_reemplazo["reemplazados"]}")
    print(f"Pluto terceros sin reemplazo:        {pluto_reemplazo["eliminados_sin_reemplazo"]}")
    print(f"Pluto ya propios conservados:        {pluto_reemplazo["ya_propios"]}")
    print(f"Pluto reubicados por categoría:        {pluto_reubicados}")
    print(f"Errores sincronizando carpetas Pluto:   {pluto_reubicados_errores}")
    print(f"Pluto duplicados por URL exacta:       {pluto_duplicados_existentes}")
    print(f"Pluto canónicos eliminados (no LATAM):  {pluto_canonicos_eliminados}")
    print(f"Pluto canónicos movidos de carpeta:     {pluto_canonicos_movidos}")
    print(f"Pluto bloques reubicados físicamente: {pluto_movidos_fisicamente}")
    print(f"Pluto Brasil movidos a carpeta Brasil: {pluto_brasil_movidos}")
    print(f"Errores al revisar Pluto Brasil:       {pluto_brasil_errores}")
    print(f"Sin categoría eliminados:           {limpieza['sin_nombre_eliminados']}")
    print(f"TOTAL/OTROS duplicados eliminados:  {limpieza['total_otros_duplicados_eliminados']}")
    print(f"TOTAL/OTROS reclasificados:          {limpieza['total_otros_movidos']}")
    print(f"Canales colaborador agregados:      {agregados_normales}")
    print(f"Canales Pluto propios agregados:    {agregados_pluto}")
    print(f"Duplicados omitidos al agregar:     {omitidos_duplicados}")
    print(f"Duplicados exactos eliminados en auditoría final: {duplicados_limpieza_final}")
    print(f"Duplicados Pluto por prioridad LATAM>ES>MX eliminados: {pluto_prioridad_eliminados}")
    print(f"Duplicados finales detectados:      {duplicados_finales}")
    print(f"Fuentes con error:                  {errores}")
    print(f"Canales finales:                    {total_final}")
    print(f"Infantil -> INFANTILES:              {orden_carpetas['infantil_a_infantiles']}")
    print(f"Teen -> INFANTILES:                  {orden_carpetas['teen_a_infantiles']}")
    print(f"Noticias -> INFORMATIVOS:             {orden_carpetas['noticias_a_informativos']}")
    if movimientos_especiales:
        print("\nCARPETAS ESPECIALES corregidas:")
        for cat, cantidad in sorted(movimientos_especiales.items()):
            print(f"  - {cat}: {cantidad} canales")

    if pluto_movidos_fisicamente_por_categoria:
        print("\nPLUTO reubicados físicamente por carpeta:")
        for cat, cantidad in sorted(pluto_movidos_fisicamente_por_categoria.items()):
            print(f"  - {cat}: {cantidad} canales")

    if limpieza["movidos_por_categoria"]:
        print("\nTOTAL/OTROS movidos por categoría:")
        for cat, cantidad in sorted(limpieza["movidos_por_categoria"].items()):
            print(f"  - {cat}: {cantidad}")

    print("\nREGLAS ACTIVAS:")
    print("  - La principal conserva su orden existente.")
    print("  - IPTVSV.m3u usa reglas propias y NO hereda ninguna regla de Pluto.")
    print("  - IPTVSV: no crea/alimenta carpetas-país genéricas; se respetan solo excepciones explícitas.")
    print("  - Dedupe global por URL para fuentes normales.")
    print("  - Pluto: dedupe por URL exacta; URLs distintas del mismo canal se conservan como opciones.")
    print("  - Auditoría final: una URL exacta solo puede quedar una vez en toda la principal.")
    print("  - Telemundo Noticias conserva solo señales Telemundo; Sky Sports solo señales Sky Sports.")
    print("  - Pluto: las carpetas existentes se sincronizan con la categoría de la fuente propia.")
    if pluto_reubicados_por_categoria:
        for cat, cantidad in sorted(pluto_reubicados_por_categoria.items()):
            print(f"      * {cat}: {cantidad} canales reubicados")
    print("  - Pluto: una sola entrada por channel ID global; mismo nombre con ID distinto se conserva.")
    print("  - No se eliminan canales existentes salvo limpieza explícita:")
    print("      * Pluto antiguo")
    print("      * categoría sin nombre")
    print("      * duplicados dentro de TOTAL/OTROS")
    print("  - TOTAL/OTROS únicos se reclasifican cuando es posible.")
    print("  - Ninguna fuente puede crear categorías nuevas.")
    print("  - Pluto antiguo se elimina antes de cargar Pluto propio.")
    print("  - Pluto propio usa exclusivamente FUENTES_PLUTO.")
    print("  - CHILE de fuentes normales -> CHILE.")
    print("  - LATAM.m3u NO crea carpeta LATAM: sus canales se redistribuyen por país/temática; los no clasificables se omiten.")
    print("=" * 72)



if __name__ == "__main__":
    main()
