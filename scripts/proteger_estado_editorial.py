"""Blindaje fail-closed del estado editorial de la playlist principal."""
from collections import defaultdict
import re
import unicodedata


_LOGO_RE = re.compile(r'(?P<key>tvg-logo|logo)="(?P<value>[^"]*)"', re.I)
_ID_RE = re.compile(r'tvg-id="([^"]*)"', re.I)
_GROUP_RE = re.compile(r'group-title="([^"]*)"', re.I)
_URL_RE = re.compile(r'^\s*(?:https?|rtmp|rtsp)://', re.I)
_OPTION_SUFFIX_RE = re.compile(
    r'\s*(?:\[\s*(?:opc(?:i[oó]n)?\.?|option)\s*\d+\s*\]|'
    r'\(\s*(?:opc(?:i[oó]n)?\.?|option)\s*\d+\s*\))\s*$',
    re.I,
)
_PLUTO_SUFFIX_RE = re.compile(
    r'\s*(?:\[\s*pluto(?:\s*tv)?(?:\s*(?:latam|mx|es))?\s*\]|'
    r'\(\s*pluto(?:\s*tv)?(?:\s*(?:latam|mx|es))?\s*\))\s*$',
    re.I,
)
_REGION_SUFFIX_RE = re.compile(r'\s*\|\s*(?:cl|co|do|mx|es|us|br|ar|pe|bo|ve|ec|cr|pa|uy|py|gt|hn|sv|ni|cu|pr|chile|mexico|espana|spain)\s*$', re.I)
_INVALID_IDS = {"", "-1", "0", "none", "null", "na", "n/a", "undefined"}
_CATEGORIAS_CON_ORDEN_AUTOMATICO = {
    "entretenimiento",
    "anime",
    "noticieros",
    "musica",
}
_CATEGORIAS_PAIS = {
    "espana", "argentina", "peru", "bolivia", "venezuela", "ecuador",
    "costa rica", "colombia", "mexico", "brasil", "republica dominicana",
    "paraguay", "honduras", "guatemala", "el salvador", "panama", "uruguay",
}
_CATEGORY_ALIASES = {
    "informativos": "noticieros",
    "noticias": "noticieros",
    "infantil": "infantiles",
    "teen": "infantiles",
    "documentales y cultura": "documentales",
    "el salvador tcs": "el salvador",
    "spain": "espana",
    "brazil": "brasil",
}


def _normalizar(value):
    value = unicodedata.normalize("NFKD", value or "")
    value = "".join(char for char in value if not unicodedata.combining(char))
    value = " ".join(value.casefold().split())
    previous = None
    while value != previous:
        previous = value
        value = _OPTION_SUFFIX_RE.sub("", value).strip()
        value = _PLUTO_SUFFIX_RE.sub("", value).strip()
        value = _REGION_SUFFIX_RE.sub("", value).strip()
    # Los símbolos decorativos (✪, ★, emojis) no forman parte de la identidad.
    value = "".join(
        char if char.isalnum() or char.isspace() else " "
        for char in value
    )
    return " ".join(value.split())


def _categoria_canonica(value):
    key = _normalizar(value)
    return _CATEGORY_ALIASES.get(key, key)


def _parsear(lineas):
    bloques = []
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            i += 1
            continue
        extinf = lineas[i]
        j = i + 1
        url = ""
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            candidate = lineas[j].strip()
            if candidate and not candidate.startswith("#") and _URL_RE.match(candidate):
                url = candidate
                break
            j += 1
        name = extinf.split(",", 1)[1].strip() if "," in extinf else ""
        name = _OPTION_SUFFIX_RE.sub("", name).strip()
        name = _PLUTO_SUFFIX_RE.sub("", name).strip()
        name = _REGION_SUFFIX_RE.sub("", name).strip()
        category_match = _GROUP_RE.search(extinf)
        id_match = _ID_RE.search(extinf)
        category_raw = category_match.group(1).strip() if category_match else ""
        category = _categoria_canonica(category_raw)
        channel_id = (id_match.group(1).strip().casefold() if id_match else "")
        if channel_id in _INVALID_IDS:
            channel_id = ""
        normalized_name = _normalizar(name)
        logos = {
            match.group("key").lower(): match.group("value")
            for match in _LOGO_RE.finditer(extinf)
        }
        bloques.append({
            "category": category,
            "category_raw": category_raw,
            "id": channel_id,
            "name_key": normalized_name,
            "logos": logos,
            "name": name,
            "url": url,
            "index": len(bloques),
        })
        i += 1
    return bloques


