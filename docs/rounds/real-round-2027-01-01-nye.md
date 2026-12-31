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
