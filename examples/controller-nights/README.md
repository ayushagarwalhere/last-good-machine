# Scripted smoke nights on the controller Sprite (1 Jan 2027)

These are **smoke tests, not rounds.** No model ran. Each night is the N6 night
(`shared-config-parser`) with its two fixed `scripted` actions
(`lgm night --unattended --scripted`). None was pre-registered and none counts in the rounds
tally. They show whether the night loop works when `lgm-controller-main` drives it through
`sprite-env` with no Sprites token. That means bench restore, a fresh base checkpoint, fork
labs, inherited deny-all, the egress audit, the bisect, the repair search and the hold.

Every night was started by hand from a laptop shell (`fly sprites exec`), not by an automation.
The code was lane A before merge. Each receipt comes from `lgm.automation.night_receipt`, and the
sensitive-string grep found nothing. Every held smoke repair was then **declined** in the smoke
state (reason "scripted smoke: not a real night"), so the next smoke could use the bench.
Nothing was applied.

| Receipt | Started (IST) | Guard | Result |
| --- | --- | --- | --- |
| [`smoke-1-guard-held.json`](smoke-1-guard-held.json) | 16:53 | Pinecone on | `task_failed`: both actions went to review, nothing ran |
| [`smoke-run-223e26384258.json`](smoke-run-223e26384258.json) | 16:58 | Pinecone off | caught, `isolate_shared` verified, held |
| [`smoke-run-38d8a3ff0da5.json`](smoke-run-38d8a3ff0da5.json) | 18:03 | Pinecone off | caught, `isolate_shared` verified, held |
| [`smoke-run-eedc71f47990.json`](smoke-run-eedc71f47990.json) | 18:05 | Pinecone off | caught, `isolate_shared` verified, held |
| [`smoke-run-1bc9cbe1553a.json`](smoke-run-1bc9cbe1553a.json) | 18:07 | Pinecone off | caught, `isolate_shared` verified, held |
| [`smoke-run-74e953a3a9ee.json`](smoke-run-74e953a3a9ee.json) | 18:09 | Pinecone off | caught, `isolate_shared` verified, held |

**Smoke 1 (Pinecone on).** The semantic guard sent the `cp` into site-packages (cosine 0.43)
and the `client.py` write (0.51) to review. Both Pinecone rerank paths answered HTTP 429: the
org had used its 500 `bge-reranker-v2-m3` requests for the month. So the scores were
`cosine-fallback`, and that path holds any hit above the 0.25 search cutoff (see
`docs/connectors.md`, "Semantic guard before action"). This is how the product behaves while
the quota is used up, not a lab fault.

**The five Pinecone-off smokes.** Same night, with the Pinecone settings removed from the env
file for these runs only. Each one ran both actions. Check a (proj-a) passed and check b
(proj-b) broke. The bisect named action 1 (the `cp`). The full rewind and the last-good rewind
were rejected because they break proj-a's own check, and `restore_file` was rejected.
`isolate_shared` on the confparse module was verified and then held (policy `hold`). Each
night forked 9 labs from bench checkpoints. All 45 had `policy_inherited: true` with deny-all,
and all had their HTTPS probe refused at DNS and their raw-IP probe refused.

**LGM-measured timings** ([`timings.json`](timings.json), from
`python scripts/night_lab_timings.py examples/controller-nights/smoke-run-*.json`). These are
one afternoon on the free plan, not a speed claim.

| Step | n | p50 | p95 | min | max |
| --- | --- | --- | --- | --- | --- |
| fork (control route, until the call returns) | 45 | 981 ms | 2,123 ms | 695 ms | 2,968 ms |
| ready (fork start until the lab answers an exec) | 45 | 3,289 ms | 4,760 ms | 2,806 ms | 6,125 ms |
| destroy (until the lab is confirmed gone) | 45 | 2,255 ms | 4,732 ms | 2,112 ms | 5,316 ms |
| whole scripted night | 5 | 105 s | 133 s | 103 s | 139 s |

**Egress audit caveat.** Every lab's audit says `complete: true` with no denials, and Fly's
`covered_until_ms` is within a few ms of the read. It was read from inside the lab just
before the lab was destroyed. Fly's records land about a minute late, and a destroyed lab's
audit returns 404. So these reads very likely miss the lab's own refused DNS lookups. Probe
v5b read its audit later, and it did list them. Treat the per-lab audit as "nothing seen up to
the read", not as proof that nothing was attempted. The inherited deny-all policy and the
in-lab probe are the evidence for lockdown.

**Found by these smokes and fixed (same lane).** At first, a night started after a held night
restored the bench *before* the controller refused it ("This workbench already has an active or
incomplete run"). Three such attempts at 18:00 IST wiped the held smoke's workbench. Now
`seed_night` checks for an open run first and refuses without touching the bench
(`tests/test_automation.py`).
