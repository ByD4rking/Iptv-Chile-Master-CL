import json
import unittest
from pathlib import Path

from scripts.blindajes_principal import _buscar_logo_autorizado, _cargar_logos_autorizados


ROBOT_WARS_LOGO = "https://images.plex.tv/photo?scale=2&size=large-720&url=https%3A%2F%2Fprovider-static.plex.tv%2Fepg%2Fcms%2Fproduction%2F499b07af-e6b1-49bc-82cb-2e682fbd6bcd%2Fcover_art_Ben_Deloughery.jpg"
ROBOT_WARS_OPTIONS = (
    "Robot Wars by MECH+",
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

    def test_playlist_has_exactly_three_robot_wars_options_with_visible_logo_field(self):
        import re

        playlist = Path(__file__).resolve().parents[1] / "IPTV-CHILE-MAESTRA_CORREGIDO.m3u"
        entries = []
        for line in playlist.read_text(encoding="utf-8").splitlines():
            if not line.startswith("#EXTINF"):
                continue
            if "robot wars" in line.lower() and 'group-title="Competencia"' in line:
                name = line.split(",", 1)[1].strip() if "," in line else ""
                match = re.search(r'tvg-logo="([^"]*)"', line)
                entries.append((name, match.group(1) if match else "", line))

        self.assertEqual(
            [name for name, _, _ in entries],
            list(ROBOT_WARS_OPTIONS),
            "Las tres entradas Robot Wars deben existir, en orden, sin extras ni pérdidas.",
        )
        for name, logo, line in entries:
            with self.subTest(name=name):
                self.assertEqual(logo, ROBOT_WARS_LOGO, "Falta el tvg-logo autorizado o fue reemplazado.")
                self.assertIn('tvg-name="Robot Wars by MECH+', line)
                self.assertTrue(logo.startswith(("https://", "http://")))

    def test_authorized_config_contains_only_the_three_scoped_robot_wars_overrides(self):
        config_path = Path(__file__).resolve().parents[1] / "config" / "logos_autorizados.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        robot_wars = {
            key: value for key, value in config.get("logos", {}).items()
            if key.startswith("Competencia::Robot Wars")
        }
        self.assertEqual(
            robot_wars,
            {f"Competencia::{name}": ROBOT_WARS_LOGO for name in ROBOT_WARS_OPTIONS},
        )


if __name__ == "__main__":
    unittest.main()
