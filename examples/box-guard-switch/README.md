# Box guard switch, flipped by hand

On 31 Dec 2026 the owner turned the guard for the incident of the desk's then-featured night (`incident-fd206f07662c`, run `run-045f5124f4b9`, N3-isolate night 5; the desk features round 6 night 9 since 1 Jan 2027) off and back on from the Box web app, and screen-recorded both moves. Nothing in LGM was changed for this.

1. At about 15:58 IST, in Box, the owner moved `guard-incident-fd206f07662c.txt` from `lgm-incidents/guard-on` to `lgm-incidents/guard-off`.
2. At 15:59:50 IST, `lgm guard refresh` on `lgm-controller-main` reported `status: disabled`, `decided_by: you moved guard-incident-fd206f07662c.txt into guard-off`.
3. At about 16:05 IST, the owner moved the file back into `guard-on`.
4. At 16:08:43 IST, the same command reported `status: active`, `decided_by: guard-incident-fd206f07662c.txt is in guard-on`.

`refresh.json` holds both results. For step 2 only the two changed fields were copied from the terminal; the full output of that refresh was not saved. For step 4 the full output was saved, and the guard entry is copied from it unchanged.

The guard rule is in `lgm/integrations.py`: a guard is on when its record is active, its file is in `guard-on`, and it is not in `guard-off`. The Fly Box connector cannot move or delete files, so only a person can flip the switch. The screen recordings are not committed. Short cuts from them appear in the demo film.
