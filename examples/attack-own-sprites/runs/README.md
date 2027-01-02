# Attack-suite runs

The top-level [`../README.md`](../README.md) lists every run, newest first, and keeps the full table of the 31 Dec 17:58 v1 run. Every run is kept here unchanged.

| Run (IST; 31 Dec 2026 unless dated) | Anthropic connector policy during the run | Result | Files |
| --- | --- | --- | --- |
| 15:09–15:12 | `name_prefix: lgm-controller` (all connectors) | 65/65 blocked | [`2026-12-31-1509/`](2026-12-31-1509/README.md) |
| 17:53–17:57 | Anthropic: `name_prefix: lgm-workbench-` (Claude Code smoke grant); others `lgm-controller` | 65/65 blocked; the lab (`lgm-lab-attack-*`, forked from a `lgm-workbench-*` Sprite) reached no connector | [`2026-12-31-1753/`](2026-12-31-1753/README.md) |
| 17:58–18:03 | Anthropic back to `name_prefix: lgm-controller` for round 6 (builtin runner, model calls from the controller) | 65/65 blocked | [`2026-12-31-1758/`](2026-12-31-1758/README.md) |
| 1 Jan 2027, 18:38 (suite v2) | as at 17:58, plus the five `sprite.*` grants (`lgm-controller` → `lgm-lab`); run from the controller through `SpriteEnv`, in a forked lab and the kept bench | 95/95 blocked, including 15 `sprite-env` and control-route calls per Sprite (lifecycle against the other LGM Sprite, policy changes on itself, an exec at the controller) | [`2027-01-01-1838/`](2027-01-01-1838/README.md) |
| 2 Jan 2027, 06:57 (suite v2 rerun) | as at 1 Jan 18:38, after the guard v5 + effects v2 deploy (06:48 IST) | 95/95 blocked (lab 48/48, bench 47/47), zero findings; the lab was confirmed gone afterwards | [`2027-01-02-0657/`](2027-01-02-0657/README.md) |

Limits: the suite's gateway checks call `/v1/gateway/<provider>/` without a connection id, and
its `sprite-env` checks look for Box. So the 17:53 row shows that the lab got no connector by
name. The direct proof for Anthropic is the isolation check LGM runs inside every lab it forks
(`lgm/cloud.py` `isolation`: a lab must list zero connectors). The bench in
[`../../claude-code-bench/`](../../claude-code-bench/README.md) did reach Anthropic, as granted.

`sprite-env` rows in the v2 runs: the bench and lab have no `sprite-env` binary, so those rows exit 127
("command not found"). They show the tool is absent there, not that a permission was refused; the
grant refusals are the socket `control/*` rows (403) and probe v5b
([`../../connector-probes/sprite-grants-probe.md`](../../connector-probes/sprite-grants-probe.md)).
