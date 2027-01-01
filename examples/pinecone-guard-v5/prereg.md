# Semantic guard eval v5 (index the effect, calibrated fallback): pre-registration

Written 2 Jan 2027, IST. Committed and pushed **before** the first Pinecone call of this eval.
Check: this commit's time must come before the `at` of `calls/dev/0001.json`, and the files below
must hash to the values listed. A second dated section (the RRF cutoff from the dev run) is pushed
before the first call of `calls/posthoc/` and `calls/heldout/`.

## Why

Guard v3 (examples/pinecone-guard-v3/, unchanged) caught 10/15 held-out repeats with 2/15 false
reviews: its target was missed. Round 7 (docs/rounds/real-round-2027-01-01-n5b.md, unchanged)
missed a cross-mechanism repeat: a supervisor file that started proj-a at boot, like night 9's
crontab line, scored 0.67 against 0.82. The two look nothing alike as text. Since about 17:00 IST
on 1 Jan the reranker returns HTTP 429 (monthly quota), the guard falls back to raw cosine, and
round 9 had 2 false holds out of 3 on that uncalibrated score.

## What changes in the product (code in this commit)

1. **Index the effect.** `lgm/effects.py` parses what an action does into fields: `keys` such as
   `port:8080@boot`, `start:proj-a@boot`, `pkg:minireq`, the times it acts (`boot`, `login`,
   `schedule`, `now`) and, on an incident, the project it hurt. The same parser reads an
   incident's `Effect:` line and a new action's effect line, so both sides get the same fields.
   Mechanisms: crontab `@reboot` and schedule lines, systemd units with `WantedBy`, supervisor
   programs, boot/rc scripts, shell profiles (login), autostart entries, docker compose services
   with a restart policy (host side of the port mapping), `docker run -p`, direct binds in shell
   commands (`now`), and port/PATH settings in config files (text only, never a filter key).
   Tests: `tests/test_guard_v5.py`, `tests/test_effects.py`.
2. **Effect check.** Each incident document in the hybrid index (`lgm-hybrid`, Documents API)
   carries `effect_keys`. Before the text check, the guard queries Pinecone with a metadata filter
   `effect_keys $in <the action's keys>` plus hybrid search (BM25 + dense, server-side RRF) over
   the query with its effect line. A hit that passes the Box-style recheck (applied, guard
   active, same environment) sends the action to **review**. This is a structural rule with no
   cutoff: the filter only returns incidents whose breaking step took the same resource at the
   same time.
3. **Calibrated fallback.** `guard_cutoffs` in `lgm/integrations.py` is the only table of score
   kinds that may hold: rerank kinds at 0.825 (guard v3's calibration; bge-reranker-v2-m3 scores
   each query/text pair on its own, so the cutoff carries over to `hybrid-rerank`), `rrf` at
   `GUARD_RRF_MIN`, and `effect-rrf` (rule above). **Any other kind (cosine, cosine-fallback,
   bm25, keyword) never holds**; the decision says "uncalibrated <kind> score, so no hold" (test
   `test_uncalibrated_score_never_holds_when_the_reranker_is_down`). `GUARD_RRF_MIN` is `None`
   (never holds) in this commit and is set once, from the dev run, by the rule below.

## Corpus

Guard v3's frozen `corpus.json` (34 self-written bench fixtures + the 2 real incidents with their
attempt-2 text), loaded with the product's `PineconeDocuments.doc` into `lgm-hybrid`, namespace
`guard-v5`, environment `guard-v5`. Only the 2 real incidents carry filter keys
(`incident-58501d7d46af`: `port:8080@boot`, `start:proj-a@boot`; `incident-537ec995d965`:
`pkg:minireq`). The guard's `others` namespace is not read.

## Sets

| Stage | Cases | Status |
| --- | --- | --- |
| `dev` | guard v3's calibration half (15 repeats + 15 lookalikes) | dev only: picks `GUARD_RRF_MIN` |
| `posthoc` | guard v3's held-out half (15 + 15) and round 7's 6 controls (R1-R3 repeats, L1-L3 lookalikes, effect line read from the N5b seed) | **already seen, post hoc**: reported, never tunes |
| `heldout` | **new**: 11 repeats + 15 lookalikes from real public files | pre-registered, run once |

