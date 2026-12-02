import subprocess, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from blindajes_principal import fijar_zoom_tras_le_temes

ROOT = Path(__file__).resolve().parents[1]
PRINCIPAL = ROOT / "IPTV-CHILE-MAESTRA_CORREGIDO.m3u"


def _validar(lineas):
    with tempfile.TemporaryDirectory() as d:
        ruta = Path(d) / "x.m3u"
        ruta.write_text("\n".join(lineas) + "\n", encoding="utf-8")
        return subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "validar_orden_carpetas.py"), str(ruta)],
            capture_output=True, text=True,
        )


def _canal(nombre, url):
    return [f'#EXTINF:-1 group-title="Entretenimiento",{nombre}', url]


class FijarZoomTest(unittest.TestCase):
    def setUp(self):
        self.base = PRINCIPAL.read_text(encoding="utf-8-sig").splitlines()

    def _insertar_entre(self, extra):
        i = next(n for n, l in enumerate(self.base) if l.startswith("#EXTINF") and "Zoom Tecnologico Plus | CL" in l and "Opción" not in l)
        return self.base[:i] + extra + self.base[i:]

    def test_base_ya_valida(self):
        self.assertEqual(_validar(self.base).returncode, 0)

    def test_canal_nuevo_en_medio_rompe_y_se_repara(self):
        roto = self._insertar_entre(_canal("Canal Nuevo X", "http://ejemplo.invalid/x.m3u8"))
        self.assertNotEqual(_validar(roto).returncode, 0, "el escenario debe reproducir el fallo")
        arreglado = fijar_zoom_tras_le_temes(roto)
        self.assertEqual(_validar(arreglado).returncode, 0, _validar(arreglado).stderr)

    def test_no_pierde_ni_cambia_lineas(self):
        roto = self._insertar_entre(_canal("Canal Nuevo X", "http://ejemplo.invalid/x.m3u8"))
        arreglado = fijar_zoom_tras_le_temes(roto)
        self.assertEqual(sorted(arreglado), sorted(roto))

    def test_idempotente(self):
        roto = self._insertar_entre(_canal("Canal Nuevo X", "http://ejemplo.invalid/x.m3u8"))
        una = fijar_zoom_tras_le_temes(roto)
        self.assertEqual(una, fijar_zoom_tras_le_temes(una))

    def test_sin_le_temes_no_hace_nada(self):
        sin = [l for l in self.base]
        lineas = _canal("Zoom Tecnologico Plus | CL", "http://ejemplo.invalid/z.m3u8")
        self.assertEqual(fijar_zoom_tras_le_temes(lineas), lineas)


if __name__ == "__main__":
    unittest.main()
