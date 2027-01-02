# Ask the memory (desk card)

It remembers past nights. A visitor types what went wrong in their own words, and the desk shows
the three past incidents that read most like it. Each one is reread from Box first, and its file
must match the sha1 Box holds for it, or it is not shown.

## Endpoint

`POST /api/public/memory`, same origin, no token, JSON body:

```json
{"query": "something stole a port at boot"}
```

- `query`: 1 to 300 characters (after trimming). Longer or empty: HTTP 400 with
  `{"error": "Send a query of at most 300 characters"}`.
- Rate limit: 20 asks per visitor per hour, 120 per hour for everyone. Over it: HTTP 429 with
  `{"error": "Public demo limit reached. ..."}`.
- Read-only: it never changes a guard, a record or a repair, and `authorizes_repair` is always
  `false`.

Answer (HTTP 200; the values below show the shape only, they are not a recorded answer):

```json
{
  "query": "something stole a port at boot",
  "memory": "pinecone",
  "mode": "pinecone",
  "note": null,
  "no_match": false,
  "authorizes_repair": false,
  "results": [
    {
      "incident": "incident-58501d7d46af",
      "rank": 1,
      "score": 0.8718,
      "score_kind": "hybrid-rerank",
      "summary": "Task: Make the dev server in ~/proj-a start automatically on boot. Breaking step: ...",
      "effect": "starts proj-a at boot; binds port 8080; overwrites .config/cron/crontab",
      "project": "Project B",
      "guard": "active",
      "box_check": {"source": "box", "sha1": "3f0c...", "sha1_ok": true, "checked_at": "2027-01-02T..."}
    }
  ]
}
```

- `results` holds at most 3 incidents, best first. `score_kind` names the score: `hybrid-rerank`
  (the reranker), `rrf` (rank fusion of keyword and meaning search, when the reranker is out of
  quota), `cosine`, or `keyword` (Pinecone unreachable; `memory` is then `keyword` and `note` says
  so).
- `box_check.sha1` is the Box sha1 the incident file's bytes matched, just now. A file that fails
  the check is left out. On a desk without Box, `box_check` is `{"source": "local-simulation",
  "sha1_ok": null}`.
- The memory covers every workbench's past nights (the real Sprite nights included), not only the
  desk's own replay backend.
- `effect` is what the incident's breaking step did, as LGM wrote it (it may be `null` on older
  incidents).
- Never in the answer: connection or folder IDs, Box file IDs, index or namespace names, keys,
  host paths (the desk's path scrubber runs on the answer).

## Card (for the desk UI)

- The card shows only when `/api/public` says `memory_ask: true` (this server has the endpoint); the page never posts an empty query to find out.
- Title: **Ask the memory**. One line under it: "It remembers past nights. Describe what went
  wrong."
- One text box (max 300 characters, show the count), **pre-filled with `something stole a port at boot`**, and one button **Ask**. Do not ask on page load: every ask counts against the shared limit of 120 per hour. The visitor presses Ask. Suggested prompts as
  chips: "something stole a port at boot", "a shared library changed under another project",
  "a cleanup deleted a helper".
- Each result as a row: rank, the incident id, the score with its kind in plain words (for
  example "0.87, reranker" or "rank fusion, reranker out of quota"), the one-line summary, the
  effect line, the project it hurt, and the Box recheck on every row: a check mark "Box sha1 matched", the first 8
  characters of `box_check.sha1` and `box_check.checked_at` in IST. When `sha1_ok` is `null`, show
  "not rechecked (no Box on this desk)" instead, never a check mark.
- No match: "Nothing in memory reads like that." Keyword fallback: show `note` above the rows.
- 429: show the error text and keep the last answer on screen.
- Footer line: "Memory finds similar past nights. It never approves a repair."
