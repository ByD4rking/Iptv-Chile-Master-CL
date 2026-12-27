# Base maestra de catálogo FAST

`catalog.json` es el registro normalizado independiente de FAST. Conserva metadatos por proveedor y país, incluso cuando el proveedor solo expone una guía descriptiva y no una URL reproducible.

## Separación de datos

- `catalog.json`: índice normalizado global de canales y sus fuentes.
- `<proveedor>/channels.json`: exportación descriptiva específica del proveedor (por ejemplo, Plex).
- `../sources/<proveedor>/channels.json`: únicamente señales con URL HLS directa apta para el generador M3U.
- `../output/`: listas generadas; nunca es fuente de verdad.

## Registro de una reproducción

Cada URL HLS debe guardar su fuente de procedencia, país, estado y base de autorización. Estados de autorización:
- `unknown`: no se ha acreditado permiso; no se publica.
- `public_official`: publicada oficialmente para reproducción pública.
- `partner_authorized`: recibida mediante acceso autorizado de partner.
- `redistribution_permitted`: existe permiso documentado para redistribuir.

No guardar cookies, credenciales, tokens de sesión ni enlaces firmados/temporales en Git. Una página de canal no es un manifiesto HLS. Un catálogo descriptivo no se convierte automáticamente en M3U.

## Importar

```bash
python fast/src/catalog_db.py import catalog-export.json
python fast/src/catalog_db.py check
```

El archivo de importación debe contener `provider`, `source_url`, `source_type` y `channels[]`. Cada canal necesita `id`, `name`, `countries[]`; `playback_sources[]` es opcional. Solo se incorporan enlaces HTTPS HLS sin credenciales ni parámetros sensibles. Los enlaces se mantienen como candidatos hasta que su estado y autorización se acrediten.

La importación fusiona por `provider + provider_channel_id`, conserva países y enlaces alternativos diferentes y no borra registros anteriores.
