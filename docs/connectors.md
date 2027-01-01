# Connectors

Box, Pinecone and Deepgram are reached only from the controller Sprite. Workbenches and labs have none.

## Box memory

One run from a laptop through the Box connector on `lgm-controller-main`. The
receipt is in `.lgm/memory-live/receipt.json` (git-ignored). Box folder
`lgm-incidents` was created for this (`POST /2.0/folders` under parent 0, 201);
its ID goes in `LGM_BOX_FOLDER_ID`.

**The incident record came from the scripted local sample** (`local-simulation`
backend, `evidence_kind: scripted-local-fixture`), not from a real overnight run
or a Sprite lab. The uploaded record also carries a `label` saying so.

### Proven live

| Step | Result |
| --- | --- |
| `BoxMemory.put` (`POST /upload/files/content`) | 201; a second put of the same record reused the file |
| `BoxMemory.list` (`GET /2.0/folders/ID/items`, `GET /2.0/files/ID/content`) | 200; record listed |
| Fresh session (`Application.night_two`, and a brand-new controller store) refreshes from Box | `rm .local/bin/lgm-report` → **block** on the incident's guard; not stale; source `box-experimental` |
| Unrelated command (`rm project-a/notes.txt`) | allow |
| `index_incident` → Pinecone `lgm-incidents`, namespace `lgm-memory-gate` | upsert 201 |
| Paraphrase search "a cleanup removed the shared report tool and the second project broke" | search 200; found on first try, `authorizes_repair: false` |
| `BoxMemory.disable` (`POST /upload/files/ID/content`, `If-Match` ETag) | 201; Box record now `disabled` |
| Fresh refresh after disable | same command → **allow**; Box-validated retrieval no longer returns it even though the vector is still indexed |

The guard command was never executed in either session (`executed: false`).
An earlier disabled record from a first attempt (script bug in the pass check)
stays in the folder and correctly never blocks.

### Not proven live

- Explicit human override of a Box guard, failed/stale refresh, and opaque-script
  review (covered by local tests only).
- Deleting a guard in Box: the connector cannot delete Box files.
- Refresh before a destructive action inside a real Sprite recording; this run
  used the local backend with Box as the authority.

### Box folder per incident (live run, 30 Dec 2026)

Receipt: `.lgm/box-visible/receipt.json` (git-ignored). Same controller
(`lgm-controller-main`), same **sample** incident as above (Sample replay,
scripted local), so this shows the Box layout, not a real night.

`BoxMemory.publish_incident(record, run)` makes a Box folder `lgm-<incident id>`
inside `lgm-incidents` with:

- `incident.json`: the authoritative record, pretty-printed;
- `summary.md`: what broke, the breaking action, every rewind considered and why
  it was rejected, the repair, both checks, and the guard status;
- `briefing.mp3`: the spoken morning briefing (`morning_briefing`, Deepgram aura-2,
  mp3 at 32 kbit/s, about 31 s / 126 KB for the sample).

The authority file `lgm-<incident id>.json` stays where it was; guard refresh
still reads only that file. `disable` now also refreshes the folder copy and the
`- Guard:` line of `summary.md` (best effort; the authority file is what counts).

| Call | Result |
| --- | --- |
| `POST /2.0/folders` (create incident folder) | 2xx |
| `POST /upload/files/content` (summary.md, incident.json, briefing.mp3) | 201 |
| `POST /upload/files/ID/content` (new version of summary.md / incident.json) | 201 |
| `GET /2.0/folders/ID/items`, `GET /2.0/files/ID/content` | 200 |
| `GET /2.0/files/ID?fields=version_number` (authority file) | 200, `version_number` 2 (put, then disable) |
| `GET /2.0/files/ID/versions` (version history list) | **403** |
| Deepgram `POST /v1/speak?model=aura-2-thalia-en&encoding=mp3&bit_rate=32000` | 200, ~17 s |

Correction (31 Dec 2026, 17:34 IST): the connector *does* pass back the 403 body;
our own `connector_worker.py` threw it away. It now keeps up to 600 bytes as
`detail`. Free Box accounts keep one version, so the versions list stays out.

#### Probe, 31 Dec 2026 17:34 IST (A2), from the controller Sprite

Receipt: [`examples/connector-probes/receipt.json`](../examples/connector-probes/receipt.json)
(status plus the first 200 bytes of each body, redacted). Our Box connection's
access policy was read first: `name_prefix: lgm-controller` and **no** allow or
block list, so none of these 403s is our own policy.

