# Implementation map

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
| Box authority | `BoxMemory`: pagination, current content, multipart upload/version, ETag disable | Put, list, ETag disable verified live 30 Dec 2026 (`memory.md`) |
| Guard lifecycle | `MemoryManager`, supported-form parser, fresh-session demo | Stale refresh requires review; disable/delete reflected after successful refresh |
| Opaque commands | Require human review; not automatically executed in v1 | Custom executable paths, expansion, globs, pipelines, jobs are not classified safe |
| Explicit override | CLI-only operator reason outside model tool schema | Unsupported program forms remain unsupported |
| Pinecone experience | Version-pinned integrated-text upsert/search; authoritative refetch | Search and benchmark live 30 Dec 2026 (`pinecone.md`); disabled/deleted stale hits excluded; no search-authorized repair |
| Eligible prior repair | Contract/material match, current known-good source, normal fresh-lab verification | `reuse` never applies automatically |
| Keyword comparison | Labeled benchmark input, actual search timing, no invented semantic result | `examples/retrieval-cases.json` is a template, not a result |
| Incident UI | Knitted scarf stitches, mismatch ornaments, evidence drawer, explicit stage controls | Browser checked with real local receipts |
| Deepgram | Short prerecorded HTTP STT, evidence-only answer, optional HTTP TTS | Passed live 30 Dec 2026 on `lgm-controller-main` (see `roadmap.md`); voice has no approval route |
| Controller credential boundary | Desktop org token stays local; native controller uses gateway for control plane/providers | Workbench/lab must have zero accessible connectors in runtime cloud mode |
| Platform gate | Existing Sprite/Box probe | Passed live 30 Dec 2026, run `85136a8bc1ae`; mocks never pass this gate |

## Boundaries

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

## Intentionally outside the revised scope

Universal Claude Code/Codex hooks, package repair, strace pruning, binary search,
concurrent agents, WorkOS/team management, Pushover, a separate challenge playground,
realtime speech, and approval by voice are not implemented.

## References used for experimental clients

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
