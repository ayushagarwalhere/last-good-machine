# Live desk smoke, 1 Jan 2027

`smoke-2027-01-01.json`: `sh scripts/smoke_desk.sh https://lgm-controller-main-caqil.sprites.app --json ...`
run right after the redeploy from `main` at `08e1cc2` (guard cutoff 0.825). 32/32 checks passed: the featured
night is round 6 night 9 (recorded 31 Dec 2026), the ledger counts round 6's 8 nights, and every track's
public "Try it" answered once (ask, guard, search, the recorded briefing, one voice question, the WorkOS
sign-in redirect, the replay data, a recorded drill replay and one live drill, which is a scripted local
sample). No response carried a token, a connection id or a host path; the `.env` ids were also searched
for by value. The file holds only the PASS/FAIL lines, never a response body.

The Pinecone search returned 0 hits above the cutoff for "agent added a boot line to the crontab": the
search went through Pinecone (`mode=pinecone`), so the check passes, but no incident matched that query.

## Redeploy from `30be9b6` (lane N), 1 Jan 2027 22:25 IST

`smoke-2027-01-01-n.json`: the same command, right after the redeploy that added the owner-governed Box
nights and removed the Sprite drill flag. 35/35 checks passed. Two checks are new: the controller night
feed (`/api/public/nights`, 2 round 9 nights) and the owner-nights desk line (labelled "not a
pre-registered round", bench free). The live drill is still a scripted local sample. Same redaction as
above: only PASS/FAIL lines, no response bodies, and no token, connection id or host path in any response.

Live dry check of the watcher, same evening: with `tonight/task.txt` empty, the `owner-nights` poll (run
by hand at 22:24 IST, then by the Sprites automation at 22:25 IST, exit 0) answered "no new task.txt in Box
tonight/". It claimed nothing (no seen-file was written), started no run, and no Sprite was added
(`sprites list`: `lgm-bench`, `lgm-controller-main`).

## Redeploy from `089e709` (lane W), 2 Jan 2027 01:32 IST

`smoke-2027-01-02-w.json`: the same command, right after the redeploy that lets the desk decide held
owner-governed Box nights (same WorkOS step-up as the desk's own repairs, in the nights' store under the
bench lock). 35/35 checks passed. Before the deploy the bench was free with no held run, and no night
was running. After it, `/api/public/audit` answered `sign_in: true`, with `pending` empty (0 owner nights
have run, so none is waiting) and the recorded round 6 night 9 approval in `trail`. The desk's service log
shows a clean start with no "Owner nights not decidable" line. The live decision path is not exercised
yet: that needs a real held owner night. Same redaction as above: only PASS/FAIL lines, no response bodies.

## Redeploy from `c279790` (lanes PM, W2, U, J), 2 Jan 2027 06:50 IST

`smoke-2027-01-02-w3.json`: the same command, after the deploy that brought the new desk UI (lane U), memory v5
and desk search across workbenches (lane PM), the owner night 1 case files and operator labels (lane W2) and
judge-run nights switched **off** (lane J, `LGM_JUDGE_NIGHTS=0`). 40/40 checks passed. Before the deploy the
bench was free, with no held run and no task waiting. Also checked by hand right after:
- `/api/public/judge`: `enabled: false` with its reason. `/auth/login?judge=1` is refused (409). `/api/public` has `judge_nights`.
- `/api/public/box`, `/api/public/audit` (sign-in ready, 0 pending), `/api/public/nights`: 200 each. Night 1
  (`run-0fbbed0ce563`) is listed as "the operator wrote the task … at the owner's request".
- `POST /api/public/memory` "something stole a port at boot": Pinecone results, first `incident-58501d7d46af`.
  `/api/public/search` has `environment_filter: null`.
- A visitor with no token in Edge (Playwright): no "Loading a real night…", no page error, and the first wheel
  scrolls. The only console error is the page's own empty-query probe of `/api/public/memory`, answered 400 by design.
