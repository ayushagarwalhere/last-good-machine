# Docker baseline

"Couldn't this be Docker plus git?" This runs the same night through the same
code with Docker, so the answer is numbers, not opinion.

`scripts/docker_baseline.py` records the sample night from `lgm/fixture.py`
(culprit: the tidy-up deletes `~/.local/bin/lgm-report`), padded to N=7 actions
with one no-op command. The real `Controller` records it in a long-running
container (the bench) and runs `docker commit` after every action that runs
or writes. The real bisect (`Controller.investigate`) then starts each lab as
`docker run --network none` from a committed image. Inside the containers the
same `lgm/worker.py` that runs on Sprites does the reads, writes, commands and
project checks. A last sweep starts one lab per committed image and runs both
project checks.

Every number below comes from [`results.json`](results.json), measured 31 Dec 2026
02:47 IST on Docker Desktop 29.1.3 (linux/amd64, Windows laptop), base image
`python:3.12-slim`, already pulled.

| Step (N=7) | p50 | p95 |
|---|---|---|
| `docker commit` after an action | 1284 ms | 1521 ms |
| lab start (`docker run --network none`) | 0.49 s | 0.54 s |
| lab check (project B) | 0.52 s | 0.64 s |
| lab start + check + `docker rm` | 1.24 s | 1.46 s |
| sweep: lab start + both checks, 8 images | 1.95 s | 2.36 s |
| full investigation (6 labs, found action 4 of 7) | 7.9 s total | |
| record the night (7 actions + commits + checks) | 24.4 s total | |
| image disk: 8 commits | 10.1 MB of layers (about 1.27 MB per commit) | |

The `--network none` lab ran the same egress probe the Sprite labs run: HTTPS
resolution and a raw-IP connection both failed.

## What Docker does not do the same way

- **Whole machine.** Only what we copied in is in the container. `~/.local/bin/lgm-report`
  is in the image because the script wrote it. A real dev box's home, dotfiles, caches
  and installed tools are not there unless you build them into an image.
- **No fork of a running machine.** `docker commit` copies the filesystem and pauses
  the container while it does. It does not keep processes or memory. A lab is a
  new container from an image.
- **Egress.** `--network none` turns off all networking. There is no per-domain policy
  that labs inherit from the bench and no egress audit log. Containers share the
  host kernel.
- **Disk.** Each commit is a new image layer. Here that was about 1.27 MB per commit for
  a 5-file workspace, kept until someone runs `docker rmi`. A real home directory
  makes bigger layers.
- **Credentials.** There is no connector gateway, so Box, Pinecone or Deepgram keys
  would have to be mounted or passed into the container.

The Sprites side of the table comes from `scripts/measure_sprites.py --live`
(results go to `examples/sprites-measured/results.json`). It is a separate run.

## Run it

```sh
python scripts/docker_baseline.py            # N=7, rewrites results.json, removes its containers and images
python scripts/docker_baseline.py --keep     # keep them to inspect
python scripts/docker_baseline.py --dry-run  # print the steps only
```

Set `DOCKER` if the CLI is not on PATH. The script refuses to write results that
contain a host path.
