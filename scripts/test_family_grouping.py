import unittest

import alimentar_principal as ap


def bloque(nombre, categoria="Entretenimiento", url=None):
    url = url or "https://example.com/" + str(abs(hash(nombre)))
    return [
        f'#EXTINF:-1 tvg-name="{nombre}" group-title="{categoria}",{nombre}',
        url,
    ]


class FamilyGroupingTests(unittest.TestCase):
    def test_groups_related_channels_without_reordering_families(self):
        lines = ["#EXTM3U"]
        lines += bloque("Los Simpson Latino")
        lines += bloque("Telemundo Internacional")
        lines += bloque("El Chavo TV")
        lines += bloque("Telemundo 51")
        lines += bloque("Los Simpson Latino HD")
        lines += bloque("Chespirito TV")
        lines += bloque("Comedy Central")
        lines += bloque("Comedy Central HD")
        result = ap.agrupar_familias_por_categoria(lines)
        names = [line.rsplit(",", 1)[-1] for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names, [
            "Los Simpson Latino",
            "Los Simpson Latino HD",
            "Telemundo Internacional",
            "Telemundo 51",
            "El Chavo TV",
            "Chespirito TV",
            "Comedy Central",
            "Comedy Central HD",
        ])

    def test_intentionally_sorted_categories_keep_the_current_order(self):
        original = ["#EXTM3U"]
        original += bloque("Naruto", categoria="Anime")
        original += bloque("Dragon Ball Z", categoria="Anime")
        original += bloque("Retro TV", categoria="Entretenimiento")
        original += bloque("Los Simpson Latino", categoria="Entretenimiento")

        current = ["#EXTM3U"]
        current += bloque("Dragon Ball Z", categoria="Anime")
        current += bloque("Dragon Ball Super", categoria="Anime")
        current += bloque("Naruto", categoria="Anime")
        current += bloque("Los Simpson Latino", categoria="Entretenimiento")
        current += bloque("Los Simpson Latino [Opción 2]", categoria="Entretenimiento")
        current += bloque("Retro TV", categoria="Entretenimiento")

        result = ap.agrupar_familias_por_categoria(current, original)
        names = [line.rsplit(",", 1)[-1] for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names, [
            "Dragon Ball Z", "Dragon Ball Super", "Naruto",
            "Los Simpson Latino", "Los Simpson Latino [Opción 2]", "Retro TV",
        ])

    def test_new_family_variant_is_inserted_after_existing_family(self):
        original = ["#EXTM3U"]
        original += bloque("CityTV SD", categoria="Series")
        original += bloque("DHE HD", categoria="Series")
        original += bloque("Caracol Internacional SD", categoria="Series")

        current = ["#EXTM3U"]
        current += bloque("Caracol HD2", categoria="Series")
        current += bloque("CityTV SD", categoria="Series")
        current += bloque("DHE HD", categoria="Series")
        current += bloque("Caracol Internacional SD", categoria="Series")

        result = ap.agrupar_familias_por_categoria(current, original)
        names = [line.rsplit(",", 1)[-1] for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names, [
            "CityTV SD",
            "DHE HD",
            "Caracol Internacional SD",
            "Caracol HD2",
        ])

    def test_new_option_is_inserted_after_existing_base(self):
        original = ["#EXTM3U"]
        original += bloque("Caracol Internacional SD", categoria="Series")
        original += bloque("CityTV SD", categoria="Series")

        current = ["#EXTM3U"]
        current += bloque("Caracol Internacional SD [Opción 2]", categoria="Series")
        current += bloque("CityTV SD", categoria="Series")
        current += bloque("Caracol Internacional SD", categoria="Series")

        result = ap.agrupar_familias_por_categoria(current, original)
        names = [line.rsplit(",", 1)[-1] for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names, [
            "Caracol Internacional SD",
            "Caracol Internacional SD [Opción 2]",
            "CityTV SD",
        ])

    def test_infantile_franchises_are_grouped_and_keep_first_family_position(self):
        cat = "Infantiles"
        current = ["#EXTM3U"]
        current += bloque("Rugrats Crecidos", categoria=cat)
        current += bloque("Bob Esponja", categoria=cat)
        current += bloque("Los Padrinos Mágicos", categoria=cat)
        current += bloque("Canal Infantil", categoria=cat)
        current += bloque("Rugrats", categoria=cat)
        current += bloque("Bob Esponja Pantalones Cuadrados", categoria=cat)
        current += bloque("Los Padrinos Mágicos [Opción 2]", categoria=cat)
        current += bloque("Rugrats", categoria=cat)

        self.assertEqual(
            ap.clave_familia_canal("Rugrats"),
            ap.clave_familia_canal("Rugrats Crecidos"),
        )
        result = ap.agrupar_familias_por_categoria(current, current)
        names = [line.rsplit(",", 1)[-1] for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names, [
            "Rugrats",
            "Rugrats",
            "Rugrats Crecidos",
            "Bob Esponja",
            "Bob Esponja Pantalones Cuadrados",
            "Los Padrinos Mágicos",
            "Los Padrinos Mágicos [Opción 2]",
            "Canal Infantil",
        ])

    def test_rugrats_crecidos_existing_order_is_preserved_when_base_is_inserted_before(self):
        cat = "Infantiles"
        current = ["#EXTM3U"]
        # Estas dos señales ya estaban ordenadas así; la agrupación no debe
        # invertirlas ni cambiar su orden relativo.
        current += bloque("Rugrats Crecidos - Señal 1", categoria=cat)
        current += bloque("Rugrats Crecidos - Señal 2", categoria=cat)
        # La serie original se incorpora antes del bloque ya existente.
        current += bloque("Rugrats - Señal 1", categoria=cat)
        current += bloque("Rugrats - Señal 2", categoria=cat)

        result = ap.agrupar_familias_por_categoria(current, current)
        names = [line.rsplit(",", 1)[-1] for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names, [
            "Rugrats - Señal 1",
            "Rugrats - Señal 2",
            "Rugrats Crecidos - Señal 1",
            "Rugrats Crecidos - Señal 2",
        ])

    def test_paw_patrol_aliases_are_kept_in_one_infantile_family(self):
        cat = "Infantiles"
        lines = ["#EXTM3U"]
        lines += bloque("PAW Patrol Patrulla de Cachorros", categoria=cat)
        lines += bloque("Patrulla Canina", categoria=cat)
        lines += bloque("Otro canal", categoria=cat)
        result = ap.agrupar_familias_por_categoria(lines)
        names = [line.rsplit(",", 1)[-1] for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names, [
            "PAW Patrol Patrulla de Cachorros",
            "Patrulla Canina",
            "Otro canal",
        ])

    def test_generic_channel_prefixes_do_not_merge_unrelated_services(self):
        lines = ["#EXTM3U"]
        lines += bloque("Canal Onza TV")
        lines += bloque("Canal Teleclásica México")
        lines += bloque("Canal Onza TV HD")
        result = ap.agrupar_familias_por_categoria(lines)
        names = [line.rsplit(",", 1)[-1] for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names, [
            "Canal Onza TV", "Canal Onza TV HD", "Canal Teleclásica México",
        ])

    def test_anime_franchises_are_grouped(self):
        lines = ["#EXTM3U"]
        lines += bloque("Naruto", categoria="Anime")
        lines += bloque("Dragon Ball Z", categoria="Anime")
        lines += bloque("Naruto Shippuden", categoria="Anime")
        lines += bloque("Dragon Ball Super", categoria="Anime")
        result = ap.agrupar_familias_por_categoria(lines)
        names = [line.rsplit(",", 1)[-1] for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names, [
            "Naruto", "Naruto Shippuden", "Dragon Ball Z", "Dragon Ball Super",
        ])

    def test_anime_saga_order_places_boruto_before_naruto_movies(self):
        lines = ["#EXTM3U"]
        lines += bloque("Naruto (Peliculas)", categoria="Anime")
        lines += bloque("Boruto: Naruto Next Generations", categoria="Anime")
        lines += bloque("Naruto Shippuden", categoria="Anime")
        lines += bloque("Naruto", categoria="Anime")
        lines += bloque("Dragon Ball GT", categoria="Anime")
        lines += bloque("Dragon Ball Z", categoria="Anime")
        lines += bloque("Dragon Ball Super", categoria="Anime")
        result = ap.ordenar_anime_alfabeticamente(lines)
        names = [line.rsplit(",", 1)[-1] for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names, [
            "Dragon Ball Z",
            "Dragon Ball Super",
            "Dragon Ball GT",
            "Naruto",
            "Naruto Shippuden",
            "Boruto: Naruto Next Generations",
            "Naruto (Peliculas)",
        ])

    def test_final_alternative_grouping_renumbers_in_playlist_order(self):
        def pitufos(nombre, numero):
            return [
                f'#EXTINF:-1 tvg-id="pluto.pitufos" tvg-name="Los Pitufos" group-title="Infantiles",{nombre}',
                f"https://example.com/pitufos-{numero}.m3u8",
            ]
        lines = ["#EXTM3U"]
        lines += pitufos("Los Pitufos", 1)
        lines += pitufos("Los Pitufos (OPCIÓN 3)", 3)
        lines += pitufos("Los Pitufos [Opción 2]", 2)
        result = ap.agrupar_alternativas_por_identidad(lines)
        entries = [line for line in result if line.startswith("#EXTINF")]
        names = [line.rsplit(",", 1)[-1] for line in entries]
        self.assertEqual(names, [
            "Los Pitufos",
            "Los Pitufos [Opción 2]",
            "Los Pitufos [Opción 3]",
        ])
        self.assertEqual(sum(1 for line in result if line.endswith(".m3u8")), 3)

    def test_cnn_services_remain_separate_families(self):
        lines = ["#EXTM3U"]
        lines += bloque("CNN Chile")
        lines += bloque("CNN en Español")
        lines += bloque("CNN Headlines International")
        lines += bloque("CNN Chile HD")
        result = ap.agrupar_familias_por_categoria(lines)
        names = [line.rsplit(",", 1)[-1] for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names, [
            "CNN Chile", "CNN Chile HD", "CNN en Español",
            "CNN Headlines International",
        ])

    def test_chavo_and_chespirito_are_distinct_families(self):
        lines = ["#EXTM3U"]
        lines += bloque("El Chavo TV")
        lines += bloque("Los Simpson Latino")
        lines += bloque("Chespirito TV")
        result = ap.agrupar_familias_por_categoria(lines)
        names = [line.rsplit(",", 1)[-1] for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names, ["El Chavo TV", "Los Simpson Latino", "Chespirito TV"])

    def test_tve_and_comedy_central_brand_variants_group(self):
        lines = ["#EXTM3U"]
        lines += bloque("TVE Internacional America")
        lines += bloque("Comedy Central")
        lines += bloque("TVE Internacional America HD")
        lines += bloque("Comedy Central en español")
        result = ap.agrupar_familias_por_categoria(lines)
        names = [line.rsplit(",", 1)[-1] for line in result if line.startswith("#EXTINF")]
        self.assertEqual(names, [
            "TVE Internacional America", "TVE Internacional America HD",
            "Comedy Central", "Comedy Central en español",
        ])

    def test_unnamed_channels_are_not_collapsed_together(self):
        lines = ["#EXTM3U",
                 '#EXTINF:-1 group-title="Test",',
                 "https://example.com/one.m3u8",
                 '#EXTINF:-1 group-title="Test",',
                 "https://example.com/two.m3u8"]
        result = ap.agrupar_familias_por_categoria(lines)
        self.assertEqual(sum(line.startswith("#EXTINF") for line in result), 2)

    def test_logo_authorization_whitelist_contains_the_nine_existing_names_and_robot_wars(self):
        self.assertEqual(len(ap.NOMBRES_LOGOS_AUTORIZADOS_PRINCIPAL), 10)
        self.assertIn("Robot Wars by MECH+", ap.NOMBRES_LOGOS_AUTORIZADOS_PRINCIPAL)
        self.assertNotIn("Radio Rancagua FM (720p)", ap.NOMBRES_LOGOS_AUTORIZADOS_PRINCIPAL)
        self.assertNotIn("Radio Ritmo FM", ap.NOMBRES_LOGOS_AUTORIZADOS_PRINCIPAL)

    def test_logo_restoration_preserves_non_authorized_original_logos(self):
        reference = [
            '#EXTINF:-1 tvg-name="Canal Permitido" tvg-logo="https://logos.example/permitido.png" group-title="Test",Canal Permitido',
            "https://streams.example/permitido.m3u8",
            '#EXTINF:-1 tvg-name="Canal Bloqueado" tvg-logo="https://logos.example/bloqueado.png" group-title="Test",Canal Bloqueado',
            "https://streams.example/bloqueado.m3u8",
        ]
        current = [
            "#EXTM3U",
            '#EXTINF:-1 tvg-name="Canal Permitido" group-title="Test",Canal Permitido',
            "https://streams.example/permitido.m3u8",
            '#EXTINF:-1 tvg-name="Canal Bloqueado" group-title="Test",Canal Bloqueado',
            "https://streams.example/bloqueado.m3u8",
        ]
        result, _ = ap.restaurar_logos_historicos(
            current,
            reference,
            nombres_autorizados={"Canal Permitido"},
            logos_bloqueados_por_identidad=ap.extraer_logos_bloqueados_por_identidad(reference),
        )
        permitido = next(x for x in result if x.startswith("#EXTINF") and "Canal Permitido" in x)
        bloqueado = next(x for x in result if x.startswith("#EXTINF") and "Canal Bloqueado" in x)
        self.assertIn('tvg-logo="https://logos.example/permitido.png"', permitido)
        self.assertIn('tvg-logo="https://logos.example/bloqueado.png"', bloqueado)

    def test_non_authorized_logo_survives_category_move_without_valid_tvg_id(self):
        reference = [
            '#EXTINF:-1 channelId="-1" tvg-name="Chinola TV (Rep. Dominicana)" tvg-logo="https://logos.example/chinola-original.png" group-title="Infantiles",Chinola TV (Rep. Dominicana)',
            "https://old.example/chinola.m3u8",
        ]
        current = [
            "#EXTM3U",
            '#EXTINF:-1 channelId="-1" tvg-name="Chinola TV (Rep. Dominicana)" tvg-logo="https://logos.example/wrong.png" group-title="Rep. Dominicana",Chinola TV (Rep. Dominicana)',
            "https://new.example/chinola.m3u8",
        ]
        result, stats = ap.restaurar_logos_historicos(
            current,
            reference,
            nombres_autorizados={"Canal Permitido"},
            logos_bloqueados_por_identidad=ap.extraer_logos_bloqueados_por_identidad(reference),
        )
        entry = next(x for x in result if x.startswith("#EXTINF"))
        self.assertIn('tvg-logo="https://logos.example/chinola-original.png"', entry)
        self.assertNotIn("wrong.png", entry)
        self.assertEqual(stats["protegidos"], 1)

    def test_name_only_logo_protection_refuses_ambiguous_logos(self):
        reference = [
            '#EXTINF:-1 tvg-logo="https://logos.example/a.png" group-title="Pais A",Canal Compartido',
            "https://a.example/live.m3u8",
            '#EXTINF:-1 tvg-logo="https://logos.example/b.png" group-title="Pais B",Canal Compartido',
            "https://b.example/live.m3u8",
        ]
        blocked = ap.extraer_logos_bloqueados_por_identidad(reference)
        self.assertNotIn("canalcompartido", blocked.get("nombre", {}))

    def test_non_authorized_logo_survives_stream_url_rotation_by_tvg_id(self):
        reference = [
            '#EXTINF:-1 tvg-id="babyfirst.us" tvg-name="BabyFirst SD" tvg-logo="https://images.pluto.tv/babyfirst.png" group-title="Infantiles",BabyFirst SD',
            "https://old.example/babyfirst.m3u8",
        ]
        current = [
            "#EXTM3U",
            '#EXTINF:-1 tvg-id="babyfirst.us" tvg-name="BabyFirst SD" tvg-logo="https://1000logos.net/babyfirst.png" group-title="Infantiles",BabyFirst SD',
            "https://new.example/babyfirst.m3u8",
        ]
        result, stats = ap.restaurar_logos_historicos(
            current,
            reference,
            nombres_autorizados={"Canal Permitido"},
            logos_bloqueados_por_identidad=ap.extraer_logos_bloqueados_por_identidad(reference),
        )
        entry = next(x for x in result if x.startswith("#EXTINF"))
        self.assertIn('tvg-logo="https://images.pluto.tv/babyfirst.png"', entry)
        self.assertNotIn("1000logos.net", entry)
        self.assertEqual(stats["protegidos"], 1)

    def test_authorized_logo_override_updates_both_logo_attributes(self):
        current = [
            "#EXTM3U",
            '#EXTINF:-1 tvg-name="TL+ (El Salvador)" tvg-logo="https://old.example/expired.png" logo="https://old.example/expired.png" group-title="Anime",TL+ (El Salvador)',
            "https://streams.example/tlplus.m3u8",
        ]
        correct = "https://kift.live/media/avatars/27ffc836-28d5-457b-9ebe-f65b0c2f5fb9/091fff8e-0e9e-46f9-b5ff-50cf24ce481b.png"
        result, _ = ap.restaurar_logos_historicos(
            current,
            [],
            nombres_autorizados={"TL+ (El Salvador)"},
            logos_autorizados_por_nombre={"TL+ (El Salvador)": correct},
        )
        entry = next(x for x in result if x.startswith("#EXTINF"))
        self.assertEqual(entry.count(correct), 2)
        self.assertNotIn("old.example", entry)

    def test_category_order_is_preserved(self):
        lines = ["#EXTM3U"]
        lines += bloque("Canal A", categoria="Primera")
        lines += bloque("Canal B", categoria="Primera")
        lines += bloque("Canal A HD", categoria="Primera")
        lines += bloque("Canal C", categoria="Segunda")
        result = ap.agrupar_familias_por_categoria(lines)
        cats = []
        for line in result:
            if line.startswith("#EXTINF"):
                cats.append(ap.normalizar(ap.extraer_categoria(line)))
        self.assertEqual(cats, ["primera", "primera", "primera", "segunda"])


    def test_competencia_uses_fixed_editorial_order_and_preserves_urls(self):
        lines = ["#EXTM3U"]
        sequence = [
            ("MasterChef México", "https://example.com/masterchef"),
            ("Dog el cazarrecompensas", "https://example.com/dog"),
            ("Monster Jam", "https://example.com/monster"),
            ("Robot Wars by MECH+", "https://example.com/robot"),
            ("Fear Factor", "https://example.com/fear"),
            ("American Ninja Warrior", "https://example.com/ninja"),
            ("Pluto TV Competencias", "https://example.com/pluto"),
            ("Wipe Out", "https://example.com/wipe"),
            ("Survivor México", "https://example.com/survivor"),
            ("Desafío Super Humanos", "https://example.com/desafio"),
            ("American Gladiators", "https://example.com/gladiators"),
            ("Shark Tank México", "https://example.com/shark"),
            ("Minuto Para Ganar", "https://example.com/minuto"),
            ("Escape Perfecto", "https://example.com/escape"),
            ("Monster Jam", "https://example.com/monster2"),
            ("WWE NXT", "https://example.com/nxt"),
            ("Hell's Kitchen", "https://example.com/hell"),
        ]
        for name, url in sequence:
            lines.extend([
                f'#EXTINF:-1 tvg-name="{name}" group-title="Competencia",{name}',
                url,
            ])
        result = ap.ordenar_competencia_editorial(lines)
        names = [
            line.rsplit(",", 1)[-1]
            for line in result
            if line.startswith("#EXTINF") and 'group-title="Competencia"' in line
        ]
        self.assertEqual(names, [
            "American Ninja Warrior",
            "Robot Wars by MECH+",
            "Fear Factor",
            "Pluto TV Competencias",
            "Wipe Out",
            "Survivor México",
            "Desafío Super Humanos",
            "American Gladiators",
            "Shark Tank México",
            "Minuto Para Ganar",
            "Escape Perfecto",
            "Monster Jam",
            "Monster Jam",
            "WWE NXT",
            "Dog el cazarrecompensas",
            "MasterChef México",
            "Hell's Kitchen",
        ])
        self.assertEqual(
            [line for line in result if line.startswith("https://example.com/")],
            [url for _, url in sorted(sequence, key=lambda item: (
                next((n for p, n in [
                    (r"american ninja warrior", 0), (r"robot wars", 1),
                    (r"fear factor", 2), (r"pluto tv\\s+competencias", 3),
                    (r"^wipe ?out", 4), (r"survivor méxico", 5),
                    (r"desafío super humanos", 6), (r"american gladiators", 7),
                    (r"shark tank méxico", 8), (r"minuto para ganar", 9),
                    (r"escape perfecto", 10), (r"monster jam", 11),
                    (r"wwe nxt", 12), (r"dog el cazarrecompensas", 13),
                    (r"masterchef", 14), (r"hells? kitchen", 15),
                ] if __import__("re").search(p, item[0].lower())), 100),
                sequence.index(item),
            ))],
        )



if __name__ == "__main__":
    unittest.main()
