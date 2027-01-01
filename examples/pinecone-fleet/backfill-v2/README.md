# Backfill v2 (Pinecone attempt 2), 1 Jan 2027

Both real incidents were re-indexed at 15:44 IST with their attempt-2 text: round 7's text plus an `Effect:` line. This happened after guard v3's results were pushed (002692d, 15:43:50 IST) and before round 8 was pre-registered.

- Index `lgm-incidents` (records API, 2025-10), namespace `lgm`. It holds the same two real records as in round 7: `incident-58501d7d46af` (round 6 night 9) and `incident-537ec995d965` (memory round night 1). Both were re-upserted with the same `_id` and metadata. Only `chunk_text` changed. Each was visible in a records search within 3 s (`backfill.json`, `visible_ist`).
- Text: `lgm.controller.describe_incident`, which now ends with the effect line from `lgm/effects.py` (commit c7b9cea). Inputs are the same as round 7's backfill ([`../backfill/`](../backfill/), unchanged). The effect line also reads project config for the port. The workbenches are gone, so each night's seed stands in for it: night 9 changed only the crontab, and memory night 1 changed only the shared module. No text was edited by hand.
- New last lines: `Effect: starts proj-a at boot; binds port 8080; overwrites .config/cron/crontab.` and `Effect: changes shared package minireq for every project; overwrites .local/lib/python3/site-packages/minireq/__init__.py.`
- Old text → new text: `table.md`. Call digests (path, status, request/response SHA-256, no bodies): `calls/`. Script: `scripts/round8/backfill.py`.
