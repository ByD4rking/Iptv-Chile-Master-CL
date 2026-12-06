#!/usr/bin/env python3
"""Ejecuta la actualización integral de la principal y reconcilia sus complementos."""
from pathlib import Path
import re
import subprocess
import sys

import requests

import alimentar_principal as alimentador
from blindajes_principal import (
    blindar_logos,
    ordenar_categorias_definitivo,
    priorizar_history_documentales,
    restaurar_categoria_bloqueada,
    validar_orden_categorias,
    validar_prioridad_history_documentales,
    validar_logos_tvn_autorizados,
    validar_logos_chile_tv,
)
from calidad_magma_cine import (
    audit_and_filter_channels as _audit_magma_cinema,
    probe_stream as _probe_magma_stream,
    remove_rejected_cinema_blocks as _remove_rejected_magma_cinema,
)
from sincronizar_complementos import (
    _group_and_label_alternatives,
    _group_azteca_tnt_premium,
    _prioritize_historical_primary_urls,
    _prioritize_infantiles,
    normalizar_nombres_solicitados,
    quitar_los_pitufos_es,
    get_last_url_priority,
    synchronize_once,
)

ROOT = Path(__file__).resolve().parents[1]
PRINCIPAL = ROOT / "IPTV-CHILE-MAESTRA_CORREGIDO.m3u"
PITUFOS_MX_URL = "https://jmp2.uk/plu-68a3a97fd8f7693ae3f8575f.m3u8"


def _trace_pitufos_mx(etapa, lineas=None):
    if lineas is None:
        lineas = PRINCIPAL.read_text(encoding="utf-8-sig").splitlines()
    entradas = []
    for indice, linea in enumerate(lineas):
        if not linea.startswith("#EXTINF") or "pitufos" not in linea.lower():
            continue
        j = indice + 1
        while j < len(lineas) and lineas[j].startswith("#"):
            j += 1
        url = lineas[j].strip() if j < len(lineas) else ""
        entradas.append((linea.split(",", 1)[-1], url))
    print(
        f"[DIAGNÓSTICO PITUFOS MX] {etapa}: "
        f"URL MX exacta={'sí' if any(url == PITUFOS_MX_URL for _, url in entradas) else 'no'}; "
        f"entradas={entradas}"
    )


