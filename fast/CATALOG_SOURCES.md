# FAST — índice internacional de catálogos y listas de investigación

Última revisión: 18-12-2026.

Este índice pertenece exclusivamente al módulo FAST. No importa, modifica ni comparte archivos con Pluto TV, la lista maestra ni otros módulos del repositorio.

## 1. Catálogos FAST por plataforma

| Plataforma | Mercados / alcance confirmado en fuentes consultadas | Qué se puede conservar ahora | Qué falta |
|---|---|---|---|
| Samsung TV Plus | Servicio localizado por país; cobertura en Norteamérica, Europa, LATAM y APAC | Inventario de mercados, canales anunciados y enlaces oficiales de referencia | Feed M3U/HLS público autorizado por mercado |
| Plex Free Live TV | Servicio internacional sujeto a restricciones territoriales | Catálogo descriptivo y disponibilidad por país | Exportación/reproducción M3U oficialmente documentada |
| LG Channels | 37 países; 5.000+ canales declarados por LG; seis mercados LATAM | Países, anuncios y canales publicados por LG/partners | Feed reproducible público y catálogo por país |
| The Roku Channel / Roku Free TV | EE. UU., Canadá, Reino Unido y México; Roku ha anunciado expansión de canales FAST en Brasil | Mercados y anuncios de canales | Fuentes exportables por país |
| Xumo Play | Distribución mediante operadores y plataformas en varios mercados | Socios y catálogo descriptivo publicado oficialmente | Países vigentes y feeds autorizados |
| Rakuten TV | Más de 500 canales FAST en 43 territorios, según Rakuten | Catálogo/territorios anunciados | Separar servicio de consumo de ofertas B2B y verificar derechos |
| Tubi | Mercados documentados por el centro de ayuda; no asumir disponibilidad en países no listados | Países admitidos y canales anunciados | Feed M3U oficial, si existe |
| TCL Channel | K-pop en 11 países y K-Stories en cuatro países, según CJ ENM | Canales y territorios anunciados por el socio | Catálogo completo y feeds autorizados |
| Xiaomi TV+ | Canal K-pop anunciado en 55 países por CJ ENM | Territorios y señales anunciadas | Catálogo completo y feeds autorizados |
| VIDAA / Hisense | Ecosistema internacional; verificar cada producto y mercado por separado | Comunicados y catálogos vigentes de TV | Distinguir canales integrados, apps y servicios discontinuados |
| Sling Freestream | EE. UU. | Catálogo descriptivo del mercado estadounidense | Fuentes reproducibles autorizadas |
| DistroTV | Distribución internacional anunciada; verificar mercado por mercado | Catálogo y territorios publicados | Feed público estable y condiciones de uso |
| Vizio WatchFree+, Whale TV+, STIRR | Cobertura y disponibilidad actual por mercado aún requieren confirmación | Solo referencias oficiales y estado de investigación | Evidencia de vigencia, mercados y fuentes autorizadas |

## 2. Índices públicos auxiliares para descubrir señales

Estos proyectos **no son catálogos oficiales de Samsung, Plex, LG, Roku ni de las demás plataformas FAST**. Se registran como directorios independientes de señales públicas que pueden ayudar a descubrir emisoras, idiomas, países y categorías. Cada señal debe verificarse individualmente antes de incorporarla a una lista generada por FAST.

| Fuente | Índice / lista principal | Utilidad | Tratamiento |
|---|---|---|---|
| iptv-org | https://github.com/iptv-org/iptv | Listas mundiales y variantes por país, idioma y categoría | Pista de descubrimiento; comprobar origen, derechos y vigencia de cada stream |
| Free-TV/IPTV | https://github.com/Free-TV/IPTV | Selección curada de canales gratuitos | Fuente auxiliar; revisar sus criterios y licencia antes de reutilizar |
| FreeCastHub public-iptv | https://github.com/freecasthub/public-iptv | Listas por categorías de canales públicos | Verificar emisora, titular y permiso de redistribución |
| Legal Free IPTV Playlist | https://biskyt.github.io/legalFreeIPTVplaylist/ | Catálogo que documenta fundamento legal y créditos por entrada | Revisar la evidencia y condiciones de cada elemento; no asumir autorización universal |

## 3. Fuentes oficiales de referencia

- LG Channels: https://www.lg.com/global/newsroom/news/media-entertainment-solution/lg-channels-surpasses-5000-channels-globally-as-poland-launch-brings-service-to-37-countries/
- CJ ENM — TCL Channel y Xiaomi TV+: https://newsroom.cj.net/cj-enm-k-pop-fast-channel-tcl-xiaomi/
- Plex Live TV FAQ: https://support.plex.tv/articles/faq-live-tv-on-plex/
- Tubi Help Center: https://tubitv.com/help-center/About-Tubi/articles/4409969055259
- Rakuten TV Enterprise: https://www.enterprise.rakuten.tv/
- Samsung TV Plus: https://www.samsungtvplus.com/

## 4. Esquema obligatorio para futuras entradas

Cada lista o catálogo que se incorpore al inventario debe registrar:

- plataforma o directorio de origen;
- país y región (no inferir disponibilidad global);
- URL de la fuente y fecha de consulta;
- idioma y categorías;
- titular de la señal / broadcaster, cuando sea identificable;
- tipo de fuente: catálogo descriptivo, M3U, HLS, API documentada o partner feed;
- estado: confirmado, pendiente, no disponible o retirado;
- base de autorización/licencia y restricciones conocidas;
- resultado de comprobación técnica, sin eludir DRM, autenticación, geobloqueos ni controles de acceso.

## 5. Regla de incorporación

La existencia de un canal en una guía FAST no demuestra que exista una URL M3U/HLS pública. Una URL accesible tampoco demuestra por sí sola que exista permiso para redistribuirla. Mantener separados los inventarios descriptivos, las pistas pendientes y las señales autorizadas para publicación.

No generar URLs ficticias, no copiar tokens privados y no sobrescribir salidas válidas con listas vacías. Las listas FAST generadas permanecerán dentro de `fast/output/` y no se mezclarán con otros módulos.
