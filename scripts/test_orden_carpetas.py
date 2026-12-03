import unittest
from scripts.validar_orden_carpetas import (
    PRIORITY_GROUPS, EXTRA_GROUPS, expected_group_order, extract_groups,
    validate_groups, validate_special_placements, validate_franchise_layout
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
    west_items = [("Entretenimiento", "Cine Western"), ("Entretenimiento", "WEST")]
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

    def test_rechaza_zoom_antes_de_west(self):
        self.assertTrue(any("después de los dos canales WEST" in e for e in validate_special_placements(sample_playlist(zoom_before_west=True))))

    def test_rechaza_si_falta_tvplus(self):
        sample = sample_playlist().replace('group-title="CHILE",TV+', 'group-title="CHILE",Canal de prueba')
        self.assertTrue(any("Falta TV+" in e for e in validate_special_placements(sample)))


    def test_detecta_familia_tvg_name_separada(self):
        sample = """#EXTM3U
#EXTINF:-1 group-title="Películas" tvg-name="Canal A",Canal A
https://a.test/1
#EXTINF:-1 group-title="Películas" tvg-name="Canal B",Canal B
https://b.test/1
#EXTINF:-1 group-title="Películas" tvg-name="Canal A",Canal A [Opción 2]
https://a.test/2
"""
        self.assertTrue(any("Franquicia separada" in e for e in validate_franchise_layout(sample)))

    def test_valida_ent_nitro_azteca_y_copias_wwe(self):
        items = []
        for name in ["ENT Channel", "ENT Family", "Nitro HD", "Nitro Latino HD"]:
            items.append(f'#EXTINF:-1 group-title="Películas" tvg-name="{name}",{name}\\nhttps://x.test/{len(items)}')
        for name in ["Azteca UNO SD (MPV)", "Azteca UNO SD (MPV) [Opción 2]", "Azteca UNO SD", "Azteca UNO SD [Opción 2]", "Azteca UNO SD [Opción 3]"]:
            items.append(f'#EXTINF:-1 group-title="Entretenimiento Premium" tvg-name="Azteca UNO SD",{name}\\nhttps://x.test/{len(items)}')
        for group in ["Competencia", "Deportes"]:
            for suffix in ["", " [Opción 2]"]:
                items.append(f'#EXTINF:-1 group-title="{group}" tvg-name="CW Presents WWE NXT",CW Presents WWE NXT{suffix}\\nhttps://x.test/{len(items)}')
        items.append('#EXTINF:-1 group-title="Deportes" tvg-name="TNA Wrestling",TNA Wrestling\\nhttps://x.test/tna')
        self.assertEqual(validate_franchise_layout("#EXTM3U\\n" + "\\n".join(items)), [])

if __name__ == "__main__":
    unittest.main(verbosity=2)
