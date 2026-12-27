# Plex FAST — catálogo oficial de metadatos

Plex publica una especificación FAST y comparte exportaciones JSON de catálogo con partners mediante un enlace y API key. Las exportaciones se actualizan periódicamente. La especificación incluye ID inmutable, países, géneros, títulos, logos y una URL de página pública del canal.

**Importante:** esa URL es una página de reproducción de Plex, no una URL HLS directa. El catálogo documentado no entrega una URL M3U/HLS reutilizable. Este importador conserva los metadatos y deja `playback_url` vacío; no inventa direcciones ni intenta extraer sesiones privadas.

## Uso

1. Obtener legalmente una exportación FAST de Plex con acceso de partner autorizado.
2. Guardarla localmente como JSON.
3. Ejecutar:

```bash
python fast/src/plex_catalog.py /ruta/al/plex-fast-catalog.json
```

Salida: `fast/catalogs/plex/channels.json`.

Fuentes:
- Especificación oficial: https://catalogs-docs.plex.tv/catalog_fast/
- Documentación general: https://catalogs-docs.plex.tv/

El catálogo resultante es un inventario descriptivo, no una playlist M3U. Solo se generarán listas reproducibles cuando exista una fuente de reproducción pública/autorizada independiente.
