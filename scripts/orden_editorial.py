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

def ordenar_entretenimiento(lineas):
    """Restaura el orden editorial de Entretenimiento y mueve Pluto TV Motor a Deportes.

    Opera sobre bloques completos para conservar URLs, logos, metadatos y opciones.
    Las señales no incluidas en el orden prioritario conservan su orden relativo.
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

    def datos(bloque):
        return _datos_bloque(bloque)

    def es_motor(bloque):
        categoria, nombre = datos(bloque)
        return categoria == "entretenimiento" and nombre.startswith("pluto tv motor")

    def prioridad(nombre):
        reglas = [
            r"^los simpson",
            r"^el chavo",
            r"^chespirito",
            r"^retro tv",
            r"^mr\.?\s*bean",
            r"^la ninera",
            r"^the king of queens",
            r"^the walking dead",
            r"^rebelde",
            r"^(?:west(?:\s|$)|cine western)",
            r"^a&e latin america",
            r"^amc en espanol",
            r"^fx latin america south",
        ]
        for indice, patron in enumerate(reglas):
            if re.search(patron, nombre, re.I):
                return indice
        return None

    entertainment = [b for b in bloques if datos(b)[0] == "entretenimiento"]
    sports = [b for b in bloques if datos(b)[0] == "deportes"]
    seleccionados = []
    restantes = []
    motores = []
    for bloque in entertainment:
        categoria, nombre = datos(bloque)
        if es_motor(bloque):
            motores.append(bloque)
            continue
        rank = prioridad(nombre)
        if rank is None:
            restantes.append(bloque)
        else:
            seleccionados.append((rank, bloque))

    # Si no existe Deportes, no se crea una categoría nueva ni se pierde el canal.
    if motores and sports:
        for bloque in motores:
            for indice, linea in enumerate(bloque):
                if linea.startswith("#EXTINF"):
                    bloque[indice] = re.sub(
                        r'group-title="[^"]*"',
                        'group-title="Deportes"',
                        linea,
                        count=1,
                        flags=re.I,
                    )
                    break
        motorvision = [
            i for i, bloque in enumerate(sports)
            if datos(bloque)[1].startswith("motorvision tv")
        ]
        insert_at = max(motorvision) + 1 if motorvision else 0
        sports[insert_at:insert_at] = motores
    else:
        restantes.extend(motores)

    seleccionados.sort(key=lambda item: item[0])
    entertainment_ordenado = [bloque for _, bloque in seleccionados] + restantes

    resultado = list(prefijo)
    inserted_entertainment = False
    inserted_sports = False
    for bloque in bloques:
        categoria, _ = datos(bloque)
        if categoria == "entretenimiento":
            if not inserted_entertainment:
                for item in entertainment_ordenado:
                    resultado.extend(item)
                inserted_entertainment = True
        elif categoria == "deportes":
            if not inserted_sports:
                for item in sports:
                    resultado.extend(item)
                inserted_sports = True
        else:
            resultado.extend(bloque)

    return resultado, {
        "reordenados": len(seleccionados),
        "pluto_motor_movidos": len(motores) if sports else 0,
    }

