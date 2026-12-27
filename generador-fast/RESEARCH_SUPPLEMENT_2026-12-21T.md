# Ampliación de catálogo oficial — LG Channels (21-12-2026)

## Evidencia de plataforma

LG informó el 14 de julio de 2026 que LG Channels superó los 5.000 canales a nivel global y alcanzó 37 países. La compañía especificó que la plataforma está disponible en seis mercados de Latinoamérica: Brasil, México, Colombia, Chile, Perú y Argentina.

Fuente oficial:
- https://www.lg.com/global/newsroom/news/media-entertainment-solution/lg-channels-surpasses-5000-channels-globally-as-poland-launch-brings-service-to-37-countries/

La misma publicación menciona tres canales o marcas de contenido relevantes para el inventario:
- **World Pup**: canal exclusivo de LG Channels basado en una competición de fútbol entre cachorros rescatados.
- **@K-MUSIC**: canal de contenido coreano citado en el contexto de la expansión en Polonia.
- **NEW KFOOD**: canal de cocina/contenido coreano citado en el mismo contexto.

## Tratamiento en el catálogo

Se incorporaron tres registros a `catalogs/catalog.json` bajo el proveedor `lg_channels`:
- `world-pup`
- `at-k-music-pl`
- `new-kfood-pl`

Los registros quedan como `catalog_only`. No se inventaron URLs HLS, IDs de canal ni disponibilidad en Chile. Para @K-MUSIC y NEW KFOOD se registra Polonia como mercado citado por el anuncio; se debe confirmar el estado efectivo del lanzamiento y su presencia en el lineup actual. Para World Pup no se atribuye país porque el anuncio no especifica de forma inequívoca el territorio de distribución.

## Implicaciones para el generador

- Los 5.000+ canales y los 37 países son cifras agregadas de la plataforma, no un catálogo nominal descargable ni una autorización de redistribución.
- La disponibilidad de LG Channels en Chile no implica que todos sus canales internacionales estén disponibles en Chile.
- No se crean M3U para estos registros: no existe feed HLS público y autorizado documentado.
- Se mantiene la separación entre catálogo descriptivo, disponibilidad territorial, prueba técnica de reproducción y autorización de redistribución.

## Estado del inventario tras la ampliación

La base maestra queda en **304 registros de 20 proveedores**. LG Channels pasa a **24 registros**. El workflow de Generador FAST construye los JSON particionados por plataforma y país y los publica como artefacto independiente de GitHub Actions.
