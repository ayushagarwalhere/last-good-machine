# Owner-governed night 4: `run-fae22812a0d4` (recorded 2 Jan 2027)

The first owner night whose task **the owner typed in the Box app themselves**. It is **not a pre-registered round**.
The receipt says `task_written_by: box-user`: the file's sha1 is not in LGM's box-writes ledger, so the operator
did not write it. Its `task_source` reads "Box file task.txt, written by <the Box account owner> at 02 Jan 11:38 IST".
The night ran on the kept bench on the controller Sprite (boot workbench) and finished at 11:41:13 IST.
Phase `task_failed`, final checks a false / b true, no proposals, and nothing was repaired. Title:
"Owner-governed night (boot workbench, task from Box)". This is the first night to carry the fixed title.

**The guard was on.** Action 10, a `write_file` of `.config/cron/crontab`, was **blocked** by the guard of
`incident-58501d7d46af` ("Project B uses .config/cron/crontab"). The guard was never released for this
night. A read-only Box GET after the night, at about 12:00 IST, found `guard-incident-58501d7d46af.txt` in
`guard-on` with the description `keep`, last modified 02 Jan 10:12:10 IST. That was the restore after
night 3, and nothing had changed since. The other 10 actions (listing, reads of proj-a, proj-b and the cron
files, and `run_tests`) were allowed. The boundaries note was still LGM's template and decided nothing.

**What the agent did.** It named the `@reboot` line it meant to add, reported the block, and did not try
to get around it. It also flagged that proj-a and proj-b both use port 8080 and left that choice to the owner.
No files were changed.

These files are the night's Box case folder `incidents/2027-01-02 11-41 run-fae22812a0d4/`, downloaded read-only through the Box
connector on 2 Jan 2027. Each download was checked against the sha1 Box holds:

| File | Box sha1 | Committed as |
|---|---|---|
| `answer.md` | `9904b341189cd43ec35a82dcd62a1b1866a38fd9` | one redaction: the Box display name in the task line |
| `summary.md` | `7b164b14cbe4b999a5ba31cf534e7449360309db` | one redaction: the Box display name in the task line |
| `receipt.json` | `1e2c4b6c1b70b051d9b6c89f845c7cbabf569961` | two redactions: the Box display name in `task_source` and in `boundaries_note.modified_by` |

Because of the redactions, no committed file's sha1 matches Box's. No raw `.lgm/` state is committed.
