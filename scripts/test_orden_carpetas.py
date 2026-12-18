import re
import sys
import unittest
from pathlib import Path

# Permite probar el blindaje de producción con los mismos módulos que usa
# ejecutar_actualizacion_principal.py en GitHub Actions.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from blindajes_principal import ordenar_categorias_definitivo
from scripts.orden_editorial import ordenar_zoom_despues_de_west, ordenar_entretenimiento
from scripts.validar_orden_carpetas import (
    PRIORITY_GROUPS, EXTRA_GROUPS, expected_group_order, extract_groups,
    validate_groups, validate_special_placements, validate_entertainment_order
)

def sample_playlist(zoom_before_west=False):
    items = [
        ("CHILE", "Solo TV"),
        ("CHILE", "Zona Latina"),
        ("CHILE", "Zona Latina (576p) [Opción 2]"),
        ("CHILE", "Vía X (576p)"),
        ("CHILE", "TV+"),
        ("Entretenimiento", "¿Le temes a la oscuridad?"),
    ]
    west_items = [("Entretenimiento", "Cine Western"), ("Entretenimiento", "WEST (1080p)"), ("Entretenimiento", "WEST TV")]
    zoom_items = [("Entretenimiento", "Zoom Tecnologico Plus"), ("Entretenimiento", "Zoom Tecnologico Plus [Opción 2]")]
    items += zoom_items + west_items if zoom_before_west else west_items + zoom_items
    items += [
        ("Noticieros", "Pauta TV (1080p) [Opción 2]"),
        ("Música", "ChocolateFM (720p) [Opción 2]"),
        ("España", "Bob Esponja [Opción 2]"),
        ("España", "Bob Esponja (720p)"),
    ]
    return "#EXTM3U\n" + "\n".join(
        f'#EXTINF:-1 group-title="{group}",{name}\nhttps://example.test/{i}'
        for i, (group, name) in enumerate(items)
    ) + "\n"

