# FAST Generator

Módulo FAST independiente dentro del repositorio IPTV. Sigue el aislamiento de `pluto/`: configuración, catálogos, pruebas, salidas y workflow propios.

## Estado real

La base técnica y el catálogo descriptivo están creados. El catálogo contiene candidatos oficiales en estado `catalog_only`; **todavía no hay feeds de reproducción autorizados incorporados ni conectores de extracción activos**. No se deben presentar esos candidatos como fuentes operativas hasta comprobar disponibilidad en Chile, derechos de acceso y reproducción HLS.

## Límites de seguridad

- No modifica Pluto TV, el generador existente ni las listas maestras.
- No extrae streams de aplicaciones, sesiones privadas, cookies ni tokens personales.
- No elude DRM, geobloqueos, autenticación, paywalls ni controles de acceso.
- Solo admite manifiestos HLS HTTPS directos y logos HTTPS.
- Nunca reemplaza listas existentes con una salida vacía.
- Las comprobaciones de red son opcionales y se ejecutan bajo demanda; no se realizan sondeos masivos de plataformas.

## Proveedores investigados

El inventario descriptivo maestro contiene **353 registros de 21 proveedores** (recuento verificado el 21-12-2026 directamente contra `catalogs/catalog.json`). Samsung TV Plus representa 205 registros en el catálogo; el desglose territorial debe consultarse en los archivos de lineup de cada mercado y no extrapolarse a Chile. LG Channels suma 24 registros: incluye lineups estadounidenses, canales regionales latinoamericanos (CINDIE TV, KBS WORLD y CazéTV) y tres incorporaciones documentadas por LG en 2026 (@K-MUSIC, NEW KFOOD y World Pup). Los tres últimos quedan como `catalog_only` hasta confirmar territorio y estado de lanzamiento; no se les asignan feeds. Shout! TV aporta 11 registros. Todos los registros sin feed HLS autorizado permanecen fuera de las M3U; los países de cada lineup se conservan separados y no se extrapolan a Chile. Se probó con éxito un candidato HLS oficial de RTVC Colombia (manifiesto, variante y segmento), pero los términos consultados no conceden permiso explícito de redistribución, por lo que sigue en `candidate` y no se exporta.

Consulta [RESEARCH.md](RESEARCH.md) y los suplementos fechados, especialmente [suplemento S](RESEARCH_SUPPLEMENT_2026-12-21S.md), para el resultado de la primera prueba HLS original. En resumen:
- Samsung TV Plus: Samsung Chile confirma disponibilidad del servicio en televisores compatibles; no se encontró un feed público oficial de reproducción para exportar a M3U.
- Plex: Plex indica que su Live TV gratuito está disponible en la mayoría de países, incluido Chile según la documentación regional; no publica un endpoint abierto y estable de streams directos para M3U.
- LG Channels: LG confirma disponibilidad en Chile; falta verificar un catálogo público de reproducción exportable.
- Roku, Xumo, Vizio, TCL, Whale TV+, STIRR y Tubi: no habilitar hasta confirmar territorio y fuente legal de reproducción.


### Distribución SOMOS FAST

La página oficial de SOMOS FAST identifica un ecosistema de distribución que incluye The Roku Channel, Sling, Plex, Fawesome, FlixLatino, Runtime, Zonefy, LG Channels, KlowdTV, rlaxx TV, wisp.tv, Streamix, FreeCast, Orka TV, Fubo, BeondTV y Zito Media. Esta relación no demuestra que cada canal esté disponible en cada plataforma. Cine en Español y Cine de Horror tienen disponibilidad confirmada en The Roku Channel para Chile y otros mercados latinoamericanos; sus feeds externos siguen sin verificarse ni contar con autorización general de redistribución. Detalle en [suplemento U](RESEARCH_SUPPLEMENT_2026-12-21U.md).


### AMC Networks International — tres canales FAST activos

