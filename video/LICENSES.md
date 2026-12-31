# Outside assets: licence ledger

Kept so the owner can add credits himself; nothing here is credited in the film. Pexels licence: free to use,
no attribution required (https://www.pexels.com/license/). Pixabay Content Licence: same.

## Footage: candidates picked by hand for the stills (31 Dec), final pick at capture

Status "candidate" = only the poster frame was used, in the rough stills. Before use: open the page, check no
faces/logos/watermark, download the 1080p file, change status to "used" with the file name.

| Slot | Page | What it shows | Status |
|---|---|---|---|
| F1 open | https://www.pexels.com/video/close-up-video-of-a-person-knitting-5899752/ | hands on white needles, rust yarn, dim moody room, no face (src 5–15 s) | used: F1_open.mp4 |
| F1 (old) | https://www.pexels.com/video/a-person-knitting-5900100/ | finger-knitting chunky cord, cool grey | rejected: not needle knitting, cold light |
| F2 ladder | searched Pexels (related-video crawl; search pages bot-checked) + Pixabay "knitting/yarn/stitch/unravel" | — | none found: draw in code, labelled illustration |
| F3 rewind | https://www.pexels.com/video/a-yarn-coming-from-a-knitted-clothes-7696971/ | yarn pulled hand-over-hand out of a white knit, no face (src 8.5–20.5 s; hair visible near src 3 s, cut) | used: F3_frog.mp4 |
| F4 backdrop | https://www.pexels.com/video/knitted-sweater-7794088/ | grey macro knit, light patch slides in (vertical, cropped y 2000–3215; src 8–22 s) | used: F4_backdrop_a.mp4 (grade warm in film) |
| F4 alt | https://www.pexels.com/video/close-up-video-of-a-a-weave-fabric-7792713/ | oatmeal knit folds slowly shifting, 4K (src 2–16 s) | used: F4_backdrop_b.mp4 |
| F4 alt (old) | https://www.pexels.com/video/knitted-cloth-7794099/ | — | rejected: page behind bot check, not fetched |
| F4 red | https://www.pexels.com/video/a-person-knitting-7579878/ | red yarn on needles, vertical | rejected: hands-at-work not a backdrop, 10 s < 12 s |
| F5 close | https://www.pexels.com/video/close-up-shot-of-a-knitted-blanket-4988911/ | chunky knit blanket, warm soft light, slow push (src 1.5–11.5 s) | used: F5_close.mp4 |
| F5 alt | https://www.pexels.com/video/close-up-video-of-person-knitting-5788041/ | finished row held on needle, warm | rejected: "1080p" file is really 1280x720 |
| misc | Pexels 5900102, 7579537, 7577358; Pixabay 146050 | knitting | rejected: faces visible |
| misc | Pixabay 191805, 191807, 390106, 143046 | knit-pattern graphics / CGI mitten / yarn with brand label | rejected: cartoonish or logo |

## Fonts

Silkscreen (OFL, already in `lgm/web/fonts`), Inter / IBM Plex Sans / IBM Plex Mono (OFL).

## Audio

None yet. Narration: Deepgram Flux `flux-haley-en` (our own Deepgram connector). Music: composed in code or CC0.
