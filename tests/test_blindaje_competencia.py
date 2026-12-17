import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import alimentar_principal as ap
import sincronizar_complementos as sync


CANALES_PROTEGIDOS = (
    "Survivor México",
    "Dog el cazarrecompensas",
    "MasterChef México",
    "MasterChef Colombia",
    "MasterChef Argentina",
    "Hell's Kitchen",
    "Robot Wars by MECH+",
)


class BlindajeCompetenciaTests(unittest.TestCase):
    def setUp(self):
        self.categories = [
            "CHILE",
            "Competencia",
            "Reality",
            "Entretenimiento",
            "México",
            "Colombia",
            "Argentina",
        ]

    def test_las_siete_franquicias_tienen_categoria_editorial_fija(self):
        for name in CANALES_PROTEGIDOS:
            with self.subTest(name=name):
                self.assertEqual(ap.categoria_forzada_por_nombre(name), "Competencia")

    def test_el_alimentador_prioriza_competencia_sobre_reality_y_pais(self):
        for name in CANALES_PROTEGIDOS:
            with self.subTest(name=name):
                self.assertEqual(
                    ap.determinar_destino("Reality", name, "mexico", self.categories),
                    "Competencia",
                )

    def test_pluto_no_puede_reclasificar_las_franquicias_protegidas(self):
        for name in CANALES_PROTEGIDOS:
            with self.subTest(name=name):
                self.assertEqual(
                    ap.determinar_destino_pluto("Reality", name, self.categories),
                    "Competencia",
                )

    def test_total_otros_y_pluto_tv_respetan_la_categoria_protegida(self):
        for name in CANALES_PROTEGIDOS:
            with self.subTest(name=name):
                self.assertEqual(
                    ap.destino_especial_total_otros(name, "OTROS", self.categories),
                    "Competencia",
                )
                self.assertEqual(
                    ap.destino_especial_total_otros(name, "Pluto TV", self.categories),
                    "Competencia",
                )

    def test_sincronizacion_no_acepta_categoria_de_origen_para_canales_protegidos(self):
        for name in CANALES_PROTEGIDOS:
            channel = {"nombre": name, "categoria": "Reality", "url": "https://stream.test/live.m3u8"}
            with self.subTest(name=name):
                self.assertEqual(
                    sync._destination(ap.FUENTES_PLUTO[0], channel, self.categories),
                    "Competencia",
                )
                self.assertEqual(
                    sync._destination(ap.FUENTE_IPTVSV, channel, self.categories),
                    "Competencia",
                )

    def test_barrera_final_rechaza_cualquier_canal_protegido_fuera_de_competencia(self):
        lines = [
            '#EXTINF:-1 group-title="Competencia",Survivor México',
            "https://stream.test/survivor.m3u8",
            '#EXTINF:-1 group-title="Reality",MasterChef Colombia',
            "https://stream.test/masterchef.m3u8",
        ]
        with self.assertRaisesRegex(RuntimeError, "BLINDAJE COMPETENCIA FALLIDO"):
            ap.validar_categoria_competencia_protegida(lines)

    def test_reparacion_automatica_mueve_las_siete_franquicias_sin_tocar_urls(self):
        lines = []
        for index, name in enumerate(CANALES_PROTEGIDOS):
            lines.extend([
                f'#EXTINF:-1 group-title="Reality",{name}',
                f"https://stream.test/channel-{index}.m3u8",
            ])
        repaired, moved = ap.forzar_categoria_competencia_protegida(lines)
        self.assertEqual(moved, len(CANALES_PROTEGIDOS))
        self.assertTrue(ap.validar_categoria_competencia_protegida(repaired))
        self.assertEqual(
            [line for line in repaired if line.startswith("https://")],
            [line for line in lines if line.startswith("https://")],
        )
        self.assertTrue(all(
            'group-title="Competencia"' in line
            for line in repaired if line.startswith("#EXTINF")
        ))

    def test_barrera_final_acepta_las_siete_franquicias_en_competencia(self):
        lines = []
        for index, name in enumerate(CANALES_PROTEGIDOS):
            lines.extend([
                f'#EXTINF:-1 group-title="Competencia",{name}',
                f"https://stream.test/channel-{index}.m3u8",
            ])
        self.assertTrue(ap.validar_categoria_competencia_protegida(lines))


if __name__ == "__main__":
    unittest.main()
