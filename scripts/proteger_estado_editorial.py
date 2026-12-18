"""Fail-closed editorial snapshot guard for the principal M3U.

Existing entries may receive a new stream URL, but may not disappear, move
between categories, change logo, or change relative order. New entries are
allowed and are ignored when comparing the historical sequence.
"""
from collections import Counter, defaultdict, deque
import re
import unicodedata


_LOGO_RE = re.compile(r'(?P<key>tvg-logo|logo)="(?P<value>[^"]*)"', re.I)
_ID_RE = re.compile(r'tvg-id="([^"]*)"', re.I)
_GROUP_RE = re.compile(r'group-title="([^"]*)"', re.I)
_OPTION_SUFFIX_RE = re.compile(
    r'\s*(?:\[\s*(?:opc(?:i[oó]n)?\.?|option)\s*\d+\s*\]|'
    r'\(\s*(?:opc(?:i[oó]n)?\.?|option)\s*\d+\s*\))'
)


def _normalizar(value):
    value = unicodedata.normalize("NFKD", value or "")
    value = "".join(char for char in value if not unicodedata.combining(char))
    value = " ".join(value.casefold().split())
    # Las etiquetas de opción y región son metadatos de presentación, no
    # identidades distintas. Se normalizan con y sin tilde para evitar falsos
    # canales perdidos cuando el agrupador reescribe "Opción" / "OPCION".
    value = _OPTION_SUFFIX_RE.sub("", value).strip()
    value = _PLUTO_SUFFIX_RE.sub("", value).strip()
    value = _REGION_SUFFIX_RE.sub("", value).strip()
    return " ".join(value.split())


def _parsear(lineas):
    bloques = []
    index = 0
    while index < len(lineas):
        extinf = lineas[index]
        if not extinf.startswith("#EXTINF"):
            index += 1
            continue
        category_match = _GROUP_RE.search(extinf)
        id_match = _ID_RE.search(extinf)
        name = extinf.split(",", 1)[1].strip() if "," in extinf else ""
        name = _OPTION_SUFFIX_RE.sub("", name).strip()
        category = _normalizar(category_match.group(1) if category_match else "")
        channel_id = _normalizar(id_match.group(1) if id_match else "")
        identity = ("id", channel_id, _normalizar(name)) if channel_id else (
            "name", _normalizar(name), ""
        )
        logos = {
            match.group("key").lower(): match.group("value")
            for match in _LOGO_RE.finditer(extinf)
        }
        bloques.append({
            "category": category,
            "identity": identity,
            "key": (category, *identity),
            "logos": logos,
            "name": name,
        })
        index += 1
    return bloques


def validar_estado_editorial(lineas_anteriores, lineas_nuevas):
    """Raise RuntimeError if a published channel's editorial state changed."""
    anteriores = _parsear(lineas_anteriores)
    actuales = _parsear(lineas_nuevas)

    old_counts = Counter(item["key"] for item in anteriores)
    new_counts = Counter(item["key"] for item in actuales)
    missing = old_counts - new_counts
    if missing:
        details = [
            f"{key[0] or '(sin categoría)'} / {key[-1] or key[-2]} x{count}"
            for key, count in missing.items()
        ]
        raise RuntimeError(
            "BLINDAJE EDITORIAL: se eliminaron o cambiaron de categoría "
            "canales existentes: " + "; ".join(details[:8])
        )

    # Folder order is protected too; newly introduced folders may be appended
    # without moving any folder that already existed.
    old_categories = list(dict.fromkeys(item["category"] for item in anteriores))
    new_categories = list(dict.fromkeys(item["category"] for item in actuales))
    category_cursor = 0
    for category in new_categories:
        if category_cursor < len(old_categories) and category == old_categories[category_cursor]:
            category_cursor += 1
    if category_cursor != len(old_categories):
        raise RuntimeError(
            "BLINDAJE EDITORIAL: se alteró el orden de las carpetas existentes."
        )

    # Existing channels must remain in exactly the same relative order.
    old_by_category = defaultdict(list)
    new_by_category = defaultdict(list)
    for item in anteriores:
        old_by_category[item["category"]].append(item["key"])
    for item in actuales:
        new_by_category[item["category"]].append(item["key"])

    for category, old_sequence in old_by_category.items():
        new_sequence = new_by_category.get(category, [])
        cursor = 0
        for key in new_sequence:
            if cursor < len(old_sequence) and key == old_sequence[cursor]:
                cursor += 1
        if cursor != len(old_sequence):
            raise RuntimeError(
                "BLINDAJE EDITORIAL: se alteró el orden de canales existentes "
                f"en la categoría '{category}'."
            )

    # Match repeated options in their preserved order; logos must be identical.
    queues = defaultdict(deque)
    for item in actuales:
        queues[item["key"]].append(item)
    for old in anteriores:
        current = queues[old["key"]].popleft()
        if current["logos"] != old["logos"]:
            raise RuntimeError(
                "BLINDAJE EDITORIAL: se modificó el logo de un canal existente: "
                f"{old['name']}."
            )

    return {
        "canales_existentes": len(anteriores),
        "canales_nuevos": len(actuales) - len(anteriores),
        "categorias_protegidas": len(old_by_category),
        "logos_existentes_verificados": len(anteriores),
        "orden_relativo": "correcto",
    }
