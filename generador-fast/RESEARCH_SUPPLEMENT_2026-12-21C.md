# FAST — investigación suplementaria C (21-12-2026)

## 1. Atresmedia Internacional: tres canales FAST oficiales

Fuente primaria del titular:
- https://www.atresmediainternacional.com/prensa/atresmedia-internacional-estrena-segmento-fast-lanza-tres-canales-mercado-hispano_2024032265fd483217c56e0001c927c7.html
- https://www.atresmediainternacional.com/prensa/atresmedia-internacional-acuerda-incluir-sus-tres-canales-fast-oferta-plataforma-freecast_20250730688a15d1ffbf4a1a6748cb84.html

Canales confirmados:
- **Cine y Series (CyS TV):** cine y series españoles, comedia, drama e intriga.
- **Zona Investigación (ZI TV):** reportajes, documentales, entrevistas e investigación periodística.
- **Única (ÚN TV):** lifestyle, bienestar e historias reales protagonizadas por mujeres.

Distribución publicada por Atresmedia:
- El lanzamiento FAST de 2024 se hizo mediante Fubo y Plex para el mercado hispano de EE.UU.
- En 2025 anunció expansión a FreeCast y confirmó acuerdos con TCL Channel, The Roku Channel, Fubo y Plex.
- En abril de 2025, Atresmedia anunció que los tres canales se incorporaban a TCL Channel en Latinoamérica y EE.UU.
- ZI TV fue incorporado a Pluto TV para Latinoamérica en agosto de 2025; esto acredita distribución regional de esa señal, no un feed M3U abierto.
- El informe corporativo 2025 de Atresmedia sigue identificando las tres señales como sus canales FAST.

Fuentes adicionales:
- https://www.atresmediacorporacion.com/informe-anual/2025/pdf/informe-de-sostenibilidad-2025.pdf
- https://www.produ.com/television/noticias/atresmedia-internacional-integra-canal-fast-zona-investigacion-en-la-oferta-de-pluto-tv-latam/

**Estado para FAST:** registros añadidos a `catalogs/catalog.json` como `catalog_only`. No se conoce manifiesto HLS/DASH público autorizado para terceros. La distribución de ZI TV en Latinoamérica no demuestra por sí sola disponibilidad en Chile; los otros dos canales requieren verificación territorial individual. No extraer reproductores, cookies, tokens ni endpoints internos de las apps de Fubo, Plex, TCL, Roku, FreeCast o Pluto.

## 2. Castalia Communications / Mexicanal Productions: Al Ritmo del Jaripeo

Fuentes:
- https://www.produ.com/television/noticias/castalia-communications-y-tcl-lanzan-canales-fast-crimen-zdf-y-al-ritmo-del-jaripeo-en-ee-uu-y-latam/
- https://www.produ.com/television/noticias/pablo-corona-asesora-a-castalia-en-el-desarrollo-y-estrategia-de-canales-fast/
- https://www.produ.com/especiales/jornadas-2025/noticias/miguel-torres-bohl-de-castalia-observamos-una-tendencia-clara-de-la-tv-paga-a-conectarse-mas-con-el-televidente/

Canal FAST de música regional mexicana y jaripeo, producido con Mexicanal Productions. La comunicación de mayo de 2025 describe más de 250 horas, con programas musicales y espectáculos de rodeo, y confirma su lanzamiento en TCL Channel México. La fuente delimita ese lanzamiento a México; no se extrapola a Chile. Castalia ha citado el canal entre sus proyectos FAST propios.

**Estado para FAST:** incorporado como `catalog_only`. Territorio Chile, feed directo y derechos para redistribución externa no confirmados.

## 3. Crimen ZDF: actualización de distribución

Fuente primaria:
- https://www.zdf-studios.com/en/news-press/press/press-releases/zdf-studios-and-castalia-communications-launch-fast-channel-crimen-zdf-samsung-tv-plus-spanish

Fuentes de expansión:
- https://www.produ.com/television/noticias/castalia-communications-y-tcl-lanzan-canales-fast-crimen-zdf-y-al-ritmo-del-jaripeo-en-ee-uu-y-latam/
- https://www.produ.com/especiales/jornadas-2026/noticias/miguel-torres-bohl-de-castalia-trabajamos-en-nuevos-acuerdos-y-alianzas-que-nos-permitiran-seguir-fortaleciendo-el-portafolio/

ZDF Studios y Castalia lanzaron Crimen ZDF en abril de 2025, con series europeas de crimen, thriller y misterio dobladas a español latinoamericano. El anuncio inicial confirmó Samsung TV Plus México. La comunicación posterior de TCL indicó distribución en México, Argentina y EE.UU. La entrevista comercial de 2026 señala que Castalia está realizando ajustes al canal y busca ampliar su distribución; por eso no se debe inferir una disponibilidad uniforme o permanente en todos los mercados.

**Estado para FAST:** registro `catalog_only`; no HLS externo ni autorización de redistribución pública identificados.

## 4. SoFast: ruta técnica B2B confirmada

Fuentes:
- https://www.sofast.tv/es/for-distributors/index.html
- https://www.sofast.tv/es/submit-your-channel/index.html
- https://www.sofast.tv/es/fast-channel/

La documentación comercial pública describe:
- Catálogo seleccionable, con más de 700 canales FAST y más de 1.500 canales de TV.
- Entrega de señales HLS, DASH o SRT y EPG XMLTV dinámica.
- Selección de canales según géneros, idiomas y mercados objetivo.
- Integración, control de calidad, playout, EPG, SSAI y distribución a plataformas.
- Para titulares que no tienen señal HLS/EPG, SoFast afirma que puede construir y operar la cadena técnica en la nube.

**Implicación:** SoFast es una vía B2B concreta para negociar un lineup de señales y recibir feeds normalizados; no es una API pública ni un directorio anónimo para descargar M3U. El catálogo completo, precios, derechos por país y canales disponibles en Chile deben confirmarse mediante relación comercial. No enviar formularios, aceptar términos ni contactar al proveedor sin autorización expresa del usuario.

## 5. REMOW / It's Anime: precisión territorial

Fuente oficial del canal: https://its-anime.com/

La página oficial identifica It's Anime como canal FAST 24/7 y muestra una referencia de canal LATAM 2294. Su programación y ventanas cambian por región/plataforma. REMOW anunció el lanzamiento de la señal en Samsung TV Plus México en mayo de 2026, con anime en español; entre los títulos de lanzamiento se mencionaron Tougen Anki, Kill Blue, 2.5 Dimensional Seduction y Beyblade X. Esto confirma México y una oferta en español, pero no un feed M3U/HLS público ni la disponibilidad específica en Chile. El registro del catálogo se actualizó manteniendo `catalog_only`.

Fuentes adicionales:
- https://its-anime.com/
- https://www.remow.com/en/service/

## 6. Estado del catálogo

Tras esta actualización:
- Base maestra: 44 registros.
- Nuevos registros en esta tanda: Cine y Series, Zona Investigación, Única y Al Ritmo del Jaripeo.
- Crimen ZDF fue incorporado en una tanda anterior.
- Todos estos registros siguen sin playback_sources y en estado catalog_only.
- Ninguno se debe publicar como canal reproducible hasta obtener una URL HLS HTTPS directa, verificar manifiesto y segmentos, confirmar territorio y documentar autorización para el uso previsto.

## 7. Separación y seguridad

Esta investigación solo actualiza el módulo `fast/` en `feature/fast-generator`. No modificar Pluto, listas maestras, el generador IPTV existente ni workflows ajenos. No se han enviado solicitudes comerciales ni se han extraído endpoints privados de las plataformas.
