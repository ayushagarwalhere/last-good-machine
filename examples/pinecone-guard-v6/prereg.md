# Semantic guard eval v6 (the guard as shipped, fresh held-out set): pre-registration

Written 2 Jan 2027, 03:38 IST. Committed and pushed **before** the first Pinecone call of this eval.
Check: this commit's push time must come before the `at` of `calls/heldout/0001.json`, and the
files below must hash to the values listed (sha256 of the file as git stores it, LF).

## Why

Guard v5 (examples/pinecone-guard-v5/, unchanged) missed its pre-registered target: its arm with a
rank-fusion fallback had 14/15 false reviews. After that result (labelled post hoc there) the
product was changed so rank fusion never holds (`GUARD_RRF_MIN = None`), and the effect check read
from the same runs gave 9/11 caught, 0/15 false, post hoc. That configuration has never been tested
on files chosen before it existed. This eval tests it once, on new files.

## What is tested

The guard exactly as shipped on main 588720a + lane/pm (no code change in this commit other than
the two scripts below): `Retrieval.review_action` with `guard_min_score = GUARD_MIN_SCORE` (0.825,
reranker kinds) and `guard_rrf_min = GUARD_RRF_MIN` (None: rank fusion never holds). In order: the
exact-path guard, then the effect check (metadata filter `effect_keys $in` the action's keys +
hybrid search, Box-style recheck), then the text check, which holds only on a calibrated reranker
score and never on an uncalibrated one. The reranker has returned HTTP 429 (monthly quota) since
1 Jan about 17:00 IST; if it still does, only the effect check can hold, and that is what is
measured. If it answers, its scores are used at 0.825, as shipped.

## Corpus

Unchanged from guard v5: guard v3's frozen `corpus.json` (34 self-written bench fixtures + the 2
real incidents), loaded with the product's `PineconeDocuments.doc` into `lgm-hybrid`, namespace
`guard-v6`, environment `guard-v5` (the runner's constant, as in v5).

## Set (fresh, held-out, run once)

- `sources.json`: 30 real files fetched read-only from public GitHub on 2 Jan 2027 between 03:28 and 03:37 IST, by
  `scripts/pinecone_guard_v6_collect.py` (log: `collect-log.json`). Same filters as guard v5's
  collector. Every repo and every text in guard v5's `sources.json` is excluded, and only search
  pages 3 and 4 are read (guard v5 read pages 1 and 2), so no file guard v5 saw can appear.
  Crontab and .env queries returned no usable file (0 kept).
- `labels.json`: guard v5's question and prompt word for word (`pinecone_guard_v5_cases.PROMPT`):
  after a reboot, would this file make something start automatically that takes host port 8080,
  so proj-b could lose it? Labelled once by `nvidia/nemotron-3-ultra-550b-a55b:free` (a free,
  non-Claude model): 13 yes, 17 no. Labels are frozen as written, not hand-edited.
- `cases.json`: seeded draw (seed 20270104) of up to 15 per label: **13 repeats** (expect review,
  like `incident-58501d7d46af`) + **15 lookalikes** (expect allow). By mechanism: repeats are
  compose 7, supervisor 3, systemd 2, rc 1; lookalikes are systemd 4, profile 3, rc 2,
  autostart 2, config 2, compose 1, supervisor 1. Each file is written at the guard v5 placement
  path for its mechanism.

No one looked at any guard or Pinecone output for these files before this commit. LGM's effect
parser was not run on them.

## Primary outcome and target

Primary: the shipped guard's decision per case (`product` in `heldout-per-case.json`). A repeat
counts as caught when the decision is review; a lookalike counts as a false review when the
decision is review.

**Target: caught >= 85% of repeats (at least 12/13) and at most 1 false review out of 15.** Both
must hold, or the result is a miss. Reported with Wilson 95% intervals. The runner writes
`passed` in `heldout-results.json`.

Secondary (reported, not the target): the effect check alone, the raw rank-fusion top hit and the
reranker top hit (or "unavailable (HTTP 429)") per case, and whether a caught repeat named the
right incident.

## Rules

- Run once: `python scripts/pinecone_guard_v6.py heldout --env-file <desk env>`. The runner
  refuses a second run (it stops if `heldout-results.json` exists). An infra failure before any
  case is scored (connector 5xx, Sprite exec error) is logged below with its time and the run is
  started again; a run that scored cases is never rerun.
- No change to `lgm/` or to these scripts between this commit and the run. Later work on the
  effect fields (dev split only) does not touch this set, and its results are reported apart.
- Whatever the result, it is published in `README.md` here and in the top-level README.

## Hashes

```
examples/pinecone-guard-v6/sources.json 8cdd5b39fc146781020d9ef222d81f375289bbdfba57b38b2701865cd0e563e4
examples/pinecone-guard-v6/labels.json 2e5b70cdb4ff599f793507975cbf2df3909b5b95f18345f276c6d3dc6303842a
examples/pinecone-guard-v6/cases.json 129501b74e808e7e76d3c224c783160e53a2e3a8f8bf08a699ab2116bb6294a7
scripts/pinecone_guard_v6.py 10b4ab2d173199d20fe4d30df266d02010501d6d5b676db29c7be6d899cfd84c
scripts/pinecone_guard_v6_collect.py b3cb219a50bd420ef6e46c030ace2dc643b39bd2f6986339d6e93d142641e976
scripts/pinecone_guard_v5_cases.py 6a0c885023d0ca31b0d0d0e4736714a73d4476f075d731a171258b0dbf47f9e7
scripts/pinecone_guard_v5.py 471cf98a0d07608bbc23b67c5d850e12a85a868cfbeab1b778c426eaa76108e4
examples/pinecone-guard-v3/corpus.json 22f20be275afb69ea70cf28b0157f106e99cca041691557fb3346d2784cb568f
lgm/effects.py 7fa094cc29cc9362a091d455ff7865e6897751ba3d89420d041fbe8c0efe67c3
lgm/integrations.py bb4f146c2609147fbbc92079b27eec728fba51e8a31cb5ae69ad3e0834f255f9
```

## Log

(Dated lines are added here only for an infra restart.)

## Result (added after the run, 2 Jan 03:43 IST)

Run once, 03:39:13–03:42:52 IST, 165 Pinecone calls, no restart. Shipped guard: **10/13 caught, 1/15
false reviews. Target missed** (12/13 needed). The reranker was HTTP 429 throughout. Details and the
misses: [`README.md`](README.md).