La entrevista de PRODU a John Huff, publicada el 7 de noviembre de 2025, identifica expresamente como activos a **The Walking Dead by AMC**, **Plato del Día** y **Dulce by elGourmet**. Los tres están registrados en el catálogo como `catalog_only`: la confirmación de que existen y están activos no acredita disponibilidad en Chile, un manifiesto HLS público ni permiso de redistribución. Fuente: [entrevista a AMCNI-LA en PRODU](https://www.produ.com/television/noticias/john-huff-de-amcni-el-upfront-2026-celebra-nuestra-evolucion-como-ecosistema-de-contenidos-locales-y-multipantalla/).

### Samsung TV Plus — directorio oficial Brasil actualizado

Se cotejó el catálogo con el directorio público oficial de Samsung Brasil y se añadieron **12 canales que faltaban**: PlayTV, SportyNet, Desimpedidos, FIFA+, Barça 24H, Red Bull TV, Woohoo Surf, FUEL TV, Tennis TV, UFC, People Are Awesome y World Poker Tour em Português. Se registraron únicamente para Brasil y como `catalog_only`; la presencia en el directorio no proporciona un feed HLS exportable ni permiso de redistribución. [Investigación](RESEARCH_SUPPLEMENT_2026-12-21AB.md).

### Samsung TV Plus — deportes en Brasil

Samsung publicó una selección de 20 canales deportivos con cobertura de fútbol, automovilismo, surf, básquetbol y deportes de combate. Se añadieron nueve entradas de canales/destinos identificados en el comunicado: **CazéTV, GOAT, GE TV, N Sports, Xsports, Acelerados, GPTV, RACER Brasil y SFT Combat**. CazéTV ya existía bajo LG Channels y se registró por separado para Samsung. Todas las entradas están limitadas a Brasil y permanecen `catalog_only`, sin feed HLS autorizado. [Investigación](RESEARCH_SUPPLEMENT_2026-12-21AA.md).

### Samsung TV Plus — lineup brasileño adicional

La selección editorial oficial de Samsung Brasil de noviembre de 2026 incluye canales locales de realities, series, cocina, cultura, educación, religión y música. Tras comparar los nombres con el catálogo existente, se agregaron **cinco registros nuevos**: PORTA TV, Receitas Fast, Sabor&Arte 2, Tastemade y Tastemade Casa. Los demás títulos mencionados ya estaban representados en el catálogo y no se duplicaron. Todos permanecen limitados a Brasil y `catalog_only`; no se encontró un feed HLS autorizado. [Investigación](RESEARCH_SUPPLEMENT_2026-12-21Z.md).

### Samsung TV Plus — nueve canales de cultura pop y creators en Brasil

Se incorporaron nueve entradas documentadas por Samsung Brasil: **Omelete TV, Manual do Mundo, Podpah, TV Flow, Letterman TV, Canal Like!, DiaTV, LinkTV y Caras TV**. Todas quedan limitadas a Brasil y portugués según el comunicado oficial; no se extrapola su disponibilidad a Chile. Permanecen en `catalog_only` porque Samsung no publica un HLS autorizado para redistribución. [Investigación oficial Samsung](https://news.samsung.com/br/10-canais-de-cultura-pop-creators-e-entretenimento-para-assistir-de-graca-na-sua-tv-samsung).

### Samsung TV Plus — Mark Rober TV en Brasil y México

Samsung confirmó el lanzamiento de **Mark Rober TV** en Brasil y México, con programación doblada 24/7 sobre ciencia e ingeniería. Se añadió un registro al catálogo con esos dos países; no se extrapoló su disponibilidad a Chile ni se incorporó un feed de reproducción. Permanece `catalog_only`. [Investigación](RESEARCH_SUPPLEMENT_2026-12-21X.md).

### CINDIE TV — disponibilidad confirmada en Chile

LG confirmó CINDIE TV en LG Channels para Chile, México, Argentina, Colombia, Perú y Brasil. El registro ya existía y se conservó sin duplicarlo. CINDIE anunció además una alianza de distribución con Ole Distribution para su servicio en Latinoamérica; ese acuerdo no prueba que el feed FAST esté disponible para redistribución externa. CINDIE TV permanece `catalog_only` hasta obtener HLS y autorización. [Investigación y fuentes](RESEARCH_SUPPLEMENT_2026-12-21W.md).

### Olympusat / OTTera — catálogo FAST latinoamericano

Se añadieron 13 canales anunciados oficialmente por Olympusat y OTTera: FreeTV Live, FreeTV Drama, FreeTV Sureño, FreeTV Horror, FreeTV Familia, FreeTV Banda, FreeTV Acción, FreeTV Estelar, FreeTV Clásico, FreeTV Asia, FreeTV Saber Más, FreeTV Hits y Popcorn Central. La fuente menciona distribución mediante plataformas como LG, MVS Hub y DirecTV, pero no publica una matriz de disponibilidad por país ni feeds HLS abiertos. Todos permanecen en `catalog_only`; Popcorn Central se mantiene como lanzamiento histórico anunciado sin confirmación actual. [Detalle de investigación](RESEARCH_SUPPLEMENT_2026-12-21V.md).

## Ruta de obtención de señales originales

Consulta [ACQUISITION.md](ACQUISITION.md) para el mapa de vías originales, partners certificados y procedimiento de adquisición. El generador ahora incluye `--probe-playback`, que además de validar el manifiesto sigue una variante HLS y descarga un segmento de muestra; esto no sustituye la autorización de redistribución.

FAST separa catálogo descriptivo, fuente de reproducción del titular/distribuidor y playlist M3U. La vía prioritaria es el feed oficial de la plataforma o del titular/distribuidor que origina la señal. Plex documenta un catálogo FAST con una página pública de reproducción, no un manifiesto HLS directo. Roku documenta cómo un socio entrega su feed y stream lineal a Roku; esa especificación no permite descargar el catálogo interno de Roku. Xumo Enterprise ofrece agregación y distribución a socios mediante una relación comercial.

La base maestra es `catalogs/catalog.json` e incluye canales candidatos identificados en fuentes oficiales/comerciales (AMC, CJ ENM, REMOW, ZAZ Gamers y Condista, entre otros). Estos registros son metadatos de descubrimiento: permanecen en `catalog_only`, con países y `playback_sources` vacíos cuando no existe evidencia suficiente. Cada HLS incorporado conserva procedencia, estado y autorización. `python generador-fast/src/catalog_export.py` proyecta al generador exclusivamente fuentes HTTPS HLS con `status=verified` y autorización `public_official`, `partner_authorized` o `redistribution_permitted`. Los candidatos, enlaces desconocidos, tokens/sesiones y señales DRM quedan fuera. La proyección se reconstruye desde la base maestra para que una señal retirada deje de ser candidata al siguiente ciclo.

## Formato de catálogo

Cada plataforma puede tener `generador-fast/sources/<id>/channels.json`:

```json
[
  {
    "name": "Nombre del canal",
    "url": "https://cdn.example/live/master.m3u8",
    "logo": "https://cdn.example/logo.png",
    "group_title": "FAST | Películas",
    "language": "spa",
    "region": "CL",
    "tvg_id": "identificador.opcional",
    "status": "verified",
    "authorization": "public_official",
    "source_url": "https://titular.example/fuente-oficial"
  }
]
```

No se agregan URLs de ejemplo al catálogo real. Las entradas deben proceder de una fuente autorizada, pública y reproducible.

## Uso

```bash
python generador-fast/src/generator.py --check
python generador-fast/src/generator.py --probe
python -m unittest discover -s generador-fast/tests -v
```

- `--check`: valida configuración y catálogos sin escribir.
- `--probe`: además solicita cada manifiesto HLS y comprueba que responde como playlist. No se ejecuta en GitHub Actions por defecto.
- Sin canales válidos, conserva las listas existentes.
- Tras una generación no vacía, reconcilia las carpetas `by-provider`, `by-country` y `by-region` y elimina solo archivos `.m3u` generados que ya no correspondan a salidas vigentes; conserva otros tipos de archivo.

## Organización de las listas generadas

Cuando existan señales HLS verificadas y autorizadas, el generador crea:
- `output/by-provider/<proveedor>.m3u`: una lista independiente por plataforma/proveedor.
- `output/by-country/<CC>.m3u`: una lista por país (ISO 3166-1 alpha-2).
- `output/by-region/<REGION>.m3u`: listas por región declarada (por ejemplo, LATAM).
- `output/fast_all.m3u`: lista global con todos los canales y sin repetir URLs idénticas.
- `output/fast_report.json`: resumen de generación.

Por compatibilidad conserva además `output/<proveedor>.m3u`. Las URLs alternativas diferentes se mantienen; una URL exactamente repetida se descarta en la lista global. Los canales sin país/región confirmados permanecen en el catálogo, pero no se asignan artificialmente a una lista territorial.

GitHub Actions genera las listas y conserva los M3U como artefacto descargable durante 7 días cuando hay canales válidos. El workflow incluye también los M3U de subcarpetas.


## Catálogos separados por plataforma y país

La base maestra no es el único catálogo visible. El workflow construye automáticamente una partición descriptiva, sin mezclar plataformas ni territorios:

- `catalogs/platforms/index.json`: índice global de plataformas y países presentes en los metadatos.
- `catalogs/platforms/by-platform/<proveedor>.json`: catálogo completo independiente de cada plataforma/proveedor.
- `catalogs/platforms/by-country/<CC>.json`: catálogo de canales asociados explícitamente a cada país.
- Cada registro conserva nombre, proveedor, identificador, idiomas, géneros, países, socios de distribución, página/fuente oficial, estado y playback_sources.

Estas particiones son catálogos de descubrimiento, no M3U reproducibles. Las M3U por plataforma y país se generan aparte desde feeds HLS verificados y autorizados. Así se conserva la estructura acordada: plataforma → catálogo → países, además del inventario global. No se asigna Chile ni otro país cuando la fuente no lo confirma.

## Inventario ALL y listas separadas por plataforma

El workflow también publica un inventario completo de todos los canales encontrados, incluidos los que todavía son solo catálogo y no tienen señal reproducible:

- output/catalogos/ALL.json y ALL.csv: inventario global.
- output/catalogos/PLATAFORMAS/PLEX.json y PLEX.csv: únicamente registros de Plex.
- output/catalogos/PLATAFORMAS/SAMSUNG.json y SAMSUNG.csv: únicamente registros de Samsung TV Plus.
- Se genera la misma separación para cada uno de los demás proveedores.

Los CSV se pueden abrir directamente en Excel. Los JSON conservan metadatos y fuentes. No son listas M3U: los canales sin enlace HLS autorizado se incluyen en el inventario, pero no se les inventa una URL. Las M3U reproducibles siguen incluyendo exclusivamente señales verificadas y autorizadas.


Las M3U de `output/catalogos/` son índices de navegación del catálogo y apuntan a páginas oficiales; no son listas de reproducción de streams HLS. La separación por plataforma usa los socios de distribución declarados en cada registro (por ejemplo, Plex y Samsung TV Plus), además del proveedor de origen. No se deben confundir con las M3U de reproducción autorizada.