,
    re.I,
)
_REGION_SUFFIX_RE = re.compile(r'\s*\|\s*(?:cl|co|do|chile)\s*


def _normalizar(value):
    value = unicodedata.normalize("NFKD", value or "")
    value = "".join(char for char in value if not unicodedata.combining(char))
    return " ".join(value.casefold().split())


def _parsear(lineas):
    bloques = []
    index = 0
    while index < len(lineas):
        extinf = lineas[index]
        if not extinf.startswith("#EXTINF"):
            index += 1
            continue
        category_match = _GROUP_RE.search(extinf)
        id_match = _ID_RE.search(extinf)
        name = extinf.split(",", 1)[1].strip() if "," in extinf else ""
        name = _OPTION_SUFFIX_RE.sub("", name).strip()
        category = _normalizar(category_match.group(1) if category_match else "")
        channel_id = _normalizar(id_match.group(1) if id_match else "")
        identity = ("id", channel_id, _normalizar(name)) if channel_id else (
            "name", _normalizar(name), ""
        )
        logos = {
            match.group("key").lower(): match.group("value")
            for match in _LOGO_RE.finditer(extinf)
        }
        bloques.append({
            "category": category,
            "identity": identity,
            "key": (category, *identity),
            "logos": logos,
            "name": name,
        })
        index += 1
    return bloques


def validar_estado_editorial(lineas_anteriores, lineas_nuevas):
    """Raise RuntimeError if a published channel's editorial state changed."""
    anteriores = _parsear(lineas_anteriores)
    actuales = _parsear(lineas_nuevas)

    old_counts = Counter(item["key"] for item in anteriores)
    new_counts = Counter(item["key"] for item in actuales)
    missing = old_counts - new_counts
    if missing:
        details = [
            f"{key[0] or '(sin categoría)'} / {key[-1] or key[-2]} x{count}"
            for key, count in missing.items()
        ]
        raise RuntimeError(
            "BLINDAJE EDITORIAL: se eliminaron o cambiaron de categoría "
            "canales existentes: " + "; ".join(details[:8])
        )

    # Folder order is protected too; newly introduced folders may be appended
    # without moving any folder that already existed.
    old_categories = list(dict.fromkeys(item["category"] for item in anteriores))
    new_categories = list(dict.fromkeys(item["category"] for item in actuales))
    category_cursor = 0
    for category in new_categories:
        if category_cursor < len(old_categories) and category == old_categories[category_cursor]:
            category_cursor += 1
    if category_cursor != len(old_categories):
        raise RuntimeError(
            "BLINDAJE EDITORIAL: se alteró el orden de las carpetas existentes."
        )

    # Existing channels must remain in exactly the same relative order.
    old_by_category = defaultdict(list)
    new_by_category = defaultdict(list)
    for item in anteriores:
        old_by_category[item["category"]].append(item["key"])
    for item in actuales:
        new_by_category[item["category"]].append(item["key"])

    for category, old_sequence in old_by_category.items():
        new_sequence = new_by_category.get(category, [])
        cursor = 0
        for key in new_sequence:
            if cursor < len(old_sequence) and key == old_sequence[cursor]:
                cursor += 1
        if cursor != len(old_sequence):
            raise RuntimeError(
                "BLINDAJE EDITORIAL: se alteró el orden de canales existentes "
                f"en la categoría '{category}'."
            )

    # Match repeated options in their preserved order; logos must be identical.
    queues = defaultdict(deque)
    for item in actuales:
        queues[item["key"]].append(item)
    for old in anteriores:
        current = queues[old["key"]].popleft()
        if current["logos"] != old["logos"]:
            raise RuntimeError(
                "BLINDAJE EDITORIAL: se modificó el logo de un canal existente: "
                f"{old['name']}."
            )

    return {
        "canales_existentes": len(anteriores),
        "canales_nuevos": len(actuales) - len(anteriores),
        "categorias_protegidas": len(old_by_category),
        "logos_existentes_verificados": len(anteriores),
        "orden_relativo": "correcto",
    }
, re.I)
_PLUTO_SUFFIX_RE = re.compile(
    r'\s*(?:\[\s*pluto(?:\s*tv)?(?:\s*(?:latam|mx|es))?\s*\]|'
    r'\(\s*pluto(?:\s*tv)?(?:\s*(?:latam|mx|es))?\s*\))


def _normalizar(value):
    value = unicodedata.normalize("NFKD", value or "")
    value = "".join(char for char in value if not unicodedata.combining(char))
    return " ".join(value.casefold().split())


def _parsear(lineas):
    bloques = []
    index = 0
    while index < len(lineas):
        extinf = lineas[index]
        if not extinf.startswith("#EXTINF"):
            index += 1
            continue
        category_match = _GROUP_RE.search(extinf)
        id_match = _ID_RE.search(extinf)
        name = extinf.split(",", 1)[1].strip() if "," in extinf else ""
        name = _OPTION_SUFFIX_RE.sub("", name).strip()
        category = _normalizar(category_match.group(1) if category_match else "")
        channel_id = _normalizar(id_match.group(1) if id_match else "")
        identity = ("id", channel_id, _normalizar(name)) if channel_id else (
            "name", _normalizar(name), ""
        )
        logos = {
            match.group("key").lower(): match.group("value")
            for match in _LOGO_RE.finditer(extinf)
        }
        bloques.append({
            "category": category,
            "identity": identity,
            "key": (category, *identity),
            "logos": logos,
            "name": name,
        })
        index += 1
    return bloques


def validar_estado_editorial(lineas_anteriores, lineas_nuevas):
    """Raise RuntimeError if a published channel's editorial state changed."""
    anteriores = _parsear(lineas_anteriores)
    actuales = _parsear(lineas_nuevas)

    old_counts = Counter(item["key"] for item in anteriores)
    new_counts = Counter(item["key"] for item in actuales)
    missing = old_counts - new_counts
    if missing:
        details = [
            f"{key[0] or '(sin categoría)'} / {key[-1] or key[-2]} x{count}"
            for key, count in missing.items()
        ]
        raise RuntimeError(
            "BLINDAJE EDITORIAL: se eliminaron o cambiaron de categoría "
            "canales existentes: " + "; ".join(details[:8])
        )

    # Folder order is protected too; newly introduced folders may be appended
    # without moving any folder that already existed.
    old_categories = list(dict.fromkeys(item["category"] for item in anteriores))
    new_categories = list(dict.fromkeys(item["category"] for item in actuales))
    category_cursor = 0
    for category in new_categories:
        if category_cursor < len(old_categories) and category == old_categories[category_cursor]:
            category_cursor += 1
    if category_cursor != len(old_categories):
        raise RuntimeError(
            "BLINDAJE EDITORIAL: se alteró el orden de las carpetas existentes."
        )

    # Existing channels must remain in exactly the same relative order.
    old_by_category = defaultdict(list)
    new_by_category = defaultdict(list)
    for item in anteriores:
        old_by_category[item["category"]].append(item["key"])
    for item in actuales:
        new_by_category[item["category"]].append(item["key"])

    for category, old_sequence in old_by_category.items():
        new_sequence = new_by_category.get(category, [])
        cursor = 0
        for key in new_sequence:
            if cursor < len(old_sequence) and key == old_sequence[cursor]:
                cursor += 1
        if cursor != len(old_sequence):
            raise RuntimeError(
                "BLINDAJE EDITORIAL: se alteró el orden de canales existentes "
                f"en la categoría '{category}'."
            )

    # Match repeated options in their preserved order; logos must be identical.
    queues = defaultdict(deque)
    for item in actuales:
        queues[item["key"]].append(item)
    for old in anteriores:
        current = queues[old["key"]].popleft()
        if current["logos"] != old["logos"]:
            raise RuntimeError(
                "BLINDAJE EDITORIAL: se modificó el logo de un canal existente: "
                f"{old['name']}."
            )

    return {
        "canales_existentes": len(anteriores),
        "canales_nuevos": len(actuales) - len(anteriores),
        "categorias_protegidas": len(old_by_category),
        "logos_existentes_verificados": len(anteriores),
        "orden_relativo": "correcto",
    }
,
    re.I,
)


