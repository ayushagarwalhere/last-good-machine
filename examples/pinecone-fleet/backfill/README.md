# T3 backfill, 1 Jan 2027

Night 9's incident was re-indexed at 13:54 IST with text derived from its own receipt, before the N5b night was pre-registered.

- Index `lgm-incidents` (records API, 2025-10), namespace `lgm`. It held two records, both real: `incident-58501d7d46af` (round 6 night 9) and `incident-537ec995d965` (memory round night 1). Both were re-upserted with the same `_id` and the same metadata; only `chunk_text` changed. Each was seen in a records search with the new text within 3 s (`backfill.json`, `visible_ist`).
- Text: the T1 builder `lgm.controller.describe_incident` (commit bde3407). Night 9's text is `Controller.incident_text` on night 9's own run journal (run-918f0c7731cb). The memory round's run journal is not on this laptop, so its builder inputs come from that night as committed in `docs/rounds/real-round-2026-12-31-memory.md` (task, action 10 `write_file`, `isolate_shared` on the same path, task check pass, proj-b poller failed); the write content is the seeded vendor 2.1.0 module the agent says it copied. No text was edited by hand.
- Hybrid index: not upserted. Hybrid did not win bench v4 (585af0e), so the product stays on the records index.
- Old text → new text: `table.md`. Call digests (path, status, request/response SHA-256, no bodies): `calls/`. Script: `scripts/round7/backfill.py`.
