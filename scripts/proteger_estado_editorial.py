"""Blindaje fail-closed del estado editorial de la playlist principal."""
from collections import Counter, defaultdict, deque
import re
import unicodedata


_LOGO_RE = re.compile(r'(?P<key>tvg-logo|logo)="(?P<value>[^"]*)"', re.I)
_ID_RE = re.compile(r'tvg-id="([^"]*)"', re.I)
_GROUP_RE = re.compile(r'group-title="([^"]*)"', re.I)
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
_REGION_SUFFIX_RE = re.compile(r'\s*\|\s*(?:cl|co|do|chile)\s*$', re.I)


def _normalizar(value):
    value = unicodedata.normalize("NFKD", value or "")
    value = "".join(char for char in value if not unicodedata.combining(char))
    value = " ".join(value.casefold().split())
    # Las etiquetas visuales no crean una identidad editorial nueva.
    previous = None
    while value != previous:
        previous = value
        value = _OPTION_SUFFIX_RE.sub("", value).strip()
        value = _PLUTO_SUFFIX_RE.sub("", value).strip()
        value = _REGION_SUFFIX_RE.sub("", value).strip()
    return " ".join(value.split())


def _parsear(lineas):
    bloques = []
    for extinf in lineas:
        if not extinf.startswith("#EXTINF"):
            continue
        name = extinf.split(",", 1)[1].strip() if "," in extinf else ""
        name = _OPTION_SUFFIX_RE.sub("", name).strip()
        name = _PLUTO_SUFFIX_RE.sub("", name).strip()
        name = _REGION_SUFFIX_RE.sub("", name).strip()
        category_match = _GROUP_RE.search(extinf)
        id_match = _ID_RE.search(extinf)
        category = _normalizar(category_match.group(1) if category_match else "")
        channel_id = _normalizar(id_match.group(1) if id_match else "")
        normalized_name = _normalizar(name)
        identity = ("id", channel_id, normalized_name) if channel_id else (
            "name", normalized_name, ""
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
    return bloques


def validar_estado_editorial(lineas_anteriores, lineas_nuevas):
    """Bloquea bajas, movimientos, cambios de logo y reordenamientos históricos."""
    anteriores = _parsear(lineas_anteriores)
    actuales = _parsear(lineas_nuevas)

    old_identity_counts = Counter(item["identity"] for item in anteriores)
    new_identity_counts = Counter(item["identity"] for item in actuales)
    missing = old_identity_counts - new_identity_counts
    if missing:
        details = [
            f"{identity[-1] or identity[-2]} x{count}"
            for identity, count in missing.items()
        ]
        raise RuntimeError(
            "BLINDAJE EDITORIAL: se eliminaron canales existentes: "
            + "; ".join(details[:8])
        )

    old_by_identity = defaultdict(list)
    new_by_identity = defaultdict(list)
    for item in anteriores:
        old_by_identity[item["identity"]].append(item)
    for item in actuales:
        new_by_identity[item["identity"]].append(item)

    # La categoría es parte del estado protegido, pero no de la detección
    # de identidad: así un movimiento se informa explícitamente como tal.
    for identity, old_items in old_by_identity.items():
        new_items = new_by_identity[identity]
        if len(new_items) < len(old_items):
            raise RuntimeError("BLINDAJE EDITORIAL: se eliminó una opción histórica.")
        for old, new in zip(old_items, new_items):
            if old["category"] != new["category"]:
                raise RuntimeError(
                    "BLINDAJE EDITORIAL: se eliminaron o cambiaron de categoría "
                    f"canales existentes: {old['name']}."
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

    old_by_category = defaultdict(list)
    new_by_category = defaultdict(list)
    for item in anteriores:
        old_by_category[item["category"]].append(item["identity"])
    for item in actuales:
        new_by_category[item["category"]].append(item["identity"])

    for category, old_sequence in old_by_category.items():
        current_sequence = new_by_category.get(category, [])
        position = 0
        for identity in current_sequence:
            if position < len(old_sequence) and identity == old_sequence[position]:
                position += 1
        if position != len(old_sequence):
            raise RuntimeError(
                "BLINDAJE EDITORIAL: se alteró el orden de canales existentes "
                f"en la categoría '{category}'."
            )

    return {
        "canales_existentes": len(anteriores),
        "canales_nuevos": max(0, len(actuales) - len(anteriores)),
        "categorias_protegidas": len(old_by_category),
        "logos_existentes_verificados": len(anteriores),
        "orden_relativo": "correcto",
    }
