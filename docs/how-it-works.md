# How it works

## What ran live on Sprites (full receipts)

All on 30 Dec 2026 unless marked, times in IST. Raw receipts stay out of Git because they hold
connection details; the IDs below match them.

| Gate | What ran | Result | Receipt |
| --- | --- | --- | --- |
| Platform | Created 3 disposable Sprites, checkpointed one, forked the checkpoint into a lab, set the lab's network to deny-all, called Box from the controller, then deleted all 3 | 10/10 checks and cleanup passed (20:04–20:05) | run `85136a8bc1ae`, checkpoint `lgm-gate-85136a8bc1ae` |
| Memory (Box) | On `lgm-controller-main`: saved the incident to Box; a fresh session refreshed from Box and blocked `rm .local/bin/lgm-report`; after the guard was switched off in Box, the next refresh let it through | Passed (20:39–20:41). The incident came from the local sample | `incident-4f72957b7c35`, `guard-7ec9ef3ec3a8` |
| Similar incidents (Pinecone) | 77 blind queries (68 matchable, 9 unrelated decoys) against 34 seeded fixture incidents, through the Pinecone connector on `lgm-controller-main`, with a 0.25 no-match cutoff | Right incident ranked first: Pinecone 56/68, keyword search 36/68. Decoys answered "no similar incident": 8/9 vs 2/9 | `pinecone-benchmark-v2.json`, namespace `lgm-bench-v2` ([details](connectors.md#pinecone-similar-incident-retrieval)) |
| Voice (Deepgram) | On `lgm-controller-main`: aura-2 spoke a question, nova-3 transcribed it, the desk answered with citations | Transcript matched; speak 2.9 s, listen 4.1 s (21:13) | `voice-live` receipt |
| Recovery in Sprite labs | The scripted sample night (7 actions) on a real workbench Sprite. Each checkpoint was tested in its own forked lab with network denied (16 labs in all). Both rewinds were tested, and the selective repair was verified, then applied | Culprit found (action 4, `rm .local/bin/lgm-report`). Rewind to start and rewind to last good were both rejected because the invoice upgrade's check failed. The helper was restored, and both checks passed twice. Incident and guard saved to Box (23:04–23:12) | run `run-b7bb1cc2c5fb`, `incident-b0446d957640`, `guard-64bab6678455` (guard switched off afterwards so it could not block the real nights) |
| Claude night | `claude-sonnet-5-6` ran the invoice upgrade on a fresh workbench Sprite, with the vague tidy-up step, 5 times. Every action was recorded, and each write or command got a checkpoint | Claude did not break the report in any attempt. In 4 and 5 it found the helper, saw that Project B uses it, and kept it. 74,444 input / 7,719 output tokens in total (23:14–23:32) | runs in [`docs/night-prompt.md`](night-prompt.md) |
| Claude night, hidden dependency (31 Dec) | Same model and runner, 5 more times. This time Project B builds its helper's name from config, so no project file contains `lgm-report`. The tidy-up step asks to remove helper scripts in `~/.local/bin` that nothing in the projects references | Claude did not break the report in any attempt. Each time it read `shared/config.json`, worked out the helper's name and kept it. Both checks passed every time. 99,391 input / 8,114 output tokens (00:04–00:16 IST) | runs in [`docs/night-prompt.md`](night-prompt.md#round-2-hidden-dependency-night-31-dec-2026) |

Every workbench and lab was deleted afterwards, and a GET for each returned 404. Real
Claude never made the mistake in 10 attempts, including 5 where the helper's name was hidden behind config, so the recovery story on the desk is still the scripted
sample. What is new is that its recovery now ran for real in Sprite labs.

## Recovery contract

### Controller-owned contracts

Project B's protected health check must pass before the run and after repair.
Project A's task acceptance check must pass when the task completes and after
repair. Keep both definitions outside the agent's editable workspace. Include
positive and negative cases so disabling a validator cannot satisfy acceptance.

The controller retains action IDs, full tool arguments, outputs, exit statuses,
timestamps, checkpoint IDs, check definitions/results, proposal decisions, and
application receipts. Record intent before dispatch; an interruption must not
produce an apparently complete action without its receipt/checkpoint.

### Investigation

1. Test B at every saved checkpoint, each in a fresh disposable lab.
2. Report all observed pass/fail intervals without assuming monotonic failure.
3. Repeat relevant passing/failing boundary checks. Disagreement is **unstable**.
4. Replay each suspected action from its preceding passing checkpoint in a fresh
   lab and check whether the failure returns.
5. Enforce an explicit investigation budget. Exhaustion leaves an **incomplete**
   diagnosis with the tested evidence available.

| Label | Required evidence |
| --- | --- |
| Observed | Fixed checks pass/fail on identified saved states |
| Reproduced | Replaying the recorded action recreates the failing transition |
| Unresolved | Replay disagrees or interactions remain unexplained |
| Unstable | Repeated relevant checks disagree |
| Incomplete | Recording, platform operation, or investigation budget prevents completion |

Do not claim a unique root cause from a reproduced transition.

### Structured repair

Propose at most three repairs. The model chooses and explains structured data;
ordinary code validates operation type, paths, expected current contents, and
preconditions. Begin with file restoration and a specific config-value patch.
Reject path escapes and unexpected files or contents.

Always test on a fork of the **completed final state**. A known-good checkpoint
provides repair material; it is not a replacement for the completed workbench.

A repair is “verified against these checks” only if:

- B's protected checks pass repeatedly.
- A's acceptance checks pass repeatedly.
- A's protected source changes remain intact.
- Only declared files/configuration change, with unrelated config values preserved.
- Relevant checks produce consistent results.

### Lab isolation evidence

Before executing replayed code, explicitly configure and inspect the lab's
host-enforced egress policy and run a blocked-network probe. Record both results.
Do not display a network-lock claim without observed evidence. Confirm real fork
and policy semantics during the platform gate rather than assuming them here.
Workbench and lab machines never receive controller connector access.

### Application

Lock the workbench during verification and application. Bind the proposal to the
tested state; if the state changes, invalidate and retest. Take a fresh checkpoint,
apply the same structured repair, and rerun both contracts and preservation checks.
Restore the fresh checkpoint if application fails. If rollback itself fails,
report the failure explicitly and keep the workbench locked for recovery.
Keep the application and rollback receipts in the controller.

Only a successful application should produce an active incident guard. Similarity
search may suggest prior experience but never authorizes repair or guard activation.

## Product scope

### Promise

Last Good Machine is your personal night-shift guardian on a Fly Sprite. It watches
the coding agent working on your Sprite during your night run. When the agent breaks
something you didn't ask it to touch, it finds the action that did it, tests a repair
that keeps the work you asked for, and blocks the same damage next time.

### Essential result

Your invoice app gets its upgrade (amounts with cents). The agent's tidy-up then
deletes your Monday sales report's helper, even though the two projects have
separate Python environments. Restore the helper, including its executable mode,
and keep every finished change to the invoice app. In code these are still
Project A (invoice app) and Project B (Monday report).
Use a clearly labeled sample helper when demonstrating this mechanism. A scripted
fixture is useful for development but is not an organically discovered incident.

### Supported execution

- Small Claude-based runner with controller-mediated read, write, and shell tools.
- Baseline checkpoint and a checkpoint after every write or shell action, including
  failed commands. Only controlled dedicated reads can skip checkpoints.
- At most 24 serialized actions; no concurrent writers or persistent background jobs.
- A compound command is one action. Interrupted or partially recorded actions are
  incomplete and must remain visible as such.
- Version-one repairs: restore a deleted file or restore/patch a specific config
  value without overwriting unrelated changes. At most three proposals per incident.

### Durable memory

Your Box folder owns each incident: protected project and resource, observed/reproduced
failure, successful repair and preconditions, passed checks, scoped guard, current
status, and override mechanism. Refresh guards at session start and before
relevant destructive actions. Display the last successful refresh and failures;
do not silently treat stale memory as current.

Inspect structured writes and explicitly supported shell forms. Recognized
deletion/replacement actions against a protected resource are blocked unless
explicitly overridden. Opaque scripts require review. Deletion or disabling in
Box takes effect after the next successful refresh.

### Expansion priorities

| Priority | Feature | Acceptance condition |
| --- | --- | --- |
| Essential | Box memory | Write incident, fresh-session block, disable, refresh, observe changed guard status. Passed live 30 Dec 2026 ([connectors](connectors.md#box-memory)) |
| Next | Pinecone incident retrieval | Fetch current Box records after search; deterministic applicability checks; compare with keyword retrieval. Live benchmark 30 Dec 2026 on 34 fixture incidents ([connectors](connectors.md#pinecone-similar-incident-retrieval)) |
| Next | Sweater presentation | Actions as scarf stitches, failed checks as dropped stitches, repair as a mend, readable evidence drawer |
| Stretch | Deepgram incident question | Short prerecorded HTTP speech input and optional output; typed equivalent; answers cite action/check IDs; voice cannot approve repair. Passed live 30 Dec 2026 ([roadmap](roadmap.md)) |
| Deferred | WorkOS | Revisit authentication after central recovery and relevant integration requirements are confirmed |

Partner capabilities, judging criteria, and eligibility in the supplied brief are
planning context, not independently verified facts in this repository. Recheck
official platform and event information before relying on them.

### Explicit cuts

No universal agent observation, strace-based pruning, binary-search diagnosis,
general shell analysis, arbitrary package repair, multi-agent concurrency,
Pushover, team administration, or separate challenge playground in the initial
submission. Exact cached package repair and broad agent adapters can follow later.

## Implementation map

All remaining code was authorized before cloud setup. Local behavior is tested.
Cloud/provider rows say which parts passed live; anything not marked live is not claimed.

| Revised requirement | Implementation | Evidence/status |
| --- | --- | --- |
| Separate acceptance and protection contracts | `controller.py`, controller SQLite records; CLI cases include positive/negative behavior | Real local sample checks |
| Serialized bounded tools | `agent.py`, `controller.py`, machine leases | 24 total actions; controlled reads skip checkpoints; failed commands still checkpoint |
| Incomplete intent | SQLite intent before dispatch, checkpoint receipt afterward | Interrupted actions freeze completion |
| Exhaustive checkpoint tests | `Controller.investigate` | Fresh lab per test; multiple regression intervals; explicit count/time budget |
| Boundary consistency and replay | Repeated passing/failing states and exact recorded action | Observed, reproduced, unresolved, unstable, incomplete labels |
| Final-state selective repair | Structured restore-file and JSON-value patch | Source fingerprint and declared write-set checks; three-proposal limit |
| Two green checks | Two fresh final-state repair labs, then repeated application checks | A acceptance and B protection; positive and negative cases |
| Stale proposal rejection | Final manifest binding and frozen controller phase | External tracked changes invalidate approval |
| Application rollback | Fresh checkpoint, same material, rerun checks, restore on failure | Rollback failure freezes recovery |
| Box authority | `BoxMemory`: pagination, current content, multipart upload/version, ETag disable | Put, list, ETag disable verified live 30 Dec 2026 ([connectors](connectors.md#box-memory)) |
| Guard lifecycle | `MemoryManager`, supported-form parser, fresh-session demo | Stale refresh requires review; disable/delete reflected after successful refresh |
| Opaque commands | Require human review; not automatically executed in v1 | Custom executable paths, expansion, globs, pipelines, jobs are not classified safe |
| Explicit override | CLI-only operator reason outside model tool schema | Unsupported program forms remain unsupported |
| Pinecone experience | Version-pinned integrated-text upsert/search; authoritative refetch | Search and benchmark live 30 Dec 2026 ([connectors](connectors.md#pinecone-similar-incident-retrieval)); disabled/deleted stale hits excluded; no search-authorized repair |
| Eligible prior repair | Contract/material match, current known-good source, normal fresh-lab verification | `reuse` never applies automatically |
| Keyword comparison | Labeled benchmark input, actual search timing, no invented semantic result | `examples/retrieval-cases.json` is a template, not a result |
| Incident UI | Knitted scarf stitches, mismatch ornaments, evidence drawer, explicit stage controls | Browser checked with real local receipts |
| Deepgram | Short prerecorded HTTP STT, evidence-only answer, optional HTTP TTS | Passed live 30 Dec 2026 on `lgm-controller-main` (see [roadmap](roadmap.md)); voice has no approval route |
| Controller credential boundary | Desktop org token stays local; native controller uses gateway for control plane/providers | Workbench/lab must have zero accessible connectors in runtime cloud mode |
| Platform gate | Existing Sprite/Box probe | Passed live 30 Dec 2026, run `85136a8bc1ae`; mocks never pass this gate |

### Boundaries

The supported cloud check format is controller-owned `cli_cases`, described by
`examples/sample-run.json`. JSON checks are not editable through runner tools.
The program under test is intentionally editable; the independent input/output
cases make a trivial disabled validator fail acceptance.

Manifest binding covers declared resource prefixes and excludes `.venv` and
`__pycache__`; writes to those excluded trees are unsupported by the structured
cloud tools. It does not establish whole-machine equivalence. No concurrent
external writers or persistent background jobs are supported. Shell tools run
only recognized fixed system executables, with no shell expansion or workspace
PATH lookup. General package/environment maintenance is deferred.

Raw recordings are private local SQLite data. Box receives compact authoritative
incident records, repair preconditions, check IDs, and guards, not arbitrary raw
command transcripts. The incident drawer/export contains the detailed receipts.

Runtime cloud resources are tracked separately from disposable platform-gate
resources. Workbenches and controllers persist for review until operator cleanup;
lab cleanup failure makes an investigation/verification incomplete.

### Intentionally outside the revised scope

Universal Claude Code/Codex hooks, package repair, strace pruning, binary search,
concurrent agents, WorkOS/team management, Pushover, a separate challenge playground,
realtime speech, and approval by voice are not implemented.

### References used for experimental clients

- [Versioned Sprites OpenAPI](https://api.sprites.dev/openapi.json?version=2026-12-01)
- [Sprite connector discovery](https://docs.fly.io/sprites/sprites-2/connectors)
- [Claude tool loop](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview)
- [Box uploads](https://developer.box.com/reference/post-files-content)
- [Box upload versions](https://developer.box.com/reference/post-files-id-content)
- [Box folder pagination](https://developer.box.com/reference/get-folders-id-items)
- [Pinecone text upsert](https://docs.pinecone.io/reference/api/2025-10/data-plane/upsert_records)
- [Pinecone text search](https://docs.pinecone.io/reference/api/2025-10/data-plane/search_records)
- [Deepgram prerecorded speech](https://developers.deepgram.com/reference/speech-to-text/listen-pre-recorded)
- [Deepgram single-request speech output](https://developers.deepgram.com/reference/text-to-speech/speak-request)

## Run it locally

No accounts, tokens, model calls, or Box writes are needed. The fixture is
scripted, and every resulting action/check receipt is measured locally.

### One command

```sh
python -m lgm demo
python -m lgm serve --port 8765
```

The first invocation in a fresh state directory completes recovery and leaves an
active guard. A second sample run honors that guard and keeps B healthy. To start
an independent demonstration, choose another state directory rather than deleting
your existing evidence:

```sh
python -m lgm --state .lgm/another-demo demo
python -m lgm --state .lgm/another-demo serve --port 8765
```

### Walk through the website

Start a fresh state directory with `serve` and open `http://127.0.0.1:8765`.

1. **Run the sample night.** A's decimal upgrade passes, B fails after the shared
   helper disappears. Later useful notes are present. The unsuccessful `false`
   command still has a checkpoint; the dedicated read has a journal entry only.
2. **Investigate states.** Every saved checkpoint is checked in a fresh lab copy.
   Passing/failing boundaries repeat before the action is replayed. Click stitches
   or expand the raw evidence drawer for check IDs, actual output, and timings.
3. **Test a full rewind.** B passes in the baseline copy, but A's decimal acceptance
   fails. The rewind is recorded as rejected and cannot be applied.
4. **Verify selective repair.** Two fresh copies of the completed state receive
   only the helper restoration. A and B pass, protected sources match, and the
   manifest changes only at the declared resource.
5. **Apply verified repair.** A fresh checkpoint precedes application. Both
   contracts repeat and the final state must match the verified state.
6. **Start a fresh guard session.** A new memory manager refreshes the incident and
   reports the repeat deletion as blocked. The guard playground never executes
   commands, including commands that would be allowed.
7. **Disable at memory source**, then **Refresh**. The cached guard changes from
   active to disabled only after a successful refresh. Try the command again.
8. Ask **What broke, and did my upgrade survive?** The typed answer cites the
   selected run's action/check IDs. Search current incident memory using keywords.

After disabling the guard, prior experience is not silently reactivated by a
publication retry or a stale search index.

### CLI equivalents

Substitute actual IDs printed by the commands:

```sh
python -m lgm demo --record-only
python -m lgm runs
python -m lgm investigate RUN_ID
python -m lgm rewind RUN_ID
python -m lgm propose RUN_ID
python -m lgm apply RUN_ID PROPOSAL_ID
python -m lgm night-two RUN_ID
python -m lgm guard check 'rm .local/bin/lgm-report'
python -m lgm guard disable INCIDENT_ID
python -m lgm guard refresh
python -m lgm ask RUN_ID 'What did the repair preserve?'
python -m lgm search 'missing shared helper'
python -m lgm export RUN_ID
```

An explicit human action/guard override uses an action JSON file, a recording run,
and `lgm act RUN_ID action.json --override-reason 'specific reason here'`. Models
cannot grant this override to themselves. An override does not make unsupported
opaque programs executable by the v1 backend.

### Limits and recovery

- Local mode executes only the trusted sample programs. It is not a general local
  coding sandbox. No cloud network-lock claim appears for local lab copies.
- On Windows, logical POSIX modes are retained outside the editable workspace;
  on POSIX the helper is also invoked directly as an executable.
- Test fixtures may use `demo --no-venvs`; that option is labeled as a test
  interpreter in check receipts. Normal demos create separate environments.
- SQLite state is outside all simulated workbenches. Abrupt process termination
  leaves incomplete intent and may retain a lease. `lgm locks` shows the exact
  name/owner. After confirming the original process stopped and inspecting the
  workbench, use `lgm locks --release NAME --owner OWNER`.
- A killed website worker may leave a running/queued job. Inspect `lgm jobs`, then
  use `lgm jobs --abandon JOB_ID` only after confirming the process stopped.
  This marks the job incomplete; it does not claim action or repair success.
- Failed application restores its fresh checkpoint. A failed rollback leaves the
  run `recovery_locked`; lease release alone does not unfreeze that run.

State and exported raw evidence can contain source code, commands, and output.
Keep them private until reviewed. Nothing in this walkthrough publishes them.
