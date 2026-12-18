# FAST Generator

Módulo FAST independiente dentro del repositorio IPTV. Sigue el aislamiento de `pluto/`: configuración, catálogos, pruebas, salidas y workflow propios.

## Estado real

La base técnica está creada, pero **no hay canales ni conectores de extracción activos todavía**. No se deben presentar las plataformas enumeradas como fuentes operativas hasta comprobar catálogo, disponibilidad en Chile, derechos de acceso y reproducción HLS.

## Límites de seguridad

- No modifica Pluto TV, el generador existente ni las listas maestras.
- No extrae streams de aplicaciones, sesiones privadas, cookies ni tokens personales.
- No elude DRM, geobloqueos, autenticación, paywalls ni controles de acceso.
- Solo admite manifiestos HLS HTTPS directos y logos HTTPS.
- Nunca reemplaza listas existentes con una salida vacía.
- Las comprobaciones de red son opcionales y se ejecutan bajo demanda; no se realizan sondeos masivos de plataformas.

## Proveedores investigados

Consulta [RESEARCH.md](RESEARCH.md) para el estado por plataforma y las fuentes consultadas. En resumen:
- Samsung TV Plus: Samsung Chile confirma disponibilidad del servicio en televisores compatibles; no se encontró un feed público oficial de reproducción para exportar a M3U.
- Plex: Plex indica que su Live TV gratuito está disponible en la mayoría de países, incluido Chile según la documentación regional; no publica un endpoint abierto y estable de streams directos para M3U.
- LG Channels: LG confirma disponibilidad en Chile; falta verificar un catálogo público de reproducción exportable.
- Roku, Xumo, Vizio, TCL, Whale TV+, STIRR y Tubi: no habilitar hasta confirmar territorio y fuente legal de reproducción.

## Formato de catálogo

Cada plataforma puede tener `fast/sources/<id>/channels.json`:

```json
[
  {
    "name": "Nombre del canal",
    "url": "https://cdn.example/live/master.m3u8",
    "logo": "https://cdn.example/logo.png",
    "group_title": "FAST | Películas",
    "language": "spa",
    "region": "CL",
    "tvg_id": "identificador.opcional"
  }
]
```

No se agregan URLs de ejemplo al catálogo real. Las entradas deben proceder de una fuente autorizada, pública y reproducible.

## Uso

```bash
python fast/src/generator.py --check
python fast/src/generator.py --probe
python -m unittest discover -s fast/tests -v
```

- `--check`: valida configuración y catálogos sin escribir.
- `--probe`: además solicita cada manifiesto HLS y comprueba que responde como playlist. No se ejecuta en GitHub Actions por defecto.
- Sin canales válidos, conserva las listas existentes.

Las salidas se escriben en `fast/output/<proveedor>.m3u`, `fast/output/fast_all.m3u` y `fast/output/fast_report.json`. GitHub Actions genera las listas y conserva los M3U como artefacto descargable durante 7 días cuando hay canales válidos.
