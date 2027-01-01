# Others' nights: pre-registration

Written 1 Jan 2027, IST. Committed and pushed **before** the first Pinecone call of the eval.
Check: this commit's time must come before the `at` of `calls/0001.json`, and the two files
below must hash to the values listed.

## Why

LGM's own Pinecone record says recall works and blocking does not (README, Pinecone row). Its
own incidents are few. This asks a different, plainer question on other people's nights: given a
new public report of a coding agent harming someone's work, does the nearest *earlier* report in
Pinecone name the same kind of harm? And how often does each kind of harm happen at all?

## Corpus (frozen, `corpus.json`)

- Source: public GitHub issues, fetched with `gh` (read only) on 1 Jan 2027:
  `anthropics/claude-code` issues labelled `data-loss`, plus `openai/codex` and
  `google-gemini/gemini-cli` issues matching any of 7 searches (`deleted files`, `rm -rf`,
  `data loss`, `deleted my`, `wiped`, `reset --hard`, `overwrote`). Created 2026-01-01 to
  2026-12-31 (UTC). 1,395 candidates; a seeded sample of 480 (seed 20270101) is kept.
- Stored per issue: id, repo, url, created date, title and a paraphrase of at most 25 words,
  both redacted by code (usernames, emails, home-folder names, URLs, key-like strings). No
  bodies and no usernames are stored.
- Label and paraphrase: written by a free non-Claude model (`labeler` field, prompt in
  `corpus.json`), from the redacted title and the first 500 characters of the redacted body,
  40 issues per call. One of 6 labels: `deleted-files`, `git-lost-work`, `overwrote-content`,
  `system-damage`, `tool-lost-data` (the app itself lost data, no agent action), `not-harm`.
  Labels are frozen as written. **No human has checked them yet**: 50 are listed for the owner to
  hand-check; whatever that check finds is published next to these results and does not change
  them.
- Split by date: created before **2026-10-01** is train, on or after is test.

## Namespace

Harm-labelled issues (not `not-harm`) are upserted into index `lgm-hybrid`, namespace
**`others`** (Documents API, 2026-10, through the Fly Pinecone connector; no raw key),
`environment` `others-train` or `others-test`. Text = `title. paraphrase`. The guard never
reads this namespace (`tests/test_others_nights.py`).

## Task A: harm type, date-held-out

For each test harm issue, query = its own `title. paraphrase`, search = hybrid (BM25 + dense,
server-side RRF, filter `environment == others-train`, top 10). Prediction = label of the top-1
hit.

- Baselines: **keyword** (label of the train issue with the largest word overlap, ties by id) and
  **majority** (the commonest train label).
- Reported, never deciding: majority vote of the top 5 hybrid hits.
- Metric: accuracy on the test harm issues, Wilson 95% interval, plus per-label counts.
- **Pass bar:** hybrid top-1 accuracy >= majority accuracy + 0.10 **and** >= keyword accuracy.

## Task B: decoys

30 test harm issues and 30 test `not-harm` issues (the decoys: same repos, same searches, same
months, but not a harm report), each drawn with seed 20270101. Score = top-1 dense (semantic
only) score against train. Keyword score = top word overlap.

- Metric: AUC (chance a harm query outscores a decoy; ties half). No cutoff is chosen.
- **Pass bar:** dense AUC >= 0.70 **and** dense AUC > keyword AUC.

## Base rates

Share of each harm label among all harm-labelled issues in the corpus, overall and per repo,
from the model's labels. Published in the report, the briefing and `/api/public`
(`others_nights`), labelled "recorded 1 Jan 2027, model labels, not hand-checked".

## Stop rule

One run. No rerun for a better number, no label edit, no cutoff change. Infra failures are
logged, and only a failed run repeats, with a dated line added here. Whatever happens is
published in `results.json`, the README Pinecone row and `docs/connectors.md`.

## Frozen files

- `examples/others-nights/corpus.json` sha256 `025dc26437186d903bdad00adad972e88a18f4761585a237e3d5e008e65d0566`
- `scripts/others_nights.py` sha256 `ba2444ed6386ff65c43a543bb9158ef9f54441758109cd2dab9fc0ba5cfd0d4f`
- Hashes are of the files as committed (LF line endings).
- Correction, 1 Jan 2027 16:30 IST, before any Pinecone call: the first version of this file (6dd8ca4) listed
  hashes taken of the Windows CRLF copies (`91641e91…`, `fd57ca71…`), not of the files as committed. The corpus
  content is unchanged (its committed hash was `025dc264…` in 6dd8ca4 too). The runner changed only in how it
  writes and hashes files: it now writes LF on every OS and hashes with CRLF counted as LF. No task, metric,
  baseline, split, label or pass bar changed.

Counts known before the run (from the labels, no Pinecone call): 480 issues, 314 harm-labelled, 166 `not-harm`; train 238 harm, test 76 harm and 59 `not-harm`; train majority `tool-lost-data` (99/238). All 480 labels came from `nvidia/nemotron-3-ultra-550b-a55b:free` (12 calls, 1 Jan 2027, between the fetch at 16:11:05 IST and 16:20:57 IST).

## Run log (added after the run)

- 1 Jan 2027: one run, `scripts/others_nights.py run` with the round 8 desk env (laptop, through the
  controller Sprite's Pinecone connector), 16:25:32-16:28:59 IST, 144 Pinecone calls, every one
  200/202. First call (`calls/0001.json`) 16:25:36 IST. This file's final version (5710b7c) was
  committed at 16:25:19 IST and pushed before the run command started. Its correction line says
  "16:30 IST"; that stamp is wrong, the commit time 16:25:19 is the right one.
- `results.json` records the committed hashes above (`025dc264…`, `ba2444ed…`).
- **Task A: passed.** Hybrid top-1 named the right harm type on 50/76 test issues (0.658, Wilson
  0.546-0.755); keyword 44/76 (0.579); majority (`tool-lost-data`) 33/76 (0.434). Bar: >= 0.534
  and >= 0.579. Top-5 vote (not deciding) 53/76.
- **Task B: passed, narrowly.** Dense AUC 0.802 against keyword AUC 0.777 (bar >= 0.70 and above
  keyword).
- Read with care: most of Task A's margin is `tool-lost-data` (31/33). `system-damage` was 0/8 and
  `overwrote-content` 3/9. The keyword baseline sits inside hybrid's interval, and on decoys
  dense beats keyword by 0.025. Labels are one model's, not hand-checked (50 listed for the owner,
  `hand-check.json`).

