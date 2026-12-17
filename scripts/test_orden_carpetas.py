import unittest
from scripts.orden_editorial import ordenar_zoom_despues_de_west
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

    def test_detecta_categoria_partida(self):
        self.assertTrue(any("dividida" in e for e in validate_groups(["Anime", "Comedia", "Anime"])))

    def test_extrae_grupos(self):
        self.assertEqual(extract_groups('#EXTINF:-1 group-title="Anime",A\nhttps://a.test/live\n'), ["Anime"])

    def test_valida_ubicaciones_especiales_aprobadas(self):
        self.assertEqual(validate_special_placements(sample_playlist()), [])



    def test_valida_orden_interno_de_entretenimiento_y_motor_en_deportes(self):
        names = [
            "Los Simpson Latino", "Los Simpson Latino Opc. 2", "El Chavo TV",
            "Chespirito TV", "Retro TV", "Mr. Bean [Opción 2]", "La Niñera",
            "The King of Queens", "The Walking Dead en español", "Rebelde",
            "Rebelde [Opción 2]", "Cine Western", "WEST", "Cine Western (Spain)",
            "WEST TV", "A&E Latin America", "AMC en Español", "FX Latin America South",
        ]
        content = "#EXTM3U\\n" + "\\n".join(
            f'#EXTINF:-1 group-title="Entretenimiento",{name}\\nhttps://example.test/ent/{i}'
            for i, name in enumerate(names)
        ) + '\\n#EXTINF:-1 group-title="Deportes",Pluto TV Motor\\nhttps://example.test/motor\\n'
        self.assertEqual(validate_entertainment_order(content), [])

    def test_rechaza_orden_incorrecto_y_motor_en_entretenimiento(self):
        names = [
            "Los Simpson Latino", "El Chavo TV", "Chespirito TV", "Retro TV",
            "La Niñera", "Mr. Bean [Opción 2]", "The King of Queens",
            "The Walking Dead", "Rebelde", "Cine Western", "WEST",
            "A&E Latin America", "AMC en Español", "FX Latin America South",
            "Pluto TV Motor",
        ]
        content = "#EXTM3U\\n" + "\\n".join(
            f'#EXTINF:-1 group-title="Entretenimiento",{name}\\nhttps://example.test/{i}'
            for i, name in enumerate(names)
        ) + '\\n'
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
