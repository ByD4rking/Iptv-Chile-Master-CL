#!/usr/bin/env python3
"""Generador FAST aislado: listas por proveedor, país, región y catálogo global."""
from __future__ import annotations

import argparse
import json
import os
import re
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import parse_qsl, urlparse

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "sources"
OUTPUT = ROOT / "output"
PROVIDERS_FILE = ROOT / "config" / "providers.json"
SAFE_ID = re.compile(r"^[a-z0-9_-]+$")
COUNTRY_CODE = re.compile(r"^[A-Z]{2}$")
USER_AGENT = "IPTV-FAST-Generator/1.0 (manifest validation)"
ALLOWED_AUTHORIZATION = {"public_official", "partner_authorized", "redistribution_permitted"}
SENSITIVE_QUERY_KEYS = {"token", "access_token", "auth", "authorization", "key", "api_key", "apikey", "session", "signature", "sig", "jwt", "expires"}


def clean_attr(value: object) -> str:
    """Sanitize M3U metadata: no quote/newline injection."""
    return str(value or "").replace("\r", " ").replace("\n", " ").replace('"', "'").strip()


def valid_https(value: str) -> bool:
    parsed = urlparse(value or "")
    return parsed.scheme == "https" and bool(parsed.hostname) and not parsed.username and not parsed.password


def valid_hls_url(value: str) -> bool:
    if not valid_https(value):
        return False
    parsed = urlparse(value)
    if not parsed.path.lower().endswith(".m3u8"):
        return False
    return not any(key.lower() in SENSITIVE_QUERY_KEYS for key, _ in parse_qsl(parsed.query, keep_blank_values=True))


def normalized_codes(value: object) -> list[str]:
    values = value if isinstance(value, list) else [value]
    return sorted({item.upper() for item in values if isinstance(item, str) and COUNTRY_CODE.fullmatch(item.upper())})


def load_providers() -> list[dict]:
    data = json.loads(PROVIDERS_FILE.read_text(encoding="utf-8"))
    providers = data.get("providers")
    if not isinstance(providers, list):
        raise ValueError("providers debe ser una lista")
    seen = set()
    enabled = []
    for provider in providers:
        if not isinstance(provider, dict):
            raise ValueError("cada proveedor debe ser un objeto")
        provider_id = provider.get("id", "")
        if not isinstance(provider_id, str) or not SAFE_ID.fullmatch(provider_id):
            raise ValueError(f"ID de proveedor no válido: {provider_id!r}")
        if provider_id in seen:
            raise ValueError(f"ID de proveedor duplicado: {provider_id}")
        seen.add(provider_id)
        if provider.get("enabled") is True:
            enabled.append(provider)
    return enabled


def load_catalog(provider_id: str) -> list[dict]:
    if not SAFE_ID.fullmatch(provider_id):
        raise ValueError(f"ID de proveedor no válido: {provider_id}")
    path = SOURCES / provider_id / "channels.json"
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"{path}: el catálogo debe ser un arreglo JSON")

    valid = []
    seen = set()
    for item in data:
        if not isinstance(item, dict):
            continue
        name = clean_attr(item.get("name"))
        url = str(item.get("url") or "").strip()
        if not name or not valid_hls_url(url):
            continue
        if item.get("status") != "verified" or item.get("authorization") not in ALLOWED_AUTHORIZATION:
            continue
        if url in seen:
            continue
        seen.add(url)
        logo = str(item.get("logo") or "").strip()
        if logo and not valid_https(logo):
            logo = ""
        countries = normalized_codes(item.get("countries") or item.get("country") or item.get("region"))
        regions = sorted({x.strip().upper() for x in item.get("regions", []) if isinstance(x, str) and x.strip()})
        if not regions:
            regions = ["LATAM"] if any(code in {"AR","BO","BR","CL","CO","CR","CU","DO","EC","GT","HN","MX","NI","PA","PE","PR","PY","SV","UY","VE"} for code in countries) else []
        valid.append({
            "name": name, "url": url, "logo": logo,
            "group_title": clean_attr(item.get("group_title") or "FAST"),
            "language": clean_attr(item.get("language") or ""),
            "region": clean_attr(item.get("region") or ""),
            "countries": countries, "regions": regions,
            "tvg_id": clean_attr(item.get("tvg_id") or ""),
            "authorization": item.get("authorization"),
            "source_url": item.get("source_url", "")
        })
    return valid


def probe_hls(url: str, timeout: int = 12) -> tuple[bool, str]:
    """Fetch a small prefix and require an HLS playlist signature."""
    request = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Range": "bytes=0-4095",
        "Accept": "application/vnd.apple.mpegurl,*/*",
    })
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            final_url = response.geturl()
            if not valid_https(final_url):
                return False, "redirected_to_non_https"
            if not valid_hls_url(final_url):
                return False, "redirected_to_unsafe_url"
            body = response.read(4096).lstrip(b"\xef\xbb\xbf \t\r\n")
            if response.status not in (200, 206):
                return False, f"http_{response.status}"
            if not body.startswith(b"#EXTM3U"):
                return False, "not_an_hls_manifest"
            return True, "ok"
    except urllib.error.HTTPError as exc:
        return False, f"http_{exc.code}"
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return False, f"network_error:{type(exc).__name__}"


