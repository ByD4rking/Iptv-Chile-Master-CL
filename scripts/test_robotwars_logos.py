import re
import unittest
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from scripts.blindajes_principal import _buscar_logo_autorizado, _cargar_logos_autorizados
from scripts.orden_editorial import ordenar_competencia
from scripts.alimentar_principal import (
    LOGOS_AUTORIZADOS_PRINCIPAL,
    NOMBRES_LOGOS_AUTORIZADOS_PRINCIPAL,
    normalizar_nombre_canal,
    restaurar_logos_historicos,
)

ROBOT_WARS_LOGO = "https://i.imgur.com/vGqha3k.png"
ROBOT_WARS_OPTIONS = (
    "Robot Wars by MECH+ [Opción 1]",
    "Robot Wars by MECH+ [Opción 2]",
    "Robot Wars by MECH+ [Opción 3]",
)
EXPECTED_COMPETITION_ORDER = (
    "American Ninja Warrior",
    "Robot Wars by MECH+",
    "Fear Factor",
    "Pluto TV  Competencias",
    "Wipe Out",
    "Survivor México",
    "Desafío Super Humanos",
    "American Gladiators",
    "Sony One Shark Tank México",
    "Minuto Para Ganar",
    "Sony One Escape Perfecto",
    "Monster Jam",
    "CW Presents WWE NXT",
    "Dog el cazarrecompensas",
    "MasterChef México",
    "MasterChef Colombia",
    "MasterChef Argentina",
    "Hells Kitchen",
)


def playlist_path():
    return Path(__file__).resolve().parents[1] / "IPTV-CHILE-MAESTRA_CORREGIDO.m3u"


def read_competition_entries():
    lines = playlist_path().read_text(encoding="utf-8").splitlines()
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
        self.assertNotIn(normalizar_nombre_canal("American Ninja Warrior"), LOGOS_AUTORIZADOS_PRINCIPAL)

    def test_main_updater_whitelist_protects_robot_wars(self):
        key = normalizar_nombre_canal("Robot Wars by MECH+")
        self.assertIn("Robot Wars by MECH+", NOMBRES_LOGOS_AUTORIZADOS_PRINCIPAL)
        normalized_logos = {normalizar_nombre_canal(name): logo for name, logo in LOGOS_AUTORIZADOS_PRINCIPAL.items()}
        self.assertEqual(normalized_logos.get(key), ROBOT_WARS_LOGO)
        for option in ROBOT_WARS_OPTIONS:
            self.assertEqual(normalizar_nombre_canal(option), key)

    def test_main_updater_restores_logo_on_all_robot_wars_options(self):
        for option in ROBOT_WARS_OPTIONS:
            with self.subTest(option=option):
                extinf = f'#EXTINF:-1 group-title="Competencia",{option}'
                block = [extinf, "https://example.invalid/robot-wars.m3u8"]
                restored, _ = restaurar_logos_historicos(
                    block, block,
                    nombres_autorizados=NOMBRES_LOGOS_AUTORIZADOS_PRINCIPAL,
                    logos_autorizados_por_nombre=LOGOS_AUTORIZADOS_PRINCIPAL,
                )
                self.assertIn(f'tvg-logo="{ROBOT_WARS_LOGO}"', restored[0])
                self.assertIn(f'logo="{ROBOT_WARS_LOGO}"', restored[0])

    def test_playlist_contains_all_three_robot_wars_logos(self):
        entries = read_competition_entries()
        robot_entries = [(name, logo) for name, logo in entries if name.startswith("Robot Wars by MECH+")]
        self.assertEqual([name for name, _ in robot_entries], list(ROBOT_WARS_OPTIONS))
        self.assertTrue(all(logo == ROBOT_WARS_LOGO for _, logo in robot_entries))

    def test_competition_family_order_matches_editorial_order(self):
        entries = read_competition_entries()
        names = [name for name, _ in entries]
        first_positions = []
        for expected in EXPECTED_COMPETITION_ORDER:
            matched = [
                name for name in names
                if name == expected or name.startswith(expected + " [") or name.startswith(expected + " OPCIÓN")
            ]
            self.assertTrue(matched, f"Falta la familia/canal esperado: {expected}")
            first_positions.append(min(names.index(name) for name in matched))
        self.assertEqual(first_positions, sorted(first_positions))

    def test_editorial_sort_is_idempotent_and_preserves_every_block(self):
        lines = playlist_path().read_text(encoding="utf-8").splitlines()
        self.assertTrue(lines and lines[0] == "#EXTM3U", "La lista perdió su encabezado M3U.")
        ordered = ordenar_competencia(lines)
        self.assertEqual(ordenar_competencia(ordered), ordered)
        self.assertEqual(
            sorted(line for line in lines if line.startswith("#EXTINF")),
            sorted(line for line in ordered if line.startswith("#EXTINF")),
        )
        def channel_blocks(content):
            result, current = [], None
            for line in content:
                if line.startswith("#EXTINF"):
                    if current is not None:
                        result.append("\\n".join(current))
                    current = [line]
                elif current is not None:
                    current.append(line)
            if current is not None:
                result.append("\\n".join(current))
            return result

        self.assertEqual(Counter(channel_blocks(lines)), Counter(channel_blocks(ordered)))
        self.assertEqual(
            sum(1 for line in lines if line.startswith("#EXTINF") and 'group-title="Competencia"' in line),
            sum(1 for line in ordered if line.startswith("#EXTINF") and 'group-title="Competencia"' in line),
        )


if __name__ == "__main__":
    unittest.main()
