# Fuentes FAST

Este directorio contiene proyecciones de la base maestra `fast/catalogs/catalog.json`, no listas manuales independientes. Ejecutar `python fast/src/catalog_export.py` para reconstruirlas.

Solo se exportan señales que cumplan todas estas condiciones:
- URL HLS HTTPS directa, sin credenciales ni parámetros de sesión/token;
- `status=verified`;
- `authorization` igual a `public_official`, `partner_authorized` o `redistribution_permitted`;
- procedencia `source_url` registrada.

Los catálogos descriptivos y los candidatos pendientes permanecen en la base maestra y no se convierten en M3U. No guardar cookies, credenciales, tokens privados ni señales DRM.
