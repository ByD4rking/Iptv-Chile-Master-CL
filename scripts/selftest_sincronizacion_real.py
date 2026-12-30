#!/usr/bin/env python3
"""Prueba end-to-end de la reconciliación real en el checkout de una PR.

Solo se ejecuta desde selftest_reconexion_principal.py cuando
GITHUB_EVENT_NAME=pull_request. Modifica el checkout temporal de Actions,
nunca publica ni hace push.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import subprocess
import sys
import time
from urllib.parse import parse_qs, urlparse
from collections import Counter, defaultdict
from pathlib import Path

import requests

import alimentar_principal as ap


ROOT = Path(__file__).resolve().parents[1]
PRINCIPAL = ROOT / "IPTV-CHILE-MAESTRA_CORREGIDO.m3u"


def norm(value: str) -> str:
    return ap.normalizar(value or "")


def base_name(value: str) -> str:
    value = value or ""
    # Primero retirar marcas de alternativa, que pueden ir anidadas después
    # de [V2]. Así la base y sus opciones producen exactamente la misma clave.
    if not re.match(r"^\s*cartoonito\s+hd\s*\(\s*opc\.?\s*\d+\s*\)\s*$", value, re.I):
        option_suffix = re.compile(
            r"\s*(?:\[\s*(?:opci[oó]n|opc\.?|option)\s*\d+\s*\]|"
            r"\(\s*(?:opci[oó]n|opc\.?|option)\s*\d+\s*\)|"
            r"(?:opci[oó]n|opc\.?|option)\s*\d+)$",
            re.I,
        )
        previous = None
        while value.strip() and value != previous:
            previous = value
            value = option_suffix.sub("", value).strip()
    value = re.sub(r"\s*\|\s*(?:cl|co|chile)\s*$", "", value, flags=re.I)
    value = re.sub(r"\s*(?:\[\s*v2\s*\]|\(\s*v2\s*\)|v2)\s*$", " 2", value, flags=re.I)
    value = re.sub(
        r"\s*(?:\[\s*(?:pluto(?:\s*tv)?(?:\s*(?:latam|mx|es|españa))?)\s*\]|"
        r"\(\s*(?:pluto(?:\s*tv)?(?:\s*(?:latam|mx|es|españa))?)\s*\))\s*$",
        "",
        value,
        flags=re.I,
    )
    # Las resoluciones son variantes independientes, no sufijos descartables.
    value = re.sub(r"\s+(?:pluto\s*(?:latam|mx|es))$", "", value, flags=re.I)
    return norm(value)


def channel_name_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", base_name(value))


def is_es_region_url(url: str) -> bool:
    value = (url or "").lower()
    return any(marker in value for marker in ("country=es", "marketingregion=es", "preferredlanguage=es-es"))


def parse_entries(path: Path) -> list[dict]:
    lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    entries = []
    for index, line in enumerate(lines):
        if not line.startswith("#EXTINF:"):
            continue
        id_match = re.search(r'tvg-id="([^"]*)"', line, re.I)
        name_match = re.search(r'tvg-name="([^"]*)"', line, re.I)
        group_match = re.search(r'group-title="([^"]*)"', line, re.I)
        display_raw = line.split(",", 1)[1].strip() if "," in line else ""
        tvg_name_raw = name_match.group(1).strip() if name_match else display_raw
        tvg_name = base_name(tvg_name_raw)
        display_name = base_name(display_raw)
        url = ""
        for next_index in range(index + 1, len(lines)):
            if lines[next_index].startswith("#EXTINF:"):
                break
            candidate_url = lines[next_index].strip()
            if candidate_url and not candidate_url.startswith("#"):
                url = candidate_url
                break
        category = group_match.group(1).strip() if group_match else ""
        country_match = re.search(r'tvg-country="([^"]*)"', line, re.I)
        country_value = norm(country_match.group(1)) if country_match else ""
        full_name = norm(tvg_name_raw + " " + display_raw)
        is_spanish_country = (
            country_value in {"es", "espana", "spain"}
            or bool(re.search(r"\b(?:espana|españa|spain)\b", full_name))
        )
        is_pitufos = channel_name_key(tvg_name_raw).startswith("lospitufos") or channel_name_key(display_raw).startswith("lospitufos")
        # La etiqueta España/Español no convierte por sí sola una señal en
        # Pluto ES. Conservar señales españolas de otros proveedores; excluir
        # únicamente streams regionales Pluto ES o etiquetas explícitas Pluto ES.
        is_pluto_es_stream = "pluto" in url.lower() and is_es_region_url(url)
        explicit_pluto_es = bool(re.search(r"\bpluto\s*es\b", full_name))
        is_pitufos_es = is_pitufos and (is_pluto_es_stream or explicit_pluto_es)
        is_es_anime = norm(category) == "anime" and (
            is_pluto_es_stream or explicit_pluto_es
        )
        option_match = re.search(
            r"(?:\[\s*(?:opci[oó]n|opc\.?|option)\s*(\d+)\s*\]|"
            r"\(\s*(?:opci[oó]n|opc\.?|option)\s*(\d+)\s*\)|"
            r"\s+(?:opci[oó]n|opc\.?|option)\s*(\d+))$",
            display_raw,
            re.I,
        )
        if re.match(r"^cartoonito\s+hd\s*\(\s*opc\.?\s*\d+\s*\)$", display_raw, re.I):
            option_match = None
        logo_match = re.search(r'(?:tvg-logo|logo)="([^"]*)"', line, re.I)
        entries.append({
            "id": (id_match.group(1).strip() if id_match else ""),
            "name": display_name,
            "tvg_name": tvg_name,
            "display_raw": display_raw,
            "is_option": bool(option_match),
            "option_number": int(next(group for group in option_match.groups() if group)) if option_match else 1,
            "logo": logo_match.group(1).strip() if logo_match else "",
            "is_pitufos": is_pitufos,
            "is_pitufos_es": is_pitufos_es,
            "is_es_anime": is_es_anime,
            "is_spanish_country": is_spanish_country,
            "category": category,
            "url": url,
            "position": len(entries),
            "extinf": line,
        })
    return entries


def source_channels(url: str) -> list[dict]:
    """Descarga una fuente externa con reintentos acotados ante fallos transitorios."""
    headers = {"User-Agent": "IPTV-PR-E2E/1.0"}
    retryable_statuses = {429, 500, 502, 503, 504}
    delays = (1, 2, 4, 8)
    for attempt in range(len(delays) + 1):
        try:
            response = requests.get(url, timeout=45, headers=headers)
            response.raise_for_status()
            parsed = ap.parsear_m3u(response.text)
            if not parsed:
                raise RuntimeError(f"Fuente sin canales M3U: {url}")
            return parsed
        except requests.HTTPError as exc:
            status = exc.response.status_code if exc.response is not None else None
            if status not in retryable_statuses or attempt == len(delays):
                raise
        except (requests.ConnectionError, requests.Timeout):
            if attempt == len(delays):
                raise
        time.sleep(delays[attempt])
    raise RuntimeError(f"No se pudo descargar la fuente tras reintentos: {url}")


def stream_id(channel: dict) -> str:
    url = channel.get("url", "") or ""
    channel_id = ap.extraer_pluto_id(url)
    if not channel_id:
        extinf = channel.get("extinf", "")
        match = re.search(r'tvg-id="([^"]+)"', extinf, re.I)
        channel_id = match.group(1).strip() if match else ""
    return norm(channel_id)


def channel_ids(channels: list[dict], *, anime_only: bool = False) -> set[str]:
    ids = set()
    for channel in channels:
        if anime_only and norm(channel.get("categoria", "")) != "anime":
            continue
        channel_id = stream_id(channel)
        if channel_id:
            ids.add(channel_id)
    return ids


def jwt_expiry(url: str) -> int:
    token = parse_qs(urlparse(url).query).get("jwt", [""])[0]
    parts = token.split(".")
    if len(parts) != 3:
        raise RuntimeError(f"URL Pluto sin JWT válido: {url[:120]}")
    payload = parts[1]
    payload += "=" * (-len(payload) % 4)
    data = json.loads(base64.urlsafe_b64decode(payload.encode("ascii")))
    expiry = data.get("exp")
    if not isinstance(expiry, (int, float)):
        raise RuntimeError("El JWT de Pluto no contiene exp.")
    return int(expiry)


def protected_hashes() -> dict[str, str]:
    paths = [
        ROOT / "IPTV-CHILE-MAESTRA_GOD.m3u",
        ROOT / "IPTV-CHILE-GENERADOR" / "IPTV-CHILE-GENERADOR.m3u",
        *sorted((ROOT / "pluto" / "output" / "playlists").glob("*.m3u")),
    ]
    return {
        str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in paths if path.is_file()
    }


def identity_key(item: dict, name_to_ids: dict[str, set[str]]) -> str:
    # Un canal puede tener una entrada sin ID y otra con ID válido. Si el nombre
    # tiene un único ID asociado en ambas versiones, ambas entradas representan
    # la misma identidad lógica y no deben contarse como una pérdida.
    channel_id = norm(item.get("id", ""))
    valid_id = channel_id if channel_id and channel_id not in {"-1", "0", "none", "null", "na", "n/a", "undefined"} else ""
    name = item.get("tvg_name") or item.get("name") or ""
    name_key = channel_name_key(name)
    if valid_id:
        # Un tvg-id válido identifica una señal concreta incluso cuando el
        # mismo nombre visible agrupa otras señales (p. ej. Canal 10 AR/CR).
        return "id:" + valid_id
    mapped_ids = name_to_ids.get(name_key, set()) if name_key else set()
    if len(mapped_ids) == 1:
        return "id:" + next(iter(mapped_ids))
    if len(mapped_ids) > 1 and name_key:
        # Sin ID explícito, una etiqueta compartida no permite inferir cuál
        # señal es; en ese caso la URL sigue siendo la identidad conservadora.
        url = str(item.get("url") or "").strip()
        if url:
            return "url:" + url
        return "name:" + name_key
    return "name:" + name_key if name_key else "name:"
def main(args: argparse.Namespace) -> None:
    if not PRINCIPAL.is_file() or PRINCIPAL.stat().st_size == 0:
        raise RuntimeError("No existe la playlist principal para la prueba end-to-end.")

    before_path = args.before if args.before else PRINCIPAL
    before = parse_entries(before_path)
    hashes_before = protected_hashes()

    iptvsv = source_channels(ap.FUENTE_IPTVSV)
    chichicasteca = [
        channel for channel in iptvsv
        if norm(channel.get("categoria", "")) == "tv chichicasteca"
    ]
    if not chichicasteca:
        raise RuntimeError("IPTVSV no entregó el grupo TV Chichicasteca para validar su clasificación.")

    pluto_latam = source_channels(ap.FUENTES_PLUTO[0])
    pluto_es = source_channels(ap.FUENTES_PLUTO[1])
    # La principal usa Pluto MX externo sin JWT, no la playlist MX propia tokenizada.
    pluto_mx = source_channels(ap.FUENTE_PLUTO_ALTERNATIVAS)

    if any("jwt=" not in (channel.get("url", "").lower()) for channel in pluto_latam + pluto_es):
        raise AssertionError("Pluto LATAM/ES entregó una URL sin JWT.")
    if any("jwt=" in (channel.get("url", "").lower()) for channel in pluto_mx):
        raise AssertionError("Pluto MX externo no debe usar JWT.")

    es_anime_ids = channel_ids(pluto_es, anime_only=True)
    latam_mx_ids = channel_ids(pluto_latam) | channel_ids(pluto_mx)
    # Anime está congelada: solo se exige conservar las señales que ya
    # existían en la maestra de entrada. Las altas nuevas de Pluto no se importan.
    anime_names_before = {
        channel_name_key(item["display_raw"])
        for item in before
        if norm(item["category"]) == "anime"
    }
    allowed_anime_names = {
        channel_name_key(channel.get("nombre") or channel.get("tvg-name") or "")
        for channel in pluto_latam + pluto_mx
        if norm(channel.get("categoria", "")) == "anime"
        and channel_name_key(channel.get("nombre") or channel.get("tvg-name") or "")
        in anime_names_before
    }
    es_only_ids = es_anime_ids - latam_mx_ids
    es_only_ids |= {norm(value) for value in ap.PLUTO_ES_ANIME_IDS_HISTORICOS} - latam_mx_ids

    if args.audit_only:
        result = {"mode": "audit-only"}
    else:
        # Ejecuta el mismo flujo de producción: alimentador histórico
        # (con su barrera de orden), reconciliación, unificación CHILE
        # y reconciliación final.
        subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "ejecutar_actualizacion_principal.py")],
            cwd=ROOT,
            check=True,
        )
        result = {"mode": "full-production-orchestrator"}
    after = parse_entries(PRINCIPAL)
    after_playable = [item for item in after if item["url"]]
    after_ids = {
        stream_id({"id": item["id"], "extinf": item["extinf"], "url": item["url"]})
        for item in after_playable
        if stream_id({"id": item["id"], "extinf": item["extinf"], "url": item["url"]})
    }
    after_urls_by_id = defaultdict(set)
    after_urls = {item["url"] for item in after_playable}
    for item in after_playable:
        # La identidad tvg-id por sí sola no demuestra que la URL final sea
        # una señal Pluto: algunos proveedores reutilizan alias EPG. Para
        # auditar la renovación, solo se agrupan URLs Pluto identificables.
        if not ap.es_url_pluto(item["url"]):
            continue
        channel_id = stream_id({"id": item["id"], "extinf": item["extinf"], "url": item["url"]})
        if channel_id:
            after_urls_by_id[channel_id].add(item["url"])

    # Pluto MX externo es una URL estable jmp2, no un JWT propio.
    mx_source_channels = [
        channel for channel in pluto_mx
        if channel.get("url")
        and norm(stream_id(channel)) not in ap.PLUTO_IDS_EXCLUIDOS_AUTORIZADOS_PRINCIPAL
    ]
    mx_source_urls = {channel["url"] for channel in mx_source_channels}
    missing_mx_urls = mx_source_urls - after_urls
    if missing_mx_urls:
        missing_names = sorted({
            channel.get("nombre", channel["url"])
            for channel in mx_source_channels
            if channel["url"] in missing_mx_urls
        })
        raise AssertionError(
            f"La maestra perdió {len(missing_mx_urls)} URLs de Pluto MX externo. "
            f"Ejemplos: {', '.join(missing_names[:8])}"
        )

    # Los M3U de origen pueden estar cacheados y traer JWT antiguos.
    # La prueba valida la URL que terminó en la maestra, no exige que el
    # token de la fuente remota siga vigente. La identidad se compara por
    # channel ID porque la renovación rota deliberadamente el JWT y la URL.
    now_epoch = int(time.time())
    for source_name, channels in (("LATAM", pluto_latam), ("ES", pluto_es)):
        for channel in channels:
            if norm(channel.get("categoria", "")) == "anime":
                continue
            if source_name == "ES" and channel_name_key(channel.get("nombre", "")).startswith("lospitufos"):
                continue
            channel_id = stream_id(channel)
            if not channel_id or channel_id not in after_urls_by_id:
                continue
            final_urls = after_urls_by_id[channel_id]
            final_jwts = [url for url in final_urls if "jwt=" in url.lower()]
            # jmp2.uk publica una alternativa estable por channel ID, sin JWT
            # propio. Se conserva como respaldo; no puede evaluarse como token
            # renovable. Las URLs directas de Pluto sí deben llevar JWT fresco.
            if not final_jwts and all("jmp2.uk/plu-" in url.lower() for url in final_urls):
                continue
            if not final_jwts:
                raise AssertionError(
                    f"La maestra no contiene una URL JWT propia de Pluto {source_name} para ID {channel_id}."
                )
            if not any(jwt_expiry(url) - now_epoch >= 5 * 60 * 60 for url in final_jwts):
                raise AssertionError(
                    f"JWT final de Pluto {source_name} para ID {channel_id} tiene menos de 5 horas de vigencia."
                )
    after_nonpluto_all = [
        item for item in after_playable if not ap.es_url_pluto(item["url"])
    ]
    # Las alternativas se validan por grupo/contigüidad, no como un cambio
    # de orden de los canales principales históricos.
    after_nonpluto = [item for item in after_nonpluto_all if not item["is_option"]]
    after_anime_names = {
        channel_name_key(item["display_raw"])
        for item in after
        if norm(item["category"]) == "anime"
    }
    missing_pluto_latam_mx = allowed_anime_names - after_anime_names
    if missing_pluto_latam_mx:
        raise AssertionError(
            f"Faltan {len(missing_pluto_latam_mx)} canales Anime de Pluto LATAM/MX en la principal."
        )

    if any(item["is_pitufos_es"] for item in after):
        raise AssertionError("La variante Los Pitufos de Pluto ES sigue presente.")
    pitufos_infantiles = [
        item for item in after
        if item["is_pitufos"] and norm(item["category"]) in {"infantil", "infantiles"}
    ]
    if not pitufos_infantiles:
        raise AssertionError("No quedó Los Pitufos de Pluto LATAM/MX en Infantiles.")
    latam_mx_identity = {norm(channel_id) for channel_id in latam_mx_ids}
    if any(
        item["is_es_anime"]
        and norm(item["id"]) not in latam_mx_identity
        for item in after
    ):
        raise AssertionError(
            "Quedó un canal exclusivo de Pluto ES o Español en Anime; "
            "las identidades compartidas LATAM/MX están permitidas."
        )

    anime_names = {
        channel_name_key(item["display_raw"])
        for item in after
        if norm(item["category"]) == "anime"
    }
    if "delmitv" not in anime_names or "delmitv2" not in anime_names:
        raise AssertionError("Falta Delmi TV o Delmi TV 2 en Anime.")
    pluto_es_anime_urls = {
        channel.get("url", "")
        for channel in pluto_es
        if norm(channel.get("categoria", "")) == "anime"
    }
    if any(item["url"] in pluto_es_anime_urls for item in after_playable):
        raise AssertionError("La principal conserva una URL exacta de Pluto ES dentro de Anime.")

    if any(
        norm(item["category"]) in {"tv chichicasteca", "los chichastecas"}
        for item in after
    ):
        raise AssertionError("La carpeta TV Chichicasteca/Los Chichastecas no fue eliminada.")

    source_urls = {
        (channel.get("url") or "").strip()
        for channel in chichicasteca
        if channel.get("url")
    }
    guatemala_urls = {
        item["url"] for item in after
        if norm(item["category"]) == "guatemala" and item["url"]
    }
    missing_chichicasteca = source_urls - guatemala_urls
    if missing_chichicasteca:
        raise AssertionError(
            f"{len(missing_chichicasteca)} canales de TV Chichicasteca no quedaron en Guatemala."
        )

    if any(
        norm(item["id"]) in es_only_ids
        and norm(item["category"]) == "anime"
        and "pluto" in item["url"].lower()
        for item in after
    ):
        raise AssertionError("Quedó Anime exclusivo de Pluto España en la principal.")

    forbidden_categories = {"pluto tv", "total", "otros", "tv chichicasteca", "los chichastecas"}
    if any(norm(item["category"]) in forbidden_categories for item in after):
        raise AssertionError("La principal conserva una carpeta prohibida o la carpeta Chichicasteca.")

    # Una URL puede repetirse de forma autorizada en carpetas distintas;
    # solo es un duplicado inválido si aparece más de una vez en la misma.
    urls_por_categoria = [
        (norm(item["category"]), item["url"])
        for item in after if item["url"]
    ]
    duplicates = [
        clave for clave, count in Counter(urls_por_categoria).items()
        if count > 1
    ]
    if duplicates:
        raise AssertionError(
            "Hay URLs duplicadas dentro de la misma categoría: "
            f"{duplicates[:10]!r}"
        )

    allowed_cleanup_categories = {
        "total", "otros", "telemundo noticias", "sky sports",
        "qatar", "palestina", "corea del norte", "corea del sur",
        "israel", "alemania", "francia", "iran", "rusia",
        "guinea ecuatorial", "estados unidos",
    }
    before_kept = [
        item for item in before
        if not item["is_pitufos_es"]
        and not item["is_es_anime"]
        and norm(item["category"]) not in allowed_cleanup_categories
        and item["url"]
        and not ap.es_url_pluto(item["url"])
        and not (
            norm(item["id"]) in es_only_ids
            and norm(item["category"]) == "anime"
            and "pluto" in item["url"].lower()
        )
    ]
    def valid_id(item):
        value = norm(item.get("id", ""))
        return value if value and value not in {"-1", "0", "none", "null", "na", "n/a", "undefined"} else ""

    def ids_by_name(items):
        result = defaultdict(set)
        for item in items:
            # Registrar tvg-name Y nombre visible permite conservar la identidad
            # cuando una fuente enriquece/cambia tvg-name sin cambiar el canal.
            names = {
                channel_name_key(item.get("tvg_name") or ""),
                channel_name_key(item.get("name") or ""),
            }
            channel_id = valid_id(item)
            for name in names:
                if not name:
                    continue
                result[name]
                if channel_id:
                    result[name].add(channel_id)
        return result

    before_ids_by_name = ids_by_name(before_kept)
    after_ids_by_name = ids_by_name(after_nonpluto_all)
    name_to_ids = defaultdict(set)
    for mapping in (before_ids_by_name, after_ids_by_name):
        for name, ids in mapping.items():
            name_to_ids[name].update(ids)

    before_by_category = defaultdict(list)
    after_by_category = defaultdict(list)
    before_families_by_category = defaultdict(list)
    after_families_by_category = defaultdict(list)
    for item in before_kept:
        category = norm(item["category"])
        # La familia histórica incluye también alternativas: si una familia
        # ya existía como OPCIÓN, su nueva URL base no es una familia nueva.
        family = ap.clave_familia_canal(item["display_raw"])
        if family and family not in before_families_by_category[category]:
            before_families_by_category[category].append(family)
        # Las alternativas se auditan por identidad, cantidad y contigüidad;
        # el orden nominal de canales principales se compara por separado.
        if item["is_option"]:
            continue
        key = identity_key(item, name_to_ids)
        if key not in before_by_category[category]:
            before_by_category[category].append(key)
    for item in after_nonpluto_all:
        category = norm(item["category"])
        if not item["is_option"]:
            key = identity_key(item, name_to_ids)
            # Las URLs alternativas del mismo tvg-id forman un solo canal lógico
            # para comparar orden; no deben contarse como canales nuevos.
            if key not in after_by_category[category]:
                after_by_category[category].append(key)
        family = ap.clave_familia_canal(item["display_raw"])
        if family and family not in after_families_by_category[category]:
            after_families_by_category[category].append(family)

    # Solo se exige vigencia a los mercados cuyo catálogo oficial se
    # consulta y renueva en este flujo (MX/CL/ES). Los mercados sin cobertura
    # se conservan por la regla de no retirar señales sin catálogo verificable.
    jwt_pluto_vencidos = [
        item for item in after_playable
        if item.get("is_pluto")
        and re.search(r"(?:[?&])country=(mx|cl|es)(?:&|$)", item.get("url", ""), re.I)
        and ap.jwt_expirado_en_url(item.get("url", ""))
    ]
    if jwt_pluto_vencidos:
        raise AssertionError(
            "La maestra conserva JWT Pluto vencidos en mercados cubiertos: "
            + repr([(item["display_raw"], item["url"][:180]) for item in jwt_pluto_vencidos[:12]])
            + f" (total={len(jwt_pluto_vencidos)})"
        )

    global_after_counts = Counter(
        identity_key(item, name_to_ids)
        for item in after_playable
    )
    # Una señal puede conservar su stream y cambiar tvg-name/nombre visible
    # durante la normalización. La auditoría no debe marcarla como perdida
    # cuando la URL exacta sigue publicada, aunque la clave textual cambie.
    global_after_urls = {
        str(item.get("url") or "").strip()
        for item in after_playable
        if str(item.get("url") or "").strip()
    }
    before_urls_by_identity = defaultdict(set)
    for item in before_kept:
        if item["is_option"]:
            continue
        key = identity_key(item, name_to_ids)
        url = str(item.get("url") or "").strip()
        if url:
            before_urls_by_identity[(norm(item["category"]), key)].add(url)

    for category, before_keys in before_by_category.items():
        # Los tres canales prioritarios se ponen al inicio de Infantiles.
        if category in {
            norm("Entretenimiento"),
            norm("Infantiles"),
            norm("Anime"),
            # España recibe reclasificaciones regionales; se audita integridad global, no orden nominal.
            norm("España"),
        }:
            continue
        after_keys = after_by_category.get(category, [])
        before_counts = Counter(before_keys)
        after_counts = Counter(after_keys)

        for key, count in before_counts.items():
            if after_counts.get(key, 0) < count and global_after_counts.get(key, 0) < count:
                # La URL exacta es una identidad inequívoca incluso si el
                # proveedor o el normalizador cambió el nombre del canal.
                # Solo se considera preservado si el stream sigue en la
                # playlist final; no se acepta una coincidencia por nombre
                # aproximado ni una URL que haya desaparecido.
                old_urls = before_urls_by_identity.get((category, key), set())
                if old_urls and old_urls.intersection(global_after_urls):
                    continue
                raise AssertionError(
                    f"Se perdió una alternativa existente: {key} en {category}; "
                    f"antes={count}, después_total={global_after_counts.get(key, 0)}; "
                    f"URLs anteriores aún presentes={bool(old_urls.intersection(global_after_urls))}; "
                    f"canal_anterior={[(x.get('display_raw'), x.get('id'), x.get('tvg_name'), x.get('url')) for x in before_kept if identity_key(x, name_to_ids) == key and norm(x.get('category')) == category][:5]!r}; "
                    f"canales_finales_nombre_similar={[(x.get('display_raw'), x.get('id'), x.get('tvg_name'), x.get('url'), x.get('category')) for x in after_playable if channel_name_key(x.get('display_raw') or x.get('name') or '') == channel_name_key(next((y.get('display_raw') for y in before_kept if identity_key(y, name_to_ids) == key and norm(y.get('category')) == category), ''))][:8]!r}; "
                    f"resumen={result!r}"
                )

        # Informativos se ordena deliberadamente por prioridad y deja los
        # canales regionales al final. La integridad/cantidad ya se comprobó
        # arriba; no comparar aquí su orden histórico anterior.
        if category == norm("Noticieros"):
            continue

        # La agrupación puede mover miembros dentro de una familia; lo que
        # debe permanecer estable es el orden histórico de las familias.
        before_families = before_families_by_category.get(category, [])
        after_families = after_families_by_category.get(category, [])

        # History y History 2 tienen prioridad explícita al inicio de
        # Documentales. Se excluyen solo de esta comparación;
        # las pruebas unitarias verifican su orden y el resto debe conservar
        # exactamente su orden relativo.
        if category == norm("Documentales"):
            before_families = [
                family for family in before_families
                if not (
                    family.split(":", 1)[-1].startswith("history")
                    or re.match(r"^h\s*2(?:\b|$)", family.split(":", 1)[-1])
                )
            ]
            after_families = [
                family for family in after_families
                if not (
                    family.split(":", 1)[-1].startswith("history")
                    or re.match(r"^h\s*2(?:\b|$)", family.split(":", 1)[-1])
                )
            ]
        expected_order = [
            family for family in before_families if family in after_families
        ]
        actual_order = [
            family for family in after_families if family in before_families
        ]
        nuevas_familias = [
            family for family in after_families if family not in before_families
        ]
        if actual_order != expected_order or after_families != expected_order + nuevas_familias:
            mismatch = next(
                (
                    index for index, (expected, actual) in enumerate(zip(expected_order, actual_order))
                    if expected != actual
                ),
                min(len(expected_order), len(actual_order)),
            )
            raise AssertionError(
                f"Cambió el orden de familias dentro de {category} "
                f"en índice {mismatch}: antes={expected_order[mismatch:mismatch + 8]!r}; "
                f"después={after_families[mismatch:mismatch + 8]!r}; "
                f"nuevas_al_final={nuevas_familias!r}; "
                f"familias_antes_finales={before_families[-5:]!r}; "
                f"familias_despues_finales={after_families[-5:]!r}; "
                f"sport_antes={[(x['display_raw'], x['category'], x['url']) for x in before_kept if 'sport vision' in x['display_raw'].lower()]!r}; "
                f"sport_despues={[(x['display_raw'], x['category'], x['url']) for x in after_nonpluto if 'sport vision' in x['display_raw'].lower()]!r}"
            )

    # Todo logo existente en la versión anterior debe sobrevivir a la actualización.
    old_logo_by_url = defaultdict(set)
    old_logo_by_id = defaultdict(set)
    old_urls_by_id = defaultdict(set)
    for item in before:
        if item.get("id") and item.get("url"):
            old_urls_by_id[item["id"]].add(item["url"])
        if item.get("logo"):
            if item.get("url"):
                old_logo_by_url[item["url"]].add(item["logo"])
            if item.get("id"):
                old_logo_by_id[item["id"]].add(item["logo"])
    logos_autorizados = {
        ap.normalizar_nombre_canal(nombre)
        for nombre in ap.NOMBRES_LOGOS_AUTORIZADOS_PRINCIPAL
    }
    for item in after_playable:
        nombre_logo = ap.normalizar_nombre_canal(item.get("display_raw", ""))
        # Chinola TV conserva el logo que ya trae la maestra; no se fuerza la referencia histórica.
        if nombre_logo == ap.normalizar_nombre_canal("Chinola TV (Rep. Dominicana)"):
            continue
        if nombre_logo in logos_autorizados:
            continue
        previous = old_logo_by_url.get(item.get("url", ""), set())
        if len(previous) == 1:
            expected_logo = next(iter(previous))
            if item.get("logo") != expected_logo:
                raise AssertionError(f"Logo histórico cambiado para {item['display_raw']}: {expected_logo} -> {item.get('logo')}")
            continue
        previous_id = old_logo_by_id.get(item.get("id", ""), set()) if item.get("id") else set()
        if len(previous_id) == 1 and item.get("logo") != next(iter(previous_id)):
            # Si la URL exacta ya existía sin logo, no es una pérdida causada
            # por la sincronización: esa alternativa estaba históricamente
            # sin logo. La identidad por ID solo exige restauración cuando
            # la URL rota o es realmente nueva para ese registro.
            same_url_was_intentionally_unlogoed = (
                item.get("url") in old_urls_by_id.get(item.get("id", ""), set())
                and item.get("url") not in old_logo_by_url
            )
            if same_url_was_intentionally_unlogoed:
                continue
            raise AssertionError(
                f"Logo histórico perdido al actualizar URL de {item['display_raw']}; "
                f"id={item.get('id')!r}; esperado={sorted(previous_id)!r}; "
                f"actual={item.get('logo')!r}; tvg_name={item.get('tvg_name')!r}"
            )
    # Anime tiene orden alfabético solicitado; las alternativas se ordenan
    # junto a su canal base y no cuentan como nombres independientes.
    anime_order = [
        ap.clave_orden_anime(item["display_raw"])
        for item in after
        if norm(item["category"]) == "anime" and not item["is_option"]
    ]
    if anime_order != sorted(anime_order):
        raise AssertionError("Anime no quedó ordenado por franquicia y saga.")

    # Canales identificados como España no pueden permanecer en Anime.
    spanish_anime = [
        item for item in after_playable
        if norm(item["category"]) == "anime" and item.get("is_spanish_country")
    ]
    if spanish_anime:
        raise AssertionError(
            "Canales de España permanecen en Anime: "
            + repr([(item["display_raw"], item["url"]) for item in spanish_anime[:20]])
        )

    # Verificar el orden de los tres canales prioritarios dentro de Infantiles.
    infantiles = [
        item for item in after_playable
        if norm(item["category"]) in {"infantil", "infantiles"}
    ]
    infantiles_unique = []
    for item in infantiles:
        key = channel_name_key(item["display_raw"])
        if key and key not in infantiles_unique:
            infantiles_unique.append(key)
    if infantiles_unique[:3] != ["popeye", "lospitufos", "heidi"]:
        raise AssertionError(
            "Infantiles no comienza en el orden Popeye, Los Pitufos, Heidi: "
            + repr(infantiles_unique[:6])
        )

    # Verificar que las alternativas estén juntas, numeradas y compartan logo/ID.
    alternatives_by_name = defaultdict(list)
    for item in after_playable:
        key = (norm(item["category"]), channel_name_key(item["display_raw"]))
        if key[1]:
            alternatives_by_name[key].append(item)
    for key, group in alternatives_by_name.items():
        if len(group) < 2:
            continue
        ids = {item["id"] for item in group if item["id"]}
        # Nombres repetidos con IDs distintos son ambiguos; no se fusionan a ciegas.
        if len(ids) > 1:
            continue
        group.sort(key=lambda item: item["position"])
        positions = [item["position"] for item in group]
        if positions[-1] - positions[0] + 1 != len(positions):
            raise AssertionError(f"Alternativas separadas para {key}: {positions}")
        # Un tvg-id vacío significa metadato ausente, no una identidad distinta.
        # Los IDs no vacíos ya se compararon arriba; solo varios IDs reales
        # diferentes hacen ambigua la agrupación y se omiten de esta validación.
        tvg_names = {item["tvg_name"] for item in group if item["tvg_name"]}
        if len(tvg_names) > 1:
            raise AssertionError(f"Alternativas con tvg-name diferentes para {key}: {tvg_names}")
        # Cada alternativa conserva su logo propio; no se exige un logo común.
        for option_index, item in enumerate(group, start=1):
            if option_index == 1 and item["is_option"]:
                raise AssertionError(f"La URL principal tiene etiqueta de opción: {key}")
            if option_index > 1 and (not item["is_option"] or item["option_number"] != option_index):
                raise AssertionError(f"Numeración incorrecta de alternativas para {key}")
            if re.search(r"\bMAGNA\b|\bMAGMA\b|\bPluto\s+(?:LATAM|MX|ES)\b", item["display_raw"] + " " + item["tvg_name"], re.I):
                raise AssertionError(f"El nombre muestra el proveedor en {key}: {item['display_raw']}")

    before_heidi = [item for item in before if item["url"] and ("heidi" in item["name"] or "heidi" in item["tvg_name"])]
    after_heidi = [item for item in after_playable if "heidi" in item["name"] or "heidi" in item["tvg_name"]]
    if before_heidi and not after_heidi:
        raise AssertionError("Heidi u otro canal Heidi existente fue eliminado.")

    hashes_after = protected_hashes()
    if hashes_before != hashes_after:
        changed = sorted(
            name for name in set(hashes_before) | set(hashes_after)
            if hashes_before.get(name) != hashes_after.get(name)
        )
        raise AssertionError("Se modificaron listas protegidas: " + ", ".join(changed))

    print("SELFTEST SINCRONIZACIÓN REAL: OK")
    print(f"Canales iniciales: {len(before)}")
    print(f"Canales finales: {len(after)}")
    print(f"Canales IPTVSV: {len(iptvsv)}")
    print(f"Canales TV Chichicasteca clasificados en Guatemala: {len(source_urls)}")
    print(f"Canales Pluto LATAM/ES/MX externo: {len(pluto_latam)}/{len(pluto_es)}/{len(pluto_mx)}")
    print(f"Canales Anime LATAM/MX integrados: {len(allowed_anime_names)}")
    print(f"Canales Heidi conservados: {len(after_heidi)}")
    print(f"Canales Pluto ES Anime exclusivos excluidos: {len(es_only_ids)}")
    print(f"Resumen sincronización: {result}")
    print("Orden existente, alternativas y archivos protegidos: OK")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--audit-only", action="store_true")
    parser.add_argument("--before", type=Path)
    main(parser.parse_args())
