#!/usr/bin/env python3
"""Compare Python and Rust runtime normalization and M3U rendering on shared fixtures."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "pluto-rust" / "tests" / "fixtures" / "runtime_channels.json"
sys.path.insert(0, str(ROOT / "pluto" / "src"))
from channels import classify_channel  # noqa: E402
from playlist import channel_sort_key, channel_to_m3u  # noqa: E402


def python_normalize(channel: dict) -> dict:
    return {
        "channel": {
            "id": channel["id"],
            "name": channel["name"],
            "slug": channel.get("slug", ""),
            "description": channel.get("description", ""),
            "number": channel.get("number"),
            "category": channel.get("category", ""),
            "logo": channel.get("logo", ""),
            "country": channel.get("country", ""),
            "region": channel.get("region", ""),
            "language": channel.get("language", ""),
        },
        "source_category": channel.get("category", ""),
        "category": classify_channel(channel),
        "stream": channel["stream"],
    }


def python_playlist(channels: list[dict]) -> str:
    lines = ["#EXTM3U"]
    seen_streams = set()
    for channel in sorted(channels, key=channel_sort_key):
        stream = channel.get("stream") or ""
        if stream in seen_streams:
            continue
        entry = channel_to_m3u(channel)
        if not entry:
            continue
        lines.append(entry.rstrip())
        seen_streams.add(stream)
    if len(lines) == 1:
        raise AssertionError("Python no generó ningún canal válido")
    return "\n".join(lines) + "\n"


def main() -> int:
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    expected = [python_normalize(row) for row in fixture["channels"]]
    python_channels = [
        {
            **item["channel"],
            "category": item["category"],
            "source_category": item["source_category"],
            "stream": item["stream"],
        }
        for item in expected
    ]
    expected_playlist = python_playlist(python_channels)
    process = subprocess.run(
        ["cargo", "run", "--quiet", "--bin", "parity_fixture"],
        cwd=ROOT / "pluto-rust",
        input=json.dumps(fixture, ensure_ascii=False),
        text=True,
        capture_output=True,
        check=True,
    )
    actual = json.loads(process.stdout)
    actual_normalized = actual["normalized"]
    if expected != actual_normalized:
        for index, (py_row, rust_row) in enumerate(zip(expected, actual_normalized)):
            if py_row != rust_row:
                print(f"DIFERENCIA en fixture #{index}: {fixture['channels'][index]['id']}", file=sys.stderr)
                print("Python:", json.dumps(py_row, ensure_ascii=False, sort_keys=True), file=sys.stderr)
                print("Rust:  ", json.dumps(rust_row, ensure_ascii=False, sort_keys=True), file=sys.stderr)
        if len(expected) != len(actual_normalized):
            print(f"Cantidad distinta: Python={len(expected)} Rust={len(actual_normalized)}", file=sys.stderr)
        raise AssertionError("Paridad runtime de normalización Python/Rust no coincide")
    if expected_playlist != actual["playlist"]:
        print("DIFERENCIA en salida M3U Python/Rust", file=sys.stderr)
        print("Python:\n" + expected_playlist, file=sys.stderr)
        print("Rust:\n" + actual["playlist"], file=sys.stderr)
        raise AssertionError("Paridad runtime de orden/render M3U no coincide")
    print(
        f"PARIDAD RUNTIME PYTHON/RUST: OK ({len(expected)} canales; campos normalizados, "
        "clasificación, orden y M3U)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
