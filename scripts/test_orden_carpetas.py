import unittest
from scripts.validar_orden_carpetas import PRIORITY_GROUPS, EXTRA_GROUPS, expected_group_order, extract_groups, validate_groups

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
    def test_detecta_orden_incorrecto(self): self.assertTrue(validate_groups(["Noticieros", "Anime"]))
    def test_detecta_categoria_partida(self): self.assertTrue(any("dividida" in e for e in validate_groups(["Anime", "Comedia", "Anime"])))
    def test_extrae_grupos(self): self.assertEqual(extract_groups('#EXTINF:-1 group-title="Anime",A\\nhttps://a.test/live\\n'), ["Anime"])

if __name__ == "__main__": unittest.main(verbosity=2)
