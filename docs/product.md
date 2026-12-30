# Product scope

## Promise

Last Good Machine watches your coding agent work, finds reproducible regressions,
and tests a repair that preserves the task you actually wanted completed.
It remembers verified incidents and blocks supported repeats.

## Essential result

Project A receives a useful upgrade. Cleanup deletes a shared helper used by
Project B, despite the projects having separate Python environments. Restore the
helper, including its executable mode, while retaining A's completed changes.
Use a clearly labeled sample helper when demonstrating this mechanism. A scripted
fixture is useful for development but is not an organically discovered incident.

## Supported execution

- Small Claude-based runner with controller-mediated read, write, and shell tools.
- Baseline checkpoint and a checkpoint after every write or shell action, including
  failed commands. Only controlled dedicated reads can skip checkpoints.
- At most 24 serialized actions; no concurrent writers or persistent background jobs.
- A compound command is one action. Interrupted or partially recorded actions are
  incomplete and must remain visible as such.
- Version-one repairs: restore a deleted file or restore/patch a specific config
  value without overwriting unrelated changes. At most three proposals per incident.

## Durable memory

Box owns each incident: protected project and resource, observed/reproduced
failure, successful repair and preconditions, passed checks, scoped guard, current
status, and override mechanism. Refresh guards at session start and before
relevant destructive actions. Display the last successful refresh and failures;
do not silently treat stale memory as current.

Inspect structured writes and explicitly supported shell forms. Recognized
deletion/replacement actions against a protected resource are blocked unless
explicitly overridden. Opaque scripts require review. Deletion or disabling in
Box takes effect after the next successful refresh.

## Expansion priorities

| Priority | Feature | Acceptance condition |
| --- | --- | --- |
| Essential | Box memory | Write incident, fresh-session block, disable, refresh, observe changed guard status |
| Next | Pinecone incident retrieval | Fetch current Box records after search; deterministic applicability checks; compare with keyword retrieval |
| Next | Sweater presentation | Actions as scarf stitches, failed checks as dropped stitches, repair as a mend, readable evidence drawer |
| Stretch | Deepgram incident question | Short prerecorded HTTP speech input and optional output; typed equivalent; answers cite action/check IDs; voice cannot approve repair |
| Deferred | WorkOS | Revisit authentication after central recovery and relevant integration requirements are confirmed |

Partner capabilities, judging criteria, and eligibility in the supplied brief are
planning context, not independently verified facts in this repository. Recheck
official platform and event information before relying on them.

## Explicit cuts

No universal agent observation, strace-based pruning, binary-search diagnosis,
general shell analysis, arbitrary package repair, multi-agent concurrency,
Pushover, team administration, or separate challenge playground in the initial
submission. Exact cached package repair and broad agent adapters can follow later.
