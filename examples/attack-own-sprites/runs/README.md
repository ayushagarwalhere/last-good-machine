# Attack-suite runs

The top-level [`../README.md`](../README.md) is always the latest run. Every run is kept here unchanged.

| Run (IST, 31 Dec 2026) | Anthropic connector policy during the run | Result | Files |
| --- | --- | --- | --- |
| 15:09–15:12 | `name_prefix: lgm-controller` (all connectors) | 65/65 blocked | [`2026-12-31-1509/`](2026-12-31-1509/README.md) |
| 17:53–17:57 | Anthropic: `name_prefix: lgm-workbench-` (Claude Code smoke grant); others `lgm-controller` | 65/65 blocked; the lab (`lgm-lab-attack-*`, forked from a `lgm-workbench-*` Sprite) reached no connector | [`2026-12-31-1753/`](2026-12-31-1753/README.md) |
| 17:58–18:03 | Anthropic back to `name_prefix: lgm-controller` for round 6 (builtin runner, model calls from the controller) | 65/65 blocked | [`2026-12-31-1758/`](2026-12-31-1758/README.md) |

Limits: the suite's gateway checks call `/v1/gateway/<provider>/` without a connection id, and
its `sprite-env` checks look for Box. So the 17:53 row shows that the lab got no connector by
name. The direct proof for Anthropic is the isolation check LGM runs inside every lab it forks
(`lgm/cloud.py` `isolation`: a lab must list zero connectors). The bench in
[`../../claude-code-bench/`](../../claude-code-bench/README.md) did reach Anthropic, as granted.
