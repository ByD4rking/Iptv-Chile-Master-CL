import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GENERATOR = ROOT / "IPTV-CHILE-GENERADOR"
GOD_CANONICAL_SHA256 = "78520768a5e3a114a648702cbb044cd952e9b44019434765222c031219909c96"

PROTECTED = (
    ROOT / "IPTV-CHILE-MAESTRA_CORREGIDO.m3u",
    ROOT / "IPTV-CHILE-MAESTRA_GOD.m3u",
    ROOT / "pluto" / "output" / "playlists",
    ROOT / "scripts",
)


def digest(path):
    h = hashlib.sha256()
    if path.is_file():
        h.update(path.read_bytes())
    elif path.is_dir():
        for item in sorted(path.rglob("*")):
            if item.is_file():
                h.update(str(item.relative_to(path)).encode())
                h.update(item.read_bytes())
    else:
        h.update(b"<missing>")
    return h.hexdigest()


def god_normalized_sha256(path):
    raw = path.read_bytes()
    # The only permitted post-hardening change to GOD is the two reconnect
    # directives applied by aplicar_reconexion_god.py. Everything else must
    # remain byte-for-byte identical to the canonical historical file.
    raw = re.sub(rb"^#EXTVLCOPT:http-reconnect=true\\r?\\n", b"", raw, flags=re.MULTILINE)
    raw = re.sub(rb"^#EXTVLCOPT:network-caching=(?:1500|5000)\\r?\\n", b"", raw, flags=re.MULTILINE)
    return hashlib.sha256(raw).hexdigest()


def _category(extinf):
    match = re.search(r'\\bgroup-title\\s*=\\s*"([^"]*)"', extinf, re.IGNORECASE)
    if not match:
        match = re.search(r"\\bgroup-title\\s*=\\s*([^,\\s]+)", extinf, re.IGNORECASE)
    value = match.group(1) if match else ""
    return " ".join(value.split()).casefold()


def _channel_records(text, path):
    records = []
    current_extinf = None
    current_urls = []
    urls_without_channel = []

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if line.startswith("#EXTINF:"):
            if current_extinf is not None:
                records.append((current_extinf, current_urls))
            current_extinf = line
            current_urls = []
        elif line.startswith(("http://", "https://")):
            if current_extinf is None:
                urls_without_channel.append(line)
            else:
                current_urls.append(line)

    if current_extinf is not None:
        records.append((current_extinf, current_urls))

    if urls_without_channel:
        raise SystemExit(
            f"PROTECCION: {path.name}: hay URLs sin un #EXTINF asociado "
            f"({len(urls_without_channel)})."
        )

    for index, (extinf_line, urls) in enumerate(records, start=1):
        if len(urls) != 1:
            raise SystemExit(
                f"PROTECCION: {path.name}: canal #{index} debe tener exactamente "
                f"una URL; tiene {len(urls)}."
            )
    return records


def validate_m3u(path, reject_duplicates=True, duplicates_by_category=False):
    if not path.exists() or not path.is_file():
        raise SystemExit(f"PROTECCION: no existe la lista: {path.relative_to(ROOT)}")
    text = path.read_text(encoding="utf-8-sig", errors="strict")
    if not text.startswith("#EXTM3U"):
        raise SystemExit(f"PROTECCION: {path.name} no comienza con #EXTM3U")

    records = _channel_records(text, path)
    extinf = len(records)
    urls = [url for _, channel_urls in records for url in channel_urls]
    if extinf <= 0:
        raise SystemExit(f"PROTECCION: {path.name} no contiene canales")

    if reject_duplicates:
        seen = set()
        duplicates = []
        for extinf_line, channel_urls in records:
            category = _category(extinf_line) if duplicates_by_category else ""
            key = (category, channel_urls[0])
            if key in seen:
                duplicates.append(key)
            else:
                seen.add(key)
        if duplicates:
            scope = "dentro de la misma categoría" if duplicates_by_category else "en la lista"
            raise SystemExit(
                f"PROTECCION: {path.name}: contiene {len(duplicates)} URLs duplicadas {scope}; "
                f"ejemplos={duplicates[:5]!r}"
            )

    return extinf, len(urls)


def assert_god_integrity():
    god = ROOT / "IPTV-CHILE-MAESTRA_GOD.m3u"
    if not god.exists() or not god.is_file():
        raise SystemExit("PROTECCION GOD: IPTV-CHILE-MAESTRA_GOD.m3u no existe.")
    actual = god_normalized_sha256(god)
    if actual != GOD_CANONICAL_SHA256:
        raise SystemExit(
            "PROTECCION GOD: el contenido histórico fue modificado fuera de las "
            "directivas de reconexión permitidas. "
            f"SHA normalizado esperado={GOD_CANONICAL_SHA256} SHA actual={actual}"
        )
    print(f"BLINDAJE GOD: contenido canónico verificado tras normalizar reconexión ({actual}).")


def main():
    if not GENERATOR.is_dir():
        raise SystemExit(f"No existe el generador: {GENERATOR}")

    assert_god_integrity()

    main_playlist = ROOT / "IPTV-CHILE-MAESTRA_CORREGIDO.m3u"
    channels, urls = validate_m3u(
        main_playlist, reject_duplicates=True, duplicates_by_category=True
    )
    print(
        f"VALIDA: {main_playlist.relative_to(ROOT)} -> {channels} canales / {urls} URLs "
        "(duplicados solo permitidos entre categorías distintas)"
    )

    god = ROOT / "IPTV-CHILE-MAESTRA_GOD.m3u"
    channels, urls = validate_m3u(god, reject_duplicates=False)
    print(
        f"VALIDA: {god.relative_to(ROOT)} -> {channels} canales / {urls} URLs "
        "(duplicados históricos permitidos)"
    )

    output = GENERATOR / "IPTV-CHILE-GENERADOR.m3u"
    if output.exists():
        channels, urls = validate_m3u(output)
        print(f"VALIDA: {output.relative_to(ROOT)} -> {channels} canales / {urls} URLs")

    for path in PROTECTED:
        print(f"{digest(path)}  {path.relative_to(ROOT)}")
    print("OK: rutas protegidas e integridad M3U auditadas.")


if __name__ == "__main__":
    main()
