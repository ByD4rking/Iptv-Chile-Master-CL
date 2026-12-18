# FAST Generator

Módulo independiente para integrar servicios FAST en el repositorio IPTV, siguiendo el aislamiento arquitectónico de `pluto/`.

## Límites de seguridad y alcance

- No modifica Pluto TV, el generador existente ni las listas maestras.
- No incorpora canales ni URLs inventadas: los catálogos se agregan solo después de verificar la fuente y la disponibilidad regional.
- Solo admite enlaces HTTPS HLS directos (`.m3u8`) y recursos de logo HTTPS.
- No intenta eludir DRM, autenticación, geobloqueos, paywalls ni controles de acceso.
- Si una fuente está vacía o falla, no reemplaza una lista publicada por una salida vacía.
- Cada proveedor se procesa por separado y la lista combinada se genera únicamente con entradas válidas.

## Estructura

```
fast/
├── config/providers.json
├── sources/<proveedor>/channels.json
├── src/generator.py
├── tests/test_generator.py
└── output/                 # listas generadas
```

## Proveedores previstos

Samsung TV Plus, Plex, Roku Channel, Xumo Play, LG Channels, Vizio WatchFree+, TCL TV+, Whale TV+, STIRR y Tubi. La inclusión en la configuración es solo una reserva arquitectónica; **no significa que sus streams estén conectados o verificados**.

## Catálogo de entrada

Cada proveedor puede tener `fast/sources/<id>/channels.json` con un arreglo JSON:

```json
[
  {
    "name": "Nombre del canal",
    "url": "https://servidor/stream/master.m3u8",
    "logo": "https://servidor/logo.png",
    "group_title": "FAST | Películas",
    "language": "spa",
    "region": "LATAM",
    "tvg_id": "identificador.opcional"
  }
]
```

No se deben agregar datos hasta comprobar que la reproducción es legalmente accesible y estable en la región indicada.

## Uso local

```bash
python fast/src/generator.py --check
python fast/src/generator.py
```

La primera orden valida los catálogos sin publicar. La segunda genera `fast/output/<proveedor>.m3u` y `fast/output/fast_all.m3u` cuando existen canales válidos.

## Estado inicial

Base técnica y pruebas. No hay todavía conectores activos ni listas de canales: primero se investigará cada plataforma y se implementarán adaptadores verificables, empezando por Samsung TV Plus y Plex.
