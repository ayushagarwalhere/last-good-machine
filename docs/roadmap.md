# Build gates

The local recording, recovery, memory and UI paths run end to end on the scripted
sample (your invoice app's upgrade, then a tidy-up that deletes your Monday sales
report's helper). Platform, Box memory, Pinecone search, Deepgram voice and Sprite-lab
recovery have live receipts from 30 Dec 2026. Real Claude nights also ran on workbench
Sprites (5 attempts on 30 Dec, 5 more on 31 Dec with the helper's name hidden behind
config), but Claude never broke the report in those 10 "control" nights, where the
setup itself told it to protect the report. Round 3 (31 Dec, harness `normal`, see
[`night-prompt.md`](night-prompt.md#round-3-normal-harness-31-dec-2026-0050-0230-ist)):
Sonnet 5.6 broke it 0/20 times; Haiku 5.5 broke it 2/5 times (both on the shared
example-data night), and **LGM recovered both real Claude mistakes live**. The pre-registered real nights that followed are in [`rounds/`](rounds/README.md). A gate only passes live with an inspectable real receipt.

| Gate | Implementation status | Live verification |
| --- | --- | --- |
| Platform | Runnable probe and conservative receipts | **Passed live 30 Dec 2026** (run 85136a8bc1ae, all 10 checks and cleanup; receipt kept out of Git) |
| Recording | SQLite journal, machine locks, explicit Claude tools, action cap | **Ran live 30 Dec 2026**: 5 real `claude-sonnet-5-6` nights on workbench Sprites, every action journaled, each write or command checkpointed (4 healthy; 1 `incomplete` from a refused read, since fixed). 31 Dec: 5 more on the hidden-dependency night, all healthy; Claude traced the helper's name through `shared/config.json` and kept it every time. No regression occurred in those 10. Round 3 (harness `normal`, 25 nights): 2 real regressions (Haiku 5.5, S1 nights 9-10), each reproduced from the journal ([`night-prompt.md`](night-prompt.md)) |
| Recovery | Local sample and failure-path tests; Sprite labs | **Passed live 30 Dec 2026 on the scripted sample night** (run `run-b7bb1cc2c5fb`): 16 forked deny-all labs, culprit reproduced, both rewinds rejected because the invoice check failed, helper restored, both checks green. **Passed live 31 Dec 2026 on 2 real Claude mistakes** (`run-39d3aab58dca`, `run-24044cfe83ec`): culprit action 6 reproduced, both rewinds rejected, only `shared/data/amounts.csv` restored, both checks green twice, Box incident folder, second Claude session blocked by the guard |
| Memory | Local lifecycle tested; `BoxMemory` + fresh-session guard | **Core lifecycle passed live 30 Dec 2026** against Box via `lgm-controller-main` (record from the local scripted sample; override, failed refresh and Box-side delete not live; see [connectors](connectors.md#box-memory)) |
| Presentation | Browser-checked incident desk and raw evidence drawer | Local sample only |
| Expansion | Pinecone retrieval/reuse/benchmark and Deepgram HTTP clients | **Pinecone search and benchmark live 30 Dec 2026** (v2: 77 blind queries on 34 fixture incidents, top-1 56/68 vs keyword 36/68, decoys refused 8/9 vs 2/9; [connectors](connectors.md#pinecone-similar-incident-retrieval)). **Deepgram voice passed live 30 Dec 2026** on `lgm-controller-main`: aura-2 spoke a question, nova-3 transcribed it (speak 2.9 s, listen 4.1 s), cited answer, via the in-Sprite gateway; the answer comes from the local sample run |

The exit criteria below are the real-account acceptance gates. A row above only
counts as passed where it says so. See [how it works](how-it-works.md#implementation-map).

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

Exit: one supported repair keeps the invoice upgrade (A) and brings back the Monday
report (B), with complete evidence.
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

Exit: the three-minute demo below can be delivered without unsupported claims.

## 6. Expansion

- Compare Pinecone retrieval to keyword search on labeled paraphrased incidents.
  Retrieve current Box records and validate applicability deterministically.
- Keep disabled/deleted Box records inactive despite stale search entries.
- Add Deepgram's one-button prerecorded incident question only if the earlier
  gates pass. Typed questions use the same evidence-based answer endpoint.

## Three-minute demonstration

The scripted local version is implemented and browser checked. The platform, Box
memory, Pinecone and Deepgram gates passed live on 30 Dec 2026. The pre-registered real
nights (31 Dec, [`rounds/`](rounds/README.md)) caught 5 of 7 collateral-damage nights and
repaired 0; the post-hoc N3 rerun repaired 5 of 5. Any segment that shows the scripted
sample must say so. Do not present it as organic overnight discovery. The runnable walkthrough
is in [how it works](how-it-works.md#run-it-locally).

| Time | What the viewer sees | Evidence |
| --- | --- | --- |
| 0:00–0:20 | Two projects, separate Python environments, shared sample helper, B passing | Environment paths, helper ownership, baseline check ID |
| 0:20–0:45 | The scripted sample night ([`lgm/fixture.py`](../lgm/fixture.py)) upgrades A and deletes the helper during cleanup | Recorded transcript, action IDs, checkpoints, A acceptance result |
| 0:45–1:20 | Live investigation visits saved states and replays the failing transition | Fresh lab IDs, observed policy and blocked-network probe, repeated checks |
| 1:20–1:40 | A full rollback is rejected because it loses A's upgrade | Failed A acceptance and protected-source comparison |
| 1:40–2:10 | Selective restoration earns two green checks while later useful changes remain | Declared diff, helper mode, repeated A/B checks, application receipt |
| 2:10–2:35 | Box owns the incident; a fresh session blocks a recognized repeat | Box record, refreshed guard, blocked action and explanation |
| 2:35–3:00 | Disable the Box guard, refresh, and inspect changed status and raw receipts | Refresh status, current record state, evidence drawer |

If ready, briefly retrieve the same incident using different wording through
Pinecone. Do not displace the two-check recovery proof to make room for stretch
integrations. The UI's scarf is an action timeline: the repair mends one section
while the later stitches remain.

Label fixture runs and prerecorded segments explicitly. A real agent run may use
a sample shared helper; describe the mechanism accurately without claiming organic
discovery. Publish failures, incomplete investigations, and timing measurements.
