#!/usr/bin/env python3
"""Fail-closed source-table parity checks for the Python -> Rust Pluto port."""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def assignment(path: Path, name: str):
    module = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
    for node in module.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == name
            for target in node.targets
        ):
            return ast.literal_eval(node.value)
    raise AssertionError(f"No se encontró {name} en {path}")


def rust_string_array(source: str, declaration: str) -> list[str]:
    match = re.search(
        rf"const {re.escape(declaration)}:.*?=\s*&\[(.*?)\];",
        source,
        flags=re.S,
    )
    if not match:
        raise AssertionError(f"No se encontró const {declaration} en Rust")
    return re.findall(r'"((?:[^"\\]|\\.)*)"', match.group(1))


def main() -> int:
    py_channels = ROOT / "pluto" / "src" / "channels.py"
    py_regions = ROOT / "pluto" / "src" / "regions.py"
    rust_categories = (ROOT / "pluto-rust" / "src" / "categories.rs").read_text(
        encoding="utf-8"
    )
    rust_regions = (ROOT / "pluto-rust" / "src" / "regions.rs").read_text(
        encoding="utf-8"
    )
    rust_overrides = json.loads(
        (ROOT / "pluto-rust" / "data" / "channel_overrides.json").read_text(
            encoding="utf-8"
        )
    )

    py_overrides = assignment(py_channels, "CL_OVERRIDES")
    if py_overrides != rust_overrides:
        missing = sorted(set(py_overrides) - set(rust_overrides))
        extra = sorted(set(rust_overrides) - set(py_overrides))
        changed = sorted(
            key for key in set(py_overrides) & set(rust_overrides)
            if py_overrides[key] != rust_overrides[key]
        )
        raise AssertionError(
            f"CL_OVERRIDES difiere: missing={missing}, extra={extra}, changed={changed}"
        )
    print(f"CL_OVERRIDES: {len(py_overrides)} reglas idénticas")

    py_groups = assignment(py_channels, "GROUPS")
    rust_groups = rust_string_array(rust_categories, "GROUPS")
    if list(py_groups[:-1]) != rust_groups:
        raise AssertionError(
            f"Orden/grupos difieren: Python={list(py_groups[:-1])}, Rust={rust_groups}"
        )
    print(f"Categorías y prioridad: {len(rust_groups)} grupos idénticos")

    py_keywords = assignment(py_channels, "KEYWORDS")
    # Parse the Rust slice with balanced delimiters. A non-greedy regex is
    # insufficient here because the type and value both contain nested slices.
    declaration = re.search(r"const KEYWORDS\\s*:", rust_categories)
    if not declaration:
        raise AssertionError("No se encontró const KEYWORDS en Rust")
    equals = rust_categories.find("=", declaration.end())
    opening = rust_categories.find("[", equals)
    if equals < 0 or opening < 0:
        raise AssertionError("Declaración KEYWORDS inválida en Rust")

    depth = 0
    in_string = False
    escaped = False
    closing = -1
    for index in range(opening, len(rust_categories)):
        char = rust_categories[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "[":
            depth += 1
        elif char == "]":
            depth -= 1
            if depth == 0:
                closing = index
                break
    if closing < 0:
        raise AssertionError("Slice KEYWORDS sin cierre en Rust")

    body = rust_categories[opening + 1:closing]
    rust_keywords = {}
    cursor = 0
    while cursor < len(body):
        tuple_start = body.find('("', cursor)
        if tuple_start < 0:
            break
        group_match = re.match(r'\\("((?:[^"\\\\]|\\\\.)*)"\\s*,\\s*&\\[', body[tuple_start:])
        if not group_match:
            cursor = tuple_start + 2
            continue
        group = bytes(group_match.group(1), "utf-8").decode("unicode_escape")
        values_start = tuple_start + group_match.end()
        value_end = values_start
        list_depth = 1
        in_string = False
        escaped = False
        while value_end < len(body) and list_depth:
            char = body[value_end]
            if in_string:
                if escaped:
                    escaped = False
                elif char == "\\\\":
                    escaped = True
                elif char == '"':
                    in_string = False
            elif char == '"':
                in_string = True
            elif char == "[":
                list_depth += 1
            elif char == "]":
                list_depth -= 1
            value_end += 1
        if list_depth:
            raise AssertionError(f"Lista de palabras clave sin cierre: {group}")
        raw_values = body[values_start:value_end - 1]
        values = re.findall(r'"((?:[^"\\\\]|\\\\.)*)"', raw_values)
        rust_keywords[group] = [
            bytes(value, "utf-8").decode("unicode_escape").lower()
            for value in values
        ]
        cursor = value_end
    normalized_python_keywords = {
        group: [str(value).lower() for value in values]
        for group, values in py_keywords.items()
    }
    if normalized_python_keywords != rust_keywords:
        missing = sorted(set(normalized_python_keywords) - set(rust_keywords))
        extra = sorted(set(rust_keywords) - set(normalized_python_keywords))
        changed = sorted(
            group for group in set(normalized_python_keywords) & set(rust_keywords)
            if normalized_python_keywords[group] != rust_keywords[group]
        )
        raise AssertionError(
            f"KEYWORDS difiere: missing={missing}, extra={extra}, changed={changed}"
        )
    print(f"Clasificador por palabras clave: {sum(map(len, rust_keywords.values()))} términos idénticos")

    py_region_nodes = ast.parse(py_regions.read_text(encoding="utf-8-sig")).body
    region_assignment = next(
        node for node in py_region_nodes
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "REGIONS" for target in node.targets)
    )
    py_region_data = {}
    for code, call in zip(
        (ast.literal_eval(key) for key in region_assignment.value.keys),
        region_assignment.value.values,
    ):
        if not isinstance(call, ast.Call) or len(call.args) != 6:
            raise AssertionError(f"Definición Python inválida para región {code}")
        values = [ast.literal_eval(arg) for arg in call.args]
        py_region_data[code] = {
            "code": values[0],
            "name": values[1],
            "country": values[2],
            "market": values[3],
            "ip": values[4],
            "language": values[5],
        }

    rust_region_data = {}
    pattern = re.compile(
        r'Region::new\("([^"]+)",\s*"([^"]+)",\s*"([^"]+)",\s*"([^"]+)",\s*"([^"]+)"\)'
    )
    for code, name, country, ip, language in pattern.findall(rust_regions):
        rust_region_data[code] = {
            "code": code,
            "name": name,
            "country": country,
            "market": country,
            "ip": ip,
            "language": language,
        }
    if py_region_data != rust_region_data:
        raise AssertionError(
            f"REGIONS difiere: Python={py_region_data}, Rust={rust_region_data}"
        )
    print(f"Mercados Pluto: {len(rust_region_data)} regiones idénticas (nombre, país, mercado, IP y lengua)")
    if len(rust_region_data) != 30:
        raise AssertionError(f"Se esperaban 30 regiones; hay {len(rust_region_data)}")

    print("PARIDAD DE TABLAS PYTHON/RUST: OK")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR DE PARIDAD: {exc}", file=sys.stderr)
        raise SystemExit(1)
