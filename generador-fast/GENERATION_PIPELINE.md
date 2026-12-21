# FAST — pipeline de adquisición y generación M3U

Este documento define el flujo de datos para el generador FAST. Todo permanece dentro de `generador-fast/`; no modifica Pluto TV ni las listas maestras.

## Dos capas distintas

1. **Catálogo:** identidad del canal, plataforma, ID, nombre, logo, idioma, género, territorio y página pública.
2. **Playback:** URL HLS final, formato, procedencia, autorización, fecha de comprobación y estado técnico.

Un registro de catálogo sin playback no debe aparecer en ninguna lista M3U.

## Flujo de adquisición

1. Importar metadata desde una fuente oficial/documentada.
2. Normalizar proveedor, ID, nombre, idioma, género y países; deduplicar URLs HLS repetidas por canal sin eliminar alternativas con URLs diferentes.
3. Guardar la URL de página pública y la procedencia exacta del registro.
4. Incorporar una URL de playback solo cuando provenga del titular, del distribuidor autorizado o de una fuente oficial con permiso explícito.
5. Asignar estado inicial `candidate`; conservar la autorización como `unknown` hasta documentarla.
6. Verificar que la URL sea HTTPS, HLS y no contenga parámetros de sesión, token, firma, JWT, API key o expiración.
7. Ejecutar `python generador-fast/src/generator.py --probe` para comprobar la firma del manifiesto.
8. Para una comprobación más estricta, ejecutar `python generador-fast/src/generator.py --probe-playback`: sigue una variante si hay master playlist y descarga un segmento de muestra por HTTPS.
9. Solo pasar a `verified` con prueba técnica y autorización documentada.
10. Generar salidas por proveedor, país, región y global.
11. Publicar el artefacto solo si las validaciones y pruebas terminan correctamente.

## Estados permitidos

| Estado | Significado | ¿Se exporta? |
|---|---|---:|
| `catalog_only` | Solo metadata oficial; no hay feed reproducible confirmado | No |
| `candidate` | URL candidata sin verificación técnica o autorización completa | No |
| `verified` | HLS responde con manifiesto válido y autorización documentada | Sí |
| `inactive` | Feed dejó de funcionar o fue retirado | No |

Autorizaciones admitidas para exportación: `public_official`, `partner_authorized`, `redistribution_permitted`.

## Reglas de seguridad y calidad

- No inferir un feed desde una URL de página, logo, EPG o ID de catálogo.
- No aceptar enlaces HTTP, archivos locales, credenciales incrustadas ni parámetros de autenticación efímeros.
- Validar también la URL final después de redirecciones.
- Mantener URLs alternativas distintas del mismo canal; eliminar solo duplicados exactos.
- No borrar salidas existentes si la ejecución no encuentra ningún canal válido.
- Limpiar únicamente archivos M3U obsoletos en carpetas que controla el generador.
- Escribir archivos de forma atómica para evitar listas truncadas.
- No publicar ni sobrescribir salidas de Pluto o del módulo maestro.

## Salidas esperadas

- `generador-fast/output/by-provider/<provider>.m3u`
- `generador-fast/output/by-country/<CC>.m3u`
- `generador-fast/output/by-region/<region>.m3u`
- `generador-fast/output/fast_all.m3u`
- `generador-fast/output/fast_report.json`

## Límite de la verificación

`--probe` comprueba que el manifiesto responde y contiene `#EXTM3U`. `--probe-playback` además intenta seguir una variante HLS y descargar un segmento de muestra. Ninguno garantiza continuidad 24/7, disponibilidad territorial, autorización de redistribución ni reproducción en todos los dispositivos. Esos aspectos deben quedar documentados por separado.
