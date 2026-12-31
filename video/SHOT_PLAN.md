# Shot plan: what a human records, what we fetch, what we capture

## A. Owner's Box footage: RECORDED (31 Dec) → beat B13 at 2:07–2:20

Real, owner-filmed, no sound, 1918×972, in `scratchpad/boxclip/`:
`box_move_27-51.mp4` (24 s: row selected, Move or Copy dialog, search "gu", pick guard-off, Move, toast
"Your file was successfully moved to guard-off"), `box_in_guardoff_63-70.mp4` (7 s), `box_moveback_8-22.mp4`
(14 s, toast "moved to guard-on"), `box_in_guardon_28-36.mp4` (8 s). Owner name "DAKSH K" visible: OK per owner.
Use: zoom to the selected row, jump-cut the dialog search (label "cut for length"), zoom to the toast; never
full frame. Copy the clips into `video/film/public/box/` before the scratchpad is cleared.

LGM's reaction (`guard refresh` on lgm-controller-main, ~16:00 IST 31 Dec): after the move
`incident-fd206f07662c` status `disabled`, decided_by "you moved guard-incident-fd206f07662c.txt into guard-off";
after moving back, status `active`, decided_by "guard-incident-fd206f07662c.txt is in guard-on".
**To do:** commit that raw output (e.g. `examples/box-guard-switch/refresh.json`) so the on-screen card has a
committed source; the guard is back on (active) per that output.

## B. Licensed b-roll (to fetch) → B1, B3, B16

Pexels/Pixabay (free use, no attribution) or Wikimedia CC0. No faces, no logos, no watermark, 1080p+.

| # | Shot | Length | Camera | Use |
|---|---|---|---|---|
| F1 | Hands knitting by warm lamplight, evening, close on the needles | 4–6 s | static or slow push | B1 open |
| F2 | A stitch slipping off a needle, the ladder running down knitted fabric (macro) | 3–5 s | static macro | B1 match-cut source |
| F3 | A knitted row being pulled back, stitches popping out (frogging) | 4–6 s | slow lateral | B3 rewind |
| F4 | Red/green fair-isle knit fabric, macro, light moving across it | 10+ s, loopable | slow drift | backdrop under every floating window |
| F5 | Hands finishing a row, or a finished scarf laid on a table, warm morning light | 4–6 s | slow pull back | B16 close |

`fetch_footage.py` needs a free `PEXELS_API_KEY` or `PIXABAY_API_KEY`; neither is set on this machine and the
Wikimedia search returned nothing for these. If no key: we pick clips by hand on pexels.com (same licence) and
log them in `footage/LICENSES.csv`. Fallback for F2 if no real dropped-stitch clip exists: the ladder is drawn in
code over F4, labelled as an illustration (it is a metaphor, not a claim).

## C. Screen capture (we do it) → `shots.json`

Live desk takes S1–S6 (real night `run-045f5124f4b9` from its committed receipt; provenance chip on each),
GitHub pages S7. The fork-tree visual is being added to the desk now: S2 is re-shot after it deploys. The SAMPLE
drill appears only in the end card mention, with its SAMPLE tag if shown at all.

## D. Audio from the product (already committed, real)

- `examples/deepgram-keyterms/refusal.mp3`: the desk's real spoken refusal (`flux-wade-en`) → B12.

## E. Edit order

B1 … B16 as in storyboard.md. Voice-first: narration takes are placed first, scene lengths follow, except B13
(owner clip) which is picture-first.