def render_m3u(channels: list[dict]) -> str:
    lines = ["#EXTM3U"]
    for channel in channels:
        attrs = [f'tvg-name="{clean_attr(channel["name"])}"']
        if channel.get("tvg_id"):
            attrs.append(f'tvg-id="{clean_attr(channel["tvg_id"])}"')
        if channel.get("logo"):
            attrs.append(f'tvg-logo="{clean_attr(channel["logo"])}"')
        attrs.append(f'group-title="{clean_attr(channel.get("group_title") or "FAST")}"')
        lines.append("#EXTINF:-1 " + " ".join(attrs) + "," + clean_attr(channel["name"]))
        lines.append(channel["url"])
    return "\n".join(lines) + "\n"


def atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def unique_streams(channels: list[dict]) -> list[dict]:
    """Remove exact URL duplicates globally while retaining different URL alternatives."""
    result, seen = [], set()
    for channel in channels:
        url = channel["url"]
        if url in seen:
            continue
        seen.add(url)
        result.append(channel)
    return result



def prune_generated_m3us(directory: Path, expected_names: set[str]) -> list[str]:
    """Remove only stale M3U files from a directory owned by this generator."""
    if not directory.exists():
        return []
    removed = []
    for path in directory.glob("*.m3u"):
        if path.is_file() and path.name not in expected_names:
            path.unlink()
            removed.append(path.name)
    return sorted(removed)


def run(check_only: bool = False, probe: bool = False) -> int:
    providers = load_providers()
    provider_results = []
    report = {"providers": {}, "valid_channels": 0, "probe_enabled": probe}
    for provider in providers:
        provider_id = provider["id"]
        channels = load_catalog(provider_id)
        rejected = 0
        if probe:
            accepted = []
            for channel in channels:
                ok, reason = probe_hls(channel["url"])
                if ok:
                    accepted.append(channel)
                else:
                    rejected += 1
                    print(f"FAST probe: {provider_id}/{channel['name']}: {reason}")
            channels = accepted
        provider_results.append((provider_id, channels))
        report["providers"][provider_id] = {
            "name": provider.get("name", provider_id),
            "valid_channels": len(channels),
            "probe_rejected": rejected
        }

    all_channels = unique_streams([channel for _, channels in provider_results for channel in channels])
    report["valid_channels"] = len(all_channels)
    if check_only:
        print(f"FAST: {len(providers)} proveedores habilitados; {len(all_channels)} canales válidos.")
        return 0
    if not all_channels:
        print("FAST: cero canales válidos; se conservan intactas todas las salidas existentes.")
        return 0

    # A) Una lista independiente por plataforma/proveedor (mantiene el nombre histórico).
    expected_provider_files = set()
    for provider_id, channels in provider_results:
        channels = unique_streams(channels)
        if channels:
            filename = f"{provider_id}.m3u"
            expected_provider_files.add(filename)
            atomic_write(OUTPUT / filename, render_m3u(channels))
            atomic_write(OUTPUT / "by-provider" / filename, render_m3u(channels))
        else:
            # Solo se retiran las salidas históricas de proveedores habilitados sin feeds válidos.
            (OUTPUT / f"{provider_id}.m3u").unlink(missing_ok=True)
    prune_generated_m3us(OUTPUT / "by-provider", expected_provider_files)

    # B) Listas por país, conservando todos los feeds alternativos de URL diferente.
    by_country: dict[str, list[dict]] = {}
    by_region: dict[str, list[dict]] = {}
    for channel in all_channels:
        for country in channel.get("countries", []):
            by_country.setdefault(country, []).append(channel)
        for region in channel.get("regions", []):
            if SAFE_ID.fullmatch(region.lower()):
                by_region.setdefault(region.upper(), []).append(channel)
    expected_country_files = {f"{country}.m3u" for country in by_country}
    expected_region_files = {f"{region}.m3u" for region in by_region}
    for country, channels in sorted(by_country.items()):
        atomic_write(OUTPUT / "by-country" / f"{country}.m3u", render_m3u(unique_streams(channels)))
    for region, channels in sorted(by_region.items()):
        atomic_write(OUTPUT / "by-region" / f"{region}.m3u", render_m3u(unique_streams(channels)))
    prune_generated_m3us(OUTPUT / "by-country", expected_country_files)
    prune_generated_m3us(OUTPUT / "by-region", expected_region_files)

    # C) Lista general global, sin repetir URLs exactas entre proveedores.
    atomic_write(OUTPUT / "fast_all.m3u", render_m3u(all_channels))
    report["country_playlists"] = sorted(by_country)
    report["region_playlists"] = sorted(by_region)
    report["provider_playlists"] = sorted(provider for provider, channels in provider_results if channels)
    atomic_write(OUTPUT / "fast_report.json", json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(
        f"FAST: {len(all_channels)} URLs únicas; "
        f"{len(report['provider_playlists'])} listas por proveedor, "
        f"{len(by_country)} por país y {len(by_region)} por región."
    )
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="validar sin escribir listas")
    parser.add_argument("--probe", action="store_true", help="comprobar manifiestos HLS por HTTPS")
    args = parser.parse_args()
    if args.check and args.probe:
        parser.error("--check y --probe no se pueden combinar")
    raise SystemExit(run(check_only=args.check, probe=args.probe))
