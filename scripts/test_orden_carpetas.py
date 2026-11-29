import unittest
from scripts.validar_orden_carpetas import (
    PRIORITY_GROUPS,
    expected_group_order,
    extract_groups,
    validate_groups,
)


class CategoryOrderTests(unittest.TestCase):
    def test_orden_prioritario_inmutable(self):
        self.assertEqual(
            PRIORITY_GROUPS,
            [
                "CHILE",
                "Anime",
                "Competencia",
                "Infantiles",
                "Entretenimiento",
                "Películas",
                "Entretenimiento Premium",
                "Películas Premium",
                "Documentales",
                "Doramas",
                "Comedia",
                "South Park",
                "Reality",
                "Retro",
                "Series",
                "Informativos",
            ],
        )

    def test_prioridades_y_paises(self):
        groups = [
            "Informativos",
            "CHILE",
            "Cine",
            "Doramas",
            "Anime",
            "Argentina",
            "España",
            "Comedia",
        ]
        self.assertEqual(
            expected_group_order(groups),
            [
                "CHILE",
                "Anime",
                "Doramas",
                "Comedia",
                "Informativos",
                "Cine",
                "Argentina",
                "España",
            ],
        )

    def test_extras_conservan_orden_actual(self):
        self.assertEqual(
            expected_group_order(["Tecnología", "Cultura", "Deportes", "Anime"]),
            ["Anime", "Tecnología", "Cultura", "Deportes"],
        )

    def test_paises_al_final_sin_reordenarlos(self):
        self.assertEqual(
            expected_group_order(["Uruguay", "Cultura", "Argentina", "Anime", "CHILE"]),
            ["CHILE", "Anime", "Cultura", "Uruguay", "Argentina"],
        )

    def test_detecta_orden_incorrecto(self):
        self.assertTrue(validate_groups(["Informativos", "Anime"]))

    def test_detecta_categoria_partida(self):
        self.assertTrue(
            any(
                "dividida" in error
                for error in validate_groups(["Anime", "Comedia", "Anime"])
            )
        )

    def test_extrae_grupos(self):
        self.assertEqual(
            extract_groups(
                '#EXTINF:-1 group-title="Anime",A\nhttps://a.test/live\n'
            ),
            ["Anime"],
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
