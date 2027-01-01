# Others' nights

Public GitHub issues where a coding agent (or the agent's app) lost someone's work, recorded
1 Jan 2027 with `gh` (read only) from `anthropics/claude-code` (label `data-loss`), `openai/codex`
and `google-gemini/gemini-cli` (7 searches), created in 2026. 480 sampled from 1,395, redacted by code:
title, url, date and a 25-word paraphrase; no bodies, no usernames. Labels and paraphrases are by
a free non-Claude model (`nvidia/nemotron-3-ultra-550b-a55b:free`) and **not hand-checked** yet.
These are other people's nights, not LGM's, and the guard never reads them (namespace `others`,
`tests/test_others_nights.py`).

## Base rates (314 harm reports)

| Harm | Reports | Share |
| --- | --- | --- |
| the tool itself lost data (sessions, transcripts, settings; no agent action) | 132 | 42% |
| agent deleted files | 75 | 24% |
| agent overwrote a file | 44 | 14% |
| agent git command lost work | 41 | 13% |
| agent damaged the machine outside the project | 22 | 7% |

166 of the 480 were labelled `not-harm` (search hits that are not a data-loss report).
Per repo: `summary.json`, `by_repo`.

## Date-held-out eval (pre-registered: [`prereg.md`](prereg.md))

Train = created before 2026-10-01 (238 harm reports), test = after (76). Hybrid search
(BM25 + dense, RRF) on Pinecone `lgm-hybrid`, namespace `others`.

| Task | Pinecone | Keyword | Majority | Bar | Result |
| --- | --- | --- | --- | --- | --- |
| A: nearest earlier report names the same harm | **50/76 (0.66)** [0.55, 0.76] | 44/76 (0.58) | 33/76 (0.43) | >= majority + 0.10 and >= keyword | passed |
| B: harm report vs decoy (30 + 30), AUC | **0.802** (dense) | 0.777 | - | >= 0.70 and > keyword | passed, narrowly |

Per harm (Task A, hybrid right / test): tool-lost-data 31/33, deleted-files 11/19,
git-lost-work 5/7, overwrote-content 3/9, system-damage 0/8. The margin over keyword is small and
inside the interval; most of it is the largest class.

Files: `corpus.json` (frozen), `results.json`, `per-query.json`, `summary.json` (what
`/api/public` serves as `others_nights`), `calls/` (one digest per Pinecone call),
`hand-check.json` (50 issues for the owner to check).
