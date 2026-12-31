# Shot plan: what a human records, what we fetch, what we capture

## A. The owner records (one clip, ~30 s) → beat B13 at 2:07–2:16

Script: `hackmas-ideas/submission/box-clip-script.md` (unchanged). In the film we use ~6 s of it: the hover on
`guard-incident-fd206f07662c.txt` (name readable), the drag into `guard-off`, and the file sitting there.

- Screen 1920×1080 (or 1440×900), browser 100 %, bookmarks bar hidden, only the Box tab open.
- Hold 1 s before the first move and 2 s after the last; move the cursor deliberately, no circling.
- No email address, avatar name or other folder names beyond `lgm-incidents` in frame (we blur if needed).
- Save as `~/Videos/last-good-machine/box-move.mp4` (or tell us where).
- Then say "moved". We record the controller's guard refresh output (terminal, cropped to the result lines) as
  `box-refresh.mp4`. Then move the file back to `guard-on`, say "back", and we confirm the guard is active
  again. **The film must not leave the live guard off.**

Nothing else needs the owner on screen or on mic: narration is Deepgram Flux.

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
