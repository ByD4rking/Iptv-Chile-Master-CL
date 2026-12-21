# Investigación de distribución — SOMOS FAST (21-12-2026)

## Fuentes oficiales

- Catálogo corporativo de canales: https://www.somosfast.com/es/our-channels
- Sala de prensa SOMOS Group: https://somosgroup.com/pressroom/874/es
- Anuncio de expansión en The Roku Channel (publicación del titular): https://www.somosfast.com/es/post/somos-fast-agrega-canales-y-expande-su-distribuci%C3%B3n-en-usa-m%C3%A9xico-y-latam-en-la-plataforma-cine-de

## Hallazgos

La página oficial de SOMOS FAST muestra un ecosistema de distribución con presencia de Roku, Sling, Plex, Fawesome, FlixLatino, Runtime, Zonefy, LG Channels, KlowdTV, rlaxx TV, wisp.tv, Streamix, FreeCast, Orka TV, Fubo, BeondTV y Zito Media.

La publicación oficial de expansión confirma que **Cine de Horror** y **Cine en Español** están disponibles en The Roku Channel en EE. UU., México y Latinoamérica; el anuncio corporativo menciona específicamente Chile entre los mercados de Latinoamérica. La sala de prensa de SOMOS Group también identifica tres canales producidos/distribuidos por la compañía: Cine en Español, Cine de Horror y Novelas de Siempre.

## Cómo se refleja en el catálogo

Se actualizó la metadata de los dos canales confirmados en Roku con el conjunto de plataformas que la página corporativa muestra como ecosistema de distribución. Esto es una lista de plataformas asociadas a la oferta de SOMOS FAST, **no una afirmación de que cada canal esté disponible en cada plataforma**. No se extrapolaron países individuales desde los logos.

- Cine en Español: disponibilidad lineal confirmada en The Roku Channel para Chile y otros mercados LATAM.
- Cine de Horror: disponibilidad lineal confirmada en The Roku Channel para Chile y otros mercados LATAM.
- Novelas de Siempre: el titular lo identifica como canal propio, pero esta investigación no confirma Chile ni su presencia en The Roku Channel.

## Feeds y derechos

La información pública de distribución no entrega un manifiesto HLS directo ni concede autorización general para redistribuir las señales fuera de las plataformas contratadas. Por tanto:
- los tres registros siguen en `catalog_only`;
- no se crea ninguna M3U;
- no se extraen tokens, cookies ni sesiones;
- la vía de adquisición correcta es solicitar al titular/distribuidor un feed de partner y autorización de redistribución por territorio.

## Siguiente paso técnico

Preparar un expediente de adquisición por canal/plataforma que registre: titular, distribuidor, territorios, contacto comercial oficial, tipo de entrega (HLS/RTMP/SRT u otro), DRM/ads markers, autorización de simulcast/redistribución, vigencia y restricciones territoriales. Ningún canal pasa a `verified` hasta tener feed reproducible y autorización documentada.
