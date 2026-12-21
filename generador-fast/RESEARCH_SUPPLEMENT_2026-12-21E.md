# FAST — investigación de feeds originales y entrega técnica (21-12-2026, suplemento E)

## Resultado principal

La búsqueda confirma que las plataformas FAST no publican un M3U universal ni un HLS abierto que permita exportar su parrilla completa. La ruta técnicamente viable es obtener el feed de reproducción directamente del titular o del distribuidor autorizado, junto con EPG y autorización territorial.

## Vías técnicas verificadas en documentación oficial

### SoFast — candidato prioritario para agregación B2B

Sitio oficial: https://www.sofast.tv/

SoFast declara una oferta de más de 700 canales FAST y 360+ plataformas/operadores. Su capa de entrega incluye playout 24/7, señales en vivo, EPG y formatos HLS, SRT y DASH; también ofrece distribución FAST/CTV/OTT e IPTV. Publica que dispone de un catálogo desplegable, pero el acceso al catálogo y a sus feeds se solicita comercialmente.

**Valor para FAST:** es la coincidencia más directa con el objetivo técnico: catálogo multi-proveedor más feeds lineales y EPG en formatos aptos para integrar. No se encontró un catálogo público descargable ni URLs de playback abiertas. Mantener como partner_access_required; no inventar enlaces ni asumir derechos en Chile.

### Wurl — distribución y preparación de canales

Sitio oficial: https://www.wurl.com/solutions/global-fast-pass/

Wurl declara distribución a más de 50 plataformas, incluyendo Roku, Samsung TV Plus y LG Channels. Su documentación indica que la distribución requiere acuerdos directos con las plataformas; Wurl puede preparar y entregar el canal, incluyendo transcodificación, EPG, closed captions, DRM, ad routing e inserción publicitaria. Para crear un canal FAST nuevo, indica como referencia típica un mínimo de 200 horas de contenido, sujeto al proyecto.

**Valor para FAST:** útil si el proyecto obtiene un feed autorizado de un titular o si se crea un canal propio con contenido licenciado. No es un repositorio público de HLS de terceros.

### Roku — requisito formal para canales lineales

Especificación oficial: https://developer.roku.com/dev/docs/ovp-linear-ingest-spec

Roku indica que la inclusión de canales lineales en The Roku Channel está limitada a socios seleccionados. Los socios lineales deben utilizar un Linear Certified Partner, entre ellos Amagi, Wurl, Frequency, OTTera, Xumo, Akta, Zype, Evrideo o Stenna. La especificación contempla entrega profesional de señal (incluye AWS MediaConnect Entitlement, Zixi Push, SRT, RTP/FEC y RTMP Push; TS over IP es el formato preferido descrito) y requisitos de EPG de ocho días.

**Valor para FAST:** confirma que el feed de un canal FAST se entrega en una relación B2B controlada y no mediante un HLS público que Roku exponga para extracción. La lista de socios certificados identifica proveedores a investigar, no concede acceso a sus feeds.

### Caracol Mix / Amagi — ejemplo regional comprobado

Fuente oficial Caracol/Ditu: https://ditu.caracoltv.com/blog/posts/caracol-mix-en-disney/

Caracol anunció el 20-10-2026 que Caracol Mix está disponible en Disney+ para países hispanohablantes de Latinoamérica. La asociación de Caracol con Amagi para lanzar y expandir su canal FAST en la región fue reportada el 27-08-2024: https://todotvnews.com/caracol-tv-lanza-su-primer-canal-fast-en-latam/

**Valor para FAST:** identifica al titular (Caracol) y a su proveedor tecnológico (Amagi), pero ni la noticia ni la página de Disney+ entregan un manifiesto HLS descargable o autorización para redistribución independiente. Se mantiene catalog_only.

## Qué significa para el generador

- El generador FAST ya soporta HLS HTTPS autorizado, pero no puede crear una señal a partir de un nombre de canal, una ficha de catálogo o una URL de aplicación.
- El paquete mínimo que se debe obtener por canal es: URL de ingest/playback autorizada, formato y protocolo, territorio permitido (Chile o LATAM), idioma, EPG/XMLTV o JSON, política de anuncios/DRM, estabilidad/SLA y autorización de redistribución.
- Para feeds HLS, se debe recibir el manifiesto final de reproducción y validar manifiesto + segmentos desde el runner. Para entregas SRT, Zixi, MediaConnect o TS/IP, hace falta una pasarela/plataforma autorizada que produzca HLS; no se debe fingir que esas entradas son M3U.
- No usar endpoints internos de apps, cookies, sesiones, tokens temporales, DRM ni mecanismos de evasión geográfica.
- El catálogo comercial de un agregador no implica que todos sus canales puedan redistribuirse en Chile. Cada canal requiere confirmación territorial y derechos.

## Priorización actual

1. SoFast: mejor encaje para consultar catálogo y entrega HLS/EPG multicanal.
2. Amagi / OTTera / Frequency: solicitar especificación y catálogo de feeds únicamente con autorización del usuario; priorizar los canales cuyos titulares ya están identificados en el catálogo FAST.
3. Wurl: vía para distribución/operación cuando se cuente con contenido y feed autorizado.
4. Titulares directos: Caracol, NBCUniversal/Telemundo, AMC Networks, SPI/FilmBox, Sony Pictures y REMOW/It's Anime. Solicitar señal/EPG y derechos por territorio; no extraer de las apps.

## Estado

No se añadió ningún HLS al catálogo ni se marcó ningún canal como verified: las fuentes consultadas confirman rutas comerciales y especificaciones, no feeds públicos reproducibles ni permisos para redistribuir en Chile. Se conserva la separación entre catálogo y señal.