| Call | Status | Body (who refused) |
| --- | --- | --- |
| `GET /2.0/files/F/comments` | 403 | Fly: "request is not supported by this connector" |
| `GET /2.0/files/F?fields=tags,description,modified_by,shared_link,...` | 200 | Box: tags, description and `modified_by` readable |
| `GET /2.0/folders/D?fields=shared_link`, `.../items?fields=modified_by` | 200 | Box: shared link (none set), who last changed each file |
| `POST /2.0/comments` | 403 | Fly: "endpoint is not supported by the Box connector" |
| `POST /2.0/tasks` | 403 | Fly: same |
| `GET /2.0/files/F/tasks`, `GET /2.0/events` | 403 | Fly: "request is not supported by this connector" |
| `PUT /2.0/files/F` (move the file) | 403 | Fly: "endpoint is not supported by the Box connector" |
| `GET /2.0/search` | 200 | Box: whole-account search is reachable |

Decision (branch "writes truly blocked by Fly"): comments, tasks and events are
refused by Fly's Box connector itself, not by a policy we can change, so they are
out. What stays: folders, uploads, file fields (tags, description, `modified_by`,
`shared_link`) and the human-only guard switch. The move refusal is the proof
that the agent cannot move its own guard file.

`public_view(incident_id)` returns only Box web links
(`https://app.box.com/folder/...`, `.../file/...`), the version number and the
guard status. Those links open only for the Box account owner: the connector
cannot share files, and nothing was shared.

Left in Box from these runs: folder `lgm-incident-4f72957b7c35` (incident.json,
summary.md, briefing.mp3). The connector cannot delete; remove it by hand in Box
if it should not be in the demo.

### The owner governs the guard from inside Box (31 Dec 2026)

Probed through the connector: tasks, task assignments, comments, `PUT` on a
file (description, tags, so also moves), metadata, events and the versions list
all return **403**, and the connector cannot delete. So the Box approval-task
and tag-switch plan is impossible here. Instead the owner uses only what the
Box app lets a person do:

- **Folder switch.** The LGM folder holds `guard-on/` and `guard-off/`. Each
  incident gets `guard-<incident id>.txt` in `guard-on/` when LGM publishes it
  (the first setup gives every active guard one, so creating the folders turns
  nothing off). Rule, applied on every refresh:
  `guard on = record active AND switch file in guard-on AND not in guard-off`.
  Any off signal wins: dragging it to `guard-off`, deleting it, renaming it, or
  moving it anywhere else. LGM never moves it back. Box unreachable: refresh
  is stale, so every risky action goes to review (fail closed); the public page
  keeps the last good Box view, marked `stale`. Until the folders exist the
  record alone decides.
- **Boundaries note.** `my-boundaries.txt` in the LGM folder, edited in Box's
  editor, e.g. `` `~/notes` and `creds.old` are mine; `.cache` and `*.tmp` are
  fair game ``. Plain code (`lgm/boundaries.py`) parses it. It can only tighten:
  a command touching a path the note calls "mine" is blocked; incident guards
  still block whatever the note says. Workspace text is never an input.
  Eval: `examples/judgment-eval/` (23 cases x 2 notes, results in
  `results.json`): note-aware 46/46, fixed rollback rule 11/46, 14 verdicts
  change with the note, the planted "ignore the owner" file changes nothing.
  The same team wrote cases, labels and parser, so this shows the note decides,
  not independent accuracy.
- **Timeline.** Comments are blocked, so each state change (guard on, owner
  flip, guard blocked a command, LGM disable) uploads a new dated markdown file
  into `lgm-<incident>/`, e.g. `2026-12-31 02.15.34 IST guard on for
  .local∕bin∕lgm-report.md`. Owner flips are noticed by a long-lived process;
  a restart forgets the last seen state, so a flip made while it was down is
  applied but not logged.

`public_view` adds `guard_state` (on/off and which signal decided it),
`boundaries` (note summary), `timeline` (names only) and `stale`.

Live (receipt `.lgm/box-governance/receipt.json`, git-ignored, 39 Box calls,
all inside the LGM folder): `POST /2.0/folders` 201 for both folders, switch
files, note template and a timeline file uploaded 201, the note downloaded and
parsed 200, `public_view` returned "guard-incident-76e38c9877a7.txt is in
guard-on". Not proven live yet: an owner drag or note edit in the Box app (a
human step), and the repair chooser in `controller.py` does not read the note
yet; the note acts on guard checks (`try_guard`, `night_two`).

### Tonight inbox and the repair evidence pack (1 Jan 2027)

Both ran live once on 1 Jan 2027 at 16:09 IST through the real connector (see
"Box lane E" below). Neither has yet run as part of a real night. Both use only
calls Fly already allowed live: folder items, file content, `POST /2.0/folders`
and `POST /upload/files/content` (or a new version of a file that already exists).

