import json
import unittest
from pathlib import Path

from scripts.blindajes_principal import _buscar_logo_autorizado, _cargar_logos_autorizados


# Logo confirmado para las tres opciones de Robot Wars; mantener la prueba alineada
# con el registro autorizado para evitar regresiones al artwork anterior.
ROBOT_WARS_LOGO = "https://i.imgur.com/vGqha3k.png"
ROBOT_WARS_OPTIONS = (
    "Robot Wars by MECH+ [Opción 1]",
    "Robot Wars by MECH+ [Opción 2]",
    "Robot Wars by MECH+ [Opción 3]",
)


class RobotWarsLogoTests(unittest.TestCase):
    def test_all_robot_wars_options_have_scoped_official_artwork(self):
        authorized = _cargar_logos_autorizados()
        for name in ROBOT_WARS_OPTIONS:
            with self.subTest(name=name):
                record = {
                    "category_key": "Competencia",
                    "name": name,
                    "tvg_name": "",
                }
                self.assertEqual(_buscar_logo_autorizado(record, authorized), ROBOT_WARS_LOGO)

    def test_logo_override_does_not_leak_to_other_channels(self):
        authorized = _cargar_logos_autorizados()
        record = {
            "category_key": "Competencia",
            "name": "American Ninja Warrior",
            "tvg_name": "",
        }
        self.assertIsNone(_buscar_logo_autorizado(record, authorized))

    def test_playlist_has_same_logo_on_all_three_robot_wars_options(self):
        playlist = Path(__file__).resolve().parents[1] / "IPTV-CHILE-MAESTRA_CORREGIDO.m3u"
        entries = []
        for line in playlist.read_text(encoding="utf-8").splitlines():
            if line.startswith("#EXTINF") and "group-title=\\"Competencia\\"" in line:
                if any(name in line for name in ROBOT_WARS_OPTIONS):
                    import re
                    match = re.search(r'tvg-logo="([^"]*)"', line)
                    entries.append((line.split(",", 1)[1].strip(), match.group(1) if match else ""))
        self.assertEqual(len(entries), 3)
        self.assertTrue(all(url == ROBOT_WARS_LOGO for _, url in entries))


if __name__ == "__main__":
    unittest.main()
