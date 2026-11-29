import unittest
from scripts.validar_orden_carpetas import expected_group_order, extract_groups, validate_groups

class CategoryOrderTests(unittest.TestCase):
    def test_prioridades_y_paises(self):
        groups=["Informativos","CHILE TV","Cine","Doramas / Asia","Anime","Argentina","España","Comedia"]
        self.assertEqual(expected_group_order(groups),["CHILE TV","Anime","Doramas / Asia","Comedia","Informativos","Cine","Argentina","España"])
    def test_extras_alfabeticos(self):
        self.assertEqual(expected_group_order(["Tecnología","Cultura","Deportes","Anime"]),["Anime","Cultura","Deportes","Tecnología"])
    def test_detecta_orden_incorrecto(self):
        self.assertTrue(validate_groups(["Informativos","Anime"]))
    def test_detecta_categoria_partida(self):
        self.assertTrue(any("dividida" in e for e in validate_groups(["Anime","Comedia","Anime"])))
    def test_extrae_grupos(self):
        self.assertEqual(extract_groups('#EXTINF:-1 group-title="Anime",A\nhttps://a.test/live\n'),["Anime"])

if __name__=="__main__": unittest.main(verbosity=2)
