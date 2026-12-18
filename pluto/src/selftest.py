from __future__ import annotations

"""Static and structural self-test for the Pluto generator/server.

This test deliberately uses only Python's standard library so it can run before
the runtime dependencies are installed and catch malformed source early.
"""

import ast
import compileall
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parent
EXPECTED_SERVER_ROUTES = {
    "/",
    "/channels",
    "/playlist.m3u",
    "/stream/<channel_id>",
    "/pluto-master/<channel_id>.m3u8",
    "/pluto-proxy/<channel_id>/<encoded_url>",
}


def fail(message: str) -> None:
    raise SystemExit(f"SELFTEST ERROR: {message}")


def main() -> None:
    py_files = sorted(ROOT.glob("*.py"))
    if not py_files:
        fail("no se encontraron archivos Python en pluto/src")

    for path in py_files:
        raw = path.read_bytes()
        if b"\x00" in raw:
            fail(f"{path.name}: contiene bytes NUL")
        try:
            source = raw.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            fail(f"{path.name}: UTF-8 inválido: {exc}")
        try:
            tree = ast.parse(source, filename=str(path))
            compile(tree, str(path), "exec")
        except (SyntaxError, ValueError, TypeError) as exc:
            fail(f"{path.name}: sintaxis Python inválida: {exc}")

        # Detecta accidentalmente código pegado después de un guard principal.
        guards = [
            node for node in tree.body
            if isinstance(node, ast.If)
            and isinstance(node.test, ast.Compare)
            and any(
                isinstance(op, ast.Eq) for op in node.test.ops
            )
            and isinstance(node.test.left, ast.Name)
            and node.test.left.id == "__name__"
        ]
        if len(guards) > 1:
            fail(f"{path.name}: múltiples guards __name__ == '__main__'")

    if not compileall.compile_dir(str(ROOT), quiet=1, force=True):
        fail("compileall falló")

    health_path = ROOT / "health.py"
    health = health_path.read_text(encoding="utf-8-sig")
    if "def _probe_once(" not in health or "def parse_master_tracks(" not in health or "SUBTITLES" not in health or "CONTINUITY_SAMPLES = 3" not in health or "muestras HLS+media OK" not in health:
        fail("health.py: falta verificación HLS master -> variant -> múltiples muestras de continuidad")
    if "consecutive_failures" not in health:
        fail("health.py: falta persistencia de fallos consecutivos")
    if "def _health_score(" not in health or '"health_score"' not in health:
        fail("health.py: falta Health Score persistente 0-100")
    if "def _cooldown_seconds(" not in health or '"cooldown_until"' not in health:
        fail("health.py: falta circuito de cooldown")
    if "BACKOFF_BASE" not in health:
        fail("health.py: falta exponential backoff")
    for fragment in (
        "def _playlist_uri_candidates(",
        "def _segment_signature_ok(",
        "#EXT-X-PART:",
        "#EXT-X-PRELOAD-HINT:",
        "def _safe_error(",
        'return f"HTTP {status}"',
    ):
        if fragment not in health:
            fail(f"health.py: falta protección/soporte HLS requerido: {fragment}")
    for fragment in (
        "def _playlist_uri_candidates(",
        "def _segment_signature_ok(",
        "#EXT-X-PART:",
        "#EXT-X-PRELOAD-HINT:",
        "def _safe_error(",
        'return f"HTTP {status}"',
    ):
        if fragment not in health:
            fail(f"health.py: falta protección/soporte HLS requerido: {fragment}")

    client_path = ROOT / "client.py"
    client = client_path.read_text(encoding="utf-8-sig")
    if "TOKEN_REFRESH_MARGIN = " in client:
        fail("client.py: no debe depender de un margen horario para renovar JWT")
    if "def ensure_session(self, *, force: bool = False)" not in client:
        fail("client.py: falta renovación forzada de sesión")
    if "expiry <= int(time.time())" not in client:
        fail("client.py: debe rechazar JWT sin exp verificable o vencidos")
    if "LEGACY_CHANNELS_URL" not in client or "_get_us_legacy_catalog" not in client or "_get_us_legacy_channels" not in client:
        fail("client.py: faltan fallbacks US de catálogo")
    if "if not channels and self.region.code == \"us\"" not in client:
        fail("client.py: falta protección contra catálogo US vacío")
    if "use_forwarded_ip: bool = True" not in client or "for forwarded in (True, False)" not in client:
        fail("client.py: el fallback US debe probar con y sin X-Forwarded-For")
    for marker in (
        '"country": self.region.country',
        '"marketingRegion": self.region.marketing_region',
        '"preferredLanguage": self.active_language',
    ):
        if marker not in client:
            fail(f"client.py: falta parámetro de mercado en boot: {marker}")

    generator_path = ROOT / "generate_multiregion.py"
    generator = generator_path.read_text(encoding="utf-8-sig")
    for fragment in (
        "client.ensure_session(force=True)",
        "MIN_PREVIOUS_RATIO = 0.50",
        "REQUIRE_NONEMPTY_PREVIOUS = True",
        "def preserve_previous_channels(",
        "def refresh_preserved_streams(",
        "LATAM_REGION_ORDER = (",
        '"bo", "co", "ec", "py", "pe", "uy", "ve",',
        '"cr", "do", "sv", "gt", "hn", "ni", "pa",',
        "def build_latam(",
        "channel_to_all_m3u(channel, region)",
        "def add_verified_candidates(",
        "VERIFIED_CANDIDATES",
        "LATAM_EXCLUDED_IDS",
        "probe_hls",
        "REGION_ORDER = CORE_REGION_ORDER + tuple(sorted(set(REGIONS) - set(CORE_REGION_ORDER)))",
        "def build_all(",
        'output = PLAYLIST_DIR / "pluto_all.m3u"',
        "if count <= 0 or not updated",
        "no se confirmó catálogo y JWT nuevos",
        "if old_count and new_count < max(1, int(old_count * MIN_PREVIOUS_RATIO)):",
        'HEALTH_REGIONS = REGION_ORDER',
        "for code in HEALTH_REGIONS:",
        "def preserve_previous_order(",
        "channels = preserve_previous_order(playlist_path, channels)",
        "ordered_channels = preserve_previous_order(",
        "sort_new=False,",

    ):
        if fragment not in generator:
            fail(f"generate_multiregion.py: falta protección requerida: {fragment}")

    server_path = ROOT / "server.py"
    server = server_path.read_text(encoding="utf-8-sig")

    # Verificación estática de las rutas públicas: no depende de Flask.
    server_tree = ast.parse(server, filename=str(server_path))
    routes = set()
    for node in server_tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            if (
                isinstance(decorator, ast.Call)
                and isinstance(decorator.func, ast.Attribute)
                and decorator.func.attr == "get"
                and decorator.args
                and isinstance(decorator.args[0], ast.Constant)
                and isinstance(decorator.args[0].value, str)
            ):
                routes.add(decorator.args[0].value)
    missing_routes = EXPECTED_SERVER_ROUTES - routes
    if missing_routes:
        fail(f"server.py: rutas ausentes: {sorted(missing_routes)}")

    required_fragments = (
        "def _fetch(",
        "def _rewrite_playlist(",
        "def _refresh_jwt(",
        '@app.get("/pluto-master/<channel_id>.m3u8")',
        '@app.get("/pluto-proxy/<channel_id>/<encoded_url>")',
        'threaded=True',
        'os.getenv("PLUTO_HOST"',
        'os.getenv("PLUTO_PORT"',
    )
    for fragment in required_fragments:
        if fragment not in server:
            fail(f"server.py: falta estructura requerida: {fragment}")

    if "127.0.0.1:5000/stream/" in server:
        fail("server.py: la playlist no debe apuntar a localhost del dispositivo cliente")

    # El servidor debe mantener la reescritura de atributos URI de HLS.
    if not re.search(r"re\.sub\(r['\"]URI=", server):
        fail("server.py: falta reescritura de URI internas HLS")

    print(f"SELFTEST OK: {len(py_files)} archivos Python sin errores de sintaxis.")
    print("SELFTEST OK: compileall correcto.")
    print("SELFTEST OK: servidor Pluto conserva proxy, renovación JWT y acceso LAN.")
    print("SELFTEST OK: health.py verifica HLS real, score 0-100, backoff y cooldown.")
    print("SELFTEST OK: cada región solicita JWT nuevo por ejecución y rechaza tokens sin exp válido.")


if __name__ == "__main__":
    main()