def restaurar_categorias_historicas_por_url(lineas_anteriores, lineas_nuevas):
    """Restaura group-title histórico cuando la misma URL fue movida accidentalmente."""
    anteriores = _parsear(lineas_anteriores)
    categorias_por_url = defaultdict(set)
    for item in anteriores:
        if item["url"] and item["category"]:
            categorias_por_url[item["url"]].add(item["category_raw"])

    salida = list(lineas_nuevas)
    restauradas = 0
    i = 0
    while i < len(salida):
        if not salida[i].startswith("#EXTINF"):
            i += 1
            continue
        extinf = salida[i]
        j = i + 1
        url = ""
        while j < len(salida) and not salida[j].startswith("#EXTINF"):
            candidate = salida[j].strip()
            if candidate and not candidate.startswith("#") and _URL_RE.match(candidate):
                url = candidate
                break
            j += 1
        categorias = categorias_por_url.get(url, set()) if url else set()
        if len(categorias) == 1:
            categoria = next(iter(categorias))
            match = _GROUP_RE.search(extinf)
            actual = _normalizar(match.group(1) if match else "")
            if actual != _categoria_canonica(categoria):
                if match:
                    salida[i] = _GROUP_RE.sub(
                        lambda _: f'group-title="{categoria}"', extinf, count=1
                    )
                else:
                    comma = extinf.find(",")
                    if comma >= 0:
                        salida[i] = extinf[:comma].rstrip() + f' group-title="{categoria}"' + extinf[comma:]
                restauradas += 1
        i += 1
    return salida, {"categorias_restauradas_por_url": restauradas}


def _emparejar(anteriores, actuales):
    """Empareja por URL, luego tvg-id; nombre solo si falta ID en al menos un lado."""
    emparejados = {}
    usados_actuales = set()

    def emparejar_grupos(key_fn, permitir_ids_distintos=False):
        old_groups = defaultdict(list)
        new_groups = defaultdict(list)
        for old_index, old in enumerate(anteriores):
            if old_index not in emparejados and key_fn(old):
                old_groups[key_fn(old)].append(old_index)
        for new_index, new in enumerate(actuales):
            if new_index not in usados_actuales and key_fn(new):
                new_groups[key_fn(new)].append(new_index)
        for key, old_indices in old_groups.items():
            new_indices = new_groups.get(key, [])
            if not new_indices:
                continue
            # El orden dentro de una misma identidad conserva base/opciones.
            for old_index, new_index in zip(old_indices, new_indices):
                old_id, new_id = anteriores[old_index]["id"], actuales[new_index]["id"]
                if not permitir_ids_distintos and old_id and new_id and old_id != new_id:
                    continue
                emparejados[old_index] = new_index
                usados_actuales.add(new_index)

    # URL exacta es la identidad más fuerte, incluso si cambió tvg-id o nombre.
    emparejar_grupos(lambda item: item["url"])

    # Primero emparejar por categoría + nombre normalizado. Esto evita que un
    # tvg-id reutilizado por dos señales distintas (p. ej. La Tele HD y
    # Latele HD) mezcle sus grupos de opciones al hacer el zip global por ID.
    # Si ambos lados tienen IDs distintos, no se fuerza la coincidencia.
    emparejar_grupos(
        lambda item: (item["category"], item["name_key"])
        if item["category"] and item["name_key"] else None,
    )

    # Después usar tvg-id para reconocer cambios de nombre/metadatos.
    # Las identidades restantes se emparejan por ID estable.
    emparejar_grupos(lambda item: item["id"])

    # Compatibilidad histórica: si falta categoría o ID, permitir nombre solo
    # cuando no existe contradicción entre dos IDs presentes.
    emparejar_grupos(lambda item: item["name_key"])
    return emparejados, usados_actuales


