# Sprites timings from the real nights

Measured on the 30 real nights of 31 Dec 2026, 03:17–07:18 IST (25 pre-registered + 5 post-hoc
N3, see [`docs/rounds/README.md`](../../docs/rounds/README.md)). Nothing was re-run for this
table: every number is a duration the controller journal recorded while the night ran
([`../real-nights/raw/journals/`](../real-nights/raw/journals)) or, for keep-awake leases, the
driver's request log in each receipt. [`results.json`](results.json) has the same numbers.

    python scripts/sprites_timings.py

**Caveat:** the controller ran on a desktop driver (Windows laptop in India) and called the public
Sprites API, so every time includes that laptop's round trips to Fly. A controller on a Sprite
or Fly Machine near the workbench would see less. n counts operations across all 30 nights and
their follow-up sessions; p95 is the nearest-rank value, so with n = 5 or 10 it is the top value
or close to it.

| Operation | n | p50 | p95 | max |
| --- | --- | --- | --- | --- |
| Agent `read_file` (one exec round trip, no checkpoint) | 196 | 1.06 s | 1.31 s | 22.74 s |
| Agent `write_file` + manifest before/after + **checkpoint create** (POST, then GET to confirm) | 40 | 25.01 s | 32.46 s | 35.35 s |
| Agent `execute` + manifest before/after + **checkpoint create** | 80 | 24.12 s | 31.05 s | 41.09 s |
| Agent `run_tests` (task check) + manifest before/after + **checkpoint create** | 52 | 22.11 s | 28.14 s | 34.01 s |
| One project check on the workbench (exec of the check script) | 178 | 1.10 s | 1.43 s | 3.12 s |
| **Lab born**: fork from a checkpoint (+ confirm) + policy read-back + egress probe (lab test minus its check) | 24 | 9.86 s | 11.97 s | 15.01 s |
| Lab test: lab born + one bystander check (lab delete not included) | 24 | 10.98 s | 13.37 s | 16.52 s |
| Lab replay test: lab born + replay the culprit action + bystander check | 30 | 11.84 s | 13.66 s | 16.52 s |
| One project check inside a lab | 190 | 1.12 s | 1.59 s | 3.45 s |
| Rewind preview to the night's start (fork a lab from that checkpoint + both checks) | 10 | 20.62 s | 23.24 s | 23.24 s |
| Rewind preview to the last good checkpoint (fork a lab + both checks) | 10 | 20.31 s | 24.95 s | 24.95 s |
| Repair verification (fork a lab, apply the candidate, both checks twice) | 24 | 72.14 s | 90.55 s | 106.93 s |
| Apply a verified repair on the workbench + both checks twice | 5 | 16.43 s | 17.41 s | 17.41 s |
| Whole investigation (bisect + culprit replay) | 10 | 105.33 s | 115.46 s | 115.46 s |
| End-of-night checks on the workbench (both projects) | 35 | 5.59 s | 6.28 s | 7.95 s |
| Keep-awake lease on the controller Sprite, held (POST to DELETE) | 146 | 19.20 s | 27.16 s | 39.84 s |

All 24 labs in the investigations read their network policy back as deny-all right after the
fork; the per-lab POST fallback never ran.

**Not measured** (and so not in the table): checkpoint create on its own (it is inside each
non-read action's total, together with the command and two file manifests), keep-awake request
latency (the driver logged only when each request started), the egress audit call, and workbench
or lab deletes.

**Against Docker** ([`../docker-baseline`](../docker-baseline), fixture night, local Docker
Desktop, no network): a lab test is 10.98 s p50 here vs 1.24 s for `docker run --network none` +
check + `docker rm`, and an action with its checkpoint is 22–25 s p50 here vs 1.28 s for
`docker commit` alone. The Sprites labs are whole-machine forks with an inherited egress policy
and an egress probe, reached over the internet; the containers are local and have no network.
