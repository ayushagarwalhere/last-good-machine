# Build gates

The user authorized implementation of later stages before cloud setup. The local
recording/recovery/memory/UI paths now run end to end. Experimental Sprite and
provider integrations are coded. Platform passed live and Memory's core lifecycle
passed live; the other live gates remain unverified. Passing a live gate requires inspectable real receipts.

| Gate | Implementation status | Live verification |
| --- | --- | --- |
| Platform | Runnable probe and conservative receipts | **Passed live 30 Dec 2026** (run 85136a8bc1ae, all 10 checks and cleanup; receipt kept out of Git) |
| Recording | SQLite journal, machine locks, explicit Claude tools, action cap | Pending |
| Recovery | Local sample and failure-path tests; experimental Sprite labs | Pending |
| Memory | Local lifecycle tested; `BoxMemory` + fresh-session guard | **Core lifecycle passed live 30 Dec 2026** against Box via `lgm-controller-main` (record from the local scripted sample; override, failed refresh and Box-side delete not live; see `memory.md`) |
| Presentation | Browser-checked incident desk and raw evidence drawer | Local sample only |
| Expansion | Pinecone retrieval/reuse/benchmark and Deepgram HTTP clients | Pinecone search live (docs/pinecone.md). **Deepgram voice passed live 30 Dec 2026** on `lgm-controller-main`: spoken question -> nova-3 transcript -> cited answer -> aura-2 audio (154 KB), via the in-Sprite gateway; the answer comes from the local sample run |

The exit criteria below remain the real-account acceptance gates, not a claim that
experimental integrations have already passed them. See `implementation.md`.

## 1. Platform

- Verify official Sprite checkpoint, fork, execution, lifecycle, and egress APIs
  against a real account. Discover connector endpoints from the platform.
- Demonstrate real checkpoint → fresh fork → fixed check execution.
- Configure/inspect lab egress and capture a blocked-network test.
- Make a real Box connector call from the controller.
- Save redacted operation IDs, timings, policy observations, and cleanup results.

Exit: platform receipts exist and disposable resources are cleaned up. Choose the
adapter implementation only after these calls are proven.

## 2. Recording

- Implement controller-owned contracts and durable journal.
- Add explicit read/write/execute tools for the small Claude runner.
- Serialize up to 24 actions; checkpoint baseline and every mutation/execute action,
  including failed commands. Mark incomplete actions.
- Build the separate-environment, shared-helper fixture with positive/negative
  acceptance cases. Clearly label scripted fixture runs.

Exit: a short history can be replayed consistently with action/checkpoint receipts.

## 3. Recovery

- Test every checkpoint in a fresh lab; exercise multiple regression intervals.
- Repeat boundary checks, replay transitions, and enforce an investigation budget.
- Reject a tempting rollback that loses A's upgrade.
- Validate structured file/config repairs, expected current state, and declared
  write-set. Verify both contracts, source preservation, and repeated checks.
- Apply with a lock, state binding, fresh checkpoint, and failure rollback.

Exit: one supported repair preserves A and repairs B with complete evidence.
Also exercise unstable checks, incomplete recording, stale proposals, failed
application, path escape, mode preservation, and undeclared changes.

## 4. Memory

- Store authoritative incident and scoped guard in Box.
- Refresh at session start and before relevant destructive actions.
- Demonstrate recognized deletion/replacement blocks and explicit override.
- Disable/delete a guard in Box, refresh, and show its new status.
- Surface failed refreshes and require review for opaque scripts.

Exit: a fresh session enforces the current Box guard with visible receipts.

## 5. Presentation

- One incident page with readable raw evidence, action/check IDs, and timings.
- Knitted-scarf action timeline, two acceptance ornaments, optional animation.
- Distinguish recorded overnight evidence, scripted fixtures, and live replay.

Exit: the three-minute demo in `demo.md` can be delivered without unsupported claims.

## 6. Expansion

- Compare Pinecone retrieval to keyword search on labeled paraphrased incidents.
  Retrieve current Box records and validate applicability deterministically.
- Keep disabled/deleted Box records inactive despite stale search entries.
- Add Deepgram's one-button prerecorded incident question only if the earlier
  gates pass. Typed questions use the same evidence-based answer endpoint.
