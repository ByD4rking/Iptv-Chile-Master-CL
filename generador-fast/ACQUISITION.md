# FAST — estrategia de adquisición de catálogos y señales originales

Este documento define cómo obtener canales y reproducción desde la fuente original. Pertenece exclusivamente a `generador-fast/`.

## Hallazgo técnico principal

No existe un único feed público universal que entregue todos los canales de Samsung TV Plus, Plex, Roku, LG Channels, Xumo, Tubi y demás plataformas junto con sus manifiestos HLS. Las plataformas agregan contenido de múltiples titulares y distribuidores; su guía de canales no equivale a un feed de reproducción exportable.

Por eso FAST tendrá dos rutas paralelas:

1. **Catálogo de plataforma:** obtener IDs, nombres, logos, géneros y territorios desde documentación, feeds oficiales o exportaciones de partner.
2. **Señal original:** obtener el HLS directamente del titular del canal o del distribuidor autorizado, con evidencia de permiso para su reproducción/redistribución.

Solo cuando ambas capas estén vinculadas y la señal sea estable se activa la entrada M3U.

## Vías originales identificadas

| Vía | Qué entrega | Condición / límite | Estado FAST |
|---|---|---|---|
| Plex FAST Catalog | Catálogo JSON, IDs, territorios, géneros, logos y URL pública de reproducción | La especificación describe una página pública que conduce a playback; no expone un HLS directo. Exportaciones compartidas mediante acceso/API Key de partner | Importador de metadatos existente; reproducción no exportable desde ese catálogo |
| Roku The Roku Channel OVP | Especificación para que el titular/partner entregue catálogo, EPG y señal lineal | Participación limitada a partners seleccionados. Los partners lineales deben usar un Linear Certified Partner | Vía de partner, no API pública de extracción |
| Xumo Enterprise | Agregación, CMS y distribución de canales FAST para socios | Acceso comercial/partner. Xumo declara más de 2.000 canales y más de 30 endpoints de distribución | Contacto de partner; sin feed público de extracción identificado |
| Wurl Global FAST Pass | Origina o restream canales, agenda programación y distribuye a más de 70 plataformas; gestiona transcodificación, EPG, marcadores publicitarios y subtítulos | Servicio comercial para titulares/distribuidores. Wurl aclara que no negocia el acuerdo de carriage: el titular debe cerrar el trato con cada plataforma | Vía B2B de distribución y operación; no catálogo público para extraer canales ajenos |
| Zype Playout → Samsung TV Plus | Entrega un canal lineal HLS y su guía de programación a Samsung TV Plus; soporta programación 24/7 y marcadores SCTE-35/SSAI | Servicio de playout/distribución para el dueño del canal; no es un endpoint para descargar HLS de canales ya presentes en Samsung | Vía de entrega B2B identificada; no es fuente de feeds de terceros |
| Titular/broadcaster original | URL HLS, metadatos, EPG y condiciones del canal | Debe publicarse oficialmente o entregarse con permiso documentado; no usar sesiones privadas, DRM ni enlaces efímeros | Ruta prioritaria para construir M3U reproducibles |
| Distribuidor certificado / agregador | HLS o entrega lineal, EPG y metadatos de varios titulares | Contrato, autorización y condiciones de uso por señal/territorio | Ruta de escala si se obtiene acceso autorizado |

## Primera señal original probada: RTVC Colombia

La página oficial de Canal Institucional confirma su emisión en directo:
- Página de señal: https://www.canalinstitucional.tv/envivo
- Página informativa del titular: https://www.rtvc.gov.co/senal-en-vivo-canal-institucional-rtvc
- Endpoint HLS alojado en el dominio oficial RTVC: `https://streaming.rtvc.gov.co/TV_CanalInstitucional_live/smil:live.smil/playlist.m3u8`

La prueba automatizada aislada del 21-12-2026 descargó el manifiesto, siguió la variante y obtuvo un segmento: `manifest_variant_segment_ok`.
Workflow: https://github.com/ByD4rking/Iptv-Chile-Master-CL/actions/runs/50835570074

**Bloqueo de derechos:** los términos de RTVC identifican el contenido del sitio como propiedad de RTVC y protegido por propiedad intelectual: https://www.rtvc.gov.co/terminos-y-condiciones. No se encontró una licencia pública que autorice redistribuir la señal completa. El registro queda como `candidate`, con prueba técnica aprobada y autorización `unknown`; no se exporta a M3U hasta contar con permiso explícito.

## Socios de distribución que Roku identifica

