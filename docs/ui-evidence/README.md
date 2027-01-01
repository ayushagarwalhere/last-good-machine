# Desk UI evidence (1 Jan 2027)

Screen recordings of the embroidered desk, served locally with `python -m lgm serve` on the
round 6 state and opened as a guest (`/?public`), headless Chromium via Playwright at
1280 × 800, re-encoded to 960 px H.264 without sound. No response was mocked. The featured
night is the live desk's: `run-918f0c7731cb`, pre-registered round 6 night 9, recorded
31 Dec 2026 on Fly Sprites.

| File | Animation item | What it shows |
| --- | --- | --- |
| `01-page-load.mp4` | 1, page load | The wordmark's outline is sewn, a needle runs the baseline, the satin (real strands, painted in a worker) wipes in, the jump threads pull taut, the night badge's ring and number are stitched. **Recorded at 0.4× speed** (GSAP's global time scale), because the headless recorder drops frames while the page boots. |
| `04-night-walk.mp4` | 4, night walk | Real speed. The pinned walk scrubbed through once: ten stitches sew in, stitch 9 (the crontab write) snags and a ladder runs, the bisect and replay labs are sewn in and the bands narrow to stitch 9, then the two rewinds, then the repairs: the first one held for the owner, and the retest that replaced it. Stitch 9 is re-sewn in gold only because the receipt says the retest's repair was applied (after the round, on the owner's WorkOS step-up approval). The final checks show the task check still failing: the agent's own task failed that night, and the desk says so. |
| `05-track-cards.mp4` | 5, track cards | Real speed except two cuts. The first 2.2 s (the page jumping to the section) are cut. Hover on three cards, open Box (frame sews round the sheet), run the guard try, then the arrow to Pinecone and Deepgram, Esc back to the card. **About 44 s of waiting are cut** between pressing Check and the answer: on this laptop the guard's Pinecone lookup through Fly's gateway took 46 s (the live desk answered the same call in 12.6 s on 1 Jan). The answer is the real one: held for review. |

`docs/media/hero.gif` is cut from the same night-walk recording (5 fps, 640 px, cropped to the
stage); `docs/media/hero.png` is the first screen at 1440 × 900.

The critique loop (scores, defects, fixes, Lighthouse) is in [`critique.md`](critique.md), with
contact sheets of every section and a 45-second tour clip at 1440, 1024 and 390 px in
[`critique/`](critique/).
