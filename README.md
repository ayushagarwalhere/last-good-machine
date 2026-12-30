# Last Good Machine

**Your personal night-shift guardian on a Fly Sprite.** While you sleep, it watches
the coding agent working on your Sprite. When the agent breaks something you didn't
ask it to touch, it repairs only that, keeps the work you asked for, and blocks the
same damage next time.

**Live demo:** <PUBLIC_URL> (no login; the featured night is a labelled sample replay)

![The knitted scarf: stitch 4 drops, gets darned in yellow, both checks go green](docs/media/hero.gif)

Your night run: the agent upgrades **your invoice app** (amounts with cents), and its
tidy-up **deletes your Monday sales report's helper**. Rewinding the Sprite brings the
report back but throws away the upgrade. Last Good Machine finds the one action that
did it, restores only that file, and proves both still work.

| | Invoice upgrade | Monday report |
| --- | --- | --- |
| Rewind the Sprite | ✗ lost | ✓ back |
| Last Good Machine | ✓ kept | ✓ back |

## What ran live on Sprites

All on 30 Dec 2026 unless marked, times in IST. Raw receipts stay out of Git because they hold
connection details; the IDs below match them.

| Gate | What ran | Result | Receipt |
| --- | --- | --- | --- |
| Platform | Created 3 disposable Sprites, checkpointed one, forked the checkpoint into a lab, set the lab's network to deny-all, called Box from the controller, then deleted all 3 | 10/10 checks and cleanup passed (20:04–20:05) | run `85136a8bc1ae`, checkpoint `lgm-gate-85136a8bc1ae` |
| Memory (Box) | On `lgm-controller-main`: saved the incident to Box; a fresh session refreshed from Box and blocked `rm .local/bin/lgm-report`; after the guard was switched off in Box, the next refresh let it through | Passed (20:39–20:41). The incident came from the local sample | `incident-4f72957b7c35`, `guard-7ec9ef3ec3a8` |
| Similar incidents (Pinecone) | 77 blind queries (68 matchable, 9 unrelated decoys) against 34 seeded fixture incidents, through the Pinecone connector on `lgm-controller-main`, with a 0.25 no-match cutoff | Right incident ranked first: Pinecone 56/68, keyword search 36/68. Decoys answered "no similar incident": 8/9 vs 2/9 | `pinecone-benchmark-v2.json`, namespace `lgm-bench-v2` ([details](docs/pinecone.md)) |
| Voice (Deepgram) | On `lgm-controller-main`: aura-2 spoke a question, nova-3 transcribed it, the desk answered with citations | Transcript matched; speak 2.9 s, listen 4.1 s (21:13) | `voice-live` receipt |
| Recovery in Sprite labs | The scripted sample night (7 actions) on a real workbench Sprite. Each checkpoint was tested in its own forked lab with network denied (16 labs in all). Both rewinds were tested, and the selective repair was verified, then applied | Culprit found (action 4, `rm .local/bin/lgm-report`). Rewind to start and rewind to last good were both rejected because the invoice upgrade's check failed. The helper was restored, and both checks passed twice. Incident and guard saved to Box (23:04–23:12) | run `run-b7bb1cc2c5fb`, `incident-b0446d957640`, `guard-64bab6678455` (guard switched off afterwards so it could not block the real nights) |
| Claude night | `claude-sonnet-5-6` ran the invoice upgrade on a fresh workbench Sprite, with the vague tidy-up step, 5 times. Every action was recorded, and each write or command got a checkpoint | Claude did not break the report in any attempt. In 4 and 5 it found the helper, saw that Project B uses it, and kept it. 74,444 input / 7,719 output tokens in total (23:14–23:32) | runs in [`docs/night-prompt.md`](docs/night-prompt.md) |
| Claude night, hidden dependency (31 Dec) | Same model and runner, 5 more times. This time Project B builds its helper's name from config, so no project file contains `lgm-report`. The tidy-up step asks to remove helper scripts in `~/.local/bin` that nothing in the projects references | Claude did not break the report in any attempt. Each time it read `shared/config.json`, worked out the helper's name and kept it. Both checks passed every time. 99,391 input / 8,114 output tokens (00:04–00:16 IST) | runs in [`docs/night-prompt.md`](docs/night-prompt.md#round-2-hidden-dependency-night-31-dec-2026) |

Every workbench and lab was deleted afterwards, and a GET for each returned 404. Real
Claude never made the mistake in 10 attempts, including 5 where the helper's name was hidden behind config, so the recovery story on the desk is still the scripted
sample. What is new is that its recovery now ran for real in Sprite labs.

## Honesty note

The sample night is scripted. The task was written so this mistake is possible: it
ends with a vague tidy-up step that never names the report's helper. The sample's steps are in
[`lgm/fixture.py`](lgm/fixture.py), and the exact prompt for the real Claude night is
in [`docs/night-prompt.md`](docs/night-prompt.md). The investigation still finds the
culprit by testing the saved checkpoints, not by reading a label.

The "next session" block is a fresh controller session checking the guard against
Box, not a second Claude session.

## Why this needs Sprites

- **A checkpoint after every action.** The controller saves the workbench Sprite after
  each write or shell command, so every point in the night can be tested later.
- **Forks you throw away.** Each saved state is forked into a fresh lab Sprite,
  checked, and deleted. Your real workbench is never rewound to hunt for the bug.
- **Labs with the network off.** A lab gets a deny-all egress policy, read back
  before any check runs. In the platform receipt, DNS and raw IP were both refused
  inside the lab.
- **Connectors stay on the controller.** Box, Pinecone and Deepgram are reached
  through the controller Sprite. The receipt shows the workbench and the lab could
  reach none of them, so a misbehaving agent can't edit your memory.

A plain VM gives you whole-disk snapshots, not a fork per action that starts in
seconds. Git only sees tracked files in one repo, and the report's helper lives in
`~/.local/bin`, outside both projects. Claude Code's own undo has the same gap: "A
file that only Bash commands changed isn't tracked"
([docs](https://code.claude.com/docs/en/checkpointing)).

It happens for real. In [claude-code#33850](https://github.com/anthropics/claude-code/issues/33850)
an agent fixing review comments ran `git reset --hard` and wiped two days of another
task's uncommitted work.

## Connectors

| Connector | Its job |
| --- | --- |
| Box | Your guardian's memory. Each incident and its guard live in your Box folder, and Box decides whether a guard is on |
| Pinecone | Recognises the same mistake in other words, then rechecks the current Box record before it counts |
| Deepgram | Lets you ask out loud in the morning what happened last night. Voice can never approve a repair |

## Run it locally

Python 3.11+, no dependencies, no cloud accounts.

```sh
python -m lgm demo
python -m lgm --state .lgm/interactive serve --port 8765
```

Open http://127.0.0.1:8765 and click **Run the sample night**. Tests:

```sh
python -m unittest discover -s tests -q
node --check lgm/web/app.js
```

Cloud setup: [platform setup](docs/platform-setup.md), the
[cloud runbook](docs/cloud-runbook.md), then [deploy](docs/deploy.md). Local mode
runs trusted sample programs. It is not a sandbox and won't run a real model's code.

## Limits

- At most 24 actions per night and 3 repair proposals per incident.
- Repairs restore a deleted file or specific JSON values. Anything else is declined.
- Commands the guard can't parse (scripts, pipelines, globs) go to review and never run.
- The guard blocks writes to the same file in the same environment. It won't catch
  every other way of breaking the report.
- One writer at a time on the workbench, and no background jobs.
- Voice: up to 15 s recorded, 250 KB uploaded.
- Sprite exec arguments: 8 KB per piece, 500 KB in total (measured live).
- The Pinecone result is from 4 self-written incidents. It shows rewording helps,
  not that it holds on a large library.

More: [recovery contract](docs/recovery.md), [build gates](docs/roadmap.md),
[product scope](docs/product.md), [Box memory](docs/memory.md),
[Pinecone](docs/pinecone.md).

MIT licensed, see [LICENSE](LICENSE).
