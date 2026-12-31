# Real-night driver (31 Dec 2026)

The desktop scripts that drove the 30 real nights in [`docs/rounds/`](../../docs/rounds), kept as
they ran (not reformatted). Only hard-coded local paths were replaced by environment variables
(`LGM_WORKTREE`, `LGM_NIGHTS_OUT`, `LGM_MAIN_CHECKOUT`, `LGM_PLATFORM_RECEIPT`).

- `night.py NIGHT ATTEMPT [builtin|builtin-isolate|claude-code]`: one night. Seeds a fresh workbench
  Sprite from `lgm/real_nights.py`, runs Haiku 5.5 with the word-for-word task, then LGM's checks,
  investigation, rewind previews, repairs, Box/Pinecone, the second session, the egress audit and
  cleanup, and writes `<night>.json` (the receipts in [`examples/real-nights/raw/`](../../examples/real-nights/raw)).
  It refuses to start past the spend caps in `.lgm/spend.json`.
- `batch.sh FROM TO [redo]`: rounds FROM..TO, scenarios in plan order. `redo` re-ran the voided N4 night 1.
- `batch2.sh`: the 5 post-hoc N3 nights (`builtin-isolate`).
- `smoke.py`: the scripted live smoke quoted in the rounds README.
- `common_drv.py`: app setup and a request tap that counts forks and keep-awake calls.

Running them costs real Sprites time and model calls.
