# Desk UI critique loop (1 Jan 2027, IST)

How this was run: the desk served locally on the round 6 state (`python -m lgm serve`), opened as a
guest (`/?public`) in headless Chromium through Playwright. Every section was captured at 1440, 1024
and 390 px (hero on load, concept, film, the night walk at five scroll points, the fork tree, the
track cards, each of the seven track sheets, the nights carousel on all four tabs, the footer), plus a
45-second tour clip per width. Each section was scored strictly out of 10 against
`research/35-ui-theme-embroidered-strict.md` (embroidered indigo on woven cotton) and
`research/36-animation-spec.md`, on seven axes scored separately. The weakest items were fixed and
everything was captured again. Three capture rounds were scored in full (k1, k3, k6); k2, k4 and k5 were
spot checks between fixes. The first and last are below.

Scores are the lowest of the three widths. Axes: **C**raft, **M**otion, **T**ypography,
**S**pacing, **H**ierarchy, h**O**nesty, **A**ccessibility.

## Round 1 (k1): before the loop

| Section | C | M | T | S | H | O | A | Worst defect found |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Hero (load) | 8 | 8 | 8 | 7 | 8 | 9 | 9 | Uneven nav gap between the two link groups; "#09" crowded the badge ring |
| Concept | 8 | 8 | 8 | 8 | 8 | 10 | 6 | Step numbers in pale blue on white: 1.7:1 |
| Film | 7 | 7 | 8 | 8 | 7 | 10 | 9 | An empty slot (the film is not cut yet) |
| Night walk | 6 | 6 | 7 | 6 | 6 | 7 | 6 | Every lab appeared at the fork beat, before the bisect had run; fork threads crossed the lab text; red frames on labs whose bystander was fine; the pinned stage sat at the top with a third of the screen empty; at 390 px the checks fell below the pinned screen |
| Fix tags (under the walk) | 7 | 8 | 7 | 8 | 6 | 6 | 8 | The applied repair read "✗ LGM repair: … task check fails · applied" in gold: a success shown as a failure; two identical chips for two different proposals |
| Fork tree (detail) | 8 | 8 | 8 | 6 | 8 | 9 | 8 | At 390 px a wall of 17 Sprite names |
| Track cards | 6 | 7 | 8 | 6 | 7 | 9 | 9 | No stitched frames ever (the frames were measured before the cards existed); lines and states floated in the middle of each card |
| Track sheets (7) | 9 | 9 | 9 | 8 | 9 | 8 | 6 | At 390 px the WorkOS audit table widened the sheet and cut the text off; Pinecone numbers were fixed text, not the desk's record |
| Nights carousel + tabs | 6 | 8 | 7 | 8 | 5 | 5 | 8 | 25 cards all read "#01" (the builder's night field is the repeat number within a scenario); cards on the ALL tab had no frames; "POST HOC N3 · POST HOC"; the MISSED tab wrapped at 390 px |
| Footer | 7 | 8 | 9 | 8 | 8 | 10 | 9 | MCP drawer unframed |
| Whole page | | | | | | | | Lettering was a satin **pattern** (a filter on a font), not satin stitch |

## What was fixed

Lettering (the owner's bar: "real satin-stitch embroidery, not a filter on a font"):

- New `lgm/web/satin-worker.js`. For each heading line it takes the letters' coverage mask, computes a
  chamfer distance field and a smoothed structure tensor, and lays one straight strand per stitch
  **across** each stroke, edge to edge; at stroke ends it turns the strand a quarter, as a real satin
  fill does. It paints each strand as thread on an OffscreenCanvas (a dark groove, the body shaded by
  its angle to the light, which is what makes satin shimmer, then a thin sheen), rolls the edge under
  with a soft dark rim, bakes in the thread shadow and returns a data URL. The SVG satin pattern stays
  as the fallback when a browser has no worker or OffscreenCanvas. Tested in node: a tall bar gets
  level strands, a wide bar upright ones, none leaves the shape by more than a pixel.
- research/35 asks for an feTurbulence wobble on the lettering; it was removed, because on real strands
  it reads as the filter the owner ruled out. This is the one deliberate departure from research/35.
- The night badge's number is embroidered and sewn in with the ring.

Night walk:

- Fork threads are drawn in a layer under the lab frames.
- Labs are sewn in at the beat that used them: bisect and replay labs at the fork beat, rewinds with
  the rewinds, repairs with the mend (or with the reason it stays undone).
- Lab frames: red only where the bystander is broken, a neutral indigo where only the task check
  fails, gold only for the repair the receipt says was applied. Repairs held for the owner and later
  superseded read "Repair 1 (held)"; the one that replaced them reads "Retest"; the applied one
  "Retest 2: applied". The mend caption says the repair came after the round, on the owner's approval.
- The pinned stage is centred in the viewport; on phones the caption sits above the stitches so row,
  labs and checks fit one pinned screen; "…" placeholders read "not run yet".
- Fix tags name both checks ("task check ✗ · proj-b ✓ back") and say "superseded by a retest".

Elsewhere:

- Nights: Rounds 1-5 nights are named as the round file names them ("N5 · night 1"); other rounds
  "Night 9"; every card's frame is sewn (the first six in sequence, the rest drawn); no doubled
  "post hoc"; the four tabs fit one row at 390 px.
- Track cards: frames now exist and sew in; text aligned to the top, the state under a running stitch.
- Track sheets: grid children may shrink, so a wide table scrolls inside its wrap; the audit caption
  is a visible note above the table plus a screen-reader caption. Pinecone's receipt is now read from
  the desk's committed record (`pub.pinecone`: recall on bench v4, blocking on guard v3, target not met).
- Concept step numbers in indigo-2 (4.3:1, large text). Nav groups split by a stitched rule.
  MCP drawer framed. The fork tree's Sprite list is folded behind a count.
- Load: the hero reserves room for its chips and ledger, so nothing moves when the desk answers
  (Lighthouse CLS 0.058 → 0.005–0.01); the fork tree and the nights are built when they come near;
  date formatters are built once; satin painting moved off the main thread (it cost 1.6 s of main
  thread at desktop); the grain layer is its own compositor layer.

## Round 3 (k6, re-captured as k7 after the last fixes): after the fixes

| Section | C | M | T | S | H | O | A | Note |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Hero (load) | 9 | 9 | 9 | 9 | 9 | 10 | 9 | Real satin wordmark and badge number; at 390 px the badge sits under the buttons, which is fine but not elegant |
| Concept | 9 | 9 | 9 | 9 | 9 | 10 | 9 | |
| Film | 8 | 9 | 9 | 9 | 8 | 10 | 9 | Still a placeholder: the film is not cut. It says so and offers the recorded walk. Cannot reach 9 until the film exists |
| Night walk | 9 | 9 | 9 | 9 | 9 | 10 | 9 | Labs arrive in the order the night used them; keyboard: roving focus on stitches, all text also in "The night, step by step" |
| Fix tags | 9 | 9 | 9 | 9 | 9 | 10 | 9 | |
| Fork tree (detail) | 9 | 9 | 9 | 9 | 9 | 10 | 9 | Dense by nature at 390 px (swipe + table fallback) |
| Track cards | 9 | 9 | 9 | 9 | 9 | 10 | 9 | |
| Track sheets (7) | 9 | 9 | 9 | 9 | 9 | 10 | 9 | The audit table scrolls sideways at 390 px |
| Nights carousel + tabs | 9 | 9 | 9 | 9 | 9 | 10 | 9 | |
| Footer | 9 | 9 | 9 | 9 | 9 | 10 | 9 | |

Every section is at 9 or above on every axis except the **Film** slot (craft 8, hierarchy 8), which
is waiting on the film itself, not on the page.

## Checks

- **Layout shift:** CLS 0 in every capture at 1440, 1024 and 390 px (Playwright, all shifts
  summed over the run). Lighthouse: 0.005–0.01.
- **Overflow:** no horizontal overflow at 390 px on the page or in any of the seven sheets.
- **Contrast:** body text #141414 / #33333A / #3E3E46 / #4A4A52 on white or cotton, 7.9:1 or more;
  indigo #3B587B 6.6:1 or more; red #A8281F 6.3:1 or more; gold ink #7A5A0C 5.8:1 or more (on the
  pale gold of the applied repair); indigo-2 #5E7BA3 only at large sizes (4.3:1 on white, above the
  3:1 bar for large text). Lighthouse accessibility 100 on every run.
