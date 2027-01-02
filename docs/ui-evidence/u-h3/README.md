# Story sections evidence (2 Jan 2027)

The night 9 comic page (#1–#8), the stitched number, How it works, the nights and the denim footer, served
locally with `python -m lgm serve --port 8713` and opened at `/?replay` (the featured night,
`run-918f0c7731cb`, round 6 night 9, recorded 31 Dec 2026 – 1 Jan 2027). Headless Chromium via Playwright.
No response was mocked.

| File | What it shows |
| --- | --- |
| `story-1440.jpg`, `story-375.jpg` | Panel #1 and the stitched NIGHT 9 title |
| `grid-1440.jpg`, `grid-375.jpg` | Panels #2–#8 and the count panel, with the source files under them |
| `numbers-*.jpg` | 95/95 from attack suite v2 (recorded 1 Jan 2027, 18:38 IST) |
| `product-*.jpg` | How it works: the six parts as they were on 2 Jan 01:21 IST, each with a small "Powered by" label. **Stale:** commit 7d59266 (2 Jan 04:23 IST) removed those labels; the desk now names each service inside its own sentence |
| `nights-*.jpg` | The nights title, note and carousel |
| `foot-*.jpg` | The denim footer and its marquee of real journal and receipt lines |
| `sections-motion.mp4` | 38 s at real speed, 1440 × 900 re-encoded to 1080 px, no sound: the loader, then a scroll through the comic page with the mouse moving, so the panels, borders and drawings sew themselves in with the cursor thread |

Stills were taken with reduced motion on, so every drawing is shown fully sewn. Every quote is copied
from the file named beside it in `web/src/content.ts`, and `web/src/content.test.ts` checks each one against that file.
