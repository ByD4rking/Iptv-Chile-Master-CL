# Investigación FAST — suplemento P (21-12-2026)

## 1. Ampliación oficial LG Channels (EE. UU.)

Fuente: https://www.lg.com/us/lg-channels

Se agregaron 18 registros al catálogo FAST a partir de canales mostrados por la página oficial estadounidense de LG Channels:

- All Chewed Up
- Mohr Stories
- Matthew Berry's Fantasy Life
- Majordomo TV
- Stories by AMC
- 50 Cent Action
- Baby Shark
- Chip & Jo: Feels Like Home
- Hallmark Movies & More
- ION
- Law & Order
- Lifetime Movie Favorites
- LiveNOW from FOX
- The Martha Stewart Channel
- MLB
- NFL Channel
- Property Brothers
- Shark Tank

Todos están registrados únicamente para `US`, en estado `catalog_only`, con `playback_sources=[]`. No se extrapola su disponibilidad a Chile ni se presume un HLS público. Los dos canales previamente confirmados para Chile (CINDIE TV y KBS WORLD) se mantienen con sus territorios y evidencias anteriores.

## 2. Ruta de entrega lineal documentada: Zype y Samsung TV Plus

Zype describe un servicio de Playout que entrega HLS lineal y guía de programación a Samsung TV Plus, con programación, XMLTV y soporte SCTE-35/SSAI.

- https://www.zype.com/resources/integrations/samsung-tv-plus

La ruta es de salida para un titular o distribuidor que quiere entregar SU canal a Samsung TV Plus. No sirve para extraer los HLS de los canales que Samsung ya distribuye.

El flujo Zype para generar MRSS de Samsung requiere haber contactado a Samsung y desbloqueado el perfil de partner. El MRSS documentado es un feed de metadata VOD; no es un manifiesto HLS lineal de cada canal.

- https://support.zype.com/hc/en-us/articles/20403363949207-Unlocking-a-Samsung-TV-Plus-Profile-and-Generating-a-VOD-Metadata-Feed

## 3. Wurl Global FAST Pass

Wurl informa que su plataforma permite originar o restrear canales y distribuirlos a más de 70 plataformas, gestionando transcodificación, almacenamiento, marcadores de anuncios y subtítulos. Su FAQ aclara que Wurl no negocia el acuerdo de distribución/carriage: el titular debe cerrar los acuerdos con las plataformas.

- https://www.wurl.com/solutions/global-fast-pass/

Conclusión: Wurl puede ser una vía B2B para un titular que posee derechos y feed, no una fuente abierta de canales de terceros.

## 4. Requisitos oficiales de Roku

La documentación oficial de Roku indica:
- The Roku Channel está limitado a socios seleccionados.
- Los socios lineales deben utilizar un Linear Certified Partner para señal y EPG.
- Lista publicada: Amagi, Wurl, Frequency, OTTera, Xumo, Akta, Zype, Evrideo y Stenna.
- Ingesta lineal a través del OVP de Roku; el flujo se coordina con el LCP/partner.
- Se definen formatos de video/audio y marcadores SCTE-35.
- La EPG requiere 7 días de programación futura y 1 día de histórico.

Fuentes:
- https://developer.roku.com/dev/docs/ovp-linear-ingest-spec
- https://developer.roku.com/dev/docs/epg-on-trc

## 5. Estado de reproducción

No se agregó ningún HLS al catálogo porque las fuentes consultadas documentan distribución B2B y requisitos de integración, no manifiestos públicos autorizados de canales ajenos.

El criterio se mantiene: `verified` solo con URL HLS funcional, segmentos accesibles sin evadir controles y permiso documentado de reproducción/redistribución. La expansión de metadata no se considera avance de reproducción por sí sola.