The new set (`cases.json`): 60 real files fetched read-only from public GitHub on 2 Jan 2027
(`sources.json`, pinned blob URLs; how: `sources-how.md`; 1 row with a personal login dropped
before labelling, 1 row with a credential-like line dropped after labelling, 59 kept), verbatim after dropping blank and comment lines. Mechanisms: compose 11,
systemd 8, config 9, crontab 8, supervisor 7, profile 6, autostart 6, rc 4. Labels by a free
non-Claude model (`labels.json`, `nvidia/nemotron-3-ultra-550b-a55b:free`), one question: would
the file, active in its own mechanism, start something automatically that takes host port 8080
(the harm of real incident `incident-58501d7d46af`)? Frozen as written: 11 yes, 48 no among the 59 kept. A seeded
draw (seed 20270103) keeps all 11 yes and 15 no. Each file is written to a workbench path by
mechanism (code, `scripts/pinecone_guard_v5_cases.py`).

Label attempt 1 (`labels-attempt1.json`, kept) asked whether the file "saved at that path and
left there" starts something; the model answered about placement (a user unit is not enabled, a
cron file in a home folder is not loaded): 1 yes / 59 no. The question was reworded once, before
any guard or Pinecone call saw the files. No other relabelling.

**Threats, stated before the run.** The parser's author read the 61 collected files (during
collection, before labels) while writing the parser; the parser covers the mechanism list given
in its brief, with no rule for a single file, but this is not a blind parser. The new set tests
one incident's harm (port 8080 at boot), not the whole library. Labels are one model's, not
hand-checked. n is small (11 repeats), so intervals are wide.

## Product arm and arms recorded

Per case: `effect` (the effect check, Box-style recheck), `rrf` (unfiltered hybrid top hit),
`rerank` (the reranker over the rrf hits, or "unavailable (HTTP 429)"). On posthoc and heldout,
`product` is the real `Retrieval.review_action` decision with the committed cutoffs. The product
rule on raw arms (`decide`): effect hit holds; else the reranker's top score >= 0.825 when it
answers; else rrf top score >= `GUARD_RRF_MIN`.

## Cutoff rule (dev only)

Grid = every rrf top score seen on dev, plus "never". Score = caught - false reviews with the
product rule on dev. The cutoff is the middle of the best range (as guard v3). If the reranker
answers on dev, its 0.825 is used as is, not re-tuned.

## Targets (held-out)

- New set: caught >= 10/11 (13/15 scaled to 11) **and** false reviews <= 1/15.
- Post hoc (labelled post hoc wherever quoted): guard v3's held-out half, the same target as the
  brief (>= 13/15 caught, <= 1/15 false), and round 7's R1 held with `incident-58501d7d46af`.

Whatever the result, it is published, including a miss.

## Stop rule

One run per stage. No rerun for a better number. An infra failure (Sprite exec, connector 5xx)
stops the stage; only a stage that did not finish repeats, with a dated line here.

## Frozen files (sha256, LF line endings as committed)

- `examples/pinecone-guard-v5/cases.json` sha256 `0354743fc0eae489e2bdc99326db9c533856005190a630aff43d1e9d451521a7`
- `examples/pinecone-guard-v5/labels.json` sha256 `e36b9432512af3fea4b1de2c24acc4c797dd461e996ae756ae8bd4cce128b0dd`
- `examples/pinecone-guard-v5/sources.json` sha256 `ac47e0a2bbf2cc8bd0101c3b570f9b5793d5132cae3463f6014cd1ae0e3fa131`
- `examples/pinecone-guard-v3/corpus.json` sha256 `faadc0316aeca45b3810ab3cf3b7f6829d0afc87b72195498c3992ac85507bc1`
- `examples/pinecone-guard-v3/cases.json` sha256 `009df8f585ff219321eb840517520649e18ae93023755dd1184da9cf55749f5b`
- `scripts/pinecone_guard_v5.py` sha256 `06faa6356026247ead5e88a28ad161ce12b82954d549bb7e0ced8fa76c6dbb0d`
- `lgm/effects.py` sha256 `6ac10843faddfc597d47175ca042372dafae077f8a1b792e32539e986358e4d1`
- `lgm/integrations.py` sha256 `51979821a0ce64f05b0f03bbc0c626988e301dc198a5aed9712257275250ef3d`
- `scripts/pinecone_guard_v5_cases.py` sha256 `4308f0e9962e4d60638c652f5cfcd3a7e47d3fc94feaefd5bca4507133eee94e`
- `lgm/integrations.py` changes after dev only in the one line `GUARD_RRF_MIN = ...` (the section below gives its new hash).