def _normalizar(value):
    value = unicodedata.normalize("NFKD", value or "")
    value = "".join(char for char in value if not unicodedata.combining(char))
    return " ".join(value.casefold().split())


def _parsear(lineas):
    bloques = []
    index = 0
    while index < len(lineas):
        extinf = lineas[index]
        if not extinf.startswith("#EXTINF"):
            index += 1
            continue
        category_match = _GROUP_RE.search(extinf)
        id_match = _ID_RE.search(extinf)
        name = extinf.split(",", 1)[1].strip() if "," in extinf else ""
        name = _OPTION_SUFFIX_RE.sub("", name).strip()
        category = _normalizar(category_match.group(1) if category_match else "")
        channel_id = _normalizar(id_match.group(1) if id_match else "")
        identity = ("id", channel_id, _normalizar(name)) if channel_id else (
            "name", _normalizar(name), ""
        )
        logos = {
            match.group("key").lower(): match.group("value")
            for match in _LOGO_RE.finditer(extinf)
        }
        bloques.append({
            "category": category,
            "identity": identity,
            "key": (category, *identity),
            "logos": logos,
            "name": name,
        })
        index += 1
    return bloques


def validar_estado_editorial(lineas_anteriores, lineas_nuevas):
    """Raise RuntimeError if a published channel's editorial state changed."""
    anteriores = _parsear(lineas_anteriores)
    actuales = _parsear(lineas_nuevas)

    old_counts = Counter(item["key"] for item in anteriores)
    new_counts = Counter(item["key"] for item in actuales)
    missing = old_counts - new_counts
    if missing:
        details = [
            f"{key[0] or '(sin categoría)'} / {key[-1] or key[-2]} x{count}"
            for key, count in missing.items()
        ]
        raise RuntimeError(
            "BLINDAJE EDITORIAL: se eliminaron o cambiaron de categoría "
            "canales existentes: " + "; ".join(details[:8])
        )

    # Folder order is protected too; newly introduced folders may be appended
    # without moving any folder that already existed.
    old_categories = list(dict.fromkeys(item["category"] for item in anteriores))
    new_categories = list(dict.fromkeys(item["category"] for item in actuales))
    category_cursor = 0
    for category in new_categories:
        if category_cursor < len(old_categories) and category == old_categories[category_cursor]:
            category_cursor += 1
    if category_cursor != len(old_categories):
        raise RuntimeError(
            "BLINDAJE EDITORIAL: se alteró el orden de las carpetas existentes."
        )

    # Existing channels must remain in exactly the same relative order.
    old_by_category = defaultdict(list)
    new_by_category = defaultdict(list)
    for item in anteriores:
        old_by_category[item["category"]].append(item["key"])
    for item in actuales:
        new_by_category[item["category"]].append(item["key"])

    for category, old_sequence in old_by_category.items():
        new_sequence = new_by_category.get(category, [])
        cursor = 0
        for key in new_sequence:
            if cursor < len(old_sequence) and key == old_sequence[cursor]:
                cursor += 1
        if cursor != len(old_sequence):
            raise RuntimeError(
                "BLINDAJE EDITORIAL: se alteró el orden de canales existentes "
                f"en la categoría '{category}'."
            )

    # Match repeated options in their preserved order; logos must be identical.
    queues = defaultdict(deque)
    for item in actuales:
        queues[item["key"]].append(item)
    for old in anteriores:
        current = queues[old["key"]].popleft()
        if current["logos"] != old["logos"]:
            raise RuntimeError(
                "BLINDAJE EDITORIAL: se modificó el logo de un canal existente: "
                f"{old['name']}."
            )

    return {
        "canales_existentes": len(anteriores),
        "canales_nuevos": len(actuales) - len(anteriores),
        "categorias_protegidas": len(old_by_category),
        "logos_existentes_verificados": len(anteriores),
        "orden_relativo": "correcto",
    }
