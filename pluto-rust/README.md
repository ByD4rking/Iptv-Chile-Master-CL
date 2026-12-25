# Pluto Rust migration candidate

Implementación Rust aislada y no publicadora del generador Pluto. Python continúa siendo el generador productivo y la ruta de reversión. Esta rama no modifica las listas existentes ni activa Rust en producción.

## Contrato de seguridad

- No escribir en `pluto/output/`, ni alterar ninguna M3U maestra o regional.
- No modificar el workflow productivo `.github/workflows/pluto.yml`.
- Solicitar una sesión JWT nueva por mercado en cada ejecución integral; reutilizarla únicamente dentro de esa ejecución y mercado.
- No reutilizar URLs firmadas antiguas: también se renuevan las URLs de canales preservados.
- Fallar de forma cerrada ante mercados ausentes, catálogos vacíos/incompletos, IDs duplicados, JWT inválidos, auditoría incompleta o fallos del guard.
- La auditoría de calidad Rust no publica archivos.

## Integración implementada

- Crate Rust aislado en `pluto-rust/`, con CI no publicador.
- Catálogo configurado de 30 mercados únicos.
- Cliente regional Pluto, sesión JWT fresca, validación de expiración, reintentos HTTP acotados y fallbacks legacy de catálogo de EE. UU.
- Normalización de canales y reglas de categorías; el mapa de 163 overrides fue comparado con Python sin diferencias.
- Renderizado y validación estructural M3U.
- Orquestador integral no publicador para los 30 mercados, con concurrencia regional limitada y fallo total si falta un mercado.
- Restauración de categoría/grupo y logo desde las M3U regionales previas del propio repositorio.
- Preservación de orden histórico, alternativas con el mismo nombre y rotación de IDs.
- Protección de canales omitidos temporalmente: umbral de cobertura, confirmación de ausencias consecutivas y obtención obligatoria de URL firmada nueva.
- Construcción en memoria de agregados LATAM y Mundial, con exclusiones LATAM, deduplicación, orden histórico y metadatos de país/región.
- Candidatos adicionales incorporados solo después de una auditoría HLS satisfactoria.
- Auditoría HLS concurrente de URLs firmadas únicas, distribución de resultados por identidad regional, reutilización solo de probes exitosos de la misma ejecución, historial compatible con el esquema Python y publication guard.
- Recorrido HLS de manifiestos anidados/variantes, segmentos completos y parciales, firmas multimedia, audio, subtítulos y closed captions.
- CLI: `self-check`, `regions`, `region-check --region <code>` y `all-regions-check`. Los comandos de comprobación generan y validan en memoria; no escriben ni publican playlists.

## Validaciones ya ejecutadas

En el commit `af5fbf8c3f845a8fbdd2b6d6a0196ca864dcc44f`:
- CI Rust: formato, compilación de todos los targets, tests, Clippy, CLI self-check y comprobación de 30 mercados: aprobado.
- Workflow de estabilidad IPTV: aprobado.
- Workflow de sincronización IPTV en rama, incluida reconciliación real y auditoría de la playlist resultante: aprobado.

Estos resultados no demuestran por sí solos paridad completa ni disponibilidad en vivo de los 30 mercados.

## Pendiente antes de declarar la migración lista para fusionar

1. Ejecutar `all-regions-check` en un entorno con acceso real a Pluto y revisar los 30 catálogos, JWT, HLS, historial y agregados.
2. Ejecutar comparaciones reproducibles Python/Rust con fixtures de entrada idénticos, campo por campo: IDs, nombres, URLs (comparación semántica por JWT fresco), categorías, logos, orden, opciones, metadatos regionales y estructura M3U.
3. Añadir o completar pruebas de integración con servidor simulado para boot regional, renovación JWT ante 401/403, 429, 5xx, timeouts y catálogos vacíos/parciales; no considerar cubierto un caso sin prueba ejecutada.
4. Revisar cualquier diferencia o fallo, corregir la causa y repetir todas las validaciones afectadas.
5. Medir rendimiento únicamente después de demostrar paridad funcional.

## Estado operativo

Rust sigue siendo candidato no publicador. Python permanece activo y sin modificaciones por esta migración. No fusionar ni sustituir el generador productivo hasta completar y documentar las validaciones pendientes y realizar una revisión final de los cambios.