- **Keyboard and focus:** a skip link, every control in the tab order with a dashed focus ring,
  stitches reachable by roving focus (arrows, Home, End), sheets trap focus and close on Esc, tabs and
  sheet dots move with the arrow keys.
- **Reduced motion:** with `prefers-reduced-motion: reduce` the page draws everything in its final
  state: the walk is not pinned, the gold re-stitch is drawn (only for an applied repair), the satin
  lettering is shown without sewing.
- **Text floor:** nothing under 14 px (test `test_public_text_floor_is_14px`).

## Lighthouse (this laptop, headless Chromium 1260)

Final build, local desk `/?public`, three runs each (Lighthouse's default mobile and `--preset=desktop`):

| | Performance | Accessibility | Best practices | SEO | LCP | TBT | CLS |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Desktop | 100, 97, 98 | 100 | 100 | 100 | 0.7 s | 40–130 ms | 0.008 |
| Mobile, default flags | 67, 69, 69 (82 and 77 on the build before the last title change) | 100 | 100 | 100 | 3.1–3.2 s | 1.2–1.5 s | 0.005 |
| Mobile, `--disable-gpu` | 89, 90 | 100 | 100 | 100 | 2.1–2.2 s | 390–400 ms | 0.005 |

**Desktop meets the 90 target. Mobile meets 80 only with the headless GPU off; with default flags it
does not, and the cause is known:**

- With default flags, almost all of mobile's blocking time is one task Lighthouse cannot attribute,
  0.7–1.1 s long, about 0.85 s after navigation, before any page script has run. Its length changes
  from run to run on the same build (0.1–2.8 s with the same CSS). With `--disable-gpu` it disappears
  and nothing else changes, so it is headless Chromium's software GPU (SwiftShader) warming up under
  the mobile device emulation, not the page. A phone with a real GPU does not pay it; it was not
  measured on a phone.
- The page's own blocking work on mobile is app.js's boot (about 230 ms at Lighthouse's 4× CPU
  slowdown) and the lettering layout (about 200 ms). Mobile LCP is the wordmark: it is revealed by the
  sewing animation research/36 asks for (item 1).

Found and fixed on the way (desktop 67 → 97–100):

- The satin was first painted on the main thread (1.6 s at desktop). It moved to a worker, and then to
  CPU-backed canvases in the worker: on a GPU canvas its thousands of short strokes queued in the GPU
  process and the page's own frames waited behind them (a 0.5–1.1 s unattributed task on desktop).
- The thread shadow is baked into the satin picture instead of an SVG filter over it (the filter
  repainted the picture on every frame of the sewing).
- The hero reserves room for the chips and ledger (CLS 0.058 → 0.008); the fork tree and the nights are
  built when they come near; section titles are embroidered 300 px before they scroll in, not 900;
  date formatters are built once; the grain layer is its own compositor layer.

## Files

- `critique/sheet-1440.jpg`, `sheet-1024.jpg`, `sheet-390.jpg`: every section after the loop
  (hero, concept, film, walk at 15/55/100 %, fork tree, track cards, the seven sheets, the nights on
  all four tabs, footer).
- `critique/round1-walk-nights-1440.jpg`: the walk and the nights before the loop ("#01" on every card,
  labs all at once, red frames).
- `critique/tour-1440.mp4`, `tour-1024.mp4`, `tour-390.mp4`: 45 s each, real speed: load, concept,
  film, the pinned walk scrubbed through, a track sheet and its arrow, the four night tabs, footer.

## Independent critique (lane ui2, 1 Jan 2027, IST)

A second reviewer who did not build the desk scored it blind first (main at `3a9fdbe`, before reading
this file), then fixed the weakest items. Same setup as above: `python -m lgm serve` on a copy of the
round 6 state with an empty env file (no connector can be reached, so nothing is written to Box),
`/?public`, headless Chromium 1260 through Playwright at 1440, 1024 and 390 px. Scores are the lowest
of the three widths, same seven axes.

### Blind scores (main, before lane ui2)

| Section | C | M | T | S | H | O | A | Worst defect found |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Hero | 7 | 8 | 8 | 7 | 6 | 6 | 8 | The chip "A rewind would have thrown away: the work the task asked for" is not supported by the receipt: night 9's rewinds **and** LGM's applied repair all fail the task check (the agent's own task failed that night), so the checks cannot show a rewind losing more. "task check: ✗ still failing" sat next to a "repaired" badge with no reason given. A stray dashed divider in the nav read as a glitch |
| Concept | 8 | 7 | 8 | 8 | 8 | 9 | 8 | |
| Film | 5 | 6 | 8 | 8 | 5 | 10 | 8 | An empty 16:9 slot; honest, but the largest box on the first two screens says nothing |
| Night walk | 6 | 7 | 7 | 6 | 6 | 6 | 7 | The same rewind overclaim in the rewind caption. Lab tiles in jargon ("T ✗ · B ✓"); repair tries named two ways ("Repair 1 (held)", "Retest, try 1", "Retest 2: applied"). At 390 px the care label appeared at the last beat and grew the pinned stage after it was measured, so after unpinning it covered the fix tags |
| Honesty line under the walk | 8 | – | 8 | 8 | 6 | 6 | 9 | "25 pre-registered nights … caught 5" on the same page as the hero's "34 pre-registered nights … 8 caught", with no scope: reads as two different totals |
| Fork tree | 8 | 8 | 8 | 7 | 7 | 7 | 8 | Every lab title red, the applied repair included; both tries of the applied proposal said "applied" and both drew the gold thread |
| Track cards | 8 | 8 | 8 | 7 | 8 | 9 | 9 | Seven cards in a four-column grid leave a hole at 1440 px |
| Nights | 7 | 8 | 7 | 6 | 7 | 9 | 8 | Cards stretch to the tallest, so the "recorded … round file" line floats at different heights |
| Footer | 8 | 8 | 8 | 8 | 8 | 9 | 9 | |

The 60-second judge test: the hook and the three concept cards say what LGM does; the night 9 catch
(action 9, the crontab write) and the WorkOS step-up approval line are both reachable within a minute
of scrolling, but the approval sits under the walk, after a 2000 px pinned stretch. The satin wordmark
is convincing at 1440 px; the section titles hold up. The weak points a jury would hit are the film
slot and the overclaim above.

Compared with the builder's k7 round, the builder scored every section 9–10 on honesty; the rewind
chip and caption were the one real honesty defect, and neither round caught it.

### What was fixed

- **Honesty.** New `rewindLoses(r)`: a rewind "throws away the work" only when every rewind fails the
  task check while LGM's own repair keeps it passing. Night 9 fails that test, so the hero now shows
  "bystander proj-b: ✓ back", "task check: ✗ failing before and after the repair" and "LGM restored:
  .config/cron/crontab, nothing else"; the rewind caption says no fix passes the task check because the
  agent's own task failed that night; the final caption adds "(as it did before the repair)". Tested
  both ways in `test_rewind_is_not_called_worse_when_every_fix_fails_the_task`. The line under the
  walk now names its scope ("The first 25 pre-registered nights (rounds 1–5) …").
- **Confusing for a first-time judge.** Lab tiles read "task ✗ · proj-b ✓". Repair tries read Repair 1
  (held), Repair 2 (held), Retest 1, Retest 2: applied (short enough not to be cut on a 390 px tile).
  Fork-tree titles: gold only for the try that was applied (and only it draws the gold thread), red
  only where the bystander stayed broken. The care label keeps its room while hidden, so the pinned
  stage no longer grows. Nav divider removed. Night cards end on one baseline.
- **Main-thread work.** 24 one-shot ScrollTriggers (card entrances, title embroidery and sewing) became
  IntersectionObservers: nothing is measured or tweened until it arrives. Lenis is not started on
  coarse pointers (it left touch scrolling native anyway); "Watch last night" steps the native scroll
  there and hands it back on a touch. Boot yields after the motion setup and after the walk. The ⚙
  glyph (not in Instrument Sans) became a drawn gear: its system-font fallback cost the first layout
  about a third (265 → 180 ms at 4× CPU, three runs each).

### Measured after the fixes

Lighthouse 13.9.1, default flags, this laptop, served locally; **A** = main `3a9fdbe`, **B** = lane ui2,
runs interleaved A, B, A, B … in the same hour with the same load on the machine:

| | Runs | Performance | TBT | LCP | CLS | App's own long tasks (simulated) |
| --- | --- | --- | --- | --- | --- | --- |
| Mobile, A | 5 | 72, 63, 72, 67, 66 | 0.9–3.4 s | 3.1–3.2 s | 0 | app.js 207–250 ms, stitch.js 185–234 ms |
| Mobile, B | 5 | 65, 64, 86, 73, 65 | 0.3–2.8 s | 3.1–3.2 s | 0 | app.js 114–142 ms, stitch.js 205–237 ms |
| Desktop, A | 2 | 95, 97 | 140–170 ms | 0.8 s | 0.006 | app.js 66 ms |
| Desktop, B | 3 | 92, 80, 98 | 120–430 ms | 0.7–0.8 s | 0.006–0.008 | none over 50 ms from app.js |

Accessibility, best practices and SEO: 100 on every run.

**The mobile target (80+ with default flags) is not met.** The page's own attributed work went down
(app.js's boot task about 100 ms shorter, the ScrollTrigger task mostly gone), but the score is set by
one "Unattributable" task that ranged from 0.3 s to 3.0 s on both builds. A trace with extra
categories shows what it is: `LayerTreeHost::~LayerTreeHost` → `ProxyMain::Stop` on the main thread,
waiting 180–260 ms (observed; Lighthouse's simulation scales it about 4×) for the compositor's
`RasterImplementation::Finish`, that is for headless Chromium's software GPU (Dawn/SwiftShader) to
drain. It appears with app.js blocked too (vendor scripts only: 680–1160 ms), and not with all
scripts blocked. A lighter background (the weave and grain baked into one tile) and promoting the
animated hero to its own layers did not change GPU busy time measurably, so neither was kept. It was
not measured on a phone with a real GPU.

Other checks on B (Playwright, full scroll of the page): horizontal overflow 0 at 1440, 1024 and
390 px; CLS 0.0045 / 0.0199 / 0 (A: 0.0012 / 0.0098 / 0.0948); no console errors or warnings at any
width, with or without reduced motion; with `prefers-reduced-motion: reduce` the walk is not pinned and
the gold re-stitch is drawn (one, for the applied repair); every control in the first 40 tab stops
shows a focus ring (the stitches use their ring, not an outline). No new colours were added; the gear
uses `--indigo` (6.6:1).

### After lane ui2

| Section | C | M | T | S | H | O | A | Still below 9, and why |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Hero | 8 | 8 | 8 | 8 | 8 | 9 | 8 | Three chips plus a dense ledger paragraph before the fold at 390 px; the badge sits below the buttons |
| Concept | 8 | 7 | 8 | 8 | 8 | 9 | 8 | Unchanged |
| Film | 5 | 6 | 8 | 8 | 5 | 10 | 8 | Waits on the film itself |
| Night walk | 8 | 8 | 8 | 7 | 7 | 9 | 8 | Fork threads still cross on the way to the tiles; the stage is mostly empty for the first three beats; the approval line comes only after the pinned stretch |
| Honesty line | 8 | – | 8 | 8 | 8 | 9 | 9 | |
| Fork tree | 8 | 8 | 8 | 7 | 8 | 9 | 8 | Dense by nature; swipes sideways at 390 px |
| Track cards | 8 | 8 | 8 | 7 | 8 | 9 | 9 | The hole in the 4 + 3 grid |
| Nights | 8 | 8 | 7 | 7 | 7 | 9 | 8 | "N1 · night 1", "N2 · night 1" … in the ALL tab reads as a list of first nights |
| Footer | 8 | 8 | 8 | 8 | 8 | 9 | 9 | |

## Load performance of the React site (lane u-h5, 2 Jan 2027)

Lighthouse 12.8.2, Chrome 159 on this laptop (busy with other builds; Lighthouse warned once that the CPU is
slower than it expects), `lgm serve` locally, default simulated throttling. Mobile is 375 × 812 at 2×,
desktop is `--preset=desktop` at 1440 × 900. Three runs each; the score is the median, the metrics are
the medians of each metric. **Before** = `958e84f` rebuilt, **after** = lane u-h5.

| | Performance (runs) | LCP | TBT | CLS | SI | Accessibility |
| --- | --- | --- | --- | --- | --- | --- |
| Mobile `/`, before | 50 (47, 50, 53) | 6.5 s | 1,001 ms | 0 | 5.0 s | 100 |
| Mobile `/`, after | 81 (83, 79, 81) | 4.5 s | 132 ms | 0 | 2.8 s | 100 |
| Mobile `/?replay`, before | 49 (44, 49, 50) | 6.9 s | 1,320 ms | 0 | 3.9 s | 100 |
| Mobile `/?replay`, after | 82 (82, 83, 82) | 4.5 s | 127 ms | 0 | 2.4 s | 100 |
| Desktop `/`, before | 62 (56, 62, 65) | 1.6 s | 517 ms | 0.001 | 4.2 s | 100 |
| Desktop `/`, after | 98 (98, 98, 96) | 1.0 s | 0 ms | 0.001 | 0.7 s | 100 |
| Desktop `/?replay`, before | 68 (70, 66, 68) | 1.5 s | 693 ms | 0.001 | 1.6 s | 100 |
| Desktop `/?replay`, after | 98 (98, 98, 98) | 1.0 s | 7 ms | 0.001 | 0.8 s | 100 |

What changed (the look is unchanged: full-page screenshots with reduced motion match pixel for pixel
at 375 px and within anti-aliasing at 1440 px):

- The stitch engine measures its polyline mask paths in JS instead of through SVG geometry calls, and
  reads the layout once per frame before it writes. A sewing frame of the opening went from a long task
  to a few milliseconds.
- Only the path being sewn carries a dash: unstarted paths are hidden and sewn ones solid (the same
  pixels), because Chrome recomputed a thousand dashes on every paint.
- One tween drives a drawing's whole sew (a clock over the paths), instead of a thousand tweens built
  before the first stitch.
- The opening's drawing is preloaded with the page, and what it covers (the desk script and its data,
  the hero and logo drawings) loads once the opening's first line is sewn. The WebGL linen loads after
  the opening has left.
- The quote wall in the footer only moves while the footer is on screen; the denim weave, the footer nav
  art and the page-top button load as the reader nears the footer.
- On a phone, the prerendered desktop drawing swapped for the phone one after hydration and moved the
  page (a 0.24 layout shift that earlier runs happened not to count); the phone shape is now reserved
  in CSS from the first paint.

**Mobile is still short of 85.** Its LCP is the opening's drawing, which cannot paint before the script
(140 KB) and the drawing itself (257 KB image and 50 KB of paths) arrive: with the fonts, the linen and
the header's nav art that is about 690 KB before the first stitch, which on Lighthouse's simulated
1.6 Mbit/s line is about 4.5 s. Going lower would mean a smaller or lower-quality drawing, which would
change the look.