def validar_estado_editorial(lineas_anteriores, lineas_nuevas):
    """Bloquea bajas, movimientos, cambios de logo y reordenamientos históricos."""
    anteriores = _parsear(lineas_anteriores)
    actuales = _parsear(lineas_nuevas)
    emparejados, usados_actuales = _emparejar(anteriores, actuales)

    faltantes = [
        item for index, item in enumerate(anteriores)
        if index not in emparejados
    ]
    if faltantes:
        counts = defaultdict(int)
        for item in faltantes:
            counts[item["name_key"] or item["id"] or "sin nombre"] += 1
        details = [f"{name} x{count}" for name, count in counts.items()]
        raise RuntimeError(
            "BLINDAJE EDITORIAL: se eliminaron canales/opciones existentes: "
            + "; ".join(details[:8])
        )

    # Verifica categoría y logos en cada pareja individual.
    for old_index, new_index in emparejados.items():
        old, new = anteriores[old_index], actuales[new_index]
        if _categoria_canonica(old["category"]) != _categoria_canonica(new["category"]):
            raise RuntimeError(
                "BLINDAJE EDITORIAL: se eliminó o cambió de categoría un canal existente: "
                f"{old['name']} ({old['category']} -> {new['category']})."
            )
        if old["logos"] != new["logos"]:
            raise RuntimeError(
                "BLINDAJE EDITORIAL: se modificó el logo de un canal existente: "
                f"{old['name']}."
            )

    old_categories = list(dict.fromkeys(item["category"] for item in anteriores))
    new_categories = list(dict.fromkeys(item["category"] for item in actuales))
    cursor = 0
    for category in new_categories:
        if cursor < len(old_categories) and category == old_categories[cursor]:
            cursor += 1
    if cursor != len(old_categories):
        raise RuntimeError(
            "BLINDAJE EDITORIAL: se alteró el orden de las carpetas existentes."
        )

    # Cada entrada histórica debe conservar su orden relativo dentro de su carpeta.
    old_by_category = defaultdict(list)
    for old_index, old in enumerate(anteriores):
        old_by_category[old["category"]].append((old_index, emparejados[old_index]))
    for category, pairs in old_by_category.items():
        # Estas carpetas tienen orden editorial propio aplicado por el
        # orquestador (Entretenimiento, Anime alfabético y Noticieros).
        # El guard sigue exigiendo presencia, categoría y logo; solo deja
        # que sus reglas específicas determinen la secuencia interna.
        if category in _CATEGORIAS_CON_ORDEN_AUTOMATICO or category in _CATEGORIAS_PAIS:
            continue
        current_positions = [new_index for _, new_index in pairs]
        if current_positions != sorted(current_positions):
            raise RuntimeError(
                "BLINDAJE EDITORIAL: se alteró el orden de canales existentes "
                f"en la categoría '{category}'."
            )

    return {
        "canales_existentes": len(anteriores),
        "canales_nuevos": max(0, len(actuales) - len(usados_actuales)),
        "categorias_protegidas": len(old_by_category),
        "logos_existentes_verificados": len(anteriores),
        "opciones_historicas_verificadas": len(anteriores),
        "orden_relativo": "correcto",
    }
, re.I)
_INVALID_IDS = {"", "-1", "0", "none", "null", "na", "n/a", "undefined"}
_CATEGORIAS_CON_ORDEN_AUTOMATICO = {
    "entretenimiento",
    "anime",
    "noticieros",
    "musica",
}
_CATEGORIAS_PAIS = {
    "espana", "argentina", "peru", "bolivia", "venezuela", "ecuador",
    "costa rica", "colombia", "mexico", "brasil", "republica dominicana",
    "paraguay", "honduras", "guatemala", "el salvador", "panama", "uruguay",
}
_CATEGORY_ALIASES = {
    "informativos": "noticieros",
    "noticias": "noticieros",
    "infantil": "infantiles",
    "teen": "infantiles",
    "documentales y cultura": "documentales",
    "el salvador tcs": "el salvador",
    "spain": "espana",
    "brazil": "brasil",
}


