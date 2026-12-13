"""Reglas pequeñas y puras de orden editorial para la playlist principal."""
import re
import unicodedata


def _normalizar(value):
    value = unicodedata.normalize("NFD", value or "")
    return "".join(c for c in value if unicodedata.category(c) != "Mn").casefold().strip()


def _datos_bloque(bloque):
    extinf = next((linea for linea in bloque if linea.startswith("#EXTINF")), "")
    if not extinf:
        return "", ""
    match = re.search(r'group-title="([^"]*)"', extinf, re.I)
    categoria = _normalizar(match.group(1)) if match else ""
    nombre = extinf.split(",", 1)[1].strip() if "," in extinf else ""
    return categoria, _normalizar(nombre)


def ordenar_zoom_despues_de_west(lineas):
    """Mueve Zoom Tecnológico tras las anclas WEST/Cine Western de Entretenimiento.

    Se mueven bloques completos (EXTINF, opciones, metadatos y URL), sin
    reconstruir atributos ni tocar otras categorías. Se conserva el criterio
    editorial existente: WEST y las señales Cine Western son anclas de orden.
    """
    prefijo = []
    bloques = []
    actual = None

    for linea in lineas:
        if linea.startswith("#EXTINF"):
            if actual is not None:
                bloques.append(actual)
            actual = [linea]
        elif actual is not None:
            actual.append(linea)
        elif not bloques:
            prefijo.append(linea)
        else:
            bloques[-1].append(linea)

    if actual is not None:
        bloques.append(actual)

    def es_zoom(bloque):
        categoria, nombre = _datos_bloque(bloque)
        return categoria == "entretenimiento" and nombre.startswith("zoom tecnologico")

    def es_west(bloque):
        categoria, nombre = _datos_bloque(bloque)
        return categoria == "entretenimiento" and (bool(re.match(r"^west(?:\s|$)", nombre)) or "western" in nombre)

    zoom_posiciones = [i for i, bloque in enumerate(bloques) if es_zoom(bloque)]
    west_posiciones = [i for i, bloque in enumerate(bloques) if es_west(bloque)]
    if not zoom_posiciones or not west_posiciones:
        return lineas, 0
    if min(zoom_posiciones) > max(west_posiciones):
        return lineas, 0

    zoom_set = set(zoom_posiciones)
    zoom = [bloques[i] for i in zoom_posiciones]
    resto = [bloque for i, bloque in enumerate(bloques) if i not in zoom_set]
    last_west = max(i for i, bloque in enumerate(resto) if es_west(bloque))
    insert_at = last_west + 1

    resultado = prefijo[:]
    for indice, bloque in enumerate(resto):
        resultado.extend(bloque)
        if indice + 1 == insert_at:
            for zoom_bloque in zoom:
                resultado.extend(zoom_bloque)
    return resultado, len(zoom)
