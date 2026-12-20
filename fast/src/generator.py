#!/usr/bin/env python3
"""Generador FAST aislado: valida catálogos JSON y emite listas M3U."""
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
USER_AGENT = "IPTV-FAST-Generator/1.0 (manifest validation)"
ALLOWED_AUTHORIZATION = {"public_official", "partner_authorized", "redistribution_permitted"}
SENSITIVE_QUERY_KEYS = {"token", "access_token", "auth", "authorization", "key", "api_key", "apikey", "session", "signature", "sig", "jwt", "expires"}


def clean_attr(value: object) -> str:
    """Sanitize M3U metadata: no quote/newline injection."""
    text = str(value or "")
    return text.replace("\r", " ").replace("\n", " ").replace('"', "'").strip()


def valid_https(value: str) -> bool:
    parsed = urlparse(value or "")
    return parsed.scheme == "https" and bool(parsed.hostname) and not parsed.username and not parsed.password


def valid_hls_url(value: str) -> bool:
    if not valid_https(value):
        return False
    parsed = urlparse(value)
    if not parsed.path.lower().endswith(".m3u8"):
        return False
    if any(key.lower() in SENSITIVE_QUERY_KEYS for key, _ in parse_qsl(parsed.query, keep_blank_values=True)):
        return False
    return True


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
        if not SAFE_ID.fullmatch(provider_id):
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
    for index, item in enumerate(data, start=1):
        if not isinstance(item, dict):
            continue
        name = clean_attr(item.get("name"))
        url = str(item.get("url") or "").strip()
        if not name or not valid_hls_url(url):
            continue
        if item.get("status") != "verified" or item.get("authorization") not in ALLOWED_AUTHORIZATION:
            continue
        logo = str(item.get("logo") or "").strip()
        if logo and not valid_https(logo):
            logo = ""
        # Same exact stream is a duplicate; different URLs remain alternatives.
        key = url.split("#", 1)[0]
        if key in seen:
            continue
        seen.add(key)
        valid.append({
            "name": name,
            "url": url,
            "logo": logo,
            "group_title": clean_attr(item.get("group_title") or "FAST"),
            "language": clean_attr(item.get("language") or ""),
            "region": clean_attr(item.get("region") or ""),
            "tvg_id": clean_attr(item.get("tvg_id") or ""),
            "authorization": item.get("authorization"),
            "source_url": item.get("source_url", "")
        })
    return valid


def probe_hls(url: str, timeout: int = 12) -> tuple[bool, str]:
    """Fetch a small prefix and require an HLS playlist signature."""
    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Range": "bytes=0-4095", "Accept": "application/vnd.apple.mpegurl,*/*"},
    )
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
        if channel["tvg_id"]:
            attrs.append(f'tvg-id="{clean_attr(channel["tvg_id"])}"')
        if channel["logo"]:
            attrs.append(f'tvg-logo="{channel["logo"]}"')
        attrs.append(f'group-title="{clean_attr(channel["group_title"])}"')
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


def run(check_only: bool = False, probe: bool = False) -> int:
    providers = load_providers()
    all_channels = []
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
        all_channels.extend(channels)
        report["providers"][provider_id] = {
            "name": provider.get("name", provider_id),
            "valid_channels": len(channels),
            "probe_rejected": rejected
        }

    report["valid_channels"] = len(all_channels)
    if check_only:
        print(f"FAST: {len(providers)} proveedores habilitados; {len(all_channels)} canales válidos.")
        return 0

    # Fail closed: if no channel survives validation, do not touch published files.
    if not all_channels:
        print("FAST: cero canales válidos; se conservan intactas todas las salidas existentes.")
        return 0

    for provider_id, channels in provider_results:
        # Never replace a previously generated provider list with an empty file.
        if channels:
            atomic_write(OUTPUT / f"{provider_id}.m3u", render_m3u(channels))
    atomic_write(OUTPUT / "fast_all.m3u", render_m3u(all_channels))
    atomic_write(OUTPUT / "fast_report.json", json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(f"FAST: publicadas {len(all_channels)} entradas válidas.")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="validar sin escribir listas")
    parser.add_argument("--probe", action="store_true", help="comprobar manifiestos HLS por HTTPS")
    args = parser.parse_args()
    if args.check and args.probe:
        parser.error("--check y --probe no se pueden combinar")
    raise SystemExit(run(check_only=args.check, probe=args.probe))
