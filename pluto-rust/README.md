# Pluto Rust migration candidate

This directory is an isolated Rust candidate. It is **not** the production generator.

## Non-negotiable safety rules

- The current Python generator under `pluto/src/` remains unchanged and is the production fallback.
- This crate must not write to `pluto/output/`, publish artifacts, commit generated playlists, or modify any master M3U.
- Do not wire this crate into `.github/workflows/pluto.yml` until parity and operational tests pass.
- Every full generation run must obtain fresh regional Pluto JWTs, even when previous tokens are still valid. A token may be reused only within the same run and region.
- Keep all existing region coverage, channel IDs, ordering, group metadata, logos, HLS checks, retry limits, and publication guards.
- Any incomplete catalog, failed HLS audit, unexplained playlist diff, or failed test must fail closed.

## Migration sequence

1. Capture and document Python behavior from `pluto/src/client.py`, `generate_multiregion.py`, `health.py`, `channels.py`, `regions.py`, and `playlist.py`.
2. Port the regional client and fresh-JWT lifecycle.
3. Port catalog normalization and channel metadata preservation.
4. Port HLS master/variant/segment/partial-segment auditing and bounded retries.
5. Port playlist rendering and publication guards; initially render only to temporary test locations.
6. Add fixture-based parity tests and mock-server tests for success, 429, 5xx, timeouts, invalid JWTs, empty catalogs, malformed manifests, and missing segments.
7. Run Python and Rust against the same captured fixtures and compare exact channel IDs, order, metadata, logos, and URL structure. Compare signed URLs semantically where tokens are intentionally fresh.
8. Benchmark identical workloads. Performance improvement is accepted only if correctness and coverage remain equal or better.
9. Only after all gates pass, propose a separate reviewed workflow change. Keep Python available as rollback until Rust has completed a sustained successful production period.

## Current status

Scaffold only. API boot, catalog retrieval, HLS audit, M3U rendering, parity tests, and production integration are not implemented. The CLI self-check does not contact Pluto and cannot publish anything.
