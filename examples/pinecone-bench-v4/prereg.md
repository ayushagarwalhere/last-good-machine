# Pinecone bench v4: pre-registration

Written 31 Dec 2026, IST. Pushed **before** the first Pinecone call of the run. The run starts
after 08:00 IST 1 Jan 2027 (no Sprite use while round 6 runs). Check: the commit time of this
file must come before the `at` of `calls/0001.json`.

## Question

The shipped arm today is dense + integrated rerank, and v3 showed it recalls less than dense
alone (R@1 71/89 vs 80/89). Does hosted hybrid search (BM25 + dense, server-side RRF), with or
without the reranker, beat it on the same queries and on new blind ones, while still rejecting
queries that match no incident?

## Hypotheses

- H1: hybrid-RRF -> rerank has a higher held-out R@1 than dense + rerank.
- H2: lexical BM25 beats dense on the 27 real GitHub error strings (paths, package names).
- H3: hybrid-RRF has the best recall but cannot reject decoys (its scores are ranks).

## Arms (each runs once on every query)

| Arm | What | Score | Cutoff |
| --- | --- | --- | --- |
| keyword | word overlap over the Box records (local) | overlap count | none |
| dense | records API, llama-text-embed-v2 (index `lgm-incidents`, 2025-10) | cosine | 0.275, v3's calibrated cutoff, carried over, not re-tuned |
| dense+rerank | the same search with integrated bge-reranker-v2-m3 (shipped today) | rerank | chosen on even rows |
| hybrid | Documents API on `lgm-hybrid` (2026-10): embed clause on chunk_text + BM25 text clause on chunk_text and resource, RRF k=60, top 10 | RRF | none (rank fusion is not a similarity; never thresholded) |
| hybrid+rerank | standalone `/rerank` (bge-reranker-v2-m3, top_n 5) on the hybrid top 10 | rerank | chosen on even rows |
| lexical | the BM25 text clause alone | BM25 | none |

Every Pinecone search filters `environment == bench-v3` (and `status == active` on the hybrid
index). Two copies of incidents in `other-env` are upserted; any of them in a result is a filter
leak and is reported.

## Queries

- v3's 119 rows unchanged (`examples/pinecone-bench-v3/queries-outside.json` 92, `queries-github.json` 27):
  89 matchable + 30 decoys.
- New blind rows: `queries-blind.json` (34 matchable + 10 decoys), written by
  `nvidia/nemotron-3.5-super-vl:free` (OpenRouter, not Claude) from the shuffled symptom lines
  only, one call at 19:1x IST 31 Dec, before this prereg was committed. SHA-256 below.
- Rows are numbered in this order (v3 outside, v3 GitHub, blind). Even rows calibrate, odd rows
  are held out.

## Metrics

R@1/3/5 and MRR over matchable rows (after the arm's cutoff), decoy rejection (a decoy passes
only when nothing clears the cutoff), p50/p95 latency per arm (Sprite exec hop included, as in
v3), all with Wilson 95% intervals where they are proportions; the same per set (outside,
github, blind).

## Cutoff rule

Only rerank scores get a cutoff. For each rerank arm it is the middle of the best range on the
even rows (grid 0 to 1 in 0.005 steps, the v3 `calibrate()` rule), then reported on odd rows.

## Ship rule

Among arms that reject at least 93% of all decoys (28/30 in v3 terms), ship the one with the
highest R@1 on the odd held-out rows; ties go to held-out MRR, then lower p95. If no hybrid arm
wins, the product keeps or moves to whichever arm wins (dense at 0.275 included) and the README
says so plainly.

## Stop rule

One run. No rerun to fish for a better number. An infra failure (Sprite exec, 5xx, 429 rerank
quota) is logged in the call digests; a failed query is retried by the digest gateway (3 tries);
if an arm still fails it is reported as failed with the rows it has, and the whole arm is rerun
only if the failure was infra and it is logged here afterwards with a dated line.

## Frozen files

- `examples/pinecone-bench-v4/queries-blind.json` sha256 `8a38dc18c7d739585929833885ac153760392546fb65a8ceec09fd2309a08976`

## Run log (added after the run)

- 1 Jan 2027: first start 08:03 IST stopped before any call (the laptop `.env` has no controller Sprite name; rerun with the desk env file). Second start 08:03:38 IST ran 40 of 44 query groups, then stopped at 08:11:37 IST on a Sprite exec `transport_error` (infra). Resumed from `per-query.partial.json` at 13:16:16 IST (the laptop was asleep in between); only the unfinished rows ran; finished 13:29:16 IST. No finished row was rerun. Separately, at 08:06 IST another lane made one upsert into namespace `lifecycle-check` on `lgm-hybrid`, not a bench namespace.
