#!/usr/bin/env python3
"""Compare Python and Rust runtime normalization on the same deterministic fixtures."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "pluto-rust" / "tests" / "fixtures" / "runtime_channels.json"
sys.path.insert(0, str(ROOT / "pluto" / "src"))
from channels import classify_channel  # noqa: E402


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


def main() -> int:
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    expected = [python_normalize(row) for row in fixture["channels"]]
    process = subprocess.run(
        ["cargo", "run", "--quiet", "--bin", "parity_fixture"],
        cwd=ROOT / "pluto-rust",
        input=json.dumps(fixture, ensure_ascii=False),
        text=True,
        capture_output=True,
        check=True,
    )
    actual = json.loads(process.stdout)
    if expected != actual:
        for index, (py_row, rust_row) in enumerate(zip(expected, actual)):
            if py_row != rust_row:
                print(f"DIFERENCIA en fixture #{index}: {fixture['channels'][index]['id']}", file=sys.stderr)
                print("Python:", json.dumps(py_row, ensure_ascii=False, sort_keys=True), file=sys.stderr)
                print("Rust:  ", json.dumps(rust_row, ensure_ascii=False, sort_keys=True), file=sys.stderr)
        if len(expected) != len(actual):
            print(f"Cantidad distinta: Python={len(expected)} Rust={len(actual)}", file=sys.stderr)
        raise AssertionError("Paridad runtime Python/Rust no coincide")
    print(f"PARIDAD RUNTIME PYTHON/RUST: OK ({len(expected)} canales; identidad, metadatos, categoría y URL)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