def _normalizar(value):
    value = unicodedata.normalize("NFKD", value or "")
    value = "".join(char for char in value if not unicodedata.combining(char))
    value = " ".join(value.casefold().split())
    previous = None
    while value != previous:
        previous = value
        value = _OPTION_SUFFIX_RE.sub("", value).strip()
        value = _PLUTO_SUFFIX_RE.sub("", value).strip()
        value = _REGION_SUFFIX_RE.sub("", value).strip()
    # Los símbolos decorativos (✪, ★, emojis) no forman parte de la identidad.
    value = "".join(
        char if char.isalnum() or char.isspace() else " "
        for char in value
    )
    return " ".join(value.split())


def _categoria_canonica(value):
    key = _normalizar(value)
    return _CATEGORY_ALIASES.get(key, key)


def _parsear(lineas):
    bloques = []
    i = 0
    while i < len(lineas):
        if not lineas[i].startswith("#EXTINF"):
            i += 1
            continue
        extinf = lineas[i]
        j = i + 1
        url = ""
        while j < len(lineas) and not lineas[j].startswith("#EXTINF"):
            candidate = lineas[j].strip()
            if candidate and not candidate.startswith("#") and _URL_RE.match(candidate):
                url = candidate
                break
            j += 1
        name = extinf.split(",", 1)[1].strip() if "," in extinf else ""
        name = _OPTION_SUFFIX_RE.sub("", name).strip()
        name = _PLUTO_SUFFIX_RE.sub("", name).strip()
        name = _REGION_SUFFIX_RE.sub("", name).strip()
        category_match = _GROUP_RE.search(extinf)
        id_match = _ID_RE.search(extinf)
        category_raw = category_match.group(1).strip() if category_match else ""
        category = _categoria_canonica(category_raw)
        channel_id = (id_match.group(1).strip().casefold() if id_match else "")
        if channel_id in _INVALID_IDS:
            channel_id = ""
        normalized_name = _normalizar(name)
        logos = {
            match.group("key").lower(): match.group("value")
            for match in _LOGO_RE.finditer(extinf)
        }
        bloques.append({
            "category": category,
            "category_raw": category_raw,
            "id": channel_id,
            "name_key": normalized_name,
            "logos": logos,
            "name": name,
            "url": url,
            "index": len(bloques),
        })
        i += 1
    return bloques


def restaurar_categorias_historicas_por_url(lineas_anteriores, lineas_nuevas):
    """Restaura group-title histórico cuando la misma URL fue movida accidentalmente."""
    anteriores = _parsear(lineas_anteriores)
    categorias_por_url = defaultdict(set)
    for item in anteriores:
        if item["url"] and item["category"]:
            categorias_por_url[item["url"]].add(item["category_raw"])

    salida = list(lineas_nuevas)
    restauradas = 0
    i = 0
    while i < len(salida):
        if not salida[i].startswith("#EXTINF"):
            i += 1
            continue
        extinf = salida[i]
        j = i + 1
        url = ""
        while j < len(salida) and not salida[j].startswith("#EXTINF"):
            candidate = salida[j].strip()
            if candidate and not candidate.startswith("#") and _URL_RE.match(candidate):
                url = candidate
                break
            j += 1
        categorias = categorias_por_url.get(url, set()) if url else set()
        if len(categorias) == 1:
            categoria = next(iter(categorias))
            match = _GROUP_RE.search(extinf)
            actual = _normalizar(match.group(1) if match else "")
            if actual != _categoria_canonica(categoria):
                if match:
                    salida[i] = _GROUP_RE.sub(
                        lambda _: f'group-title="{categoria}"', extinf, count=1
                    )
                else:
                    comma = extinf.find(",")
                    if comma >= 0:
                        salida[i] = extinf[:comma].rstrip() + f' group-title="{categoria}"' + extinf[comma:]
                restauradas += 1
        i += 1
    return salida, {"categorias_restauradas_por_url": restauradas}