Para sus canales lineales, Roku enumera como Linear Certified Partners: Amagi, Wurl, Frequency, OTTera, Xumo, Akta, Zype, Evrideo y Stenna. Esto es una lista de posibles vías B2B de adquisición; no significa que sus catálogos o streams sean públicos ni que FAST tenga acceso a ellos.

## Requisitos de entrega documentados por Roku (para evaluar feeds lineales)

La especificación oficial de Roku confirma que The Roku Channel está limitado a socios seleccionados. Los socios lineales deben utilizar un Linear Certified Partner (LCP) para la distribución de señal y EPG. Roku enumera Amagi, Wurl, Frequency, OTTera, Xumo, Akta, Zype, Evrideo y Stenna.

Puntos técnicos relevantes de la especificación:
- Ingest lineal a través del OVP de Roku; la especificación entrega opciones de transporte a los LCP/partners, no URLs públicas de reproducción.
- Video H.264/H.265/MPEG-2; audio AAC/MPEG/AC3/PCM, con HD 1080p como perfil preferido.
- Marcadores SCTE-35 para oportunidades de publicidad.
- Requisitos de EPG y datos de canal; la guía de EPG pide al menos 7 días de programación futura y 1 día histórico.
- Los acuerdos y la revisión de Roku son necesarios; cumplir el esquema técnico no garantiza inclusión.

Fuentes oficiales:
- OVP linear ingest: https://developer.roku.com/dev/docs/ovp-linear-ingest-spec
- EPG: https://developer.roku.com/dev/docs/epg-on-trc

## Comparación práctica de rutas de adquisición

| Proveedor | Qué puede resolver | Lo que no resuelve |
|---|---|---|
| Wurl Global FAST Pass | Originación/restream, playout, EPG, entrega y monetización a plataformas | No otorga derechos sobre canales de terceros ni reemplaza el acuerdo de carriage |
| Zype Playout | Crear y entregar un canal lineal HLS/EPG a Samsung TV Plus | No descarga los feeds de los canales que Samsung ya distribuye |
| Roku + LCP | Ingesta lineal y EPG para socios aprobados | No es una API pública de extracción de streams |
| Xumo Enterprise | Crear, agregar y distribuir canales FAST a través de endpoints de socios | Acceso comercial; no hay endpoint público general de reproducción para exportar |

## Nueva vía B2B documentada: Zype Playout

La integración oficial/comercial de Zype describe entrega de un canal lineal HLS y su guía de programación a Samsung TV Plus. Zype Playout programa la señal, genera la guía XMLTV y admite marcadores SCTE-35/SSAI.

- Integración Samsung TV+: https://www.zype.com/resources/integrations/samsung-tv-plus
- Perfil/feed de partner Samsung en Zype: https://support.zype.com/hc/en-us/articles/20403363949207-Unlocking-a-Samsung-TV-Plus-Profile-and-Generating-a-VOD-Metadata-Feed

**Interpretación correcta para FAST:** esto es una ruta para que un titular o distribuidor entregue SU canal a Samsung TV Plus. No permite obtener las URLs HLS de los canales de terceros que ya aparecen en Samsung. El feed MRSS de la guía de Zype descrito en el segundo enlace es metadata VOD, no el HLS lineal de cada canal. No debe implementarse como extractor ni poblar `playback_sources` con URLs de catálogo.

### Especificación mínima a solicitar al titular/distribuidor

- URL maestra HLS (y variantes) o endpoint de ingest aprobado.
- Requisitos de transporte, códecs, resolución, bitrate y disponibilidad.
- EPG XMLTV o formato requerido por la plataforma.
- Política de SCTE-35/SSAI y marcadores de cortes publicitarios.
- Método de autenticación de partner, expiración/rotación y rangos IP permitidos.
- Territorios, derechos de redistribución, restricciones y duración del permiso.
- Entorno de QA/staging y criterios de aceptación.

## Proceso por cada canal

1. Identificar el nombre, ID y plataforma donde aparece.
2. Identificar al titular del canal (broadcaster, estudio o propietario de la marca).
3. Localizar la página, catálogo o documentación oficial del titular.
4. Buscar una URL HLS publicada oficialmente o solicitar el feed al titular/distribuidor.
5. Registrar país, idioma, género, logo, procedencia, fecha, estado y autorización.
6. Probar técnicamente el manifiesto HLS HTTPS.
7. Verificar estabilidad y que no dependa de cookies, sesión, token personal, DRM o acceso georrestringido que no tengamos autorizado.
8. Marcar `verified` únicamente cuando la comprobación técnica y la autorización estén acreditadas.
9. Exportar a `generador-fast/sources/<provider>/channels.json` y generar M3U.

