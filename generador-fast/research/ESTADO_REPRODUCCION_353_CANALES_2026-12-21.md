# Estado real de reproducción — inventario FAST de 353 canales

Fecha de auditoría: 2026-12-21  
Rama: `feature/fast-generator`

## Resultado comprobado

Auditoría directa de `generador-fast/catalogs/catalog.json`:

| Métrica | Resultado |
|---|---:|
| Registros de canales | 353 |
| Proveedores/plataformas de origen | 21 |
| Registros con alguna URL HLS candidata | 2 |
| Registros `catalog_only` | 351 |
| Registros `verified` | 0 |
| Canales autorizados para exportar a M3U de reproducción | 0 |

Los dos HLS candidatos del catálogo son Televisión Legislativa de El Salvador y Canal Institucional de RTVC Colombia. El candidato salvadoreño falló la prueba de red. RTVC pasó una prueba de manifiesto, variante y segmento, pero su autorización de redistribución sigue como `unknown`. TV Senado y Señal Colombia tuvieron pruebas técnicas positivas documentadas por separado, pero no deben contarse como canales reproducibles/autorizados del catálogo hasta completar la incorporación correcta y la revisión de permisos.

## Por qué la lista de 353 entradas no reproduce

`generador-fast/output/catalogos/ALL.m3u` y las M3U bajo `output/catalogos/PLATAFORMAS/` son índices descriptivos. Sus URLs apuntan a páginas web oficiales o directorios de plataformas (por ejemplo, la portada de Samsung TV Plus), no a manifiestos HLS de cada canal. Por eso el reproductor puede mostrar el nombre, pero al seleccionar el canal no tiene una señal IPTV que reproducir.

No se debe presentar ese archivo como una playlist funcional. Tampoco se debe convertir automáticamente una página web, un ID de catálogo o una URL de reproductor en una supuesta señal HLS.

## Qué hace falta para que reproduzcan

Para cada canal se necesita obtener del titular o distribuidor autorizado:

1. Un feed de reproducción directo compatible (HLS/DASH según el reproductor).
2. Confirmación de que el feed está habilitado para el territorio correspondiente.
3. Permiso para el uso previsto y, si corresponde, redistribución en una playlist externa.
4. Prueba técnica repetida de manifiesto, variante y segmento; además de una prueba audiovisual en un reproductor compatible.

Las plataformas que entregan streams mediante acuerdos B2B, DRM o autenticación no se pueden convertir legítimamente en M3U pública simplemente extrayendo enlaces de sus aplicaciones.

## Decisión de ingeniería

- Mantener los 353 registros en el inventario de descubrimiento, sin borrar metadatos.
- Mantener los catálogos descriptivos separados de las listas de reproducción.
- Exportar a M3U de reproducción solo HLS verificados y con autorización documentada.
- No contar una entrada como “se ve” solo porque su nombre aparece en la lista.
- No alterar Pluto TV, la lista maestra ni sus workflows.
- No fusionar esta rama a `main` sin autorización.

**Conclusión:** el inventario de 353 canales existe, pero hoy no hay 353 señales de reproducción disponibles. El bloqueo principal no es el generador M3U: es la falta de feeds directos y permisos de distribución para la gran mayoría de los canales.
