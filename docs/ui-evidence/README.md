# Desk UI evidence (1 Jan 2027)

Screen recordings of the embroidered desk, served locally with `python -m lgm serve` on the
round 6 state and opened as a guest (`/?public`), headless Chromium via Playwright at
1280 × 800, re-encoded to 960 px H.264 without sound. No response was mocked. The featured
night is the live desk's: `run-918f0c7731cb`, pre-registered round 6 night 9, recorded
31 Dec 2026 on Fly Sprites.

| File | Animation item | What it shows |
| --- | --- | --- |
| `01-page-load.mp4` (**stale**, see below) | 1, page load | The wordmark's outline is sewn, a needle runs the baseline, the satin (real strands, painted in a worker) wipes in, the jump threads pull taut, the night badge's ring and number are stitched. **Recorded at 0.4× speed** (GSAP's global time scale), because the headless recorder drops frames while the page boots. |
| `04-night-walk.mp4` | 4, night walk | Real speed. The pinned walk scrubbed through once: ten stitches sew in, stitch 9 (the crontab write) snags and a ladder runs, the bisect and replay labs are sewn in and the bands narrow to stitch 9, then the two rewinds, then the repairs: the first one held for the owner, and the retest that replaced it. Stitch 9 is re-sewn in gold only because the receipt says the retest's repair was applied (after the round, on the owner's WorkOS step-up approval). The final checks show the task check still failing: the agent's own task failed that night, and the desk says so. |
| `05-track-cards.mp4` | 5, track cards | Real speed except two cuts. The first 2.2 s (the page jumping to the section) are cut. Hover on three cards, open Box (frame sews round the sheet), run the guard try, then the arrow to Pinecone and Deepgram, Esc back to the card. **About 44 s of waiting are cut** between pressing Check and the answer: on this laptop the guard's Pinecone lookup through Fly's gateway took 46 s (the live desk answered the same call in 12.6 s on 1 Jan). The answer is the real one: held for review. |

`docs/media/hero.gif` is cut from the same night-walk recording (5 fps, 640 px, cropped to the
stage); `docs/media/hero.png` is the first screen at 1440 × 900.

**All three files on this page show the earlier vanilla desk (1 Jan), not the React desk served since
2 Jan.** `docs/media/hero.png` also carries that day's counts (34 pre-registered nights, 10 with damage,
8 caught, 2 missed, 1 repaired: rounds 1–5, round 6 and round 7 added together), which predate round 9
and memory night v5; the README no longer uses it. Current screenshots are in [`../media/`](../media/).

**Re-recorded by lane ui2 (1 Jan 2027, about 21:25 IST):** `04-night-walk.mp4`, `docs/media/hero.gif` and
`docs/media/hero.png`, same setup (1280 × 800, real speed, the walk scrolled with the mouse wheel), after
the copy fixes in [`critique.md`](critique.md): the hero no longer says a rewind would have thrown away
the task's work (the receipt does not show that), the lab tiles say "task ✗ · proj-b ✓", and the repair
tries are named Repair 1 (held), Repair 2 (held), Retest 1, Retest 2: applied. `01-page-load.mp4` was **not**
re-recorded (the headless recorder missed the sewing on this laptop): from its second second on it
shows the earlier hero chips, including "A rewind would have thrown away: the work the task asked for",
which lane ui2 removed. `05-track-cards.mp4` shows only the track cards and sheets, which did not change.

The critique loop (scores, defects, fixes, Lighthouse) is in [`critique.md`](critique.md), with
contact sheets of every section and a 45-second tour clip at 1440, 1024 and 390 px in
[`critique/`](critique/).
