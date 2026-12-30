# Last Good Machine

Keep the useful work. Repair the regression. Remember the incident.

Last Good Machine watches a bounded coding-agent run, finds reproducible
regressions, and tests a repair that preserves the task you wanted completed.
The result must earn two green checks:

- **Project A:** the requested upgrade still works.
- **Project B:** the protected project works again.

This repository starts from the **revised proposal**. It currently contains the
product specification and implementation plan; cloud integrations and recovery
are not implemented or verified yet.

## The first demonstration

Two Python projects use separate environments but share a clearly labeled sample
CLI helper in `~/.local/bin`. A small Claude-based runner upgrades Project A and
then deletes the helper during cleanup. Project B fails. LGM investigates saved
states, replays the suspected action, and restores the helper into the completed
state while preserving A's upgrade. A fresh session loads the resulting Box guard
and blocks a supported repeat.

## Architecture

| Component | Responsibility |
| --- | --- |
| Controller Sprite | Claude runner, serialized action journal, fixed checks, investigation, connector access, incident page |
| Workbench Sprite | Both projects and shared resources; receives recorded tool actions |
| Disposable lab Sprite | Fresh checkpoint investigations, action replay, repair verification |
| Box | Authoritative incident records and refreshable scoped guards |

The controller owns the journal and check definitions outside the agent's editable
workspace. Workbench and lab machines receive no Box or Pinecone access.

## Build order

1. Prove real checkpoint → fork → execution and a real Box connector call.
2. Record and consistently replay a short, serialized action history.
3. Repair the final state and pass both projects' checks repeatedly.
4. Persist a Box incident and enforce its guard in a fresh session.
5. Build the incident page, evidence drawer, and knitted-scarf timeline.
6. Evaluate Pinecone retrieval; add Deepgram only after the core works.

See the [product scope](docs/product.md), [recovery contract](docs/recovery.md),
[build gates](docs/roadmap.md), and [three-minute demo](docs/demo.md).
The [original revised brief](docs/revised-brief.txt) is retained as supplied.

## Scope boundaries

Version one supports deleted shared files and specific shared configuration
values, at most 24 serialized tool actions, and a controlled runner with explicit
read, write, and execution tools. Broad Claude Code/Codex adapters, arbitrary
package repair, strace pruning, binary search, concurrent agents, Pushover,
team administration, and a separate challenge playground are deferred.

Claims must follow receipts. Use “reproduced regression” and “verified against
these checks”; publish unstable and incomplete investigations honestly.
