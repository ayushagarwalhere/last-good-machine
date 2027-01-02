# UI hooks for the new desk (lane GH → lane C)

Lane GH added server APIs only and did not touch `lgm/web/`. These are the hooks for the new
design to wire. All of them are public (no token), same-origin, and already redacted on
the server, so the page can render the fields as they come.

## 1. WorkOS judge path: "Try to approve" + the public audit trail

`GET /api/public/audit`

```json
{
  "sign_in": true,
  "notice": "Signing in records your WorkOS user id and first name in this desk's audit log; this public view shows only actor type, role, decision and time.",
  "pending": [
    {"run_id": "run-…", "title": "…", "owner_night": false, "proposal_sha256": "89ee6324d09f0ad8",
     "approve_url": "/auth/login?approve=run-…", "decline_url": "/auth/login?decline=run-…"}
  ],
  "trail": [
    {"decision": "refused", "actor_type": "user", "role": "member", "run_id": "run-…",
     "time_ist": "2027-01-01 14:05:09 IST", "source": "live journal"},
    {"decision": "declined", "actor_type": "agent", "role": "agent", "run_id": "run-…",
     "time_ist": "…", "source": "live journal"},
    {"decision": "approved", "actor_type": "user", "role": "admin", "run_id": "run-918f0c7731cb",
     "time_ist": "2027-01-01 01:32:47 IST", "step_up": true, "auth_age_s": 5,
     "proposal_sha256": "89ee6324d09f0ad8",
     "source": "recorded 1 Jan 2027, round 6 night 9 receipt"}
  ]
}
```

What to draw:

- For each `pending` item, a button **"Try to approve"** that is a plain link to
  `approve_url` (a full-page navigation, not fetch: it redirects to WorkOS AuthKit and comes
  back to `/auth/callback`, which renders its own result page). Show `proposal_sha256` next
  to it ("repair 89ee6324…") and `notice` under it, plus "Needs an authenticator app" if MFA
  is on. Hide the button when `sign_in` is false or `pending` is empty; then say "No repair
  is waiting for approval right now."
- The refusal is decided on the server: a signed-in account that is not the owner / not the
  approver role gets a 403 page "… Nothing was changed." and a `refused` row appears in
  `trail` (newest first). Add a "Back to the desk" link on return; the callback page already
  has one.
- **Audit trail table**: columns *Time (IST)*, *Decision*, *Who* (`actor_type`), *Role*,
  *Run*, *Source*. Label rows whose `source` starts with `recorded` as recorded (they come
  from a committed receipt, not the live journal). Never add names, emails or user ids: the
  API does not send them, on purpose.
- `role` is the WorkOS role checked at the time when there was one (`admin`, `member`,
  `not a member`, `not an approver`); otherwise who decided (`owner`, `operator`, `agent`).
- Keep the existing "Open the WorkOS audit log" link to `/audit/workos` as a plain link
  (rate limited, 302 to a fresh 5-minute WorkOS link). Never fetch it from JS, print it, or
  cache it: it is a bearer URL.

## 2. #build drawer: the read-only MCP endpoint

A drawer (or section) in the `#build` area titled **"Read it from your own agent (MCP)"**:

- One line: "Read-only MCP over HTTP: the committed night receipts and the desk's health. No
  operator actions."
- The endpoint, copyable: `https://<this desk>/mcp` (use `location.origin + '/mcp'`).
- The four tools as a small table: `list_nights`, `get_night {id}`, `get_receipt {id}`,
  `health` (descriptions in [docs/mcp.md](mcp.md)).
- One copyable curl block:
  ```sh
  curl -s https://<desk>/mcp -H 'Content-Type: application/json' \
    -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"list_nights","arguments":{}}}'
  ```
- Optional "Try it" button: `fetch('/mcp', {method: 'POST', headers: {'Content-Type':
  'application/json'}, body: JSON.stringify({jsonrpc: '2.0', id: 1, method: 'tools/call',
  params: {name: 'list_nights', arguments: {}}})})`, then render
  `result.structuredContent.result` as a list of `id · final_phase · verdict`. It is
  rate-limited (300 per client per hour); on HTTP 429 show the `error.message`.
- Link to `docs/mcp.md` on GitHub for the rest.

## 3. Nothing else changed