## Estados y publicación

- `catalog_only`: canal identificado, sin fuente reproducible.
- `candidate`: HLS localizado, pendiente de comprobación o autorización.
- `verified`: HLS probado y autorización documentada.
- `inactive`: fuente retirada o temporalmente no disponible; conservar historial y no publicar.

El generador debe aceptar únicamente `verified` y autorizaciones `public_official`, `partner_authorized` o `redistribution_permitted`. Una URL técnicamente accesible no prueba por sí sola el derecho de redistribución.

## Prioridades de implementación

1. Plex: automatizar importación de la exportación oficial cuando se disponga del enlace/API Key de partner; mantener separado el catálogo y el playback.
2. Roku: modelar el feed de socio y documentar el requisito de LCP; no implementar un extractor de catálogo interno.
3. Xumo: registrar la vía Enterprise y preparar importador de feed autorizado si se obtiene acceso.
4. Titulares y distribuidores: crear el registro de canales con fuentes oficiales HLS públicas o entregadas con permiso.
5. Replicar conectores únicamente cuando se conozca el esquema real del feed de cada proveedor.

## Referencias oficiales

- Plex FAST Catalog: https://catalogs-docs.plex.tv/catalog_generador-fast/
- Roku OVP Linear Ingest: https://developer.roku.com/dev/docs/ovp-linear-ingest-spec
- Xumo Enterprise: https://www.xumo.com/enterprise
- Xumo Enterprise CMS: https://www.xumo.com/enterprise/cms

## Restricción

No se extraerán enlaces de aplicaciones mediante inspección de tráfico privado, no se copiarán cookies o tokens de sesión y no se intentará eludir DRM, geobloqueos o autenticación. Si la vía original no ofrece acceso exportable, se mantiene el canal en catálogo descriptivo y se solicita acceso al titular/distribuidor.

## Fuente de descubrimiento complementaria: Broadcast Atlas

Se añade Broadcast Atlas como fuente auxiliar para localizar señales servidas desde la web del propio broadcaster:
- Directorio oficial de streams: https://broadcastatlas.com/official
- Playlist publicada: https://broadcastatlas.com/official.m3u
- EPG: https://broadcastatlas.com/guide.xml

La página declara que filtra streams gratuitos sin inicio de sesión y comprueba su disponibilidad. También aclara que la inclusión no implica licencia concedida por el broadcaster. Por tanto, esta fuente sirve para descubrimiento y contraste, no como autorización para reemitir o redistribuir.

### Candidatos chilenos para contacto/verificación

- **Suyai TV:** su página institucional describe una señal gratuita y declara que la entrega a cableoperadoras, plataformas OTT y televisiones digitales comunitarias. Es una vía razonable para solicitar el feed y las condiciones escritas de uso; no se interpreta como permiso automático para FAST.
- **TV Senado:** su sitio institucional ofrece seguimiento en vivo de sesiones y comisiones. Debe comprobarse si existe un feed lineal permanente y cuáles son las condiciones de reutilización; la disponibilidad de sesiones públicas no equivale a autorización de redistribución.
- **Fortaleza TV:** su sitio institucional confirma que opera un canal y radio propios. Se puede solicitar confirmación del feed oficial y autorización de uso.

No se incorporan estos candidatos a la exportación M3U. Se mantienen en investigación hasta tener permiso verificable y pruebas de reproducción.

## Fuente auxiliar automatizable: Alplox / json-teles

Repositorio: https://github.com/Alplox/json-teles

Se incorpora como **origen de candidatos y metadatos**, no como proveedor de señales FAST ni como autorización de redistribución.

Puntos de integración propuestos:
- Leer los JSON por país desde `countries/<iso>.json`; para Chile, `countries/cl.json`.
- Conservar nombre, ID, país, categoría, sitio oficial, tipo de señal y `last_checked`.
- Tratar las señales `m3u8` como candidatas; tratar las señales `iframe` como páginas de reproducción, nunca como HLS.
- Cruzar cada candidato con el dominio oficial del broadcaster y registrar evidencia de titularidad/permiso.
- Validar manifiesto, segmentos, estabilidad y restricciones de acceso desde un runner con conectividad.
- No promover a `verified` ni exportar a M3U por el solo hecho de estar publicado en el JSON o playlist de Alplox.

El proyecto indica que sus datos se mantienen manualmente y que las playlists se compilan con GitHub Actions. Su licencia de repositorio no licencia automáticamente los contenidos audiovisuales de los canales. La importación debe preservar procedencia y fecha de revisión, y evitar convertir redirects, iframes o enlaces efímeros en fuentes persistentes.

