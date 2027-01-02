# Desk functions on the embroidered site (2 Jan 2027)

> **Fixture-backed clips, not live recordings.** Deepgram, WorkOS, Box and drill replies below are
> fixtures; none of these clips is a real voice request, approval, Box read or drill.

Four clips of the new React/Vite desk doing its live jobs, recorded by the Playwright checks in
`web/e2e/` (`LGM_E2E_VIDEO=on npx playwright test`). Headless Chromium at 1440 × 900 against
`python -m lgm serve` on this laptop, re-encoded to 960 px H.264 without sound, the last frame held
for 2 s. Real speed, no cuts.

**Mocked, and said so:** a laptop desk has no Deepgram, no WorkOS and no drill Sprite, so the
checks answer those endpoints with fixtures shaped like the server's own replies (`page.route`).
Nothing in these clips is a real voice request, a real approval or a real drill. The page, the
server, the static files and every other API call are real.

| File | What it shows | Fixture |
| --- | --- | --- |
| `voice.mp4` | A signed-in owner presses **Say a boundary** (Chromium's fake microphone), stops, reads the readback "Did you mean .config/cron/crontab?", presses **Mine**: the button says Saving…, then turns into **✓ saved: .config/cron/crontab is yours · written to your boundaries note in Box**. The check also asserts the job carried the readback's `request_id`. | `/api/public/voice`, `/api/jobs`, `/api/jobs/<id>`, `/auth/me` |
| `workos.mp4` | The WorkOS sheet: **Try to approve** and **Decline** are plain links to `auth/login?approve=run-…` / `?decline=run-…`; a pending item whose links are not the desk's own sign-in is not drawn. The six-column trail, with the recorded row labelled and `via` next to the role. | `/api/public/audit` |
| `box.mp4` | The Box card filled from `/api/public/box` (docs/box-card.md), then the same page with a 404: the card is gone and only the product line's plain link remains. | `/api/public/box` |
| `tryit.mp4` | **Break it** in the Fly Sprites sheet: the progress steps run, then the result is scrolled into view. The drill's night record is the committed round 6 night 9 receipt standing in, which is why "LGM found" names the crontab write rather than the option picked. | `/api/public/drill`, `/api/public/drill/<id>` |