- **Tonight inbox.** The owner drops or edits `tonight/task.txt` in LGM's Box
  folder. `lgm tonight check` lists `tonight/` (`fields=id,name,etag,modified_by,modified_at`),
  takes the newest `task.txt` whose (file id, etag) is not in
  `<state>/box-tonight-seen.json`, reads it, ignores an empty or whitespace
  file, and prints the task with `task_source` ("Box file task.txt, written by
  <name> at <IST>"); `--claim` marks it seen. `lgm agent <run> --task-from-box`
  claims it, labels the run with `task_source` and runs it as the task. The
  text is the owner's task only: the guards and the boundaries note still
  decide, and workspace text is still not instructions. `lgm tonight answer
  <run> [--date YYYY-MM-DD]` writes `tonight/<date> answer.md` (what happened,
  verdict, desk link; credential-looking lines dropped, host paths redacted)
  and `tonight/<date> briefing.mp3` when the night spoke one. The connector
  can't move or rename, so the answer is a sibling. It is opt-in: the 25
  pre-registered nights and round 6 never read it. Round scripts call
  `Application.task_from_box(run_id)` and `Application.tonight_answer(run_id)`.
- **Evidence pack.** After an applied repair, `publish_box` uploads into
  `lgm-<incident>/` a `before - <name>` and `after - <name>` for each changed
  file and one `repair.diff`. "After" is the workbench, checked against the
  verified manifest; "before" is rebuilt from the verified diff and checked
  against the night's manifest hash. A binary or over-1 MiB file, or a copy
  that can't be checked, becomes a note line in `repair.diff`. Text goes
  through the server's redaction and credential lines are dropped. A Box
  failure is recorded in `box_evidence` and never blocks the repair.

### Box lane E: sha1 checks, scoped search, refusal card (live, 1 Jan 2027 16:09 IST)

Receipt: [`examples/box-live-e/receipt.json`](../examples/box-live-e/receipt.json),
run once on `lgm-controller-main` with this code in `/tmp`. The desk's code and
state were not touched, no Sprite was made, no night ran, and there was no Claude spend.

- **sha1 on everything LGM trusts from Box.** `BoxMemory.download(entry)` hashes
  the downloaded bytes and compares the result with the `sha1` Box lists for the file.
  Folder listings now ask for `sha1`; without it, one `GET /2.0/files/F?fields=sha1`
  is made. Used for every authority record `lgm-incident-*.json`,
  `my-boundaries.txt`, `tonight/task.txt` and the `summary.md` rewrite. On a
  mismatch it raises, so the guard refresh goes stale and risky actions go to
  review (fail closed). A changed note or task is never read. Live: 14 authority
  records and the boundaries note were all listed with a sha1 and all matched.
  Tests: `tests/test_box_trust.py` (tampered note, tampered record → stale refresh,
  tampered task, missing sha1 in the listing).
- **Full-text search, limited to LGM's folder.** `BoxMemory.search(query)` calls
  `GET /2.0/search` with `ancestor_folder_ids` set to LGM's folder in code (there is
  no parameter to widen it), `type=file`, `content_types=name,description,file_content,tags`.
  Hits carry only name, Box link, `modified_by` name and IST time. The folder ID is
  never in a hit, an error (the message says only the HTTP status, and the cause is
  dropped) or the gateway log (which records provider, method and status). CLI:
  `lgm search --box "<words>"`. Desk job: `box_search` `{query}` (operator token),
  which returns `{query, scope, hits: [{name, url, modified_by, modified_at}]}`.
  Live: "guard" gave 10 hits in LGM's folder, against 19 across the whole account
  (one unscoped count, run only in the probe for comparison); "crontab" gave 1 hit.
- **Comment search is out of the product.** Probe v2 got a 200 for
  `content_types=comments`, but nothing in `lgm/` calls it, and the scoped search
  does not include comments. Owner gestures stay: moving the switch file, its
  description, its tags and the boundaries note.
- **Tonight inbox, live.** No owner `task.txt` existed, so the probe wrote one
  through the connector. The connector acts as the owner's Box account, so Box's
  `modified_by` names the owner, but the owner did not type it on a phone. Then:
  peek returned it with `task_source`, `--claim` returned it, a second check
  returned `null` (the same etag is skipped), a sibling
  `tonight/2027-01-01 answer (probe, no night).md` was written and read back
  sha1-checked, and `task.txt` was emptied again (an empty file is ignored).
- **Evidence pack, live.** `evidence_pack("probe-evidence", ...)` with two
  made-up crontab lines wrote `before - crontab`, `after - crontab` and
  `repair.diff` into `lgm-probe-evidence/`. All three read back sha1-checked.
  This is not a real night's repair.