## Nuevas plataformas y titulares para adquisición (20-12-2026)

### Plex

La especificación FAST oficial de Plex define catálogo de canales con ID, territorios, género, imágenes y URL pública a la página de reproducción. La exportación JSON de integración requiere enlace/API Key de partner; la URL de reproducción del catálogo no equivale a HLS directo. Mantener el importador de metadatos separado del playback. Referencia: https://catalogs-docs.plex.tv/catalog_generador-fast/

Como fuente secundaria de nombres para Chile, el directorio The Channel List registra 250 canales en Plex Chile (corte 29-10-2026). Es útil para buscar a los titulares de canales en español (Azteca Internacional, Canela.TV, CombaTV, Estrella News, Novelisima, PeliMex, RCN Más, Telemundo al Día, entre otros), pero no como fuente de reproducción ni prueba oficial de disponibilidad.

### Samsung TV Plus

TAVI Latam entrevistó a la responsable regional el 30-09-2026: la operación latinoamericana enumerada es México y Brasil; México supera los 180 canales lineales. Chile no aparece como mercado operativo en esa entrevista. La expansión regional se declara como plan para 2027, no como disponibilidad actual. No existe en las fuentes consultadas un M3U/HLS público de Samsung TV Plus.

Vía: identificar titulares de canales y distribuidores con acuerdos de Samsung; solicitar feeds originales y condiciones. No intentar obtener streams desde la aplicación o el televisor.

### Xumo Enterprise / plataformas OEM

Xumo informa que distribuye más de 2.000 canales en más de 30 plataformas y alimenta ofertas FAST de Hisense, TCL, LG, Vizio, Samsung y Roku/Google TV. Es una vía B2B de distribución/agregación, no un feed público abierto. Contacto comercial solo con autorización del usuario.

### Titulares concretos: Shout! TV

Shout! TV confirma canales lineales FAST 24/7 y presencia de su contenido en Plex, Samsung TV Plus, Pluto TV, Tubi, Roku Channel, Xumo/LG Channels, TCL, Vizio, Peacock, Fubo y Local Now. Priorizar su sitio oficial para localizar canales y solicitar un feed de socio. No asumir que el contenido VOD gratuito o la disponibilidad en una plataforma permite redistribuir la señal lineal.

### Inventario adicional de plataformas para descubrimiento

Roku Channel, Xumo Play, LG Channels, Vizio WatchFree+, TCL TV+, Whale TV+, STIRR, Sling Freestream, Local Now, Vidaa Free TV, ViX y Zeam. Usar sus catálogos solo para extraer nombres, IDs, países, géneros y titulares desde interfaces o documentación pública. La reproducción debe venir de un feed del broadcaster/distribuidor autorizado.

### Regla de integración

- Catálogo de plataforma = metadatos y disponibilidad por país.
- Feed del titular/distribuidor = señal de reproducción.
- No extraer endpoints internos, sesiones, cookies, tokens, DRM o geobloqueos.
- No publicar un canal hasta tener manifiesto HLS reproducible y autorización documentada.


## Actualización de adquisición — 21-12-2026

### Nueva plataforma a investigar: FLOUtv

FLOUtv se presentó en marzo de 2026 como una plataforma FAST para audiencias hispanohablantes de Estados Unidos y Latinoamérica. Su lanzamiento se apoya en Spanglish Movies y en FAST Channels TV para playout, infraestructura OTT, monetización y operación. La comunicación pública describe una oferta de canales en vivo y catálogo AVOD con películas, documentales, música, cultura y entretenimiento latino, pero no publica en el material consultado un listado nominal completo de canales ni una URL HLS exportable.

Tratamiento: mantener como prospecto de distribución/adquisición B2B. Solicitar al operador un catálogo de canales, países habilitados, identificadores, EPG, especificación de ingest/playback, condiciones de partner y autorización por territorio. No crear entradas de canal ni playback_sources hasta recibir nombres/IDs verificables y documentación.

Fuentes:
- https://fastchannels.squarespace.com/news/spanglish-movies-launches-floutv-a-new-spanish-language-fast-streaming-platform-for-us-and-latin-american-audiences
- https://fastchannels.tv/case-studies/floutv-launching-a-spanish-language-fast-streaming-ecosystem-for-the-us-and-latin-america

### Actualización de titulares existentes

