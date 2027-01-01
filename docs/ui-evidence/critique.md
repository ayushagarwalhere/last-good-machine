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