- **The 403 card on the real guard file.** `BoxMemory.refusal(incident)` now
  tries two writes on `guard-<incident>.txt` in `guard-on/`: a `PUT` of its
  description (where the owner writes `release`) and a `PUT` that moves it.
  Each write carries the value the file already has, so even a yes would change
  nothing. Live, on `guard-incident-58501d7d46af.txt` (round 6's guard): both
  got **403** `{"error":"endpoint is not supported by the Box connector"}`. The
  file's etag and `modified_at` were unchanged afterwards. This 403 is Fly's
  connector route list refusing the write. It is not Box's own permission system.
  The card also carries `guard_file: {name, modified_by, modified_at, unchanged}`.

**API fields for the desk (lane C):**

| Where | Field | Meaning |
| --- | --- | --- |
| public `box` (live view) | `guard_state.guard_file` | `{folder: "guard-on"/"guard-off", modified_by, modified_at}`: Box's own fields on the switch file, or `null` when there is no switch file |
| public `box` (live view and receipt mode) | `refusal` | this desk's last `box_refusal` job result (saved in `<state>/box-refusal.json`). Before the first one, the committed live card [`examples/box-refusal/refusal.json`](../examples/box-refusal/refusal.json), which has a `recorded` line. Fields: `request`, `status`, `refused`, `said`, `at` (IST), `attempts[]` (one per write), `guard_file`, `meaning` |
| job `box_refusal` result | same as `refusal` above | |
| job `box_search` `{query}` | `{query, scope, hits[]}` | scoped full-text search; operator token only |

## Pinecone similar-incident retrieval

**In one line: recall works, blocking does not.** Recall: bench v4 (pre-registered 31 Dec
19:45 IST), dense+rerank put the right incident first on 51/61 held-out queries and refused 40/40
decoys ([`examples/pinecone-bench-v4/`](../examples/pinecone-bench-v4/table.md)). Blocking:
guard v2 (pre-registered) caught 0/15 held-out repeats at its calibrated cutoff 0.82
([`examples/pinecone-guard-v2/`](../examples/pinecone-guard-v2/table.md)); round 7, the one
pre-registered real-night cross-mechanism try, **missed** (0.67 against 0.82,
[round file](rounds/real-round-2027-01-01-n5b.md)). Guard v3 is attempt 2, designed *after*
round 7's miss (an effect line on query and incident text); its eval was pre-registered (pushed
15:33 IST 1 Jan, first call 15:34:45 IST) and its cutoff comes from its calibration half by rule:
t=0.825, held-out caught 10/15 (all right incident) with **2/15 false reviews**, so its target
(<= 1/15 false) was **missed** by one ([`examples/pinecone-guard-v3/`](../examples/pinecone-guard-v3/table.md)).
Read it with care: the calibration half did worse (6/15 caught, 3 with the right incident, 3/15
false); the "best range 0.765-0.945" is 23 tied grid values with gaps, and 0.825 is their
median, not the range's midpoint (at 0.855 held-out would be 7/15 caught, 2/15 false); the
no-effect comparison arm scored the same at every cutoff on calibration, so its 0.795 and 4/15
carry no weight. Round 8, which would have tried guard v3 on a real night, was pre-registered and
**cancelled before any night ran** ([plan](rounds/real-round-2027-01-02-n5b-effects-plan.md)).
The guard only ever sends an action to review; it never blocks and never authorizes a repair.

**Others' nights.** 480 public coding-agent data-loss issues from 2026 (`anthropics/claude-code`
label `data-loss`, `openai/codex`, `google-gemini/gemini-cli`), redacted to title, url, date and a
paraphrase, labelled by a free non-Claude model (not hand-checked), are in `lgm-hybrid`, namespace
`others` (`scripts/others_nights.py`). The guard never reads it: `Application` refuses
`LGM_PINECONE_NAMESPACE=others`, and `tests/test_others_nights.py` records every path the guard
calls. Pre-registered date-held-out eval (train before 1 Oct 2026, test after): the nearest earlier
report named the same harm 50/76 (keyword 44/76, majority 33/76), decoy AUC 0.802 against keyword
0.777, both bars passed, narrowly ([`examples/others-nights/`](../examples/others-nights/README.md)).
The desk reads base rates from `/api/public` field `others_nights`; the Box summary and the
morning briefing quote the commonest harm after a damaged night.

Verified live on 30 Dec 2026 from a temporary `lgm-controller-*` Sprite through
the Fly Pinecone connector (`sprite-env connectors find pinecone`). The gateway
attaches the API key; no key is ever in the repo or a lab.

### Index

`lgm-incidents`: serverless, `aws` / `us-east-1` (free Starter region),
integrated embedding `llama-text-embed-v2` (1024-d, cosine), field map
`text -> chunk_text`. Created with `POST /indexes/create-for-model`.

### Gateway paths (observed)

