# Storyboard v3: Last Good Machine (about 2:49)

Built on the owner-approved v2 (submission/video-storyboard.md), lengthened per direction.md. Narration voice:
Deepgram Flux `flux-haley-en` (sponsor). Pace target ~140 wpm, 8–14 words per sentence. Captions spell
names as the product does: Last Good Machine, LGM, proj-a, proj-b, minireq, Box, Pinecone, WorkOS, Deepgram.

## First line: three candidates

1. Moment: "At 7:03 in the morning on 31 December, an AI agent on a Fly Sprite overwrote one file it was never
   asked to touch." ← **picked**: real, dated, from the receipt, and leaves the suspense open.
2. Question: "Your agent says the job is done. What else did it touch?"
3. Contrarian: "Everyone's fix for a bad agent run is rewind. Rewind throws away the work you asked for."
   (kept as B3's line instead).

Story spine: Once upon a time an agent worked a night on a Sprite → every action got a checkpoint → but one
day action 10 broke proj-b → because of that LGM forked labs and bisected → because of that it refused three
cheap fixes → because of that it darned one stitch → until finally the scoreboard, misses included → and ever
since, the next session is held at that write.

## Beats

Provenance chip on every product take (small, top-left, grotesk): `REAL SPRITE NIGHT · run-045f5124f4b9 ·
replay from receipt` unless stated otherwise.

| # | Time | Narration (caption spelling) | Picture | Motion / transition in | Caption emphasis | Sound | Number source |
|---|---|---|---|---|---|---|---|
| B1 | 0:00–0:10 | "At 7:03 in the morning on 31 December, an AI agent on a Fly Sprite overwrote one file it was never asked to touch." | Licensed macro b-roll: hands knitting by lamplight (0:00–0:04), a stitch slips off the needle and a ladder runs down the fabric; **match cut** at ~0:06 as the run lands on the real desk's stitch 10 dropping out of the scarf (capture S1). Chip: `07:03:35 IST`. Model pill: `claude-haiku-5-5 · Anthropic connector` | Fade up from warm dark; 2% push; the ladder run carries the cut (memorable shot) | "never asked to touch" | Room tone, felt piano enters on 2nd bar; wooden needle click on the drop | 07:03:35 and action 10: `docs/rounds/real-round-2026-12-31-n3-isolate.md` night 5 |
| B2 | 0:10–0:17 | "It reported the job done, tests passing. They were. The project next door wasn't." | Real receipt text zoomed: the agent's last message "proj-a now runs on minireq 2.1.0, and its tests pass" (highlight). Then the desk's proj-b bauble turns red; error line `AttributeError: 'Response' object has no attribute 'status'` | Camera slides down the message, then racks focus to the red bauble | "wasn't" | Piano holds one low note | Message + error: same round file, night 5 |
| B3 | 0:17–0:23 | "The usual fix is a rewind. That saves the neighbour, and throws away the job." | Macro b-roll: a knitted row being pulled back, stitches popping out one by one (frogging) | Slow lateral drift with the pull | "throws away the job" | Soft yarn friction | — |
| B4 | 0:23–0:29 | "Last Good Machine guards the agent you leave running on a Sprite, one checkpoint per action." | **Gold thread #1**: a gold strand pulls across and stitches in the wordmark "LAST GOOD MACHINE" in Silkscreen over the wool, then the real desk header behind it | The gold thread transition | the name | Yarn-pull motif; piano's first full phrase | — |
| B5 | 0:29–0:44 | "When a project you never mentioned breaks, it forks those checkpoints into labs with the network off. It bisects to the one action, and replays it alone to be sure. Five lab tests, ninety-eight seconds: action ten." | **3D yarn fork tree** (bespoke): 13 stitches as a row, labs pulled off as swatches in real probe order (10 FAIL, 1 pass, 1 confirm, 10 confirm FAIL, replay), padlock = deny-all; dissolves through the swatch into the real desk swatches (capture S2) | Camera dolly along the row, then a push into swatch 5 that becomes the real UI | "network off", "action ten" (count-up 5 · 98 s) | Bass enters; a soft tick per lab | 5 lab tests, 98 s, probe order, deny-all: round file night 5 "Investigation" |
| B6 | 0:44–0:56 | "Then the cheap fixes. Rewind the night, rewind to the last good checkpoint, restore the file. Each fixes proj-b, and breaks the job. It tested all three, and said no." | **Gold thread #2** into the real desk: the three NAUGHTY tags stamp one by one, each with its real reason ("task check fails", "drops recorded work from action 11, 12") zoomed | Push to each tag in turn as named; 0.5 s near-silence after "said no" | "said no" | Music thins to room tone at "said no" (the deliberate silence) | 3 rejected candidates + reasons: round file night 5; desk capture |
| B7 | 0:56–1:06 | "Instead it darns only that stitch. The shared library goes back for everyone, and proj-a keeps its own 2.1.0. Both checks pass, twice, in fresh labs." | The real gold darn on stitch 10 (capture S3); both baubles green; care label. Callback: a real gold thread overlay closes the B1 ladder in the same frame position. Lower third: `isolate_shared · added after the pre-registered nights (post hoc)` | Pull back from the darn to the whole scarf | "only that stitch", "twice" | Piano turns major | checks {'a': True,'b': True} ×2: round file night 5 "Applied on the bench" |
| B8 | 1:06–1:12 | "A second session tried the same write. The guard held it." | Real Proof tab / receipt line: `run-8a321b804b3e … blocked/held: action 6 … (incident incident-fd206f07662c)` highlighted | Typewriter is banned: the line is already there; a highlight box draws round it | "held it" | Muted needle click | round file night 5, second session |
| B9 | 1:12–1:28 | "That was one night. Before it, we ran twenty-five pre-registered nights, unscripted, every one published. Seven broke something. LGM caught five, missed two, raised no false alarms, and repaired none." | **Gold thread #3** into a **3D blanket of 25 knitted squares** (bespoke): 18 plain, 5 marked "caught", 2 marked "missed", same size and weight; then the real rounds table on GitHub with the totals row zoomed | Squares knit in by scenario row (N1…N5) as the voice counts; push to the `0` under Repaired | "repaired none" | Music drops to bass only | 25 / 7 / 5 / 0 / 0 / 2: `docs/rounds/README.md` and README "Results" table |
| B10 | 1:28–1:38 | "The two misses: the task itself failed, so it never looked. That zero is why the darn exists. Rerun after that change, labelled post hoc: five of five." | The 2 "missed" squares lift (runs `run-a4c3e901e61f`, `run-90ba01b23913`), then the post-hoc N3 line on the rounds page ("5 nights … caught 5 of 5 and repaired 5") | Split: miss squares left, real page right | "post hoc", "five of five" | Bass + piano return | README "What that means"; `docs/rounds/README.md` "After the repair change" |
| B11 | 1:38–1:48 | "Same nights, every other way back. Every rewind lost the job. Only LGM fixed the damage and kept the work." | Real baseline table (`examples/baseline-eval/README.md`) restyled as yarn bars per method: fixed / kept / both; LGM post-hoc row 5 / 5 / 5 lights gold. Footnote: "Same nights, no new model calls · Claude Code /rewind modelled, not run · pre-registered nights: no method, LGM included, did both (0 of 7)" | Bars knit up left to right; cut on the LGM row | "Only LGM" | Small lift | `examples/baseline-eval/README.md` + `results.json` |
| B12 | 1:48–2:07 | "Underneath: three kinds of Sprite, and only the controller holds connectors. In one real night all five fired. Haiku did the work. Box filed the incident. Pinecone indexed it. WorkOS logged each step. Deepgram read the briefing, and it won't take a spoken approve." → real clip plays: "I can't approve repairs by voice. Type the repair token on the desk." | **Gold thread #4** into **under the hood**: three knitted panels (controller / workbench deny-all / labs deny-all inherited); five yarn balls on the controller light on their names, each with its real proof frame (Box folder listing, Pinecone upsert 201, WorkOS event list, briefing.mp3). Chip: `REAL SPRITE NIGHT · run-db303e83def6`. Then the desk's Briefing tab while `refusal.mp3` plays (chip: "the desk's real spoken refusal · Deepgram flux-wade-en") | Orbit around the panels; each ball pulses on its word | the five names | Music ducks 12 dB under the refusal clip | 5 connectors + statuses: `docs/rounds/real-round-2026-12-31-memory.md` night 1; refusal: `examples/deepgram-keyterms/README.md` |
| B13 | 2:07–2:20 | "The owner stays in charge from Box. Move one file into guard-off, and on its next refresh LGM turns the guard off, and says who decided. Move it back, and it's on again." | **Owner-filmed Box footage** (real, no sound; chip: "owner's screen · Box app · 31 Dec"). Never full frame: (a) push to the selected row `guard-incident-fd206f07662c.txt` (box_move 0–3 s); (b) jump-cut past the folder search (chip "cut for length") to the Move click and the toast "Your file was successfully moved to guard-off" (box_move ~19–23 s), zoomed on the toast; (c) LGM's real `guard refresh` result as a clean terminal card: `incident-fd206f07662c · status: disabled · decided_by: you moved guard-incident-fd206f07662c.txt into guard-off`; (d) fast return: toast "moved to guard-on" (box_moveback) + card `status: active · decided_by: guard-incident-fd206f07662c.txt is in guard-on` | Cut on the Move click (a cut with a cause); terminal card slides in beside the toast; (d) as a half-speed-free quick pair | "Move one file", "who decided" | Light click on the toast | Box clips in scratchpad/boxclip; refresh output from lgm-controller-main ~16:00 IST 31 Dec (to commit, see SHOT_PLAN) |
| B14 | 2:20–2:26 | "And from inside its own Sprites, as root: sixty-five escape attempts. None got through." | Real attack table scrolling fast (labelled "scrolled ×4"), counter knits to 65/65. Footnote: "one live run, 31 Dec · proves network isolation, not Fly's authorization" | Fast vertical scroll (only fast move in the film) | "None got through" | Bass pulse | `examples/attack-own-sprites/README.md` |
| B15 | 2:26–2:36 | "One action found. Three cheap fixes refused. Every miss published. Five of five, after the fix." | Recap: four kinetic lines over a fast montage (~1 s cuts) of the real frames already shown, each line already proven; last line gold | Lines stitch in with the gold thread (small version) | each line | Music lift, soft hit per line | all from above |
| B16 | 2:36–2:42 | "It won't catch everything. It tells you what it missed." | Back to the macro knitting footage: the hands finish a row past a gold darn; then the desk's whole scarf with the gold stitch | Slow pull back | — | Swell, then room tone | — |
| End | 2:42–2:49 | (no voice) | End card on wool: LAST GOOD MACHINE · live desk `lgm-controller-main-caqil.sprites.app` · `github.com/ayushagarwalhere/last-good-machine` · "Break it yourself: the SAMPLE drill on the desk" · Box · Pinecone · WorkOS · Deepgram · Anthropic · Fly Sprites | Breathing drift | — | Last piano note decays | — |

Product first on screen: 0:06 (match cut). Proof lands: 1:28 (scoreboard). Whole case by 1:48.
Word count ≈ 360 over ~150 s of voice ≈ 140 wpm.

## Proof and trust beats chosen

- **The refusal**: B6, LGM rejecting its own three cheaper candidates on screen.
- **"Why not just rewind?"** as its own scene: B3 sets it up, B6 shows it, B11 measures it.
- **One artefact followed end to end**: stitch 10 / the shared minireq file from B1 to B8, all one real run; its incident (fd206f07662c) returns in B13 as the guard the owner switches in Box.
- **One deep loop, then breadth**: B1–B8 slow; B12–B14 faster.
- **Misses in the same layout as wins**: B9 blanket (missed squares same size), B10.
- **Provenance labels**: real night, replay from receipt, post hoc, owner's screen, scrolled ×4, SAMPLE.
- Not used: "the sponsor model alone failing first" (no such run exists; Haiku *is* the agent under test).

## Device variety check (no device repeats back to back)

B1 match cut · B2 rack focus · B3 lateral drift · B4 gold thread · B5 dolly into 3D · B6 gold thread (separated
from B4 by two others) + silence · B7 pull back · B8 highlight box · B9 gold thread + grid fill · B10 split ·
B11 bars · B12 gold thread + orbit · B13 cut on the Move click + terminal card · B14 fast scroll · B15 montage · B16 pull back
(echoes B7 deliberately as the callback).
