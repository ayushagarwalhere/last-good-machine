# Product scope

## Promise

Last Good Machine is your personal night-shift guardian on a Fly Sprite. It watches
the coding agent working on your Sprite during your night run. When the agent breaks
something you didn't ask it to touch, it finds the action that did it, tests a repair
that keeps the work you asked for, and blocks the same damage next time.

## Essential result

Your invoice app gets its upgrade (amounts with cents). The agent's tidy-up then
deletes your Monday sales report's helper, even though the two projects have
separate Python environments. Restore the helper, including its executable mode,
and keep every finished change to the invoice app. In code these are still
Project A (invoice app) and Project B (Monday report).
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

Your Box folder owns each incident: protected project and resource, observed/reproduced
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
| Essential | Box memory | Write incident, fresh-session block, disable, refresh, observe changed guard status. Passed live 30 Dec 2026 (`memory.md`) |
| Next | Pinecone incident retrieval | Fetch current Box records after search; deterministic applicability checks; compare with keyword retrieval. Live benchmark 30 Dec 2026 on a small set (`pinecone.md`) |
| Next | Sweater presentation | Actions as scarf stitches, failed checks as dropped stitches, repair as a mend, readable evidence drawer |
| Stretch | Deepgram incident question | Short prerecorded HTTP speech input and optional output; typed equivalent; answers cite action/check IDs; voice cannot approve repair. Passed live 30 Dec 2026 (`roadmap.md`) |
| Deferred | WorkOS | Revisit authentication after central recovery and relevant integration requirements are confirmed |

Partner capabilities, judging criteria, and eligibility in the supplied brief are
planning context, not independently verified facts in this repository. Recheck
official platform and event information before relying on them.

## Explicit cuts

No universal agent observation, strace-based pruning, binary-search diagnosis,
general shell analysis, arbitrary package repair, multi-agent concurrency,
Pushover, team administration, or separate challenge playground in the initial
submission. Exact cached package repair and broad agent adapters can follow later.