`/api/public`, `/api/public/health`, `/auth/*` and `/audit/workos` are unchanged. The CLI
additions (`lgm doctor`, `--help` examples) have no UI.

## 4. Voice boundary (lane F, voice session 2): keep these existing hooks

- `#tab-briefing`: the Briefing tab. The human steps for voice session 2 send the owner there.
- `#record-boundary`, labelled "Say a boundary": the first click starts a MediaRecorder clip and the
  label becomes "Stop recording"; the second click (or 15 s) sends it as `act('voice', {audio, content_type, boundary: true})`.
  The server only reads it back (`voice_boundary` event with `request_id`) and never writes the note.
- The readback shows "Did you mean <path>? Press Mine to keep the agent off it." with a **Mine** button that calls
  `ownerAct('boundary', {path: result.boundary_path, owner: 'mine', request_id: result.request_id})`.
  The `request_id` is required: `scripts/voice_night/session2.py` starts the night only when the
  `voice_boundary_confirmed` event carries the same request id as a spoken readback.
- The spoken refusal `REFUSAL_LINE` (`lgm/integrations.py`) names the button text
  "Approve with a fresh WorkOS sign-in"; `tests/test_owner_note_night.py` checks that both still match.

## Status (lane C, 1 Jan 2027)

Wired in the new desk: hook 1 is the WorkOS track sheet (#06: "Try to approve" links, the
six-column trail, the recorded approval under Receipt; the replay site links to the live desk
instead). Hook 2 is the footer drawer `#build` with a live `list_nights` try (disabled on the
replay site). Lane E's Box refusal card (`box.refusal` in `/api/public`) shows under the Box
sheet's Receipt, and operators get the folder-scoped Box search (`box_search` job) there too.

For lane F's list: the new desk has no tabs. The Briefing tab is now track sheet
#05 Deepgram; `#tab-briefing` and `#briefing` still open it, and `#record-boundary` ("Say a
boundary"), the Mine button with its `request_id`, and "Approve with a fresh WorkOS sign-in"
are unchanged.

## Held owner nights and Decline (lane W, 1 Jan 2027)

- `pending` now also lists held **owner-governed Box nights** from the nights' store
  (`owner_night: true`; their `title` starts "Owner-governed night"). They use the same links.
- Every `pending` item has `decline_url` (`/auth/login?decline=run-…`): the same fresh WorkOS
  step-up as approve, bound to the same digest. `renderAudit` (now in `web/src/desk/desk.js`) draws it as a plain
  `a.button` "Decline" next to "Try to approve" (full-page navigation, never fetch). Restyle it
  freely; keep it a link and keep the `^/auth/login\?decline=run-[a-z0-9]+$` check.
- `trail` rows for approvals/declines carry `via`: `workos` (a signed-in approver), `token` (the
  operator token on the desk) or `operator-cli` (the operator fallback on the controller). Refusal
  rows have no `via`. Show it in the Role or Who column if there is room.

## Status (lane U, 2 Jan 2027): the linen desk

The desk source now lives in `web/` (React + Vite) and builds into `lgm/web/` with
`cd web && npm ci && npm run build` (`npm run art` rewrites the committed art in `lgm/web/art/`, only after art changes). The desk logic is `web/src/desk/desk.js`
(`startDesk()`), run once after hydration; every hook above keeps its id.

- The product parts replace the numbered track sheets. They sit in `#product` ("How it works"),
  one `li.part` per service in product words (the small "Powered by" credit was removed on 2 Jan, commit 7d59266; each part now names its service in its own sentence). Each part's
  button (`button.part-open[data-track=<key>]`) still opens the same sheet, so
  `#track=<key>` deep links keep working, and the old `#tracks` hash scrolls to `#product`.
- The WorkOS sheet keeps "Try to approve" (a plain link to `approve_url`), the six-column trail
  and "Approve with a fresh WorkOS sign-in". The Deepgram sheet keeps `#tab-briefing`,
  `#record-boundary` ("Say a boundary") and Mine with its `request_id`.
- The Box part shows `#box-card` from `GET /api/public/box` (see `docs/box-card.md`). It stays
  hidden on 404 and never shows sample values. The Pinecone part keeps a hidden
  `#memory-card` slot for "Ask the memory".
- `#build` (the read-only MCP drawer), Try it / operator token / jobs and the drill replays now
  sit in the desk tools section above the footer.
