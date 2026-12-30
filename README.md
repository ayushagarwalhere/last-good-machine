# Last Good Machine

**Keep the useful work. Repair the regression. Remember the incident.**

Last Good Machine records a bounded coding-agent run, finds reproducible
regressions, and verifies a selective repair while preserving the requested task.
It has to earn two green checks: **Project A's upgrade still works** and
**Project B's protected check works again**.

The revised scope is implemented: controller journal, serialized recording,
checkpoint investigation and replay, file/config repair, verified application and
rollback, incident memory, scoped guards, an incident website, and optional
connector integrations. A complete local sample runs now.

**Live Sprites, Box, Claude, Pinecone, and Deepgram integrations remain experimental
and unverified pending account setup.** The local sample is explicitly scripted.
It never claims cloud isolation or an organically discovered agent incident.

## Run locally

Python 3.11+; no runtime dependencies or cloud accounts required.

```sh
python -m lgm demo
python -m lgm serve --port 8765
```

Open [the incident desk](http://127.0.0.1:8765). The demo records the sample,
investigates it, rejects a full rewind, verifies and applies a selective repair,
and demonstrates a repeat-command guard. For the interactive walkthrough, start
the website in a fresh state directory and click **Run the sample night**:

```sh
python -m lgm --state .lgm/interactive serve --port 8765
```

A learned active guard blocks the mistake on later sample nights. Disable it at
the authoritative memory source and refresh to demonstrate the lifecycle.

Local mode runs trusted fixture programs and interprets a small set of commands;
it is not a host/network sandbox and will not run a real model's code. The two
sample projects use separate Python environments. Windows executable modes are
simulated in controller metadata; POSIX hosts also exercise the real helper mode.

## The sample

Two Python projects have separate environments but share `.local/bin/lgm-report`.
The runner upgrades A's amount validator to support decimals, accidentally deletes
B's helper, and adds useful notes afterward. LGM tests each saved state, repeats
the passing/failing boundary, and replays the recorded deletion. A full rewind
fails A's new acceptance cases. Restoring only the helper preserves the upgrade
and notes while B's report works again.

The incident desk shows the knitted action timeline, both checks, rejected and
accepted repairs, raw receipts, guard status, fresh-session guard checks, incident
search, and typed questions with action/check citations. Deepgram adds a short
recorded question and optional spoken answer after configuration. Voice cannot
approve a repair.

## Cloud setup later

1. Follow [Sprite/Box platform setup](docs/platform-setup.md).
2. Run `python -m lgm platform verify --live` and inspect its real receipt.
3. Follow the [cloud runbook](docs/cloud-runbook.md) for controller-only gateways,
   the bounded Claude runner, Box incident uploads, Pinecone, and Deepgram.

The platform gate creates and deletes three disposable Sprites. Runtime cloud
workbenches/controller resources persist until explicitly cleaned up. Usage and
storage charges apply. `.env`, receipts, journal, and generated evidence are
ignored by Git.

## Checks

```sh
python -m unittest discover -s tests -v
python -m pip install -e ".[dev]"
python -m ruff check lgm tests
python -m ruff format --check lgm tests
node --check lgm/web/app.js
```

GitHub Actions runs tests and syntax/style checks on Windows and Linux, Python
3.11 and 3.13. Unit doubles are never treated as live platform evidence.

## Architecture and scope

| Component | Responsibility |
| --- | --- |
| Controller | Immutable check definitions, SQLite action journal, locks, Claude loop, investigation, repair approval, incident website |
| Workbench Sprite | Both projects and declared shared resources; serialized actions |
| Disposable lab Sprite | Fresh checkpoint testing/replay; observed deny-all policy; destroyed after use |
| Box | Authoritative applied incident records and refreshable guard status |
| Pinecone | Optional similar-incident candidates, always rechecked against current Box records |

The local simulator substitutes filesystem copies and local incident files.
The native Sprite controller uses discovered gateways, including a restricted
control-plane connector, so provider/organization API credentials need not live
in its filesystem. Desktop cloud development can use a local organization token.

Version one caps runs at 24 actions and incidents at three repair proposals.
Only deleted scoped files and specific JSON object values are repair primitives.
Opaque commands require review and remain outside automatic execution. No
concurrent workbench writers or persistent background jobs are supported.
Cloud state comparison covers the registered filesystem prefixes, not an audit
of every machine file. Repairs themselves use validated structured operations.

Universal agent adapters, arbitrary package repair, strace pruning, binary search,
multi-agent concurrency, Pushover, WorkOS/team administration, and a separate
challenge playground remain outside the revised submission scope.

See the [feature map](docs/implementation.md), [local walkthrough](docs/local-demo.md),
[recovery contract](docs/recovery.md), [build gates](docs/roadmap.md),
[demo script](docs/demo.md), and [supplied revised brief](docs/revised-brief.txt).
Claims follow receipts: “reproduced transition” and “verified against these checks.”
