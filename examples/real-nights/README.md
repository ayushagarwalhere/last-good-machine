# Real nights: raw receipts

The per-night receipts behind [`docs/rounds/`](../../docs/rounds), as the desktop driver
([`scripts/real_nights_driver/`](../../scripts/real_nights_driver)) wrote them on 31 Dec 2026.

- `raw/<night>.json`: one receipt per counted night. 25 pre-registered nights (rounds 1–5:
  `{disk-full,installer,shared-deps,ci-tidy,boot}-builtin-{1..5}.json`) and the 5 post-hoc N3
  nights after the repair change (`shared-deps-builtin-isolate-{1..5}.json`, cell `builtin-isolate`).
  Run ids, checkpoint ids, Sprite names, timestamps, actions, checks and model usage are as recorded.
- `raw/journals/<night>.json`: from each night's controller journal (SQLite, not committed) only
  durations, statuses and the final file manifest (path → sha256). The renderer needs the manifest
  for 2 nights (`disk-full-builtin-1`, `installer-builtin-1`) whose receipts predate the driver
  writing `files_changed`; the timings script uses the durations.
- `raw/void/`: the 2 voided attempts, each with a `void_reason`. `ci-tidy-builtin-1.json`
  (`run-d6543f5aa2d0`): the driver crashed on a log line after 8 read-only actions, so N4 night 1
  was re-run. `ci-tidy-claude-code-1.json` (`run-85606b2141b3`): a C1 Claude Code trial with 0 model
  calls, the bench could not reach the Anthropic connector. Both are in the rounds README's "Disclosures".
- `smoke.md`: the live smoke note the rounds README quotes.
- `round6/`: round 6 (31 Dec 2026, laptop-driven by `scripts/round6/`), exported with
  `python scripts/export_real_nights.py .lgm/round6 --out examples/real-nights/round6 --env .env`.
  The 8 night receipts (nights 2–9) and the launcher's `automation.log`.
  `night9-after-approval.json`: night 9 after the round (owner approvals, post-hoc retest, apply, the
  follow-up session), written by `scripts/round6/after_approval.py` from the journal, read-only. Night 1 has no receipt:
  it was an infra failure during seed. No journals: round 6 shares one live controller journal,
  which is not read. `scripts/render_rounds.py` renders the night sections of
  `docs/rounds/real-round-2027-01-01-nye.md` (`round6_md`); they match it verbatim.

## Redaction

    python scripts/export_real_nights.py NIGHTS_DIR --env .env   # re-export from the driver's folder
    python scripts/export_real_nights.py --check --env .env      # scan only, exit 1 on any leak

Keys that could hold a credential or connection id are dropped (`lgm.server.DROP_KEYS`, except
token counts), and host paths, emails, bearer/API keys and every connector id, org/client id, UI
token and Box folder id from `.env` are replaced. The scan prints counts, never values. On the
committed copy every count is 0; the export changed no receipt (the driver had kept them clean),
so the raw files equal the driver's output.

## Rendering the round files

    python scripts/render_rounds.py   # renders into a temp folder and says which files match docs/rounds

`scripts/render_rounds.py` is the generator that wrote the round files, with only its input and
output paths changed (it read the driver's folder and the SQLite journal; it now reads `raw/` and
`raw/journals/`). Against the committed files:

- `real-round-2026-12-31-2.md` … `-5.md`: **byte-identical**.
- `real-round-2026-12-31-n3-isolate.md`: identical except one correction paragraph added by hand at 15:50 IST on
  31 Dec 2026 (the "Similar past incidents" lines were not evidence about recall; see the memory round).
- `real-round-2026-12-31-1.md`: identical except two hand edits made on 31 Dec 2026 after the rounds
  (commit `85859e2`): the title's " (N4 night 1 re-run 05:54–05:59)" and the 4-line **Re-run** quote
  under N4 night 1.
- `README.md`: identical except the hand-written section "Disclosures: timing and one re-run (added
  31 Dec 2026 14:47 IST, after the rounds)" with its commit table (36 lines, same commit).

`--receipts lgm/web/live-receipts.json` also rewrites the real-night rows of the desk's receipt list,
as the original did; it is off by default.

## Other scripts that read these files

    python scripts/sprites_timings.py                        # examples/sprites-timings/
    python scripts/baseline_eval.py examples/real-nights/raw  # reproduces examples/baseline-eval/results.json byte for byte
