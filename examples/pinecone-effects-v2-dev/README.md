# Effects v2, measured on the dev split only

**Dev result, not a held-out claim.** Run 2 Jan 2027, 03:48–03:50 IST, with 106 Pinecone calls
([`calls/dev/`](calls/dev/)), on guard v3's calibration half. These are the same 30 cases guard v5
calibrated on (15 repeats, 15 lookalikes). Guard v6's held-out set was not touched.

Effects v2 (`lgm/effects.py`) widens the effect check beyond "same resource at the same time". It
adds three kinds of filter key:

- `env:KEY`: an env var set in a shared file. That means an env file, a login file or a systemd
  `Environment=` line outside any one project folder. Inside a project folder the key is marked
  `@local` and is text only.
- `file:PATH`: a shared file itself (`shared/…`, `.config/…`, a login file), whatever writes to it.
  Inside a project folder it is `@local`.
- `sock:PATH@when`: a listener on a unix socket (`unix:`, `ListenStream=`, `--socket`, `--bind unix:`,
  or a `*.sock` path) in a start line.

| Set | rule | caught | right incident | false review |
| --- | --- | --- | --- | --- |
| dev, effects v1 (guard v5's dev run) | effect filter match | 0/15 [0, 0.204] | 0 | 0/15 [0, 0.204] |
| dev, effects v2 | effect filter match | 0/15 [0, 0.204] | 0 | 0/15 [0, 0.204] |

**No change on dev.** 9 of the 30 cases gained a shared-file key, but no past incident in the corpus
touched those exact files, so none matched, in either direction. No dev case sets an env var in a
shared file or listens on a socket. This dev split can't show whether the widening helps. It shows
only that it added no false review here. Tests of the parsing are in
[`tests/test_guard_v5.py`](../../tests/test_guard_v5.py) (`test_effects_v2_env_shared_files_and_sockets`).
To claim anything, the widening needs its own pre-registered held-out set.