def main():
    # La referencia de orden es la M3U comprometida en main, antes de que el
    # alimentador base normalice o reordene canales.
    original_lines = PRINCIPAL.read_text(encoding="utf-8-sig").splitlines()

    print("\n[ORQUESTADOR] Actualización base: Pluto, IPTVSV, MAGMA y fuentes existentes.")
    # El alimentador conserva las barreras de identidad/cobertura Pluto.
    alimentador.main()
    _trace_pitufos_mx("después de alimentar_principal")

    print("\n[ORQUESTADOR] Unificando categorías CHILE.")
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "unificar_chile.py")],
        cwd=ROOT,
        check=True,
    )

    print("\n[ORQUESTADOR] Sincronizando todas las fuentes complementarias.")
    result = synchronize_once()
    _trace_pitufos_mx("después de synchronize_once")

    # Restaurar el orden histórico DESPUÉS de sincronizar: el reconciliador puede
    # insertar alternativas en medio de una categoría. La restauración también
    # recupera bloques retirados; por eso se reaplican inmediatamente las
    # exclusiones explícitas de Pluto ES.
    current_lines = PRINCIPAL.read_text(encoding="utf-8-sig").splitlines()
    ordered_lines = alimentador.restaurar_orden_original_por_categoria(
        current_lines,
        original_lines,
    )
    _trace_pitufos_mx("después de restaurar orden", ordered_lines)
    ordered_lines = quitar_los_pitufos_es(ordered_lines)
    _trace_pitufos_mx("después de filtro Pitufos ES", ordered_lines)
    ordered_lines = [line.rstrip() for line in ordered_lines]

    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0"})

    print("\n[ORQUESTADOR] Aplicando exclusiones y reclasificaciones finales.")
    ids_pluto_es_anime = alimentador.cargar_ids_pluto_es_anime(session)
    ordered_lines = alimentador.aplicar_ajustes_referencia(
        ordered_lines,
        ids_pluto_es_anime,
    )
    _trace_pitufos_mx("después de ajustes referencia", ordered_lines)

    # MAGMA se vuelve a ordenar DESPUÉS de sincronizar: así los canales que
    # entren en este ciclo no quedan mezclados con el bloque histórico.
    ordered_lines, magma_stats = alimentador.ordenar_bloques_magma_y_originales(
        ordered_lines,
        session,
    )
    alimentador.validar_orden_canales(
        original_lines,
        ordered_lines,
        categorias_reordenables={
            "Entretenimiento",
            "Infantiles",
            "Anime",
            "CHILE",
            # España recibe reclasificaciones regionales desde Anime.
            "España",
        },
    )

    print("\n[ORQUESTADOR] Agrupando alternativas y priorizando Infantiles.")
    ordered_lines = _group_and_label_alternatives(
        ordered_lines,
        get_last_url_priority(),
    )
    ordered_lines = _prioritize_infantiles(ordered_lines)
    ordered_lines = normalizar_nombres_solicitados(ordered_lines)
    _trace_pitufos_mx("después de agrupar/priorizar", ordered_lines)

    # Última restauración de orden después de sincronizar y agrupar alternativas.
    # CHILE y Anime no son categorías reordenables: los canales históricos
    # mantienen su posición; los nuevos quedan al final. Infantiles y MAGMA
    # conservan sus reglas explícitas.
    ordered_lines = alimentador.restaurar_orden_original_por_categoria(
        ordered_lines,
        original_lines,
        categorias_reordenables={
            "Entretenimiento",
            "Infantiles",
        },
    )
    # Reagrupar después de restaurar: el sincronizador ancla cada grupo en
    # la posición del canal base, por lo que las opciones quedan contiguas sin
    # desplazar el orden histórico de la categoría.
    ordered_lines = _group_and_label_alternatives(
        ordered_lines,
        get_last_url_priority(),
    )
    _trace_pitufos_mx("después de segunda agrupación", ordered_lines)
    ordered_lines = alimentador.ordenar_anime_alfabeticamente(ordered_lines)
    ordered_lines = alimentador.ordenar_informativos(ordered_lines)
    ordered_lines = quitar_los_pitufos_es(ordered_lines)
    # Restaurar logos perdidos desde la versión anterior y el catálogo oficial Pluto.
    try:
        pluto_por_id, pluto_por_nombre, _, _, _ = alimentador.cargar_catalogo_pluto_propio(session)
    except Exception as error:
        print(f"[ORQUESTADOR] Catálogo Pluto no disponible para logos: {error}")
        pluto_por_id, pluto_por_nombre = {}, {}
    # GOD se consulta solo como catálogo histórico de logos; nunca se escribe ni modifica.
    god_path = ROOT / "IPTV-CHILE-MAESTRA_GOD.m3u"
    god_lines = god_path.read_text(encoding="utf-8-sig").splitlines() if god_path.is_file() else []
    referencias_logos = original_lines + god_lines
    ordered_lines, logo_stats = alimentador.restaurar_logos_historicos(
        ordered_lines,
        referencias_logos,
        pluto_por_id,
        pluto_por_nombre,
        logos_bloqueados_por_url=alimentador.extraer_logos_bloqueados_por_url(original_lines),
        # La identidad histórica se toma de GOD (solo lectura), no de la
        # maestra corriente: esta puede traer ya un logo sustituido por error.
        # Así se conserva el logo histórico cuando cambian URL/categoría.
        logos_bloqueados_por_identidad=alimentador.extraer_logos_bloqueados_por_identidad(god_lines),
        nombres_autorizados=alimentador.NOMBRES_LOGOS_AUTORIZADOS_PRINCIPAL,
        logos_autorizados_por_nombre=alimentador.LOGOS_AUTORIZADOS_PRINCIPAL,
    )
    # Último blindaje de orden: España y todos los países deben quedar al final.
    ordered_lines = alimentador.mover_paises_al_final(ordered_lines)
    # Agrupar variantes de una misma familia al final del flujo, preservando
    # el orden actual de categorías y de la primera aparición de cada familia.
    ordered_lines = alimentador.agrupar_familias_por_categoria(ordered_lines, original_lines)
    # La sincronización complementaria tampoco puede recrear General.
    ordered_lines = alimentador.blindar_categoria_general(ordered_lines)

    # La sincronización complementaria y las restauraciones de orden pueden
    # retirar una URL MX aunque el alimentador base ya la haya integrado.
    # Reconciliar Pluto MX DESPUÉS de todas las transformaciones estructurales
    # para que las alternativas externas sobrevivan en la salida publicada.
    ordered_lines, pluto_mx_final = alimentador.integrar_pluto_mx(
        ordered_lines,
        session,
    )
    print(
        "[ORQUESTADOR] Blindaje terminal Pluto MX: "
        f"{pluto_mx_final['agregadas']} alternativas recuperadas; "
        f"{pluto_mx_final['sin_coincidencia']} sin coincidencia."
    )
    _trace_pitufos_mx("después del blindaje terminal Pluto MX", ordered_lines)

    # La integración terminal puede añadir opciones después del agrupador inicial.
    # Reagrupar aquí para mantenerlas contiguas y renumerarlas por posición real.
    ordered_lines = alimentador.agrupar_alternativas_por_identidad(ordered_lines)

    # La restauración del orden histórico puede recuperar bloques previos.
    # Reaplicar al final la regla estricta solo a URLs de Cine/Películas MAGMA.
    respuesta_magma = session.get(alimentador.FUENTE_MAGMA, timeout=30)
    respuesta_magma.raise_for_status()
    canales_magma = alimentador.parsear_m3u(respuesta_magma.text)
    _, rechazados_magma, no_verificados_magma = _audit_magma_cinema(
        canales_magma,
        probe=lambda url: _probe_magma_stream(url, session=session),
    )
    urls_rechazadas_magma = {
        item["channel"].get("url", "").strip()
        for item in rechazados_magma
        if item["channel"].get("url", "").strip()
    }
    # No eliminar canales históricos por URL: la M3U no registra de forma
    # fiable su procedencia y una URL compartida podría afectar otra entrada.
    # Los nuevos candidatos MAGMA no conformes ya se bloquean en sincronización.
    print(
        "[ORQUESTADOR] Canales existentes preservados; "
        "nuevas importaciones MAGMA no conformes bloqueadas."
    )
    print(
        "[ORQUESTADOR] Regla MAGMA Cine/Películas: "
        f"{len(rechazados_magma)} rechazados por resolución/formato; "
        f"{len(no_verificados_magma)} sin verificar y conservados sin cambios."
    )

    # La agrupación global puede alterar el orden de las sagas; Anime se reordena
    # aquí, al final, para que Naruto/Boruto/Películas y las demás franquicias
    # respeten la secuencia canónica después de todas las reconciliaciones.
    ordered_lines = alimentador.ordenar_anime_alfabeticamente(ordered_lines)

    # Blindaje terminal de Anime: se restaura íntegro desde la maestra de
    # entrada antes de renovar Pluto. Restaurarlo después de la renovación
    # reintroducía los 14 JWT históricos vencidos de esa categoría.
    ordered_lines = restaurar_categoria_bloqueada(
        ordered_lines, original_lines, "Anime"
    )
    # Inventario previo: separa enlaces JWT, alternativas estables y expiraciones.
    pluto_inventario_previo = alimentador.auditar_urls_pluto(ordered_lines)
    print("[ORQUESTADOR] Inventario Pluto antes de renovar:", pluto_inventario_previo)
    # Última reconciliación de Pluto DESPUÉS de todas las restauraciones,
    # agrupaciones y sincronizaciones complementarias. Así ningún bloque
    # histórico (incluido Anime) puede reintroducir JWT antiguos.
    ordered_lines, pluto_renovacion_final = alimentador.reemplazar_pluto_tercero_por_propio(
        ordered_lines,
        session,
    )
    print(
        "[ORQUESTADOR] Renovación final Pluto: "
        f"{pluto_renovacion_final['reemplazados']} URLs actualizadas; "
        f"{pluto_renovacion_final['conservados_sin_reemplazo']} conservadas sin "
        "correspondencia; "
        f"{pluto_renovacion_final['expirados_eliminados']} expiradas retiradas; "
        f"{pluto_renovacion_final['ya_propios']} ya propias vigentes; "
        f"{pluto_renovacion_final['sin_jwt_conservados']} alternativas estables sin JWT; "
        f"catálogos completos={'sí' if pluto_renovacion_final['catalogo_completo'] else 'no'}; "
        f"errores de catálogo={pluto_renovacion_final['errores_catalogo']}."
    )
    pluto_inventario_posterior = alimentador.auditar_urls_pluto(ordered_lines)
    print("[ORQUESTADOR] Inventario Pluto después de renovar:", pluto_inventario_posterior)
    # Blindajes terminales: todos los logos existentes se congelan por identidad;
    # el orden global de carpetas se aplica al final para que ninguna
    # sincronización lo deshaga.
    ordered_lines, blindaje_logos_previo_stats = blindar_logos(
        ordered_lines, original_lines
    )
    validar_logos_chile_tv(ordered_lines, original_lines)
    ordered_lines = ordenar_categorias_definitivo(ordered_lines)
    # Reaplicar el orden de familias al final de todas las reconciliaciones.
    # Las inserciones tardías (por ejemplo, canales deportivos regionales) no
    # pueden quedar intercaladas entre familias históricas; las novedades van
    # al final sin alterar el orden relativo de los canales existentes.
    ordered_lines = alimentador.agrupar_familias_por_categoria(
        ordered_lines,
        original_lines,
    )
    ordered_lines = _prioritize_infantiles(ordered_lines)
    ordered_lines = priorizar_history_documentales(ordered_lines)
    validar_orden_categorias(ordered_lines)
    validar_prioridad_history_documentales(ordered_lines)
    print("[ORQUESTADOR] Blindaje de logos previo a orden final:", blindaje_logos_previo_stats)
    print("[ORQUESTADOR] History + History 2/H2: prioridad y cobertura validadas.")
    print("[ORQUESTADOR] Orden global definitivo de categorías: validado.")
    jwt_pendientes = []
    for linea in ordered_lines:
        url = linea.strip()
        if "jwt=" not in url.lower() or not alimentador.es_url_pluto(url):
            continue
        country_match = re.search(r"(?:[?&])country=([A-Za-z]{2})", url, re.I)
        # Bloquear JWT vencidos o próximos a vencer en mercados cubiertos
        # por los catálogos: LATAM (MX/CL), España y Brasil. Mercados ajenos
        # al catálogo se preservan para no borrar canales históricos.
        if country_match and country_match.group(1).lower() not in {"mx", "cl", "es", "br"}:
            continue
        if alimentador.jwt_necesita_renovacion_en_url(url):
            jwt_pendientes.append(url)
    if jwt_pendientes:
        raise RuntimeError(
            "La maestra no se publica: quedan "
            f"{len(jwt_pendientes)} URLs Pluto con JWT vencido o con menos de "
            "5 horas de vigencia. Se conserva la lista anterior."
        )

    # La renovación final puede hacer coincidir dos URLs exactas de Pluto.
    # La regla editorial exige conservar una sola copia de cada URL idéntica.
    ordered_lines, duplicados_finales = alimentador.deduplicar_urls_exactas(ordered_lines)
    if duplicados_finales:
        print(f"[ORQUESTADOR] URLs exactas duplicadas retiradas al cierre: {duplicados_finales}")

    ids_pluto_orden = (
        alimentador.obtener_ids_pluto_existentes(original_lines)
        | alimentador.obtener_ids_pluto_existentes(ordered_lines)
    )
    alimentador.validar_orden_canales(
        original_lines,
        ordered_lines,
        categorias_reordenables={
            "Entretenimiento",
            "Infantiles",
            "Anime",
            "Noticieros",  # Se ordena explícitamente por prioridad y regionales.
            # España recibe reclasificaciones regionales desde Anime.
            "España",
        },
        ids_pluto_omitidos=ids_pluto_orden,
    )

    # Última barrera: algunas fuentes heredadas repiten la misma URL bajo
    # distintos nombres (EnerGeek Radio/Retro). Conservamos el primer bloque
    # completo, sin tocar logos, nombres ni URLs únicas.
    # La renovación terminal de Pluto puede reincorporar variantes después del
    # agrupador inicial: reagrupar ahora garantiza una base y opciones contiguas.
    ordered_lines = alimentador.agrupar_alternativas_por_identidad(ordered_lines)
    # Orden terminal: nada puede desordenar Anime después de esta barrera.
    ordered_lines = alimentador.ordenar_anime_alfabeticamente(ordered_lines)

    # La deduplicación debe ser la última transformación estructural: así también
    # cubre alternativas reincorporadas por las reconciliaciones terminales.
    ordered_lines, urls_duplicadas_eliminadas = alimentador.deduplicar_urls_exactas(ordered_lines)
    print(f"[ORQUESTADOR] URLs exactas duplicadas eliminadas: {urls_duplicadas_eliminadas}")
    # Reagrupar todas las franquicias después de las últimas reconciliaciones.
    ordered_lines = alimentador.agrupar_familias_por_categoria(ordered_lines, original_lines)
    print("[ORQUESTADOR] Franquicias reagrupadas tras las reconciliaciones finales.")
    # La agrupación no debe desplazar la secuencia editorial de Anime.
    ordered_lines = alimentador.ordenar_anime_alfabeticamente(ordered_lines)
    # Las reconciliaciones tardías pueden insertar noticias después del primer
    # ordenado. Aplicar la prioridad informativa al cierre, tras todas las altas.
    ordered_lines = alimentador.ordenar_informativos(ordered_lines)
    ordered_lines, wwe_reubicados = alimentador.mover_wwe_a_deportes(ordered_lines)
    print(f"[ORQUESTADOR] WWE reubicado a Deportes después de las reconciliaciones: {wwe_reubicados} entradas.")
    inventario_pluto_pre_wwe = alimentador.auditar_urls_pluto(ordered_lines)
    if inventario_pluto_pre_wwe["urls_exactas_duplicadas"]:
        raise RuntimeError(
            "La principal conserva "
            f"{inventario_pluto_pre_wwe['urls_exactas_duplicadas']} URLs exactas duplicadas antes de restaurar WWE NXT."
        )
    print("[ORQUESTADOR] Inventario Pluto previo a WWE NXT validado:", inventario_pluto_pre_wwe)

    # La agrupación final y la deduplicación pueden reconstruir EXTINF después
    # del primer blindaje. Congelar logos una última vez, ya con el orden final,
    # para que ninguna transformación posterior los quite o los sustituya.
    ordered_lines, blindaje_logos_final_stats = blindar_logos(
        ordered_lines, original_lines
    )
    validar_logos_chile_tv(ordered_lines, original_lines)
    validar_logos_tvn_autorizados(ordered_lines)

    # Barrera editorial terminal: el blindaje de logos puede reconstruir bloques.
    # Reaplicar orden de familias, prioridades y WWE después de todas las mutaciones.
    ordered_lines = alimentador.agrupar_familias_por_categoria(ordered_lines, original_lines)
    ordered_lines = _prioritize_infantiles(ordered_lines, original_lines)
    ordered_lines = _group_azteca_tnt_premium(ordered_lines)
    ordered_lines = _prioritize_historical_primary_urls(ordered_lines, original_lines)
    ordered_lines = priorizar_history_documentales(ordered_lines)
    ordered_lines = alimentador.ordenar_informativos(ordered_lines)
    ordered_lines, wwe_reubicados_finales = alimentador.mover_wwe_a_deportes(ordered_lines)
    # La agrupación terminal puede alterar el orden de Anime; reaplicarlo al final.
    ordered_lines = alimentador.ordenar_anime_alfabeticamente(ordered_lines)
    ordered_lines = alimentador.ordenar_musica_y_mover_mtv_hd(ordered_lines, original_lines)
    print("[ORQUESTADOR] Música terminal: MTV > VEVO Pluto USA > VEVO resto > Totalmusic > franquicias; MTV HD máximo 3.")
    validar_orden_categorias(ordered_lines)
    validar_prioridad_history_documentales(ordered_lines)
    validar_logos_chile_tv(ordered_lines, original_lines)
    validar_logos_tvn_autorizados(ordered_lines)
    print(f"[ORQUESTADOR] Orden editorial terminal validado; WWE reubicado={wwe_reubicados_finales}.")
    print("[ORQUESTADOR] Blindaje final de logos:", blindaje_logos_final_stats)
    print("[ORQUESTADOR] Logos CHILE: congelados y validados por URL, channelId, tvg-id y nombre.")
    print("[ORQUESTADOR] Logos TVN HD (LOCAL) y TV Chile 1080p: copiados y validados.")

    # Validación final estricta: no se permiten URLs exactas repetidas.
    entradas_finales = alimentador.parsear_m3u("\n".join(ordered_lines))
    duplicadas_no_autorizadas = alimentador.urls_duplicadas_no_autorizadas(entradas_finales)
    if duplicadas_no_autorizadas:
        raise RuntimeError(
            "La principal conserva URLs exactas duplicadas: "
            f"{duplicadas_no_autorizadas[:10]!r}"
        )
    inventario_pluto_final = alimentador.auditar_urls_pluto(ordered_lines)
    if inventario_pluto_final["urls_exactas_duplicadas"]:
        raise RuntimeError(
            "La principal conserva URLs Pluto exactas duplicadas: "
            f"{inventario_pluto_final['urls_exactas_duplicadas']}."
        )
    print("[ORQUESTADOR] Inventario Pluto final validado:", inventario_pluto_final)

    _trace_pitufos_mx("antes de escribir", ordered_lines)
    # Normalizar solo espacios finales y exigir cabecera antes de escribir.
    ordered_lines = [line.rstrip() for line in ordered_lines]
    if not ordered_lines or ordered_lines[0].lstrip("\ufeff").strip() != "#EXTM3U":
        raise RuntimeError("La maestra final debe comenzar con #EXTM3U.")
    temporary = PRINCIPAL.with_name(PRINCIPAL.name + ".orden.tmp")
    temporary.write_text("\n".join(ordered_lines) + "\n", encoding="utf-8")
    temporary.replace(PRINCIPAL)

    print("[ORQUESTADOR] Orden previo restaurado por categoría.")
    print("[ORQUESTADOR] Bloque MAGMA:", magma_stats)
    print("[ORQUESTADOR] Resultado de sincronización:", result)
    return result


if __name__ == "__main__":
    main()
