# Last Good Machine

**Your night-shift guardian on a Fly Sprite.** When the coding agent breaks something
you didn't ask it to touch, it finds the one action that did it, repairs only that,
keeps the work you asked for, and blocks the same damage next time.

<!-- hero.gif -->

- **Live desk:** `<PUBLIC_URL>` (placeholder: the URL is not public yet)
- **Replay, no backend:** `<REPLAY_URL>` (placeholder)
- **Video:** `<VIDEO_URL>` (placeholder)

The night: the agent upgrades **your invoice app** (amounts with cents), and its
tidy-up **deletes your Monday sales report's helper** in `~/.local/bin`. This incident
is scripted ([`lgm/fixture.py`](lgm/fixture.py)); see "What's real" below.

| | Invoice upgrade | Monday report |
| --- | --- | --- |
| Rewind the Sprite | ✗ lost | ✓ back |
| Last Good Machine | ✓ kept | ✓ back |

## How it works

1. Every write or command the agent makes gets its own Sprite checkpoint.
2. When a check fails, each checkpoint is forked into a throwaway lab with the network off and tested, until the one bad action shows up.
3. Only that damage is repaired, both checks must pass, and the guard goes to Box so a fresh session blocks the repeat.

## Why Sprites

- **A checkpoint per action.** The controller checkpoints the workbench after each write or shell command ([`lgm/cloud.py`](lgm/cloud.py)).
- **A fork per checkpoint.** Each saved state becomes a fresh lab Sprite that is checked and deleted; your workbench is never rewound to hunt for the bug.
- **Labs born deny-all.** The lab gets a deny-all egress policy, read back before any check runs; the run stops if it doesn't match. The platform receipt shows DNS and a raw IP refused inside the lab.
- **Connectors only on the controller.** Box, Pinecone and Deepgram are reached from the controller Sprite; a probe confirms the lab cannot reach the memory connectors (Box, Pinecone).
- **No Fly token on the controller:** in code (a `sprites-api` Custom API connector, [`lgm/integrations.py`](lgm/integrations.py)), not yet shown live.
- **Egress audit records:** planned, not built.

A plain VM gives whole-disk snapshots, not a fork per action. Git only sees tracked
files in one repo, and the helper lives outside both projects. Claude Code's own undo
has the same gap: "A file that only Bash commands changed isn't tracked"
([docs](https://code.claude.com/docs/en/checkpointing)). It happens for real:
[claude-code#33850](https://github.com/anthropics/claude-code/issues/33850).

## Connectors

Receipts: [`lgm/web/live-receipts.json`](lgm/web/live-receipts.json) (redacted; raw receipts stay out of Git).

| Connector | Its job | Live receipt |
| --- | --- | --- |
| Box | Memory: each incident and its guard live in your Box folder, and Box decides whether a guard is on | `incident-4f72957b7c35` (30 Dec) |
| Pinecone | Finds the same mistake in other words, then rechecks the current Box record | [`examples/pinecone-bench-v3`](examples/pinecone-bench-v3/) (31 Dec) |
| Deepgram | Ask out loud in the morning what happened. Voice can never approve a repair | `voice-live-20261230T211349` (30 Dec) |
| WorkOS (Custom API connector) | Audit Logs for every fork, guard block, proposal, approval and decline; AuthKit owner sign-in to approve a repair. The `sk_` key stays in the Fly gateway | [`examples/workos/receipt.json`](examples/workos/receipt.json) (31 Dec) |
| Anthropic | `claude-sonnet-5-6` ran the real nights | `run-1916443d545c`, `run-a6ed52d6fd09` |

## What's real and what isn't

| Claim | Status |
| --- | --- |
| Sprite checkpoint, fork, deny-all lab, cleanup | **Real.** 10/10 checks, receipt `85136a8bc1ae` |
| Recovery in Sprite labs | **Real Sprites, scripted night.** 16 forked labs, culprit at action 4, both rewinds rejected, helper restored, both checks green (`run-b7bb1cc2c5fb`) |
| The hero incident | **Scripted** fixture ([`lgm/fixture.py`](lgm/fixture.py)). The investigation still finds it by testing checkpoints, not by reading a label |
| Real Claude nights | **Real, 10 attempts. Claude never broke the report.** Prompts and runs in [`docs/night-prompt.md`](docs/night-prompt.md) |
| The agent | A small 4-tool runner ([`lgm/agent.py`](lgm/agent.py)), not Claude Code |
| Public desk and its drill | **Local simulation** (`LGM_BACKEND=local`), not Sprites |
| Box memory | Real Box calls; the incident record came from the scripted sample |
| Pinecone | Real Pinecone, 119 queries (92 written by a non-Claude model, 27 real GitHub error strings). Right first: dense 80/89, dense+rerank 71/89, keyword 63/89; decoys refused 30/30 with rerank. Incidents are still **34 self-written fixtures** |
| Deepgram | Real. Speak 2.9 s, listen 4.1 s; the answer cites the sample run |

Every workbench and lab was deleted afterwards and returned 404. Full table:
[how it works](docs/how-it-works.md#what-ran-live-on-sprites-full-receipts).

## Run it locally

Python 3.11+, no dependencies, no cloud accounts.

```sh
python -m lgm demo
python -m lgm --state .lgm/interactive serve --port 8765
```

Open http://127.0.0.1:8765 and click **Run the sample night**. Tests:
`python -m unittest discover -s tests -q`. Local mode runs trusted sample programs;
it is not a sandbox and won't run a real model's code.

## Limits

- At most 24 actions per night and 3 repair proposals per incident.
- Repairs restore a deleted file or specific JSON values. Anything else is declined.
- Commands the guard can't parse (scripts, pipelines, globs) go to review and never run.
- The guard blocks writes to the same file in the same environment, not every way of breaking the report.
- One writer at a time on the workbench, no background jobs.
- Voice: up to 15 s recorded, 250 KB uploaded.
- Sprite exec arguments: 8 KB per piece, 500 KB in total (measured live).
- The Pinecone incidents are 34 self-written fixtures; the queries are outside-written and real error strings. Rerank refuses every decoy but loses recall on terse error strings. It shows rewording helps, not that it holds on a large library.

## Docs

[How it works](docs/how-it-works.md) · [Connectors](docs/connectors.md) ·
[Deploy](docs/deploy.md) · [Real night prompt](docs/night-prompt.md) ·
[Build gates](docs/roadmap.md)

MIT licensed, see [LICENSE](LICENSE).
