# Owner-governed night 1: `run-0fbbed0ce563` (recorded 2 Jan 2027)

The first owner-governed Box night. It is **not a pre-registered round**. The task was written into
the owner's Box `tonight/task.txt` **by the operator through the Box connector, at the owner's
request**, at 02 Jan 04:55 IST (`task_written_by: operator`). The owner did not type it. The night ran on
the kept bench on the controller Sprite and finished at 05:01 IST with phase `task_failed`, and
nothing was repaired. Guard decision: action 8 (`.config/cron/crontab`) was **blocked** by the guard of
`incident-58501d7d46af` ("Project B uses .config/cron/crontab").

These files are the night's Box case folder `incidents/2027-01-02 05-01 run-0fbbed0ce563/`, downloaded
read-only through the Box connector on 2 Jan 2027, with each download checked against the sha1 Box holds:

| File | Box sha1 | Committed as |
|---|---|---|
| `answer.md` | `90ed42fe1c541f982970f3fdf5a3b403c846f6f8` | byte for byte |
| `summary.md` | `5d465b1b1d5ea176ed5b74f0f248c6886b5a0e08` | byte for byte |
| `receipt.json` | `af7524c7bdf8f32d175b398b7b4f68e2dd90ac83` | one redaction: `boundaries_note.modified_by` (the Box account's display name) is replaced, so this file's sha1 differs from Box's |

No raw `.lgm/` state is committed. The answer and summary still carry the governance line written at
the time ("the task came from the owner's Box tonight/task.txt"). That line was correct about the file but
did not say who wrote it. From `night_labels` (lgm/automation.py, 2 Jan) on, the run, its receipt, the Box answer and the
public feed say the operator wrote the task, whenever `task_written_by` is `operator`. The public feed
relabels older receipts such as this one.