- SOMOS FAST: sus tres canales existentes tienen distribución regional ampliada; esto refuerza la prioridad de solicitar al titular un paquete autorizado de HLS/EPG y territorios, pero no cambia su estado técnico/jurídico.
- CJ ENM: K-Pop y K-Stories cuentan con lanzamiento confirmado en las plataformas/territorios publicados. K-Reality, K-Novelas en Español y K-Food & Travel permanecen anunciados como planificados en el comunicado del 02-12-2026 hasta que exista confirmación posterior.
- AMCNI-LA: Dulce by elGourmet, Plato del Día y The Walking Dead by AMC ya están registrados; no duplicar. Solicitar a AMC Networks International el feed o contacto de distribución autorizado para Latinoamérica.

La solicitud a cada titular debe pedir: feed HLS lineal estable (o método de entrega de partner), EPG, territorios, idiomas, autorización de reproducción/redistribución, duración, condiciones de monetización/publicidad y restricciones técnicas. No pedir ni reutilizar tokens de sesión personales.


## Expediente específico: Olympusat + OTTera StreamBridge / AdNet+

La fuente primaria del titular confirma un acuerdo de expansión de 13 canales FAST en Latinoamérica y nombra LG, MVS Hub y DirecTV como plataformas de distribución. También identifica a **OTTera StreamBridge** como servicio de distribución/gestión y **AdNet+** como capa de monetización publicitaria. Fuente: https://www.olympusat.com/press-releases/olympusat-and-ottera-expansion-latam/

### Lo que se puede y no se puede obtener públicamente

- Confirmado: nombres de los 13 canales, distribución regional anunciada, plataformas asociadas y proveedores tecnológicos.
- No publicado en la nota: URL HLS, manifiestos maestros, EPG, API pública de reproducción, credenciales de partner, matriz de derechos por país ni permiso para redistribuir fuera de las plataformas contratadas.
- StreamBridge es una vía de distribución/entrega para socios, no un catálogo abierto de URLs que debamos rastrear.
- AdNet+ gestiona monetización; no es una fuente de señal ni una licencia de redistribución.
- No extraer la reproducción desde las apps LG/MVS/DirecTV ni intentar recuperar tokens, cookies, DRM o endpoints privados.

### Paquete técnico y jurídico a solicitar

Para cada canal, pedir al titular o a OTTera, por escrito:

1. Feed lineal de distribución autorizado (HLS master y variantes, o el protocolo acordado) y entorno de QA.
2. EPG oficial (XMLTV u otro formato), zona horaria, actualización y ventana mínima.
3. Países autorizados individualmente, idiomas/audio, restricciones de blackout y geobloqueo.
4. Permiso expreso para redistribución/simulcast en reproductor externo y creación de playlist M3U; confirmar si está permitido o prohibido.
5. Requisitos de DRM, autenticación, IP allowlist y rotación de credenciales; FAST solo almacenará referencias seguras y nunca secretos en el catálogo.
6. Política de anuncios: SCTE-35, SSAI, ad breaks, sustitución de anuncios y si el feed permite reproducción fuera de las apps asociadas.
7. Atribución, logos, nombre comercial, vigencia, revocación y contacto de soporte técnico.
8. SLA, bitrate/resoluciones, codecs, disponibilidad y procedimiento de incidentes.

### Puerta de aceptación

No basta con que el HLS responda HTTP 200. Se requiere manifiesto y segmento reproducibles, estabilidad comprobada, procedencia verificable y autorización escrita que cubra el uso y cada territorio. Hasta entonces, los 13 registros permanecen `catalog_only` y fuera de cualquier M3U.


## Expediente CINDIE TV / Ole Distribution

LG confirmó CINDIE TV en Chile, México, Argentina, Colombia, Perú y Brasil. Ole Distribution anunció una alianza para ampliar la distribución de suscripciones de CINDIE en Latinoamérica, mientras CINDIE mantiene acuerdos directos con plataformas como Roku, Samsung y LG. Esta alianza de suscripción **no equivale** a autorización para redistribuir el canal FAST ni entrega un HLS abierto.

Ruta de adquisición: solicitar a CINDIE/Ole el feed FAST de CINDIE TV, EPG, territorios, derechos de simulcast/M3U, requisitos de autenticación/DRM, publicidad/SSAI y SLA. Mantener `catalog_only` hasta obtener feed técnico y autorización por escrito. Investigación: [suplemento W](RESEARCH_SUPPLEMENT_2026-12-21W.md).

Fuentes:
- LG: https://www.lg.com/mx/acerca-de-lg/press-and-media/cindie-tv-se-integra-a-lg-channels-/
- Ole Distribution: https://oledistribution.com/es/cindie-se-asocia-con-ole-distribution-para-acelerar-su-crecimiento-en-america-latina/
