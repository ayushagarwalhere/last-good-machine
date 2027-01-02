# Box: the owner decides, the agent cannot

`refresh-1946.json`: a live read-only refresh through Fly's Box connector from the laptop, via
the controller Sprite, 31 Dec 2026 19:46 IST (`scripts/live_lifecycle_check.py box`). Box ids are
replaced with `<id>`.

- `guards`: every guard and who decided it. Today every decision is a switch-file location
  (`guard-on/`) or LGM's own record; no owner description or tag was set yet.
- `refusal`: LGM asked Box, through the connector, to move guard
  `guard-incident-064657f91123.txt` into the folder it is already in (so a yes would change
  nothing). Fly answered **403 "endpoint is not supported by the Box connector"**. The agent
  cannot move, rename, describe or tag its own guard file; only a person in the Box app can.
- `public_view.shared_url` is `null`: no folder is shared yet. When the owner makes a "people
  with the link, can view" link on a case folder by hand in Box, the desk shows it.

Shown live on 2 Jan 2027 (added after this receipt): before owner night 2 the owner wrote `release` in the
Box description of `guard-incident-58501d7d46af.txt` (Box records 09:56 IST), and that night's journal retired
the guard with the reason "[owner] wrote 'release' on the guard file in Box"; before night 3 the owner moved the
file into `guard-off`, and afterwards moved it back and wrote `keep` (10:12:10 IST). See
[`../owner-nights/night2-run-80624b497f7f/`](../owner-nights/night2-run-80624b497f7f/README.md) and
[`../owner-nights/night3-run-10e3bbf78cfd/`](../owner-nights/night3-run-10e3bbf78cfd/README.md). The rule is
covered by `tests/test_box_owner_word.py`.
