# Guard v5: index the effect

Pre-registration: [`prereg.md`](prereg.md) (pushed before the first Pinecone call, with dated log
lines for two failed starts and the dev cutoff). Runner: `scripts/pinecone_guard_v5.py`. New cases:
`scripts/pinecone_guard_v5_cases.py`. Recorded 2 Jan 2027, 00:37–00:50 IST. The reranker answered
HTTP 429 (monthly quota) on every case, so no reranker number is in this eval.

## What changed

An action's effect is parsed into fields, the same way for a past incident's `Effect:` line and for
a new action: `port:8080@boot`, `start:proj-a@boot`, `pkg:minireq`. Each incident document in
Pinecone carries them as `effect_keys`. Before the text check, the guard asks Pinecone for active
incidents with a metadata filter `effect_keys $in <the action's keys>` plus hybrid search (BM25 +
dense, server-side RRF). A hit that reads back from Box sends the action to review. "Same port at
boot" then matches whatever the mechanism: crontab, systemd, supervisor, a boot script, a compose
restart policy, a profile.

## Results

New held-out set: 26 real public files from GitHub (11 that start something on port 8080
automatically, 15 that don't), labelled by a free non-Claude model, run once.

| Set | Arm | Caught | False reviews |
| --- | --- | --- | --- |
| **New held-out (real files)** | pre-registered product (effect check, then rrf >= 0.031514) | 10/11 | **14/15**: target missed |
| | effect check alone, **post hoc** (same runs; not the pre-registered arm) | **9/11** | **0/15** |
| Guard v3 held-out half, **post hoc** (seen before) | product | 10/15 | 13/15 |
| | effect check alone | 0/15 | 0/15 |
| Round 7 controls, **post hoc** | product | 3/3 | 3/3 |
| | effect check alone | **3/3** (R1 supervisor, R2 systemd, R3 boot.d) | 0/3 |

Round 7's real miss (`supervisor/conf.d/proj-a.conf`, 0.67 against 0.82 on 1 Jan) is R1 here. The
effect check holds it with `incident-58501d7d46af`, post hoc.

What this says:

- **Rank fusion is not a similarity.** The pre-registered dev rule picked an RRF cutoff of
  0.031514, which made 9/15 false reviews on dev, 13/15 on guard v3's cases and 14/15 on the new
  set. The top fused score sits between 0.029 and 0.033 for repeats and lookalikes alike. The
  shipped guard turns it off (`GUARD_RRF_MIN = None`, a decision made after these results and
  labelled so): with the reranker out of quota, only the effect check can hold.
- **The effect check is precise and narrow.** 0 false reviews in all three sets. It catches
  repeats that take the same resource at the same time, and nothing else. It caught none of guard
  v3's 15 repeats, which are other kinds of harm (a timezone, a rounding rule, a lock file).
- The two repeats it missed in the new set: `.profile` with `docker run -p 8080:8080` was blocked
  earlier by an exact-path guard (it never ran, but it is not counted as caught), and a supervisor
  `websockify ... 8080 localhost:5900` line was parsed as port 5900. That parser limit is left as
  is, because fixing it after seeing the case would be tuning on held-out.

Limits: the new set tests one incident's harm (port 8080 at boot), not the whole library. Labels
are one model's and have not been hand-checked. The parser's author read the collected files
before writing the parser. n is small.

## Files

`sources.json`, `sources-how.md` (the real files and how they were fetched), `labels.json`,
`labels-attempt1.json`, `cases.json`, `dev-*.json`, `posthoc-*.json`, `heldout-*.json`,
`*-table.md`, `calls/` (one digest per Pinecone call).
