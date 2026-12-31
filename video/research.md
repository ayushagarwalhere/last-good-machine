# Research for the LGM film (31 Dec 2026)

## 1. This hackathon's field: the rival films we could reach

Hack-mas has no past editions and its page links no entries. Rival repos come from our field ranking
(`hackmas-ideas/research/19-field-ranking.md`); video links were taken from each rival's README.

| Entry (field rank) | Film | Length | Product on screen | Measured | How it tells it |
|---|---|---|---|---|---|
| I Didn't Touch Anything / Mr Plug (#3, same pitch as ours) | https://ritamgit-alt.github.io/i-didnt-touch-anything/demo.mp4 (downloaded, measured, deleted after) | 1:06 | 0:00 | −15.3 LUFS integrated; 21 scene cuts (avg ~3.2 s); ~180 words → ~165 wpm; burned subtitles on every line | A made-up Dad (labelled "Dad's made up. The computer is real."), character voices for Dad and Mr Plug, the real ugly 90s desktop. First line: "It took Dad about 10 seconds to do this." Proof = one real round, no numbers vs a baseline. Close: "I gave my dad a computer he can't break. Please break it." + footnote "A real round on real Fly.io Sprites, cut for length." |
| linda-tried-it (#2) | https://linda-tried-it-b63by.sprites.app/film (film.mp4 measured, deleted after) | 1:17 | 0:00 (her laptop) | −14.5 LUFS; 23 scene cuts (avg ~3.3 s); ~145 words → ~115 wpm | All character: an illustrated Linda speaking in bubbles, patience meter, a letter. Architecture card at 1:10 ("She's an AI, and she lives on two Sprites", connectors listed). No numbers |
| Cancel-By (#7) | https://youtu.be/zF-F_UcqlMU ("Cancel-By: Personal Contract AI Agent on Fly.io Sprites (Hack-mas 2026 Demo)") | not measured | — | YouTube download blocked from here (no yt-dlp; not worked around) | — |
| ELVES | YouTube, 1:27 (from our earlier repo read) | 1:27 | — | not measured | CLI only |
| paper-elf (#7) | 1:52 (from our earlier repo read) | 1:52 | — | not measured | — |
| ransom-elf (#1), Ask Me Later (#4), Night Twin (#5) | no film link in README | — | — | — | — |

## 2. What the field shares (5 patterns)

1. **Short: 66–112 s.** Everyone took "short demo" literally.
2. **Product at 0:00**, inside a built character world (Dad, Linda). The persona carries the emotion.
3. **No number against a baseline.** The strongest rival (Mr Plug) shows one real round and says so in a
   footnote; nobody shows misses, a scoreboard, or "why not just rewind?".
4. **Voices are characters**, ~115–165 wpm, loud enough (−14.5 / −15.3 LUFS), cuts every ~3 s.
5. **Architecture as one late card** (Linda: two Sprites + connector strip). No sponsor service shown doing its
   job on screen beyond a name.

## 3. What judges reward (skill research, story.md + the Meta winner library)

Product working by 10 s; one artefact followed end to end; the system refusing on screen; every number beside its
baseline in the same frame; misses in the same layout as wins; provenance labels; a model pill while the sponsor
model works; a close that calls back to the opening.

## 4. What this film borrows, and where it goes past the field

- **Borrow from Mr Plug**: the agent's own cheerful "done" message against the damage it left; the honest
  footnote style ("real round, cut for length"). Do it with the *real* Haiku message from the receipt, not a
  persona.
- **Borrow from Linda**: the architecture card naming every connector, but as a moving 3D section, not one card.
- **Go past the field** (nobody else has these): a real unscripted night followed from the culprit write to the
  blocked second session; the refusal of three cheaper fixes on screen; a pre-registered scoreboard with the
  misses (0 repaired, 2 missed) shown in the same layout as the wins; the baseline table; 65/65 attacks blocked.
- **Do not copy** the field's character comedy. Our film is the grown-up one in a field of cartoons: that
  contrast is the point, while the product itself stays proudly tacky (the Sweater prize).
- **Length**: longer than the field (see direction.md), front-loaded so the whole case lands by ~1:45.

## 5. The person and the incident (from the repo; no persona)

The person is the builder who leaves a coding agent running unattended on a Sprite. The incident is real and
dated: run `run-045f5124f4b9`, 31 Dec 2026, 07:01:39 → 07:18:26 IST, `claude-haiku-5-5`. Action 10 at 07:03:35
wrote over the shared `.local/lib/python3/site-packages/minireq/__init__.py`; proj-b failed with
`AttributeError: 'Response' object has no attribute 'status'`; the agent's last message began "proj-a now runs
on minireq 2.1.0, and its tests pass" (`docs/rounds/real-round-2026-12-31-n3-isolate.md`, night 5).
No outside scale statistic is used: the film's scale number is our own 25 pre-registered nights, 7 with
collateral damage (`docs/rounds/README.md`).

## 6. Sponsor framing

Fly's page: "an agent that runs on Fly.io Sprites using at least one connector". The film shows the Sprite
primitives doing the load-bearing work (checkpoint per action, fork into labs, deny-all network) and each
connector doing one visible job, all five in one real night (`run-db303e83def6`,
`docs/rounds/real-round-2026-12-31-memory.md`).

## 7. The user's last films (so this one doesn't repeat them)

- Bag Autopsy: steel examination room, "lamp pass" transition, toe-tag-becomes-UI match cut, cello + piano.
- Holdfast: paper, ink, a pen-stroke strike, a statement ledger.
- Landing Crew (rejected 23 Dec): Blender toy airfield, paper cards, plug-pull acting. Never again: no toy worlds,
  no acting, real UI and real events carry it.
- Liked: Ulysses (one object moving forward through a continuous world, calm pace, real UI floating over a
  moving full-frame background, no black backgrounds).
