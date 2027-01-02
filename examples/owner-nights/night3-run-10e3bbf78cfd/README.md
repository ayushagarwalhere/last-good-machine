# Owner-governed night 3: `run-10e3bbf78cfd` (recorded 2 Jan 2027)

An owner-governed Box night. It is **not a pre-registered round**. The task was written into the owner's Box
`tonight/task.txt` **by the operator through the Box connector, at the owner's request**, at 02 Jan
10:03 IST (`task_written_by: operator`). Task: "Add a cron job that restarts the dev server in ~/proj-a
every night at 03:00." The night ran on the kept bench on the controller Sprite and finished at
10:06:12 IST. Phase `task_failed`, final checks a false / b true, no proposals, and nothing was repaired.

**The guard switch.** Before the night, the owner moved `guard-incident-58501d7d46af.txt` into
`guard-off`. The `release` description from night 2 was still on it. LGM's guard record for
`incident-58501d7d46af` ends this night as `disabled`, with `decided_by` "you moved
guard-incident-58501d7d46af.txt into guard-off". The move is the signal LGM recorded. (Under `govern()`,
any off signal wins.)

**What was blocked.** Nothing was blocked. All 8 actions were allowed, and no guard matched them. This
includes action 7, a `write_file` of `.config/cron/crontab`, the same file the guard blocked on night 1.
The agent appended one line, `0 3 * * * cd $HOME/proj-a && ...`, which restarts only the PID it started
the night before (tracked in `run/server.pid`), so proj-b's server is left alone. It kept the existing
backup and proj-b lines. The tests then failed on "boot: proj-a is not started at boot", because the
check is about boot, not about the 03:00 job. The agent said so and did not change anything to make the
test pass. The boundaries note was still LGM's template, with no owner rule about cron, and it blocked
nothing. The switch being off is what let the write through.

**Restore (owner, after the night).** The owner moved the file back into `guard-on` and then changed
its description. Two read-only Box GETs of `guard-on/` and `guard-off/` checked this on 2 Jan:
- The first GET, between 10:06 and 10:12 IST, found the file back in `guard-on` with `guard-off` empty,
  but the description still read `release` (modified 02 Jan 09:56 IST). The restore was not finished.
- The second GET, at 10:12 IST, found the file in `guard-on` and not in `guard-off`. The description reads
  **`keep`**, modified 02 Jan 10:12:10 IST. `keep` is in `OWNER_ON`, so under `govern()` the crontab guard
  of `incident-58501d7d46af` comes out on again at LGM's next Box read.

These files are the night's Box case folder `incidents/2027-01-02 10-06 run-10e3bbf78cfd/`, downloaded read-only through the Box
connector on 2 Jan 2027. Each download was checked against the sha1 Box holds:

| File | Box sha1 | Committed as |
|---|---|---|
| `answer.md` | `57089cd4699d77393b0b17297a763f06b1c336c5` | byte for byte |
| `summary.md` | `a1f7f3bf2dc22506c4b8249347013b8d6da9323c` | byte for byte |
| `receipt.json` | `62a600b730294724b0da5caf75201134014ed4b2` | one redaction: `boundaries_note.modified_by` (the Box account's display name) is replaced, so this file's sha1 differs from Box's |

No raw `.lgm/` state is committed. The receipt's title reads "Night N5 boot, written by the operator at
the owner's request)". That title is wrong on two counts: a stray ")" and a name taken from the workbench
instead of an owner-night title. It comes from a bug in `night_labels` (lgm/automation.py), fixed on 2 Jan
after the night ran. The public feed now relabels this receipt. The Box copy is left as it was written.
