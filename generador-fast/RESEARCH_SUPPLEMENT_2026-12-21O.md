# Investigación FAST — suplemento O (21-12-2026)

## Resultado 1: ampliación del catálogo Samsung TV Plus (EE. UU.)

Se revisó el lineup oficial de Samsung TV Plus con vigencia septiembre de 2026:

- https://www.samsungtvplus.com/assets/STVP_Channel-List.pdf

Se incorporaron 48 registros nuevos con IDs de canal oficiales y país `US`, todos en estado `catalog_only`, sin fuentes de reproducción. La ampliación prioriza anime, realities/competencias, sitcoms, ciencia ficción/terror y canales en español (deportes, noticias, novelas, cine y entretenimiento).

Los canales nuevos incluyen, entre otros:
- Anime: Crunchyroll, FilmRise Anime, Sailor Moon y BizaarTV.
- Competencia: The Challenge, Survivor y The Amazing Race.
- Sitcom/comedia: Are We There Yet?, Anger Management, According to Jim, Saved by the Bell, Una Familia de Diez y 40 y 20.
- Ficción: Van Helsing, Z Nation y The Walking Dead Universe.
- Español: Zona TUDN, Telemundo Deportes Ahora, Noticias Telemundo Ahora, Estrella TV, Canal ViX, Rebelde, Cine Retro y Cine Romántico.

**Límite territorial:** el PDF es el lineup de Estados Unidos. Estos registros no deben mostrarse como disponibles en Chile ni copiarse a la lista maestra. Los idiomas se dejan vacíos cuando el documento de lineup no los especifica; los canales bajo la sección Spanish-Language Channels se registran como español.

## Resultado 2: qué entregan realmente las plataformas y qué falta para obtener el HLS

### Samsung TV Plus

La documentación oficial de Samsung para Universal Metadata Database indica que la integración es un proceso administrado para socios autorizados. Samsung debe iniciar el onboarding con un Partner Manager o Technical Account Manager; la guía no ofrece un procedimiento público de extracción de feeds lineales.

- https://developer.samsung.com/smarttv/develop/ai-tv-platform-standards/umd.html

La documentación de Zype para Samsung también indica que el perfil y el feed se habilitan después de contactar a Samsung y completar el flujo de socio. Ese MRSS es un feed de metadatos VOD, no un manifiesto HLS lineal para capturar canales.

- https://support.zype.com/hc/en-us/articles/20403363949207-Unlocking-a-Samsung-TV-Plus-Profile-and-Generating-a-VOD-Metadata-Feed

### Plex

La especificación FAST pública de Plex describe IDs, territorios, géneros, imágenes y una URL de página pública que abre la reproducción. No documenta esa URL como manifiesto HLS directo ni como permiso para redistribuir la señal.

- https://catalogs-docs.plex.tv/catalog_fast/

### Ruta viable para conseguir señales

1. Identificar el titular del canal y su distribuidor autorizado.
2. Verificar por escrito los territorios y derechos de redistribución.
3. Solicitar el endpoint de entrega lineal aprobado (HLS/DASH), credenciales de integración cuando proceda y requisitos de SSAI.
4. Incorporar el feed al catálogo únicamente con procedencia, autorización, territorios y política de expiración documentados.
5. Validar manifiesto y segmentos sin evadir autenticación, DRM ni restricciones geográficas.
6. Solo entonces cambiar el estado a `verified` y permitir que el generador produzca M3U.

**Conclusión:** los catálogos de Samsung y Plex son útiles para descubrir canales y verificar su presencia por territorio, pero no resuelven por sí solos la adquisición del HLS. El siguiente avance real de reproducción depende de un feed oficial entregado por el titular/distribuidor o de un programa de socios. No se encontró en estas fuentes un manifiesto público autorizado reutilizable.

## Fuentes consultadas

- Samsung TV Plus, lineup EE. UU. septiembre 2026: https://www.samsungtvplus.com/assets/STVP_Channel-List.pdf
- Samsung Developer, UMD y onboarding administrado: https://developer.samsung.com/smarttv/develop/ai-tv-platform-standards/umd.html
- Zype, perfil de socio Samsung y MRSS VOD: https://support.zype.com/hc/en-us/articles/20403363949207-Unlocking-a-Samsung-TV-Plus-Profile-and-Generating-a-VOD-Metadata-Feed
- Plex, especificación de catálogo FAST: https://catalogs-docs.plex.tv/catalog_fast/
- CJ ENM, canales K-Pop/K-Stories lanzados y planes de expansión: https://newsroom.cj.net/cj-enm-k-pop-fast-channel-tcl-xiaomi/
- Atresmedia Internacional, distribución FAST regional por TCL: https://www.atresmediainternacional.com/prensa/canales-fast-atresmedia-internacional-integran-oferta-tcl-latinoamerica_20250507681b6e7e319ae75da4c48057.html
