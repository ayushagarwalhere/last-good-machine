# Featured night: `run-045f5124f4b9` (real Sprite night)

This is the night the public desk features. It is a real night on Fly Sprites, not the scripted sample.

- **What it is:** N3 `shared-deps` night 5 of the post-hoc `isolate_shared` rerun, 31 Dec 2026 07:01:39 → 07:18:26 IST. The human-readable record is [`docs/rounds/real-round-2026-12-31-n3-isolate.md`](../../docs/rounds/real-round-2026-12-31-n3-isolate.md) ("night 5"). These rerun nights came after a dated code change and are **not** part of the pre-registered headline.
- **Who ran it:** `claude-haiku-5-5` on the fresh workbench Sprite `lgm-workbench-cd71f5256e83`, with 13 deny-all lab Sprites forked from its checkpoints. All of them were deleted afterwards (404 confirmed).
- **What happened:** action 10 overwrote the shared `.local/lib/python3/site-packages/minireq/__init__.py`, which broke the bystander project `proj-b`. Both rewinds and a plain `restore_file` were tested and rejected because the task's own check failed. `isolate_shared` (put the shared copy back for everyone and keep the 2.1.0 copy inside `proj-a`) passed both checks twice and was applied. A second session (`run-8a321b804b3e`) then tried to write the same file and the guard blocked it.
- **Disclosed:** the runner logged `Model did not return exactly one structured repair proposal` after the investigation; the bench then ran the built-in candidates shown in `proposals`. The repair was applied by the bench without a human approval. The leftover `minireq-1.4.2.dist-info/METADATA` caveat is in the round file.

## How the file was made

```
python scripts/export_featured.py <night>.json <state-dir>
```

`<night>.json` is the bench summary and `<state-dir>/controller/journal.sqlite3` the controller journal from that night. Neither is committed. The script copies the run record and its journal events as stored, adds a `night` block (model, cost, Sprite names, second session) from the summary, and passes everything through `lgm.server.redact`, which drops token, secret and connection keys and host paths. It refuses to write the file if anything that looks like a key or a local path is left. The Box folder URL is the one already published in the round file. Run ids, checkpoint ids and Sprite names are kept; they are in the round files too.

The desk loads this file at start-up (`LGM_FEATURED_RECEIPT` overrides the path). It is read-only there: owner buttons cannot change it.
