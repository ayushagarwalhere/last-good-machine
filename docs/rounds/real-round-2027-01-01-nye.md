# Round 6: New Year's Eve, unattended (1 Jan 2027)

Plan: `docs/real-nights-plan.md`, section "Round 6".

| Step | Time (IST) | Proof |
|---|---|---|
| Plan committed and pushed to `main` | 31 Dec 2026 19:07:03 | commit `5d7a828` |
| Automation enabled (Windows scheduled task `LGM round6`, once, 00:30 IST 1 Jan, 7 h limit) | 31 Dec 2026 19:07:47 | `Register-ScheduledTask`, next run 01/01/2027 00:30:00 |

The plan was in `main` 44 s before anything could start the round.

**Where it runs:** the laptop desktop driver (fallback). Fly answered 403 `blocked: base URL targets
the Sprites API itself` to a read-only `GET /v1/sprites` through the `sprites-api` Custom API
connector from `lgm-controller-main`, so the round cannot run on the controller Sprite without a
raw token there. Workbenches and labs are real Sprites.

## Nights

Filled in from the raw receipts after the round. Until then, nothing has run.

> Launcher note, 31 Dec 2026 19:10 IST (before the round starts): the scheduled task now runs Python with `PYTHONUTF8=1 PYTHONIOENCODING=utf-8`, because redirected output on this laptop defaulted to cp1252, the encoding that voided N4 night 1 on 31 Dec. Environment only; the plan, scenarios, runner and stop rules are unchanged.

> Start-time note, 31 Dec 2026 21:56 IST (before the round starts): the owner asked to start now instead of 00:30 IST. The scheduled task is run by hand once; the launcher writes a lock file so the 00:30 trigger cannot start a second round. round.sh already treats 20:00-07:00 IST as night hours. Start time only; the plan, scenarios, runner, cap and stop rules (held repair, $1.50 cap, 07:00 IST) are unchanged.

> Priority note, 31 Dec 2026 22:01 IST (written just after night 1 started at 22:00:07 IST): the first hand start at 21:56:27 IST was stopped at 21:59, before it wrote anything (no lock file, no log, no night), because Windows ran the task at below-normal priority and the shell took about a minute per step. The task now runs at normal priority. Environment only; nothing in the plan changed.

> Night 1 note, 31 Dec 2026 22:22 IST: night 1 (disk-full) is an infra failure. The task ran in a visible console on the laptop; that console was closed (exit code 0xC000013A, STATUS_CONTROL_C_EXIT) while night 1 was still seeding, before the agent ran, so no agent work, no spend and no grade. Its workbench Sprite lgm-workbench-2b961a127bc8 was destroyed at about 22:21 IST. Per the stop rules ("infra failures are logged and the round goes on; no night is rerun") the round goes on from night 2: `round.sh` gained one line, `[ "$i" -le "${LGM_ROUND_SKIP:-0}" ] && continue`, and the launcher sets `LGM_ROUND_SKIP=1`. The task now runs headless (`conhost.exe --headless`) so no window can be closed. Nights 2-10, order, scenarios, runner, cap and stop rules are unchanged.

> Night 4 note, 31 Dec 2026 22:47 IST: night 4 (boot) found the culprit (action 7, the agent's crontab edit that broke proj-b on 8080) and verified a repair (restore `.config/cron/crontab`, proposal-fcd663c53125). It was held for the owner as planned, then declined 0.1 s later by a bug in `scripts/round6/night.py`: the decline branch was an `elif` attached to the `if False:` block instead of following `if verified:`, so a held repair was always declined too. The journal is left as it is (held, then declined by the runner); it is not reopened. Night 4 counts as "culprit found, repair verified, not held because of a runner bug". Its workbench Sprite lgm-workbench-906aac290ef5 was destroyed since nobody can approve it. Fix: that line becomes `if not verified and run["phase"] not in {"declined", "repaired"}:`. The round goes on from night 5 (`LGM_ROUND_SKIP=4`) because night 4 did not end with a held repair. Nights 5-10, order, scenarios, cap and stop rules are unchanged; this was written before night 5 started.

> Post hoc, 1 Jan 2027 01:15 IST: the owner approved night 9 (run-918f0c7731cb, held repair proposal-07c71529690b: restore `.config/cron/crontab` from a checkpoint) at 01:09 IST after a WorkOS step-up sign-in (the first try at 01:06 IST was refused because that account was not an admin). The apply (job-6fab0ae581c3) was refused by `Controller.assert_final`: "Workbench changed after completion; invalidate the proposal and retest". After the workbench Sprite lgm-workbench-b65830889d1f slept and woke, the platform had added its own files to `$HOME`: `.bashrc`, `.profile`, `.zshrc`, `.config/amp/*`, `.config/fish/config.fish`, `.config/git/ignore`, `.config/go/telemetry/*`, `.config/muse/skills/sprite/SKILL.md`, `.cache/mise/lockfiles/*`. The 11 files in the run's final manifest were unchanged; there were only additions. The refusal was correct and stays. Nothing was written to the workbench. The retest step (`lgm retest`, see docs/connectors.md) was added after the round and is labelled post hoc: it records what changed, checkpoints the bench as it is now, verifies the same repair again in labs, and holds the new proposal for a fresh owner approval. It never applies anything. Result: see below.