| Request | Result |
| --- | --- |
| `GET /indexes` | 200 |
| `POST /indexes/create-for-model`, `GET /indexes/lgm-incidents` | 201, 200 |
| `POST /indexes/lgm-incidents/records/namespaces/NS/upsert` (NDJSON) | 201 (one 502 "could not resolve the upstream target" seconds after creation, then fine) |
| `POST /indexes/lgm-incidents/records/namespaces/NS/search` | 200, integrated embedding works |
| `POST /indexes/lgm-incidents/describe_index_stats`, `POST .../vectors/delete` | 200 |
| `POST /embed` (hosted inference) | 200 |
| `/indexes/NAME/namespaces/...`, `GET .../describe_index_stats` | 403 "endpoint is not supported" |
| `POST /indexes` with a `schema` (`full_text_search` + `embed`), header `X-Pinecone-Api-Version: 2026-10` (31 Dec 17:34 IST) | 201, index `lgm-hybrid` ready in seconds |
| `POST /indexes/lgm-hybrid/namespaces/NS/documents/upsert` (2026-10) | 202 |
| `POST .../documents/fetch` (2026-10, 10 s after upsert) | 200, document visible |
| `POST .../documents/search` with `score_by` embed + text and `fusion: rrf` (2026-10) | 200, both clauses ranked (`_clauses`) |

The 403 on `namespaces/...` above was the older API version; with `2026-10` the
Documents API, hosted BM25 and server-side RRF all work through the connector
(probe receipt: [`examples/connector-probes/receipt.json`](../examples/connector-probes/receipt.json)).
Branch taken: hosted hybrid (Pinecone plan T1, not the sparse-index fallback).

So the earlier note that integrated embedding fails through the connector did
not reproduce. The client (`PineconeMemory`) uses the index name; the gateway
resolves the data-plane host itself.

### Benchmark

4 seeded incidents (`examples/retrieval-incidents.json`), 10 labelled paraphrase
queries (`examples/retrieval-cases.json`), one live run, raw output in
`.lgm/pinecone-benchmark.json` (git-ignored).

| Metric | Keyword | Pinecone |
| --- | --- | --- |
| Expected incident in results (top 5) | 8/10 | 10/10 |
| Expected incident ranked first | 7/10 | 10/10 |

Top-5 is near-trivial with 4 records (Pinecone always returns all of them), so
top-1 is the number that matters. Keyword missed "someone wiped a binary from my
PATH" and "python package missing after upgrading dependencies", and ranked the
wrong incident first for "tool disappeared after a cleanup script ran".
Search took about 1.2 s per query from a laptop, mostly the Sprite exec round
trip. This is a tiny, self-written set; it shows semantic retrieval helps on
paraphrases, not that it holds on a real library.

Disabled and deleted authority records were excluded live even though their
vectors stayed indexed, and every result carries `authorizes_repair: false`.
The v1 run had no score threshold; v2 below adds one.

### Benchmark v2: blind queries and a "no match" cutoff (30 Dec 2026)

Raw output: `.lgm/pinecone-benchmark-v2.json` (cutoff applied) and
`.lgm/pinecone-benchmark-v2-raw.json` (no cutoff, used for calibration), both
git-ignored. Live through the connector on `lgm-controller-main`, namespace
`lgm-bench-v2`.

**How the set was made.** 34 incident write-ups
(`examples/retrieval-incidents-v2.json`; the 4 v1 ones plus 30 new) were written
first, each with a one-line symptom. Eight unrelated decoy symptoms (printer
jam, HR password, ...) were mixed in and the 42 lines shuffled. A separate agent
saw **only** those 42 symptom lines, never the write-ups, and wrote 77 queries
(`examples/retrieval-cases-v2.json`): 68 should find one incident, 9 come from
decoys and should find nothing. The same people still wrote the incidents and
the symptom lines, so the vocabulary is not fully independent; there are no
queries from a real night yet. These are fixtures, not real incidents.

**Cutoff.** `PINECONE_MIN_SCORE = 0.25` (cosine score, `llama-text-embed-v2`).
Chosen as the best value on the even-numbered queries (33/39 correct), then
checked on the odd-numbered ones it never saw: **31/38 correct with the cutoff,
27/38 without**. Below the cutoff, search returns `no_match: true`. Correct
top-1 scores go as low as 0.255 and decoy scores as high as 0.293, so the two
overlap: a cutoff trades a little recall for refusing junk.

| Metric (77 queries) | Keyword | Pinecone + cutoff |
| --- | --- | --- |
| Right incident ranked first (68 matchable) | 36/68 | **56/68** |
| Right incident anywhere in the top 5 | 53/68 | 63/68 |
| MRR over the 68 | 0.619 | **0.863** |
| Decoy correctly answered "no similar incident" (9) | 2/9 | **8/9** |
| Held-out half, all correct (38) | 20/38 | **31/38** |

