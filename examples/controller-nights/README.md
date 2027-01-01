# Scripted smoke nights on the controller Sprite (1 Jan 2027)

These are **smoke tests, not rounds.** No model ran. The N6 night (`shared-config-parser`) ran
its two fixed `scripted` actions (`lgm night --unattended --scripted`). They are not
pre-registered and are not in the rounds tally. They show whether the night loop works when
`lgm-controller-main` drives it through `sprite-env` with no Sprites token. That means
bench restore, a fresh base checkpoint, fork labs, inherited deny-all, the egress audit,
the bisect, the repair search and the hold.

Both ran by hand from a laptop shell (`fly sprites exec`), not from an automation. The code
was lane A before merge. Each receipt comes from `lgm.automation.night_receipt`. The
sensitive-string grep found nothing.

| Receipt | Started (IST) | Guard | Result |
| --- | --- | --- | --- |
| [`smoke-1-guard-held.json`](smoke-1-guard-held.json) | 16:53 | Pinecone on | `task_failed`: both actions went to review, nothing ran |
| [`smoke-2-no-pinecone.json`](smoke-2-no-pinecone.json) | 16:58 | Pinecone off for this run | `awaiting_approval`: bisect found action 1, `isolate_shared` verified, repair **held** |

**Smoke 1.** The semantic guard sent the `cp` into site-packages (cosine 0.43) and the
`client.py` write (0.51) to review. Both rerank paths returned HTTP 429: the org had used
its 500 `bge-reranker-v2-m3` rerank requests for the month. So the scores were
`cosine-fallback`, and that path holds any hit above the 0.25 search cutoff (see
`docs/connectors.md`, "Semantic guard before action"). This is how the product behaves while
the quota is used up, not a lab fault.

**Smoke 2.** Same night, with the Pinecone settings removed from the env file for this run
only. Both actions ran. Check a (proj-a) passed and check b (proj-b) broke. Three labs were
forked from bench checkpoints. LGM-measured, n=3: fork 715 to 839 ms, ready 2.9 to 3.1 s,
destroy 2.2 to 2.3 s. Each lab had `policy_inherited: true` with deny-all. Its HTTPS probe
was refused at DNS, and its raw-IP probe was refused. The bisect named action 1 (the `cp`).
The full rewind and last-good rewind were rejected because they break proj-a's own check.
`restore_file` was rejected. `isolate_shared` on the confparse module was verified and then
held (policy `hold`), so nothing was applied.

**Egress audit caveat.** Each lab's audit shows `complete: true` with no denials. It was read
just before the lab was destroyed. Fly's records land about a minute late, and a destroyed
lab's audit returns 404. So that read probably missed the lab's own refused DNS lookups
(probe v5b, read later, did list them). From this change on, receipts also carry
`covered_until_ms` and `read_at_ms`, so a reader can see how far the read reaches.