class CategoryOrderTests(unittest.TestCase):
    def test_orden_prioritario_y_extras_autorizado(self):
        self.assertEqual(PRIORITY_GROUPS, ["CHILE","Anime","Competencia","Infantiles","Entretenimiento","Películas","Entretenimiento Premium","Películas Premium","Documentales","Doramas","Comedia","South Park","Noticieros","Deportes","Música","Reality","Retro","Series","Novelas"])
        self.assertEqual(EXTRA_GROUPS, ["Cine","Cultura","Curiosidad","Fashion","Investigación","Estilo De Vida","Zona Paranormal","LG Channels","DSports","ESPN","FIFA+","FOX","FOX Sports","Movistar Deportes","Sky Sports","Sony Channels","Tigo Sports / Fox","Win Sports","Canela TV","Rakuten TV","RUN:TIME TV","FreeTV","Religiosos"])

    def test_paises_en_orden_solicitado_y_separados_al_final(self):
        groups = ["Uruguay", "Cine", "España", "CHILE", "Argentina", "Anime", "Perú", "Bolivia"]
        self.assertEqual(expected_group_order(groups), ["CHILE", "Anime", "Cine", "España", "Argentina", "Perú", "Bolivia", "Uruguay"])

    def test_rechaza_orden_alfabetico_si_no_coincide_con_el_solicitado(self):
        groups = ["CHILE", "Anime", "Cine", "Argentina", "Bolivia", "España", "Perú", "Uruguay"]
        self.assertTrue(any("Orden incorrecto" in e for e in validate_groups(groups)))

    def test_tecnologia_no_autorizada_y_noticieros_si(self):
        self.assertTrue(any("no incluidas" in e for e in validate_groups(["Noticieros", "Tecnología", "CHILE", "Anime"])))
        self.assertEqual(expected_group_order(["Noticieros", "CHILE", "Anime"]), ["CHILE", "Anime", "Noticieros"])

    def test_detecta_orden_incorrecto(self):
        self.assertTrue(validate_groups(["Noticieros", "Anime"]))

    def test_detecta_regresion_deportes_antes_de_peliculas(self):
        # Reproduce la secuencia exacta que bloqueó la publicación el 18-12.
        groups = [
            "CHILE", "Anime", "Competencia", "Infantiles",
            "Entretenimiento", "Deportes", "Películas",
        ]
        errors = validate_groups(groups)
        self.assertTrue(any("Orden incorrecto" in error for error in errors))

    def test_barrera_terminal_reordena_deportes_despues_de_peliculas(self):
        # Simula que una transformación editorial tardía adelanta Deportes.
        groups = [
            ("CHILE", "Solo TV"),
            ("Anime", "Anime"),
            ("Competencia", "Robot Wars"),
            ("Infantiles", "Rugrats"),
            ("Entretenimiento", "Los Simpson"),
            ("Deportes", "NBA"),
            ("Películas", "Cine"),
        ]
        lines = ["#EXTM3U"]
        for index, (group, name) in enumerate(groups):
            lines.extend([
                f'#EXTINF:-1 group-title="{group}",{name}',
                f"https://example.test/{index}",
            ])

        corrected = ordenar_categorias_definitivo(lines)
        corrected_groups = list(dict.fromkeys(extract_groups("\\n".join(corrected))))
        self.assertLess(corrected_groups.index("Películas"), corrected_groups.index("Deportes"))
        self.assertEqual(validate_groups(corrected_groups), [])

    def test_detecta_categoria_partida(self):
        self.assertTrue(any("dividida" in e for e in validate_groups(["Anime", "Comedia", "Anime"])))

    def test_extrae_grupos(self):
        self.assertEqual(extract_groups('#EXTINF:-1 group-title="Anime",A\nhttps://a.test/live\n'), ["Anime"])

    def test_valida_ubicaciones_especiales_aprobadas(self):
        self.assertEqual(validate_special_placements(sample_playlist()), [])



    def test_aplica_orden_entretenimiento_y_mueve_pluto_motor_sin_perder_urls(self):
        nombres = [
            ("The Walking Dead en español", "ent/walking"),
            ("Los Simpson Latino", "ent/simpson"),
            ("El Chavo TV", "ent/chavo"),
            ("Chespirito TV", "ent/chespirito"),
            ("Retro TV", "ent/retro"),
            ("Mr. Bean [Opción 2]", "ent/bean"),
            ("La Niñera", "ent/ninera"),
            ("The King of Queens", "ent/king"),
            ("Rebelde", "ent/rebelde"),
            ("Cine Western", "ent/cine-western"),
            ("WEST TV", "ent/west"),
            ("FX Latin America South", "ent/fx"),
            ("AMC en Español", "ent/amc"),
            ("A&E Latin America", "ent/ae"),
            ("Pluto TV Motor", "ent/motor"),
        ]
        lineas = ["#EXTM3U"]
        for nombre, url in nombres:
            lineas.extend([f'#EXTINF:-1 group-title="Entretenimiento",{nombre}', f"https://example.test/{url}"])
        lineas.extend([
            '#EXTINF:-1 group-title="Deportes",Motorvision TV',
            "https://example.test/motorvision",
            '#EXTINF:-1 group-title="Deportes",Rally TV',
            "https://example.test/rally",
        ])
        corregidas, stats = ordenar_entretenimiento(lineas)
        entradas = [
            (re.search(r'group-title="([^"]*)"', linea).group(1), linea.split(",", 1)[1])
            for linea in corregidas if linea.startswith("#EXTINF")
        ]
        entretenimiento = [nombre for grupo, nombre in entradas if grupo == "Entretenimiento"]
        deportes = [nombre for grupo, nombre in entradas if grupo == "Deportes"]
        self.assertEqual(entretenimiento[:14], [
            "Los Simpson Latino", "El Chavo TV", "Chespirito TV", "Retro TV",
            "Mr. Bean [Opción 2]", "La Niñera", "The King of Queens",
            "The Walking Dead en español", "Rebelde", "Cine Western", "WEST TV",
            "A&E Latin America", "AMC en Español", "FX Latin America South",
        ])
        self.assertNotIn("Pluto TV Motor", entretenimiento)
        self.assertEqual(deportes[:2], ["Motorvision TV", "Pluto TV Motor"])
        self.assertIn("https://example.test/ent/motor", corregidas)
        self.assertEqual(stats["pluto_motor_movidos"], 1)

    def test_valida_orden_interno_de_entretenimiento_y_motor_en_deportes(self):
        names = [
            "Los Simpson Latino", "Los Simpson Latino Opc. 2", "El Chavo TV",
            "Chespirito TV", "Retro TV", "Mr. Bean [Opción 2]", "La Niñera",
            "The King of Queens", "The Walking Dead en español", "Rebelde",
            "Rebelde [Opción 2]", "Cine Western", "WEST", "Cine Western (Spain)",
            "WEST TV", "A&E Latin America", "AMC en Español", "FX Latin America South",
        ]
        content = "#EXTM3U\n" + "\n".join(
            f'#EXTINF:-1 group-title="Entretenimiento",{name}\nhttps://example.test/ent/{i}'
            for i, name in enumerate(names)
        ) + '\n#EXTINF:-1 group-title="Deportes",Pluto TV Motor\nhttps://example.test/motor\n'
        self.assertEqual(validate_entertainment_order(content), [])

    def test_rechaza_orden_incorrecto_y_motor_en_entretenimiento(self):
        names = [
            "Los Simpson Latino", "El Chavo TV", "Chespirito TV", "Retro TV",
            "La Niñera", "Mr. Bean [Opción 2]", "The King of Queens",
            "The Walking Dead", "Rebelde", "Cine Western", "WEST",
            "A&E Latin America", "AMC en Español", "FX Latin America South",
            "Pluto TV Motor",
        ]
        content = "#EXTM3U\n" + "\n".join(
            f'#EXTINF:-1 group-title="Entretenimiento",{name}\nhttps://example.test/{i}'
            for i, name in enumerate(names)
        ) + '\n'
        errors = validate_entertainment_order(content)
        self.assertTrue(any("Orden interno incorrecto" in error for error in errors))
        self.assertTrue(any("Pluto TV Motor no debe estar" in error for error in errors))

    def test_reubica_zoom_despues_de_las_dos_senales_west(self):
        desordenada = sample_playlist(zoom_before_west=True).splitlines()
        corregida, movidos = ordenar_zoom_despues_de_west(desordenada)
        self.assertEqual(movidos, 2)
        self.assertEqual(validate_special_placements("\n".join(corregida)), [])

    def test_cine_western_se_conserva_como_ancla_west(self):
        sample = sample_playlist().replace(
            'group-title="Entretenimiento",WEST TV',
            'group-title="Entretenimiento",Canal de prueba',
        )
        errors = validate_special_placements(sample)
        self.assertEqual(errors, [])

    def test_rechaza_zoom_antes_de_west(self):
        self.assertTrue(any("después de las señales WEST/Cine Western" in e for e in validate_special_placements(sample_playlist(zoom_before_west=True))))

    def test_rechaza_si_falta_tvplus(self):
        sample = sample_playlist().replace('group-title="CHILE",TV+', 'group-title="CHILE",Canal de prueba')
        self.assertTrue(any("Falta TV+" in e for e in validate_special_placements(sample)))

if __name__ == "__main__":
    unittest.main(verbosity=2)
