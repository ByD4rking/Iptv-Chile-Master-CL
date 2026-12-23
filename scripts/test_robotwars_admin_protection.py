import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CODEOWNERS = ROOT / ".github" / "CODEOWNERS"
EXPECTED = {
    "/IPTV-CHILE-MAESTRA_CORREGIDO.m3u": "@ByD4rking",
    "/config/logos_autorizados.json": "@ByD4rking",
    "/scripts/blindajes_principal.py": "@ByD4rking",
    "/scripts/test_robotwars_logos.py": "@ByD4rking",
    "/scripts/test_robotwars_admin_protection.py": "@ByD4rking",
    "/.github/CODEOWNERS": "@ByD4rking",
    "/.github/workflows/proteger-listas-logos.yml": "@ByD4rking",
    "/.github/workflows/actualizar.yml": "@ByD4rking",
    "/.github/workflows/pluto.yml": "@ByD4rking",
}


class RobotWarsAdministrativeProtectionTests(unittest.TestCase):
    def test_all_robot_wars_control_surfaces_have_explicit_code_owner(self):
        self.assertTrue(CODEOWNERS.is_file(), "Falta .github/CODEOWNERS")
        actual = {}
        for raw in CODEOWNERS.read_text(encoding="utf-8").splitlines():
            line = raw.split("#", 1)[0].strip()
            if not line:
                continue
            parts = line.split()
            self.assertGreaterEqual(len(parts), 2, f"Regla CODEOWNERS inválida: {raw}")
            actual[parts[0]] = parts[1]
        for path, owner in EXPECTED.items():
            with self.subTest(path=path):
                self.assertEqual(actual.get(path), owner, f"La ruta {path} debe requerir revisión de {owner}")


if __name__ == "__main__":
    unittest.main()