def _emparejar(anteriores, actuales):
    """Empareja por URL, luego tvg-id; nombre solo si falta ID en al menos un lado."""
    emparejados = {}
    usados_actuales = set()

    def emparejar_grupos(key_fn, permitir_ids_distintos=False):
        old_groups = defaultdict(list)
        new_groups = defaultdict(list)
        for old_index, old in enumerate(anteriores):
            if old_index not in emparejados and key_fn(old):
                old_groups[key_fn(old)].append(old_index)
        for new_index, new in enumerate(actuales):
            if new_index not in usados_actuales and key_fn(new):
                new_groups[key_fn(new)].append(new_index)
        for key, old_indices in old_groups.items():
            new_indices = new_groups.get(key, [])
            if not new_indices:
                continue
            # El orden dentro de una misma identidad conserva base/opciones.
            for old_index, new_index in zip(old_indices, new_indices):
                old_id, new_id = anteriores[old_index]["id"], actuales[new_index]["id"]
                if not permitir_ids_distintos and old_id and new_id and old_id != new_id:
                    continue
                emparejados[old_index] = new_index
                usados_actuales.add(new_index)

    # URL exacta es la identidad más fuerte, incluso si cambió tvg-id o nombre.
    emparejar_grupos(lambda item: item["url"])
    # Un tvg-id estable permite corregir nombres y metadatos sin simular una baja.
    emparejar_grupos(lambda item: item["id"])
    # Compatibilidad para entradas históricas sin ID que luego reciben uno.
    emparejar_grupos(
        lambda item: item["name_key"],
        permitir_ids_distintos=False,
    )
    return emparejados, usados_actuales


def validar_estado_editorial(lineas_anteriores, lineas_nuevas):
    """Bloquea bajas, movimientos, cambios de logo y reordenamientos históricos."""
    anteriores = _parsear(lineas_anteriores)
    actuales = _parsear(lineas_nuevas)
    emparejados, usados_actuales = _emparejar(anteriores, actuales)

    faltantes = [
        item for index, item in enumerate(anteriores)
        if index not in emparejados
    ]
    if faltantes:
        counts = defaultdict(int)
        for item in faltantes:
            counts[item["name_key"] or item["id"] or "sin nombre"] += 1
        details = [f"{name} x{count}" for name, count in counts.items()]
        raise RuntimeError(
            "BLINDAJE EDITORIAL: se eliminaron canales/opciones existentes: "
            + "; ".join(details[:8])
        )

    # Verifica categoría y logos en cada pareja individual.
    for old_index, new_index in emparejados.items():
        old, new = anteriores[old_index], actuales[new_index]
        if _categoria_canonica(old["category"]) != _categoria_canonica(new["category"]):
            raise RuntimeError(
                "BLINDAJE EDITORIAL: se eliminó o cambió de categoría un canal existente: "
                f"{old['name']} ({old['category']} -> {new['category']})."
            )
        if old["logos"] != new["logos"]:
            raise RuntimeError(
                "BLINDAJE EDITORIAL: se modificó el logo de un canal existente: "
                f"{old['name']}."
            )

    old_categories = list(dict.fromkeys(item["category"] for item in anteriores))
    new_categories = list(dict.fromkeys(item["category"] for item in actuales))
    cursor = 0
    for category in new_categories:
        if cursor < len(old_categories) and category == old_categories[cursor]:
            cursor += 1
    if cursor != len(old_categories):
        raise RuntimeError(
            "BLINDAJE EDITORIAL: se alteró el orden de las carpetas existentes."
        )

    # Cada entrada histórica debe conservar su orden relativo dentro de su carpeta.
    old_by_category = defaultdict(list)
    for old_index, old in enumerate(anteriores):
        old_by_category[old["category"]].append((old_index, emparejados[old_index]))
    for category, pairs in old_by_category.items():
        # Estas carpetas tienen orden editorial propio aplicado por el
        # orquestador (Entretenimiento, Anime alfabético y Noticieros).
        # El guard sigue exigiendo presencia, categoría y logo; solo deja
        # que sus reglas específicas determinen la secuencia interna.
        if category in _CATEGORIAS_CON_ORDEN_AUTOMATICO or category in _CATEGORIAS_PAIS:
            continue
        current_positions = [new_index for _, new_index in pairs]
        if current_positions != sorted(current_positions):
            raise RuntimeError(
                "BLINDAJE EDITORIAL: se alteró el orden de canales existentes "
                f"en la categoría '{category}'."
            )

    return {
        "canales_existentes": len(anteriores),
        "canales_nuevos": max(0, len(actuales) - len(usados_actuales)),
        "categorias_protegidas": len(old_by_category),
        "logos_existentes_verificados": len(anteriores),
        "opciones_historicas_verificadas": len(anteriores),
        "orden_relativo": "correcto",
    }
