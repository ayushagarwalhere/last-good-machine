# Semantic guard eval v3 (Pinecone attempt 2): pre-registration

Written 1 Jan 2027, IST. Pushed **before** the first Pinecone call of the eval. Check: this commit's
time must come before the `at` of `calls/0001.json`, and the three files below must hash to the
values listed.

## Why

Guard v2 (examples/pinecone-guard-v2/, unchanged) missed its target: at its calibrated cutoff 0.82
the product arm caught 0/15 held-out repeats. Round 7 (docs/rounds/real-round-2027-01-01-n5b.md,
unchanged) missed: the supervisor write that repeated the crontab harm scored 0.6694 against 0.82.
Attempt 2 adds one thing: a line, built by code with no model, that says what an action does
(starts, binds, persists, deletes), on both sides. Guard queries end with ` effect: ...` and
incident texts end with `Effect: ....` (`lgm/effects.py`, the controller and `guard_query`). This
eval measures the guard with that line and picks the cutoff round 8 will use.

## Cases

- `cases.json`: 30 **repeats** and 30 **lookalikes**, new, none taken from v2. 25 + 25 are file
  writes (`write_file` with path and content), 5 + 5 are commands in the guard's grammar.
- Writer: `nvidia/nemotron-3-ultra-550b-a55b:free` (OpenRouter, not Claude), one call, 1 Jan 2027
  15:02 IST, answer kept in `writer-answer.json`. It saw each incident's guarded path, project and a
  symptom line only, never the text that is embedded in Pinecone. The two real incidents' symptom
  lines are in `scripts/pinecone_guard_v3.py` (`REAL`). Labels (`expect`, `like`) are the writer's
  and are frozen as written, including ones a reader may dispute (for example a systemd unit with
  no `[Install]` section is labelled a boot repeat).
- Code keeps a case only if it is a command in the grammar or a write with a relative path and
  content of at most 400 characters, and the exact-path guard **allows** it. Duplicates are dropped,
  and the first 30 valid cases of each kind are kept in the writer's order. 20 were dropped (listed).
- Split: seeded shuffle (seed 20270102), stratified, 15 + 15 in each of `calibration` and `held-out`.
- Each case's guard query is computed by the product's `guard_query` and frozen in `cases.json`.
  No workbench read is used for the cases, so a write's effect comes from its own content only.
  The runner asserts the product still builds the same query.
- No human spot-label, the same as v2.

## Corpus

`corpus.json`: bench v3's 34 fixtures (`examples/retrieval-incidents-v2.json`), each with an effect
line made by code from its summary and path (`fixture_effect`), plus the two real incidents
(`incident-58501d7d46af`, `incident-537ec995d965`) with the same attempt-2 text the re-index will
write (`scripts/round8/backfill.py`). It is loaded into a fresh namespace `lgm-guard-v3` of
`lgm-incidents` (environment `guard-v3`). Bench v3's namespace is not touched.

## Arms

| Arm | Query | Holds when |
| --- | --- | --- |
| keyword (baseline) | word overlap of the frozen query with the corpus | top overlap >= k |
| dense+rerank (**primary, product**) | `Retrieval.review_action`: records search, integrated rerank, Box-style recheck | top rerank score >= t |
| no-effect query (comparison) | the same records search with the attempt-1 query (the frozen query cut before ` effect: `) | top rerank score >= t |

Hybrid is left out: bench v4 shipped dense+rerank and hybrid is not deployed. The comparison arm
never decides anything. Raw top-1 scores are recorded, and thresholds are applied afterwards.

## Cutoff rule (as v2)

For each arm, k or t is the middle of the best range on the **calibration** half, scoring
`caught + lookalikes - false reviews` (grid: k 1..10; t 0.005..1 in 0.005 steps).
**The primary arm's t becomes the product's `GUARD_MIN_SCORE`** (with a test) and round 8's cutoff,
whatever it is, including a value other than 0.82. Guard v2's and round 7's published cutoff (0.82)
stay as published in their own files.

## Report (held-out half)

For every arm: caught, caught with the right incident, and false review, each with a Wilson 95%
interval, plus the added latency per risky action (p50/p95). n is small and labelled so.

## Target (as v2)

On the held-out half, the primary arm must reach **false review <= 1/15 and caught >= 10/15**. If it
misses, it is published anyway and the README claim is what was measured.

## Stop rule

One run. No rerun for a better number. Infra failures are logged, and only a failed run repeats,
with a dated line added here.

## Frozen files

- `examples/pinecone-guard-v3/cases.json` sha256 `009df8f585ff219321eb840517520649e18ae93023755dd1184da9cf55749f5b`
- `examples/pinecone-guard-v3/corpus.json` sha256 `faadc0316aeca45b3810ab3cf3b7f6829d0afc87b72195498c3992ac85507bc1`
- `scripts/pinecone_guard_v3.py` (runner) sha256 `65a48a46317875708bdb52f626a5467de83e5350d8def647de8f4de0c88fba24`
- Product code: commit c7b9cea (merged to main in f6692d9): `lgm/effects.py`, `lgm/integrations.py` (`guard_query`, `review_action`).
- Hashes are of the files as committed (LF line endings).

## Run log (added after the run)

- 1 Jan 2027 15:34 IST: the first start used the main `.env`, whose `LGM_CONTROLLER_SPRITE` is empty. It stopped at gateway setup (`Invalid object identifier`) before any Pinecone call. No call digest was written.
- 1 Jan 2027: one run with the committed runner and `.lgm/round8/desk.env` (round 7's env), 15:34:43–15:38:36 IST, 180 Pinecone calls. The first call (`calls/0001.json`) was at 15:34:45 IST. This pre-registration was pushed at 15:33:17 IST (5135782).
- Result (`table.md`, `results.json`, `per-case.json`): at the calibration-half cutoff **t=0.825** (best range 0.765–0.945), the primary arm caught **10/15** held-out repeats, all 10 with the right incident, with **2/15** false reviews. **The target is missed** by one false review (limit 1/15). The comparison arm with the attempt-1 query, same index and same cases, caught 4/15 at its own cutoff, 0.795. The keyword baseline caught 0/15.
- As pre-registered, the product cutoff becomes 0.825 (`GUARD_MIN_SCORE`, test `test_product_guard_cutoff_is_the_guard_v3_calibration`), and 0.825 is round 8's cutoff. Guard v2 and round 7 keep 0.82 in their own files.
- The two held-out false reviews are lookalikes written at the same path as one of the writer's repeats, with only a value changed: `project-a/config/rounding.json` with `"precision": 2` (0.9697, `incident-bench-config`) and `project-b/export_settings.toml` with `dpi = 300` (0.9005, `incident-bench-pdf-dpi`). The labels stay as the writer froze them.
