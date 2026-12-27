# FAST — Investigación complementaria 2026-12-21 (segunda ronda)

## Objetivo
Identificar señales FAST concretas y rutas legítimas para obtener sus feeds originales. Este documento amplía la investigación; no incorpora streams ni modifica catálogos, generadores, Pluto o listas maestras.

## Hallazgos nuevos y verificados

### 1. AMC Networks International Latin America: tres canales FAST regionales identificados
En entrevista publicada por PRODU el 7 de noviembre de 2025, John Huff, Managing Director de AMCNI-LA, identifica expresamente los tres FAST activos en ese momento:
- **The Walking Dead by AMC** — canal temático de la franquicia.
- **Plato del Día** — programación gastronómica.
- **Dulce by elGourmet** — programación de repostería/postres.

El informe anual 10-K de AMC Networks para 2025 confirma que AMCNI-LATAM lanzó tres canales FAST en la región, pero no los nombra; la entrevista de PRODU aporta los nombres. La referencia a expansión regional no acredita disponibilidad individual en Chile ni concede acceso a los feeds. Estado: catalog_only; feed y derechos para integración externa pendientes.

Fuentes:
- https://www.produ.com/television/noticias/john-huff-de-amcni-el-upfront-2026-celebra-nuestra-evolucion-como-ecosistema-de-contenidos-locales-y-multipantalla/
- https://www.sec.gov/Archives/edgar/data/1514991/000151499126000011/amcx-20251231.htm

### 2. FLOUtv / Spanglish Movies: ecosistema de 80 canales FAST
El caso de estudio publicado por FAST Channels TV describe FLOUtv como una plataforma FAST/AVOD en español creada con Spanglish Movies. Declara una oferta de **80 canales lineales FAST** y más de **2.000 títulos AVOD**, con programación de Puerto Rico, República Dominicana, Venezuela, Cuba y otros mercados latinoamericanos. FAST Channels TV aporta playout, aplicaciones white-label, distribución, monetización y operación.

La misma publicación describe oportunidades para que titulares de contenido conviertan bibliotecas en canales lineales y los presenten a distribuidores OTT. Esto identifica un agregador/operador útil para rastrear titulares y acuerdos, pero no publica un directorio completo de los 80 canales ni manifiestos HLS de libre uso. Estado: plataforma/proveedor identificado; catálogo detallado, territorios por canal, feed y autorización externa pendientes.

Fuentes:
- https://www.fastchannels.tv/case-studies/floutv-launching-a-spanish-language-fast-streaming-ecosystem-for-the-us-and-latin-america
- https://www.fastchannels.tv/catalog

### 3. CJ ENM: K-Pop activo y tres canales adicionales planificados
Comunicado oficial de CJ ENM fechado el 2 de diciembre de 2026:
- **K-Pop** está lanzado en TCL Channel en 11 países, incluidos México y Brasil; también está en Xiaomi TV+ en 55 países, incluidos 15 mercados latinoamericanos no enumerados individualmente.
- **K-Stories** está disponible en TCL Channel en cuatro países; el comunicado no identifica todos esos países.
- Para finales de 2026, CJ ENM planea añadir **K-Reality**, **K-Novelas en Español** (dramas coreanos doblados al español) en TCL Channel y Xiaomi TV+, y **K-Food & Travel** en TCL Channel.

Los canales planificados no deben tratarse como lanzados hasta que exista confirmación posterior. Tampoco se puede inferir que Chile esté incluido en los 15 mercados de Xiaomi TV+. Estado: K-Pop/K-Stories catalog_only con territorios parciales; K-Reality/K-Novelas/K-Food & Travel candidate hasta confirmar lanzamiento, territorios y feed.

Fuente:
- https://newsroom.cj.net/cj-enm-k-pop-fast-channel-tcl-xiaomi/

### 4. It's Anime / REMOW: canal FAST y ruta de distribución
La página oficial de It's Anime mantiene la señal como canal FAST 24/7 y publica la referencia **LATAM Ch.2294**. Advierte que los títulos y ventanas cambian según región y plataforma. REMOW describe una división de distribución que licencia contenido japonés a broadcasters y plataformas, además de su división de canales.

Esto confirma un canal lineal FAST de anime con referencia regional, pero no publica un manifiesto HLS ni autoriza redistribución directa. La numeración de canal no prueba disponibilidad en Chile en todos los operadores. Estado: catalog_only; feed y derechos externos pendientes.

Fuentes:
- https://its-anime.com/
- https://www.remow.com/en/service/

### 5. ZAZ Gamers: canal español disponible para distribución comercial
FAST Channels TV presenta ZAZ Gamers como canal FAST en español de videojuegos y cultura pop, con retro gaming, reseñas, noticias, entrevistas y programas como Cybernet. La ficha indica “Available for Distribution” y territorios “USA / Canada / International”, sujeto a solicitud y confirmación.

Es una coincidencia directa con la categoría gaming del proyecto, pero la ficha no proporciona HLS público ni garantiza aprobación para Chile. Estado: catalog_only; solicitar disponibilidad territorial y método de entrega solo con autorización expresa del propietario del proyecto.

Fuente:
- https://www.fastchannels.tv/catalog/blog/zaz-gamers

### 6. Condista International: distribuidor regional y contacto de portafolio
Condista International declara distribución de canales lineales, VOD, AVOD, SVOD y soluciones OTT para Latinoamérica. Su página oficial identifica a Pablo Mancuso como responsable de información de portafolio LATAM y publica el correo comercial pablo@condista.com.

Esto confirma una ruta comercial para consultar Senpai TV y otros canales, no una fuente técnica abierta. No se ha enviado ningún mensaje ni se ha solicitado acceso. Estado: proveedor/distribuidor identificado; feed y condiciones por canal pendientes.

Fuentes:
- https://www.condista.com/condista-international/
- https://www.condista.com/contact/

## Conclusiones técnicas
1. Ninguna de estas páginas publica un manifiesto HLS/DASH reutilizable con autorización general para terceros.
2. La ruta realista es solicitar al titular/distribuidor un feed de contribución o distribución, especificación de entrega, EPG y autorización territorial por escrito.
3. En el catálogo FAST se deben conservar campos separados: catalog_status, territories, feed_type, feed_url, authorization_status, rights_scope, last_verified.
4. Un canal listado en una plataforma de TV conectada no implica que el titular permita redistribuirlo fuera de esa plataforma.
5. No extraer URLs internas de aplicaciones, tokens, cookies, DRM ni endpoints privados.

## Estado de incorporación
No se incorporó ningún canal a fast/catalogs/catalog.json ni se generó una playlist con estas señales. No se alteró Pluto, la lista maestra ni otros módulos. No se contactó a proveedores ni se enviaron formularios.
