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
- CLI: `self-check`, `regions`, `region-check --region <code>` y `all-regions-check`. Los comandos de comprobación generan y validan en memoria; no escriben ni publican playlists.\n- Harness nuevo `scripts/verify_runtime_parity.py` + fixture compartido: compara campos normalizados, clasificación, orden de canales nuevos y salida M3U entre Python y Rust; se ejecuta en CI después de instalar las dependencias Python.

## Validaciones ya ejecutadas

Estado comprobado sobre el HEAD `ddd7e5dda20b619e1c249783f0c028fd4d7dbe8b` (27-12-2026):

- Workflow `Pluto Rust candidate (non-publishing)`: aprobado. Incluye formato, compilación de todos los targets, tests, Clippy, autochequeo CLI, 30 mercados únicos y comparación de tablas fuente Python/Rust.
- Integración live Pluto `30 markets + HLS`: aprobada en el mismo HEAD. El flujo integral comprobó los 30 mercados y la auditoría HLS sin publicar archivos.
- Sincronización IPTV en rama: aprobada, incluida reconciliación real y auditoría de playlist.
- Sincronización complementaria: aprobada.
- Actualización y verificación de listas IPTV: aprobada.
- Protección de listas críticas y logos: aprobada.
- Estabilidad IPTV y orden fijo de Competencia: aprobados.

Estas ejecuciones prueban que los controles indicados pasaron en ese commit histórico. El harness runtime se añadió después y todavía debe pasar CI sobre el HEAD actual. Su cobertura inicial incluye normalización y M3U con fixtures; **no demuestra todavía paridad integral del generador**, especialmente preservación histórica, restauración de metadatos, rotación de IDs, fallbacks regionales y agregados. Tampoco existe todavía un benchmark comparativo medido. Por tanto, el estado sigue siendo candidato no publicador y no está listo para fusionar.

## Pendiente antes de declarar la migración lista para fusionar

1. Ejecutar `all-regions-check` en un entorno con acceso real a Pluto y revisar los 30 catálogos, JWT, HLS, historial y agregados.
2. Ejecutar comparaciones reproducibles Python/Rust con fixtures de entrada idénticos, campo por campo: IDs, nombres, URLs (comparación semántica por JWT fresco), categorías, logos, orden, opciones, metadatos regionales y estructura M3U.
3. Añadir o completar pruebas de integración con servidor simulado para boot regional, renovación JWT ante 401/403, 429, 5xx, timeouts y catálogos vacíos/parciales; no considerar cubierto un caso sin prueba ejecutada.
4. Revisar cualquier diferencia o fallo, corregir la causa y repetir todas las validaciones afectadas.
5. Medir rendimiento únicamente después de demostrar paridad funcional.

## Estado operativo

Rust sigue siendo candidato no publicador. Python permanece activo y sin modificaciones por esta migración. No fusionar ni sustituir el generador productivo hasta completar y documentar las validaciones pendientes y realizar una revisión final de los cambios.
