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

## Box folder per incident (live run, 30 Dec 2026)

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

The connector does not pass back the 403 body, so it is not established whether
Box (free accounts keep no version history) or the gateway refused it. We can show
the version count and the current guard state, not a list of old versions.

`public_view(incident_id)` returns only Box web links
(`https://app.box.com/folder/...`, `.../file/...`), the version number and the
guard status. Those links open only for the Box account owner: the connector
cannot share files, and nothing was shared.

Left in Box from these runs: folder `lgm-incident-4f72957b7c35` (incident.json,
summary.md, briefing.mp3). The connector cannot delete; remove it by hand in Box
if it should not be in the demo.
