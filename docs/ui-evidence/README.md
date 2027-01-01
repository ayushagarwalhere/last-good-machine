# Desk UI evidence (1 Jan 2027)

Screen recordings of the embroidered desk, served locally with `python -m lgm serve` on the
round 6 state and opened as a guest (`/?public`), headless Chromium via Playwright at
1280 × 800, re-encoded to 960 px H.264 without sound. No response was mocked.

| File | Animation item | What it shows |
| --- | --- | --- |
| `01-page-load.mp4` | 1, page load | The wordmark's outline is sewn, a needle runs the baseline, the satin wipes in, the jump threads pull taut, the night badge's ring is stitched. **Recorded at 0.4× speed** (GSAP's global time scale), because the headless recorder drops frames while the page boots. |
| `04-night-walk.mp4` | 4, night walk | Real speed. The pinned walk scrubbed through once for `run-045f5124f4b9` (post-hoc N3 night 5): stitches sew in, stitch 10 snags, nine lab threads drop to their labs, the bisect bands narrow to stitch 10, and stitch 10 is re-sewn in gold because that receipt says the repair was applied. |
| `05-track-cards.mp4` | 5, track cards | Real speed except one cut. Hover on three cards, open Box (frame sews round the sheet), run the guard try, then the arrow to Pinecone and Deepgram, Esc back to the card. **About 42 s of waiting are cut** between pressing Check and the answer: on this laptop the guard's Pinecone lookup through Fly's gateway took 44 s (the live desk answered the same call in 12.6 s). The answer is the real one: held for review. |

`docs/media/hero.gif` is cut from the same night-walk recording (6 fps, 640 px);
`docs/media/hero.png` is the first screen at 1440 × 900.
