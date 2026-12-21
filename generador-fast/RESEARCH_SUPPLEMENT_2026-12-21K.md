# FAST — ampliación Samsung TV Plus y fuentes de plataforma (2026-12-21)

## Samsung TV Plus: 23 canales añadidos desde lineup oficial de EE. UU.

Se incorporaron 23 entradas descriptivas de la lista oficial de Samsung TV Plus, efectiva septiembre de 2026. La fuente es el PDF de lineup de Samsung alojado en samsungtvplus.com:

- AMC en Español (3809)
- Historia (3810)
- El Señor de los Cielos (3855)
- Caso Cerrado (3860)
- Escape Perfecto (3890)
- Dramon (3894)
- Canela.TV (3900)
- Novelas Turcas (3905)
- CJ ENM K-Novela en Español (3991)
- Anime All Day (3205)
- RetroCrush (3207)
- ANIME x HIDIVE (3209)
- Naruto (3213)
- Hunter x Hunter (3215)
- JoJo's Bizarre Adventure (3216)
- Hell's Kitchen (2705)
- Wipeout Xtra (2716)
- American Ninja Warrior (2718)
- Fear Factor (2720)
- TNA Wrestling (2408)
- WWE Superstar Central (2904)
- Dog the Bounty Hunter (1966)
- Mystery Science Theater 3000 (2689)

Todos se guardan con país US, `catalog_status=catalog_only`, `playback_sources=[]` y nota explícita: lineup estadounidense confirmado, Chile/feed externo no confirmados. No exportar a M3U.

Fuente primaria: https://www.samsungtvplus.com/assets/STVP_Channel-List.pdf

## LG Channels: escala y territorio

LG informó el 14-07-2026 que LG Channels superó 5.000 canales a nivel global y opera en 37 países. En Latinoamérica indicó seis mercados: Brasil, México, Colombia, Chile, Perú y Argentina. Esto confirma que Chile es un mercado de la plataforma, pero no demuestra que todos los canales de otros territorios estén presentes en Chile ni que haya HLS público.

Fuente primaria: https://www.lg.com/us/newsroom/media-entertainment/lg-channels-surpasses-5000-channels-globally-as-poland-launch-brings-service-to-37-countries

## Xumo Enterprise: oportunidad B2B, no feed público

Xumo declara más de 2.000 canales programados en su CMS y más de 30 endpoints de distribución. Esto la convierte en una fuente prioritaria para identificar titulares y acuerdos de distribución; no es una API pública para extraer manifiestos. La vía válida es acuerdo de distribución o entrega autorizada del titular.

Fuente primaria: https://www.xumo.com/enterprise

## Samsung TV Plus: contexto regional

En entrevista publicada el 30-09-2026, la dirección regional de Samsung TV Plus indicó que el servicio operaba en Latinoamérica en Brasil y México, y que la expansión a otros países se evaluaba para el año siguiente. Por tanto, el lineup estadounidense del PDF no debe tratarse como lineup chileno. Mantener los 23 registros etiquetados US.

Fuente secundaria de entrevista: https://tavilatam.com/latinoamerica-samsung-tv-plus-la-siguiente-etapa-del-fast-es-menos-foco-en-volumen-y-mas-en-relevancia-curaduria-y-en-construir-habitos-de-consumo/

## Prioridades de adquisición de feeds

1. Para canales con presencia chilena en LG Channels, investigar primero documentación de entrega oficial y socios titulares.
2. Para Samsung TV Plus, buscar primero feeds de titulares y territorios latinoamericanos; el lineup US sirve como catálogo de descubrimiento, no como autorización.
3. Para TCL Channel y Xiaomi TV+, seguir K-Pop y K-Stories ya lanzados; verificar individualmente K-Reality y K-Novelas en Español antes de cambiar su estado de planificado.
4. Para Xumo, solicitar únicamente documentación pública de partners o feeds expresamente autorizados; no extraer sesiones privadas.
5. No crear M3U de prueba con nombres/códigos de canal. Solo incluir URLs HLS HTTPS probadas, sin tokens efímeros ni DRM, con autorización registrada.

## Estado de la ampliación

- Catálogo FAST actualizado a 90 registros en total.
- 23 entradas Samsung TV Plus añadidas desde una fuente oficial.
- Ninguna de estas 23 entradas se marca como reproducible ni se incorpora a las listas M3U.
- No se modifica Pluto, las listas maestras ni sus workflows.