# Guard v6: the guard as shipped, on a fresh held-out set

Pre-registered in [`prereg.md`](prereg.md) (pushed 2 Jan 2027 03:38:52 IST in cc336a9, first Pinecone call
03:39:17 IST), then run once, 03:39–03:42 IST, with 165 Pinecone calls ([`calls/heldout/`](calls/heldout/)).

**Result: target missed.** The shipped guard caught 10/13 repeats with 1/15 false reviews. The target
was at least 12/13 caught with at most 1 false review. False reviews were within target; catches were not.

| Arm | Caught | Right incident | False reviews |
| --- | --- | --- | --- |
| **Shipped guard (primary)** | **10/13** [0.497, 0.918] | 10 | **1/15** [0.012, 0.298] |
| Effect check alone | 10/13 | 10 | 1/15 |

The reranker answered HTTP 429 on every call (monthly quota), so, as shipped, only the effect check
could hold. Both rows are therefore the same. Rank fusion scored every case but never holds.

Files: 30 real public GitHub files that guard v5 never saw ([`sources.json`](sources.json), how:
[`collect-log.json`](collect-log.json), [`../../scripts/pinecone_guard_v6_collect.py`](../../scripts/pinecone_guard_v6_collect.py)).
A free non-Claude model labelled them with guard v5's question, frozen ([`labels.json`](labels.json)). A seeded
draw gave 13 repeats and 15 lookalikes ([`cases.json`](cases.json)). Per case: [`heldout-per-case.json`](heldout-per-case.json).

## What it missed, and the false review

Read after the run. Nothing was changed because of it, and any fix needs a new held-out set to be claimed.

- **S16, supervisor (missed):** noVNC with `--listen 8080` in a file with five programs. The parser took
  `localhost:5900` from the same command as the host port, so the keys said `port:5900@boot`.
- **S17, supervisor (missed):** `control start 8080`, a bare port argument. No port was parsed, so the
  only key was `start:app@boot`, which no incident has.
- **S21, rc.local (missed):** `/usr/sbin/httpd -p8080` in the foreground. `-p8080` without a space is not
  read as a port, and a foreground line is not read as a start. Only the backgrounded `wifi start` was.
- **S04, systemd (false review):** `Environment=PORT=8080` in a unit whose `ExecStart` is a placeholder. The
  labeller said it starts nothing. The parser said it starts something at boot on port 8080.

Guard v5's real-file misses were the same kind of problem (a port read from the wrong token). The effect check
is as good as the static parse of the command.
