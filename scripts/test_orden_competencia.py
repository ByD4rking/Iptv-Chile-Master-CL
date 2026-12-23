import unittest

from scripts.alimentar_principal import ordenar_competencia_editorial, restaurar_anclas_editoriales_protegidas
from scripts.orden_editorial import ordenar_zoom_despues_de_west


def block(name, url, category="Competencia"):
    return [
        f'#EXTINF:-1 tvg-logo="logo-{name}" group-title="{category}",{name}',
        f"#EXTVLCOPT:http-reconnect=true",
        url,
    ]


class TestOrdenCompetencia(unittest.TestCase):
    def test_restaura_anclas_west_y_bob_esponja_desde_la_referencia(self):
        referencia = ["#EXTM3U"]
        referencia += block("Cine Western (Spain) (1080p)", "https://example.com/cine-west", "Entretenimiento")
        referencia += block("WEST (1080p)", "https://example.com/west", "Entretenimiento")
        referencia += block("Bob Esponja [Opción 2]", "https://example.com/bob2", "España")
        referencia += block("Bob Esponja (720p)", "https://example.com/bob720", "España")

        actual = ["#EXTM3U"]
        # WEST fue desplazado a Películas: debe recuperarse a Entretenimiento.
        actual += block("WEST (1080p)", "https://example.com/west", "Películas")
        actual += block("Zoom Tecnológico Plus", "https://example.com/zoom", "Entretenimiento")
        # La opción 2 de Bob Esponja fue desplazada a Infantiles.
        actual += block("Bob Esponja [Opción 2]", "https://example.com/bob2", "Infantiles")
        actual += block("Canal España", "https://example.com/espana", "España")

        result, stats = restaurar_anclas_editoriales_protegidas(actual, referencia)
        result, _ = ordenar_zoom_despues_de_west(result)
        entries = []
        for i, line in enumerate(result):
            if line.startswith("#EXTINF"):
                url = next((value.strip() for value in result[i + 1:]
                            if value.strip() and not value.lstrip().startswith("#")), "")
                entries.append((line, url))
        west = [
            (line, url) for line, url in entries
            if 'group-title="Entretenimiento"' in line
            and ("WEST" in line or "Western" in line)
        ]
        bob = [
            line for line in result
            if line.startswith("#EXTINF") and (
                "Bob Esponja [Opción 2]" in line or "Bob Esponja (720p)" in line
            )
        ]
        self.assertEqual(len(west), 2)
        self.assertTrue({"https://example.com/cine-west", "https://example.com/west"}.issubset(set(url for _, url in entries)))
        self.assertEqual(len(bob), 2)
        self.assertTrue(all('group-title="España"' in line for line in bob))
        self.assertEqual(stats, {"west": 2, "bob_esponja": 2})
        zoom_index = next(i for i, line in enumerate(result) if line.startswith("#EXTINF") and "Zoom Tecnológico" in line)
        west_indices = [i for i, line in enumerate(result) if line.startswith("#EXTINF") and 'group-title="Entretenimiento"' in line and ("WEST" in line or "Western" in line)]
        self.assertGreater(zoom_index, max(west_indices))

    def test_lista_principal_real_ya_cumple_el_orden_fijo(self):
        from pathlib import Path

        playlist = Path(__file__).resolve().parent.parent / "IPTV-CHILE-MAESTRA_CORREGIDO.m3u"
        original = playlist.read_text(encoding="utf-8").splitlines()
        ordenada = ordenar_competencia_editorial(original)
        self.assertEqual(
            ordenada,
            original,
            "La lista principal real se desordenó: corregirla antes de publicar.",
        )

    def test_aplica_orden_acordado_y_conserva_bloques(self):
        source = [
            "#EXTM3U",
            *block("MasterChef Argentina [Opción 2]", "url-mca2"),
            *block("American Gladiators", "url-ag"),
            *block("Fear Factor [Opción 2]", "url-ff2"),
            *block("Robot Wars by MECH+ [Opción 2]", "url-rw2"),
            *block("Monster Jam [OPCIÓN 3] (720p)", "url-mj3"),
            *block("MasterChef México", "url-mcm"),
            *block("Wipeout [Opción 3]", "url-w3"),
            *block("Pluto TV Competencias", "url-ptc"),
            *block("American Ninja Warrior", "url-anw"),
            *block("Hell's Kitchen", "url-hk"),
            *block("Survivor México", "url-sm"),
            *block("Desafío Super Humanos", "url-dsh"),
            *block("Robot Wars by MECH+", "url-rw1"),
            *block("Fear Factor", "url-ff1"),
            *block("Shark Tank México", "url-st"),
            *block("Minuto Para Ganar", "url-mpg"),
            *block("Escape Perfecto", "url-ep"),
            *block("Monster Jam", "url-mj1"),
            *block("American Gladiators [Opción 2]", "url-ag2"),
            *block("American Gladiators OPCIÓN 3", "url-ag3"),
            *block("WWE NXT", "url-wwe"),
            *block("Dog el cazarrecompensas", "url-dog"),
            *block("MasterChef Colombia", "url-mcc"),
            *block("Canal ajeno", "url-other", "Noticias"),
        ]
        result = ordenar_competencia_editorial(source)
        names = [
            line.split(",", 1)[1]
            for line in result
            if line.startswith("#EXTINF") and 'group-title="Competencia"' in line
        ]
        expected = [
            "American Ninja Warrior",
            "Pluto TV Competencias",
            "Wipeout [Opción 3]",
            "Robot Wars by MECH+",
            "Robot Wars by MECH+ [Opción 2]",
            "Fear Factor",
            "Fear Factor [Opción 2]",
            "Survivor México",
            "Desafío Super Humanos",
            "Shark Tank México",
            "Minuto Para Ganar",
            "Escape Perfecto",
            "Monster Jam",
            "Monster Jam [OPCIÓN 3] (720p)",
            "American Gladiators",
            "American Gladiators [Opción 2]",
            "American Gladiators OPCIÓN 3",
            "WWE NXT",
            "Dog el cazarrecompensas",
            "Hell's Kitchen",
            "MasterChef México",
            "MasterChef Colombia",
            "MasterChef Argentina [Opción 2]",
        ]
        self.assertEqual(names, expected)
        self.assertIn("url-other", result)
        self.assertEqual(sum(line.startswith("#EXTINF") for line in result), 24)
        # Los bloques ajenos a Competencia conservan su posición relativa y contenido.
        other_block = block("Canal ajeno", "url-other", "Noticias")
        self.assertEqual(result[result.index(other_block[0]):result.index(other_block[0]) + len(other_block)], other_block)
        # La operación es idempotente: una segunda pasada no vuelve a mover nada.
        self.assertEqual(ordenar_competencia_editorial(result), result)
        for url in ("url-anw", "url-ptc", "url-w3", "url-rw1", "url-rw2",
                    "url-ff1", "url-ff2", "url-sm", "url-dsh", "url-st",
                    "url-mpg", "url-ep", "url-mj1", "url-mj3", "url-ag", "url-ag2", "url-ag3", "url-wwe",
                    "url-dog", "url-hk", "url-mcm", "url-mcc", "url-mca2",
                    "url-ag", "url-other"):
            self.assertIn(url, result)


if __name__ == "__main__":
    unittest.main()
