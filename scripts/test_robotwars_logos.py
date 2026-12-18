import re
import unittest
from pathlib import Path

from scripts.blindajes_principal import _buscar_logo_autorizado, _cargar_logos_autorizados

ROBOT_WARS_LOGO = "https://i.imgur.com/vGqha3k.png"
ROBOT_WARS_OPTIONS = (
    "Robot Wars by MECH+ [Opción 1]",
    "Robot Wars by MECH+ [Opción 2]",
    "Robot Wars by MECH+ [Opción 3]",
)
EXPECTED_COMPETITION_ORDER = (
    "American Ninja Warrior",
    "Fear Factor",
    "Pluto TV  Competencias",
    "Wipe Out",
    "Survivor México",
    "Desafío Super Humanos",
    "American Gladiators",
    "Sony One Shark Tank México",
    "Minuto Para Ganar",
    "Sony One Escape Perfecto",
    "Robot Wars by MECH+",
    "Monster Jam",
    "CW Presents WWE NXT",
    "Dog el cazarrecompensas",
    "MasterChef México",
    "MasterChef Colombia",
    "MasterChef Argentina",
    "Hells Kitchen",
)


def read_competition_entries():
    playlist = Path(__file__).resolve().parents[1] / "IPTV-CHILE-MAESTRA_CORREGIDO.m3u"
    lines = playlist.read_text(encoding="utf-8").splitlines()
    entries = []
    for line in lines:
        if not line.startswith("#EXTINF"):
            continue
        group = re.search(r'group-title="([^"]*)"', line)
        if not group or group.group(1) != "Competencia":
            continue
        name = line.split(",", 1)[1].strip() if "," in line else ""
        logo = re.search(r'tvg-logo="([^"]*)"', line)
        entries.append((name, logo.group(1) if logo else ""))
    return entries


class RobotWarsLogoTests(unittest.TestCase):
    def test_all_robot_wars_options_have_scoped_authorized_artwork(self):
        authorized = _cargar_logos_autorizados()
        for name in ROBOT_WARS_OPTIONS:
            with self.subTest(name=name):
                record = {"category_key": "Competencia", "name": name, "tvg_name": ""}
                self.assertEqual(_buscar_logo_autorizado(record, authorized), ROBOT_WARS_LOGO)

    def test_robot_wars_override_does_not_leak_to_other_channels(self):
        authorized = _cargar_logos_autorizados()
        record = {"category_key": "Competencia", "name": "American Ninja Warrior", "tvg_name": ""}
        self.assertIsNone(_buscar_logo_autorizado(record, authorized))

    def test_playlist_contains_all_three_robot_wars_logos(self):
        entries = read_competition_entries()
        robot_entries = [(name, logo) for name, logo in entries if name.startswith("Robot Wars by MECH+")]
        self.assertEqual([name for name, _ in robot_entries], list(ROBOT_WARS_OPTIONS))
        self.assertTrue(all(logo == ROBOT_WARS_LOGO for _, logo in robot_entries))

    def test_competition_family_order_matches_editorial_order(self):
        entries = read_competition_entries()
        names = [name for name, _ in entries]
        family_names = []
        for expected in EXPECTED_COMPETITION_ORDER:
            matched = [name for name in names if name == expected or name.startswith(expected + " [") or name.startswith(expected + " OPCIÓN")]
            self.assertTrue(matched, f"Falta la familia/canal esperado: {expected}")
            first_index = min(names.index(name) for name in matched)
            family_names.append((first_index, expected))
        self.assertEqual(
            [name for _, name in sorted(family_names)],
            list(EXPECTED_COMPETITION_ORDER),
        )


if __name__ == "__main__":
    unittest.main()
