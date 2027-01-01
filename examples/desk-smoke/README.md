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
