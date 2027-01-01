# Sprite-to-Sprite control through service grants (probe, 1 Jan 2027, 10:00 IST)

Question: with service grants by label, can `sprite-env sprite ...` run inside `lgm-controller-main`
(no token on the Sprite) checkpoint, restore, create/fork, exec on and destroy another Sprite?

Written from `fly sprites grants --help` and `sprite-env sprite --help` only. Script:
[`scripts/sprite_grants_probe.sh`](../../scripts/sprite_grants_probe.sh). Every step and its output:
[`sprite-grants-probe.jsonl`](sprite-grants-probe.jsonl).

| Step | Result |
| --- | --- |
| Label the controller `lgm-controller`; create `lgm-probe-target` labelled `lgm-probe-target` | ok |
| Grants by label for services `restore`, `checkpoint`, `create`, `fork`, `exec`, `destroy` (source label `lgm-controller`, target label `lgm-probe-target`) | all 6 created |
| `sprite-env sprite exec lgm-probe-target -- echo probe-ok` | **403 Forbidden** |
| `sprite-env sprite checkpoint lgm-probe-target lgm-probe-cp1` | **403 Forbidden** |
| `sprite-env sprite restore lgm-probe-target lgm-probe-cp1` | **403 Forbidden** |
| `sprite-env sprite create '{"id":"lgm-probe-fork",...}'` | **403 Forbidden** |
| `sprite-env sprite destroy lgm-probe-target` | **403 Forbidden** |
| `http://exec--lgm-probe-target.sprite.internal/` | no answer (the target runs no such service) |
| Clean-up: 6 grants deleted, target destroyed, controller label removed; `sprites list` shows only `lgm-controller-main` | ok |

Reading: a service grant opens a *service port* on the target Sprite (`SERVICE--SPRITE.sprite.internal`),
as the help text says; it does not authorize the control-plane calls behind `sprite-env sprite`.
None of checkpoint, fork, exec or destroy worked, so round 8 is **not** moved to the controller
Sprite; the nights stay laptop-driven, as disclosed in the README. Same result as the earlier probe
([`../sprite-socket-probe/README.md`](../sprite-socket-probe/README.md)).