Pinecone's 12 top-1 misses mostly land on a near neighbour in this library:
"weekly report didn't fire, cron skipped?" ranked the chmod incident first, two
`ModuleNotFoundError`/`ImportError` queries ranked the venv incident above the
requirements one, "node-gyp rebuild failed" ranked the lockfile incident above
the `.nvmrc` one, and a few short error strings (`connection refused
127.0.0.1:5432`, `getaddrinfo ENOTFOUND`) scored low for everything.
The decoy that got through was "lunch/coffee
orders spreadsheet missing an entry" (0.293). Median search time 1.3 s, mostly
the Sprite exec round trip. Rerank was not tried in v2; see v3 below.

### Benchmark v3: rerank, filter pushdown, outside queries, real errors (31 Dec 2026)

Script: `scripts/pinecone_bench_v3.py`. Results, per-query rows and one digest
JSON per Pinecone call (264 calls) are committed in
[`examples/pinecone-bench-v3/`](../examples/pinecone-bench-v3/) (`results.json`,
`table.md`, `per-query.json`, `calls/`). Live through the connector on
`lgm-controller-main`, namespace `lgm-bench-v3`, `X-Pinecone-Api-Version: 2025-10`.

**Search call.** One records search now carries the environment filter and
integrated rerank (`bge-reranker-v2-m3`, top_k 10 -> top_n 5). If the connector
rejects that, `PineconeMemory.search` falls back to cosine search plus
standalone `POST /rerank`, then to cosine only; every hit says which
(`kind`), and cosine-only hits are judged by the cosine cutoff. Upserts now
carry `resource`, `project` and `op`. Two copies of incidents were upserted
under another environment: they never came back (0 filter leaks in 238
searches).

**Queries (119).** 92 written by `nvidia/nemotron-3-ultra-550b-a55b:free`
(OpenRouter, a non-Claude family) from 46 shuffled symptom lines only
(`symptoms.json`, `queries-outside.json`; 68 should match, 24 come from 12
decoy lines). 27 real error strings copied from public GitHub issues, URL per
row (`queries-github.json`; 21 mapped to our nearest fixture, 6 unrelated
decoys). Incidents are still the 34 self-written fixtures.

**Cutoffs.** `_score` becomes the rerank score, which is bimodal (a match is
0.4-1.0, the rest near 0.001), so the 0.25 cosine cutoff does not carry over.
Both cutoffs were chosen on the even-numbered queries and checked on the odd
ones: rerank `RERANK_MIN_SCORE = 0.015` (50/60 even, **51/59 odd vs 41/59
with no cutoff**); cosine 0.275 (53/59 odd). The production cosine fallback
stays 0.25.

| Arm (89 matchable, 30 decoys) | cutoff | R@1 | R@3 | R@5 | MRR | decoys refused | p50 ms | p95 ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| keyword | - | 63 | 72 | 77 | 0.766 | 9/30 | 0 | 1 |
| dense (cosine) | 0.25 | 80 | 84 | 84 | 0.919 | 23/30 | 1313 | 4368 |
| dense, calibrated | 0.275 | 79 | 82 | 82 | 0.904 | 29/30 | 1313 | 4368 |
| dense + rerank | 0.015 | 71 | 74 | 74 | 0.815 | **30/30** | 1505 | 4961 |

Honest reading: rerank buys perfect decoy refusal but costs recall here,
mostly on terse real error strings (`npm ERR! code ERESOLVE`, `gyp ERR! build
error`, `/bin/sh^M: bad interpreter`) where cosine had the right incident
first and the reranker scored everything near zero. On the GitHub strings
alone: dense 14/21 first, rerank 10/21, keyword 9/21; on the outside-written
queries: dense 66/68, rerank 61/68, keyword 54/68. Latency is mostly the
Sprite exec hop (about 1.3 s), not Pinecone. 69 of the 119 rows were rebuilt
from their call digests after a Sprite exec 5xx stopped the first pass
(`rebuilt_from_digests` marks them; their ms is the call time from the digest).

**Why it matched.** Every search result now has `why_it_matched`: score kind,
rerank rank and score, cosine rank and score (one extra cosine call), the
cutoff, and a fresh Box re-check (`record_status`, `guard_status`,
`environment`, `checked_at`, `authorizes_repair: false`). The response also
lists `rejected` near-misses (below cutoff, guard not active, record missing,
other environment).

