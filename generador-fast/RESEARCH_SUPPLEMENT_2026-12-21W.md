# Investigación — CINDIE TV, LG Channels y Ole Distribution (21-12-2026)

## Confirmación de disponibilidad FAST en Chile

LG publicó el 16 de febrero de 2026 que **CINDIE TV**, su canal FAST de cine independiente, se integró a LG Channels en México, Brasil, Argentina, Colombia, Chile y Perú. El comunicado identifica el canal 702 en México, Argentina, Chile, Colombia y Perú, y el 924 en Brasil.

El catálogo ya contenía un único registro `lg_channels/cindie-tv`, con los seis países documentados y estado `catalog_only`. Se revisó y no se creó un duplicado ni se cambió su estado: la presencia en la guía de LG confirma disponibilidad en la plataforma, pero no entrega una URL HLS reutilizable ni permiso para redistribuir la señal fuera de LG.

Fuente primaria LG:
https://www.lg.com/mx/acerca-de-lg/press-and-media/cindie-tv-se-integra-a-lg-channels-/

## Acuerdo CINDIE — Ole Distribution

Ole Distribution anunció el 28 de septiembre de 2026 una alianza para liderar y ampliar la distribución de las suscripciones de CINDIE a operadores de TV paga, proveedores de internet y plataformas OTT seleccionadas en América Latina. El comunicado también indica que CINDIE mantiene alianzas directas con Amazon, Roku, Samsung y LG, y describe a Cindie TV como canal gratuito con publicidad disponible en español y portugués.

**Distinción importante:** el acuerdo de Ole se refiere principalmente a la distribución del servicio de suscripción de CINDIE; no constituye por sí mismo un contrato de entrega del feed FAST ni autoriza extraer o redistribuir CINDIE TV. No se agregó Ole como fuente de playback ni se modificó la lista de países del canal FAST a partir del acuerdo de suscripción.

Fuente primaria Ole Distribution:
https://oledistribution.com/es/cindie-se-asocia-con-ole-distribution-para-acelerar-su-crecimiento-en-america-latina/

## Vía técnica y permisos

La página corporativa de CINDIE/Ole confirma que el canal FAST existe, pero las fuentes consultadas no publican manifiesto HLS directo, EPG de partner, API abierta de reproducción ni autorización general para M3U. La vía correcta es solicitar a CINDIE o a su distribuidor un paquete de afiliación FAST que especifique:
- URL de contribución/distribución y protocolo admitido.
- EPG, logos, metadatos y territorios habilitados.
- Autorización expresa de reproducción, redistribución y simulcast por país.
- Requisitos de autenticación, DRM, IP allowlist y rotación de credenciales.
- Reglas de publicidad/SSAI, marcadores SCTE-35, subtítulos y SLA.

No se extrajeron sesiones privadas, cookies ni tokens. No se añadió ninguna URL de playback.

## Resultado

- Registro CINDIE TV existente: conservado, sin duplicados.
- Países del canal FAST: CL, MX, AR, CO, PE y BR, respaldados por el anuncio de LG.
- Estado: `catalog_only`; no hay feed HLS público autorizado confirmado.
- Nueva vía de distribución investigada: Ole Distribution, sin confundir suscripción OTT con entrega FAST.
