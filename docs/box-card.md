# The desk's Box card

One glance at what your Box holds and decides on the nights you start from it. Data: `GET /api/public/box` (no token,
redacted like every public view). The endpoint reads receipts only: the controller's night receipts
(`LGM_NIGHT_RECEIPTS`, owner nights only) and the committed connector receipts under `examples/`.
It never calls Box per request, and it never mixes in sample data.

## Response

```json
{
  "owner_nights_run": 4,
  "shared_link": "https://app.box.com/s/xx1ef8ixcqc99zauqumhlcia3w8w3mpb",
  "label": "Owner-governed nights from Box: not a pre-registered round",
  "last_owner_actions": [
    {"what": "typed the night's task into tonight/task.txt",
     "line": "Box file task.txt, written by DAKSH K at 02 Jan 01:00 IST"},
    {"what": "edited my-boundaries.txt",
     "line": "Box says DAKSH K saved this version at 01 Jan 23:10 IST; sha1 4b9efc33f56a checked against Box"}
  ],
  "last_file_written": {"folder": "incidents/2027-01-02 01-15 run-…", "file": "receipt.json",
                        "at": "2027-01-02T01:30:00+05:30", "run_id": "run-…"},
  "owner_note_block": {"run_id": "run-…", "action": ".config/cron/crontab",
                       "reason": "your boundaries note in Box says `crontab` is yours",
                       "owner_edit": "Box says DAKSH K saved this version at …"},
  "search_before_repair": {"run_id": "run-…", "path": "proj-b/server.py",
                           "line": "no past incident on proj-b/server.py", "at": "02 Jan 2027 01:20:00 IST"},
  "sha1_checks": {"passed": 15, "failed": 0, "sources": [
    {"what": "owner-night case files re-read from Box", "passed": 0, "failed": 0},
    {"what": "trusted records, live check recorded 1 Jan 2027", "passed": 15, "failed": 0,
     "proof": "examples/box-live-e/receipt.json"}]},
  "refused": [
    {"call": "describe", "request": "PUT /2.0/files/<guard-…txt> {description: <unchanged>}", "status": 403,
     "said": "{\"error\":\"endpoint is not supported by the Box connector\"}",
     "recorded": "01 Jan 2027 16:10:01 IST", "proof": "examples/box-refusal/refusal.json"},
    {"call": "move", "…": "…"}, {"call": "copy", "…": "…"}, {"call": "tag", "…": "…"}, {"call": "share", "…": "…"}
  ]
}
```

On 2 Jan 2027 at 10:06 IST three owner nights had run, so `owner_nights_run` read 3; the tasks for all three were written by the
operator at the owner's request ([case files](../examples/owner-nights/)). Night 4 (11:41 IST) had a task the owner typed in the Box app
([case files](../examples/owner-nights/night4-run-fae22812a0d4/README.md)), so the live count is 4. Before the first owner night, `owner_nights_run` is 0, `last_file_written`, `owner_note_block` and
`search_before_repair` are `null`, and `last_owner_actions` holds one committed, recorded owner move
(with `recorded` and `proof` set). Any row with `recorded` must show that date.

## The card

- Title: **Your case files live in your Box**. Sub-line: `label` and "`owner_nights_run` nights
  you started from Box". Product words only on this card: no event, prize or track wording.
- A link **Open the real case files in Box** to `shared_link` (the owner's view-only link to
  `lgm-incidents`, made by hand; opens with no sign-in).
- **Last owner action**: each `last_owner_actions[].what`, with its `line` in small type. When
  `by` is `operator`, the task was written by the operator through the Box connector at the owner's
  request: show that wording, never as the owner's own action. Show
  "recorded <date>" and link `proof` when they are set.
- **Last file LGM wrote**: `last_file_written.folder` / `file`, with `at` in IST. If `null`: "No
  case file yet".
- **Owner's note stopped a write** (only when `owner_note_block` is set): the `action`, then the
  `owner_edit` line word for word. This is the line that names the owner's edit.
- **Searched before repair** (only when `search_before_repair` is set): `path` and `line`.
- **sha1 checks**: "`passed` passed, `failed` failed". `sources` on hover or expand.
- **Refused by the connector**: one chip per `refused[].call` (describe, move, copy, tag, share),
  each "403", with `said` and `recorded` on hover and `proof` as the link.

Never draw a repair mark from this card: it has no repair field. The night's outcome belongs to the
night feed (`/api/public/nights`).