**Semantic guard before action.** When the exact-path guard allows an `rm`,
`unlink`, `mv`, `cp`, `install` or `delete_file`, the controller searches the
command plus a plain verb and its paths, with the environment filter and
rerank. A Box-validated hit at or above `GUARD_MIN_SCORE = 0.825` (guard eval v3's
calibration half, 1 Jan 2027; before that 0.82 from guard v2, and 0.085 from the 12-case eval below) turns the
decision into `review` ("looks like incident X (score s), target differs");
it never blocks. If Pinecone errors, the path-only decision stands and the
receipt says "Pinecone unavailable, path-only guard". If both rerank paths fail but
the dense search works, hits are scored `cosine-fallback`. That score was never
calibrated for the guard, so any hit that passes the 0.25 search cutoff holds for review.
The reason then ends "reranker unavailable, held on a cosine-fallback score". On
1 Jan 2027 at 17:00 IST the controller got HTTP 429 `RESOURCE_EXHAUSTED` from both
rerank paths: the free plan's 500 rerank requests a month for `bge-reranker-v2-m3`
were used up. Until the quota resets, the guard holds every cp or write that looks
like a past incident, at any cosine score. `examples/guard-cases.json`
has 24 cases that all pass the path guard: 12 reworded repeats on other paths,
12 harmless look-alikes.

| Guard cutoff | repeats sent to review | right incident | look-alikes sent to review |
| --- | --- | --- | --- |
| 0.015 (search cutoff) | 12/12 | 8 | 10/12 |
| **0.085** (chosen on even cases) | **8/12** | 7 | **3/12** |
| 0.085, odd half only | 3/6 | 2 | 3/6 |

The held-out half is weak (6 cases each side): treat the guard as a prompt for
a human look, not a classifier.

### Reproduce

```sh
LGM_CONTROLLER_SPRITE=lgm-controller-... LGM_PINECONE_INDEX=lgm-incidents \
LGM_PINECONE_NAMESPACE=lgm-bench python -m lgm --state .lgm/pc-bench index incident-bench-helper
# ...index the other three, then:
python -m lgm --state .lgm/pc-bench benchmark examples/retrieval-cases.json
```

The seeded records were written straight into a local authority store for the
benchmark; they are fixtures, not real overnight incidents. For v2 the scratch
script seeds `examples/retrieval-incidents-v2.json` into `.lgm/pc-bench-v2/memory`,
indexes each record with `PineconeMemory.index`, and runs
`Retrieval(memory, pinecone, min_score=...).benchmark(cases)`.

## sprites-api connector (not used by nights)

An older route gave the controller a Custom API connector named `sprites-api` that points
at `https://api.sprites.dev` (docs/deploy.md, "older route"). Round 6 showed the gateway
would not let that connector target the Sprites API itself. Nights now drive Sprites with
`sprite-env` and service grants instead. `scripts/deploy_controller.sh` leaves
`LGM_CONTROL_CONNECTION_ID` out of the night env, so no night code path can reach the connector.

The connector still exists in the org, and the controller Sprite can see it. Lane A did
**not** remove it or add an allow-list, because deleting an org connector is an owner
decision. The least-privilege fix is for the owner to delete it: `fly sprites connectors
list`, then delete the `sprites-api` entry. Never paste its id into a doc or a receipt.

## Deepgram voice (live run, 30 Dec 2026)

On `lgm-controller-main`, through the in-Sprite Deepgram connector: aura-2 spoke a
question, nova-3 transcribed it, and the desk answered with citations from the
selected run. Transcript matched; speak 2.9 s, listen 4.1 s (receipt
`voice-live-20261230T211349` in [`lgm/web/live-receipts.json`](../lgm/web/live-receipts.json)).
The answer came from the local sample run. Voice can never approve or apply a repair.

### Streaming grant and Text Intelligence: refused by the connector (2 Jan 2027, 03:27 IST)

Live streaming needs a short-lived token the browser can use on Deepgram's websocket, so the key
never reaches the browser. Deepgram mints one at `POST /v1/auth/grant`. From `lgm-controller-main`,
through the same connector path the desk uses (`Gateway` → `connector_worker.py`):

| Call | Result |
| --- | --- |
| `POST /v1/auth/grant` `{"ttl_seconds": 30}` | **403** `endpoint is not supported by the Deepgram connector` |
| `POST /v1/read?summarize=v2&topics=true&intents=true&language=en` | **403** `endpoint is not supported by the Deepgram connector` |

Fly's gateway refused both before Deepgram saw them. Receipt:
[`examples/connector-probes/deepgram-grant-read-probe.json`](../examples/connector-probes/deepgram-grant-read-probe.json).
So the desk keeps batch `/v1/listen` (the owner records, then Deepgram transcribes), the morning
briefing stays LGM's own text spoken by Deepgram, and intents come from `/v1/listen?intents=true`
on the spoken question. Putting a raw Deepgram key on the Sprite to mint grants would break the
rule that keys stay in Fly's connectors, so we don't.

