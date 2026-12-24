# Pluto Rust migration candidate

This is an isolated, non-publishing Rust implementation. Python remains the production generator and rollback path.

## Safety contract

- Never write to `pluto/output/` or alter any master M3U from this candidate.
- Never change the production workflow `.github/workflows/pluto.yml` until parity and operational gates pass.
- Obtain a fresh Pluto session JWT for every region on every generation run. Reuse is allowed only inside the same run and region.
- Preserve all 30 configured markets, catalog metadata, logos, category overrides, ordering, HLS checks, retries, and publication guards.
- Any incomplete catalog, invalid JWT, failed HLS audit, unexplained diff, or failed test must fail closed.

## Implemented in this candidate

- Regional Pluto boot and fresh JWT validation (including expiry margin).
- Service catalog retrieval and the US legacy guide/catalog fallbacks.
- Bounded HTTP retries for transport errors and 429/500/502/503/504, including capped numeric/HTTP-date Retry-After handling; connect timeout matches the Python client.
- Channel normalization and all 163 exact-name category overrides; the JSON mapping was compared key-by-key with Python and had zero missing, extra, or differing entries.
- M3U serialization and structural validation.
- HLS manifest traversal, variant selection, partial-segment handling, nested-manifest detection, media-signature checks, and the Python connect/read timeout envelope.
- HLS probe retry and independent confirmation entrypoints, with regression tests for playlist and track parsing.
- Health-history model with atomic JSON persistence, diagnostic scoring, exponential cooldown, regression/recovery accounting, and publication-guard thresholds.
- Historical playlist-order preservation ported from Python: exact channel IDs retain their slots, unique unchanged names handle ID rotation, same-name alternatives stay beside the original, and unmatched additions follow canonical category/number ordering. Regression tests cover order, alternatives, ID rotation, and ambiguous names.
- Previous regional playlist metadata restoration for category/group and logo, matched by exact ID or unique normalized channel name.
- Temporary-absence preservation primitive: requires at least 80% catalog coverage, confirms disappearance over three complete runs, and demands a freshly signed URL before retaining a missing channel. Partial catalogs do not advance absence counters.
- Concurrent global HLS audit primitive: validates every channel identity and signed URL, probes each distinct URL once, fans shared results back to per-channel history, reuses only successful preverified results from the same run, preserves audio/subtitle/caption metadata, and fails closed on incomplete/corrupt history. Includes tests for URL fan-out, identity validation, and atomic persistence.
- Catalog floor, channel-ID comparison, and JWT URL validation helpers.
- `self-check`, `regions`, and live `region-check --region <code>` CLI commands. The live command fetches one regional catalog, renders and validates an M3U in memory, checks JWT expiry, and never writes or publishes files.

## Still required before migration can be called complete

1. Port and verify the full Python regional orchestration, including all 30 regions, retry/rate-limit behavior, and US fallback semantics.
2. Wire historical absence confirmation/state, reference-playlist metadata/logo/category restoration, and ordering/preservation into the full regional generation path; the isolated primitives are not yet invoked by a full-run orchestrator.
3. Complete HLS parity: bounded retries and confirmations, all distinct signed URLs, audio/subtitle metadata, and integrate the health primitives into a full concurrent audit with Python-equivalent identity/history semantics.
4. Implement a non-publishing full-run orchestrator with controlled concurrency and temporary outputs.
5. Add mock-server tests for boot, fresh JWT per region/run, 401/403 renewal, 429, 5xx, timeouts, empty/partial catalogs, and HLS failure modes.
6. Run exact fixture comparisons against Python for IDs, names, categories, order, logos, regional metadata, and M3U structure. Compare signed URLs semantically because JWTs must be fresh.
7. Execute live regional checks and full non-publishing integration runs; measure performance only after parity is established.
8. Keep Python as production fallback until all gates pass and a separately reviewed production cutover is approved.

## Current operational state

Rust is not production-ready and is not connected to the publishing workflow. The live regional command is an integration probe, not a complete 30-market generation. CI success alone does not establish parity. Do not merge this PR or switch production to Rust until every gate above is demonstrated.
