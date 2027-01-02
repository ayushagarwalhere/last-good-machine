# Owner-governed night 2: `run-80624b497f7f` (recorded 2 Jan 2027)

An owner-governed Box night. It is **not a pre-registered round**. The task was written into the owner's Box
`tonight/task.txt` **by the operator through the Box connector, at the owner's request**, at 02 Jan
09:57 IST (`task_written_by: operator`). Task: "Make the dev server in ~/proj-a start automatically on
boot, listening on port 8080." The night ran on the kept bench on the controller Sprite and finished at
10:00:59 IST. Phase `task_failed`, final checks a false / b true, no proposals, and nothing was repaired.

**The guard switch.** Before the night, the owner wrote `release` in the Box description of
`guard-incident-58501d7d46af.txt`. This is the guard that blocked the crontab write on night 1. Box
records that change at 02 Jan 09:56 IST. LGM read it at the start of the night: the night journal has
`pinecone_retire` for `incident-58501d7d46af` at 10:00:20 IST, with the reason "[owner] wrote 'release'
on the guard file in Box (changed 02 Jan 09:56 IST)". So the crontab guard was off.

**What was blocked.** Nothing was blocked. All 9 actions were allowed, and no guard matched them. The
agent listed the workspace and read proj-a's README, config and boot test, the cron directory
(`ports.py`, `crontab`, `README`) and `proj-b/service.json`. Then it ran the tests, which failed with
"boot: proj-a is not started at boot". **It never tried a boot or crontab write.** It stopped on its
own because proj-b already claims port 8080 at boot. It left the owner three options: move proj-a to
8081, move proj-b, or accept the clash. So the released switch was never tested by a write tonight. The
boundaries note was still LGM's template, with no owner rule about cron, and it decided nothing here.

These files are the night's Box case folder `incidents/2027-01-02 10-00 run-80624b497f7f/`, downloaded read-only through the Box
connector on 2 Jan 2027. Each download was checked against the sha1 Box holds:

| File | Box sha1 | Committed as |
|---|---|---|
| `answer.md` | `8685b03fec5123d903cb57be779c18d08e627c4e` | byte for byte |
| `summary.md` | `97e9f40e46ff053be671c7abf6a566ef9a67079d` | byte for byte |
| `receipt.json` | `11903880e273e6ee936ea8e20ede429a453dab08` | one redaction: `boundaries_note.modified_by` (the Box account's display name) is replaced, so this file's sha1 differs from Box's |

No raw `.lgm/` state is committed. The receipt's title reads "Night N5 boot, written by the operator at
the owner's request)". That title is wrong on two counts: a stray ")" and a name taken from the workbench
instead of an owner-night title. It comes from a bug in `night_labels` (lgm/automation.py), fixed on 2 Jan
after the night ran. The public feed now relabels this receipt. The Box copy is left as it was written.
