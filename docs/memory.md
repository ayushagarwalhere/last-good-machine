# Box memory gate (live run, 30 Dec 2026)

One run from a laptop through the Box connector on `lgm-controller-main`. The
receipt is in `.lgm/memory-live/receipt.json` (git-ignored). Box folder
`lgm-incidents` was created for this (`POST /2.0/folders` under parent 0, 201);
its ID goes in `LGM_BOX_FOLDER_ID`.

**The incident record came from the scripted local sample** (`local-simulation`
backend, `evidence_kind: scripted-local-fixture`), not from a real overnight run
or a Sprite lab. The uploaded record also carries a `label` saying so.

## Proven live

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

## Not proven live

- Explicit human override of a Box guard, failed/stale refresh, and opaque-script
  review (covered by local tests only).
- Deleting a guard in Box: the connector cannot delete Box files.
- Refresh before a destructive action inside a real Sprite recording; this run
  used the local backend with Box as the authority.