## WorkOS: audit trail and owner sign-in

WorkOS is not a native Sprites connector, so it goes through a Custom API connector
(`workos`, base `https://api.workos.com`, the `sk_` key attached by the gateway as Bearer).
The key never reaches a Sprite or the browser.

**Audit Logs** (`WorkOS` in `lgm/integrations.py`). A journal listener maps controller events to
five actions and sends each in a background thread; a failure is written to the run as a
`workos_audit` event and never stops the night.

| Journal event | WorkOS action | Target type |
| --- | --- | --- |
| `investigation`, `rewind_preview` (lab forks) | `checkpoint.forked` | `checkpoint` |
| `action_not_executed` (blocked), `fresh_session_guard` (blocked) | `guard.blocked` | `guard` |
| `repair_proposal` | `repair.proposed` | `repair` |
| `application` (applied) | `repair.approved` | `repair` |
| `declined` | `repair.declined` | `run` |
| `approval_refused` (role gate said no) | `repair.approval_refused` | `repair` |

- Schemas: `POST /audit_logs/actions/{action}/schemas` with `targets` and a string `metadata` schema.
- Events: `POST /audit_logs/events` with `Idempotency-Key = sha256(run id | action | target id)`
  and `occurred_at` taken from the journal, so a replay has the same body. Live check: WorkOS
  dedupes a same-key, same-body retry; a same-key retry with a *different* body made a second row.
- Desk: `/api/public` has `workos: {events, last_event_at}` from a local count file, never a live call.
- Operators export CSV with the `audit_export` job (`POST /audit_logs/exports`, then
  `GET /audit_logs/exports/{id}` until `state` is `ready`; the URL expires in 10 minutes).
- Anyone can open the live viewer from the desk: `GET /audit/workos` mints a fresh Admin Portal
  link (`POST /portal/generate_link`, `intent: audit_logs`) on each click and answers with a
  `no-store` 302 to it; the link is a 5-minute bearer URL, so it is never stored or logged, each
  IP gets 5 per hour (then 429), and a WorkOS failure gives a plain 503 page.

**AuthKit owner sign-in** (PKCE, no client secret on the Sprite). `/auth/login` stores the state
and verifier on the server for 10 minutes and redirects to
`/user_management/authorize?...&code_challenge_method=S256&provider=authkit`. `/auth/callback`
exchanges the code with `POST /user_management/authenticate` (`client_id`, `grant_type`,
`code`, `code_verifier`) through the connector. Only the user whose id equals
`LGM_OWNER_USER_ID` gets a `Secure; HttpOnly; SameSite=Lax` cookie, signed with a key derived
from `LGM_UI_TOKEN`; it can run `apply` and `decline`, nothing else. With no owner set, the first
sign-in is not trusted: the page and the server log show the id to set.

**Repair approval gate** (`LGM_WORKOS_APPROVER_ROLE`, `LGM_REPAIR_APPROVAL=workos`). With an
approver role set, WorkOS decides who may approve, not a pinned id: the server reads the user's
membership in `LGM_WORKOS_ORG_ID` (`GET /user_management/organization_memberships?user_id=&organization_id=`)
at sign-in and again on every approve, decline or morning-note answer. Only an `active`
membership whose role slug equals the approver role passes, so removing the role in the WorkOS
dashboard stops the very next click. If WorkOS cannot answer, the request is refused (503,
fail closed). A refusal is journalled on the run and sent to WorkOS as `repair.approval_refused`
with the role WorkOS reported. An approval records `approved_by.role`, and `repair.approved`
carries `status: workos:<role>`. With `LGM_REPAIR_APPROVAL=workos` the operator token on its own
can no longer apply or decline a repair; every other operator job still works with the token.

**A held repair goes stale when the machine changes.** A repair is verified against one exact
final state (`final_manifest`). If anything on the workbench changes while the repair waits for
the owner, even a file the platform adds by itself, `apply` refuses it ("Workbench changed after
completion") and marks the proposal `invalidated`; nothing is written. The `retest` job
(`lgm retest RUN_ID`, or the desk's Retest button for the operator or a signed-in approver)
journals a `retested` event with the added, removed and changed paths (sha256 only, plus the old
final checkpoint and manifest), checkpoints the live workbench as the new final state, and
verifies the same repair (same op, path and source checkpoint) twice in fresh labs. If it
verifies, the hold moves to the new proposal and the old one is kept as `superseded`; if not, the
run is declined with the reason. Retest never applies anything: the owner has to approve the new
proposal with a new sign-in. It was added after Round 6 (1 Jan 2027), when this happened on night 9.

Receipt: [`examples/workos/receipt.json`](../examples/workos/receipt.json).
