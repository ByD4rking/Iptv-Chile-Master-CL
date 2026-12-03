#!/usr/bin/env python3
"""Fail-closed guard for every pre-existing channel/alternative in the main M3U.

The snapshot is taken immediately before the automatic reconciliation. A channel
may move category and URLs may refresh, including Pluto JWT rotation, but the
logical channel and the number of distinct streams in its family may not shrink.
"""
from __future__ import annotations

import argparse
import re
from collections import defaultdict
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
import unicodedata


INVALID_IDS = {"", "-1", "0", "none", "null", "na", "n/a", "undefined"}
OPTION_SUFFIX = re.compile(
    r"\s*(?:\[\s*(?:opci[oó]n|opc\.?|option)\s*\d+\s*\]|"
    r"\(\s*(?:opci[oó]n|opc\.?|option)\s*\d+\s*\))\s*$",
    re.I,
)


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFKD", value or "")
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    value = value.casefold()
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return " ".join(value.split())


def family_name(value: str) -> str:
    previous = None
    value = (value or "").strip()
    while value and value != previous:
        previous = value
        value = OPTION_SUFFIX.sub("", value).strip()
    value = re.sub(r"\s*\|\s*(?:cl|co|chile)\s*$", "", value, flags=re.I)
    return normalize(value)


def canonical_url(url: str) -> str:
    """Ignore rotating auth query parameters while retaining stream identity."""
    parts = urlsplit((url or "").strip())
    ignored = {"jwt", "token", "access_token", "expires", "exp", "signature"}
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
             if k.casefold() not in ignored]
    return urlunsplit((parts.scheme.casefold(), parts.netloc.casefold(),
                       parts.path, urlencode(query), ""))


def parse_playlist(path: Path) -> list[dict]:
    lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    entries = []
    for index, line in enumerate(lines):
        if not line.startswith("#EXTINF:"):
            continue
        attrs = {
            key.casefold(): value
            for key, value in re.findall(r'([\w-]+)="([^"]*)"', line)
        }
        display = line.split(",", 1)[1].strip() if "," in line else ""
        tvg_name = attrs.get("tvg-name", display)
        url = ""
        for candidate in lines[index + 1:]:
            candidate = candidate.strip()
            if candidate.startswith("#EXTINF:"):
                break
            if candidate and not candidate.startswith("#"):
                url = candidate
                break
        channel_id = normalize(attrs.get("tvg-id", ""))
        if channel_id in INVALID_IDS:
            channel_id = ""
        name = family_name(tvg_name or display)
        # ID is the stable signal identity; name disambiguates feeds that reuse
        # generic IDs. Without an ID, use the normalized family name.
        identity = f"id:{channel_id}|name:{name}" if channel_id else f"name:{name}"
        logo_values = {
            value.strip() for key, value in attrs.items()
            if key in {"tvg-logo", "logo"} and value.strip()
        }
        entries.append({
            "identity": identity,
            "name": name,
            "url": url,
            "stream": canonical_url(url),
            "logos": logo_values,
            "category": attrs.get("group-title", ""),
            "display": display,
        })
    return entries


def audit(before_path: Path, after_path: Path) -> dict:
    before = parse_playlist(before_path)
    after = parse_playlist(after_path)
    if not before:
        raise AssertionError("La instantánea anterior no contiene canales; se rechaza una comparación vacía.")
    if not after:
        raise AssertionError("La lista resultante está vacía.")

    old_streams = defaultdict(set)
    new_streams = defaultdict(set)
    old_logos = defaultdict(set)
    new_logos = defaultdict(set)
    names = defaultdict(set)
    for item in before:
        old_streams[item["identity"]].add(item["stream"] or f"entry:{item['display']}")
        old_logos[item["identity"]].update(item["logos"])
        names[item["identity"]].add(item["display"])
    for item in after:
        new_streams[item["identity"]].add(item["stream"] or f"entry:{item['display']}")
        new_logos[item["identity"]].update(item["logos"])

    missing = []
    for identity, streams in old_streams.items():
        current = new_streams.get(identity, set())
        if not current:
            missing.append(
                f"{identity}: desapareció la familia ({', '.join(sorted(names[identity])[:3])})"
            )
        elif len(current) < len(streams):
            missing.append(
                f"{identity}: alternativas distintas antes={len(streams)}, después={len(current)}"
            )
        lost_logos = old_logos[identity] - new_logos.get(identity, set())
        if lost_logos:
            missing.append(
                f"{identity}: logos históricos perdidos={sorted(lost_logos)!r}"
            )

    if missing:
        raise AssertionError(
            "BLOQUEO: la actualización intenta perder incorporaciones previas:\n- "
            + "\n- ".join(missing[:80])
            + (f"\n... y {len(missing) - 80} más" if len(missing) > 80 else "")
        )
    return {
        "before_entries": len(before),
        "after_entries": len(after),
        "families": len(old_streams),
        "distinct_streams_before": sum(map(len, old_streams.values())),
        "distinct_streams_after": sum(len(new_streams[k]) for k in old_streams),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--before", required=True, type=Path)
    parser.add_argument("--after", required=True, type=Path)
    args = parser.parse_args()
    result = audit(args.before, args.after)
    print(
        "PROTECCIÓN GENERAL DE INCORPORACIONES: OK | "
        f"entradas antes/después={result['before_entries']}/{result['after_entries']} | "
        f"familias protegidas={result['families']} | "
        f"streams distintos antes/después="
        f"{result['distinct_streams_before']}/{result['distinct_streams_after']}"
    )


if __name__ == "__main__":
    main()
