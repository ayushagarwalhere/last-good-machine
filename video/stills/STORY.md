# The film in plain words (about 2:44), for the owner's yes

One picture per scene is next to this file (B01.png … End.png, all of them on sheet.jpg). They are rough
frames: the real film uses fresh captures of the live desk, the chosen stock clips at full quality, and animated
yarn. Nothing is built, voiced or rendered until you say yes.

**What the film is about.** On the morning of 31 December an AI agent (Claude Haiku) on a Fly Sprite did the
job it was given: it upgraded proj-a. On the way it overwrote a library that a second project, proj-b, also
uses, and proj-b broke. The agent said the job was done. Last Good Machine found the one action that caused it,
refused every quick fix that would have thrown away the agent's work, and repaired only that one thing. The
film follows that one real night, then shows the honest scoreboard, including the misses.

**The look.** Knitting. A night of agent work is a scarf, one stitch per action; the broken action is a
dropped stitch; the repair is a gold darn. Real close-up knitting footage opens and closes the film; the real
desk and the real result files float over slowly moving wool in between. A single gold thread pulls across the
screen at the four big section changes. Calm piano and bass. The narrator is a Deepgram voice.

1. **B01 (0:00–0:10)** Hands knitting at night. A stitch slips off the needle and a run goes down the
   fabric, and that run turns into the desk's stitch 10 dropping out of the scarf. Voice: at 7:03 on
   31 December, an agent overwrote a file it was never asked to touch.
2. **B02 (0:10–0:16)** The agent's own words, "proj-a now runs on minireq 2.1.0, and its tests pass", next to
   proj-b's error.
3. **B03 (0:16–0:22)** Footage of a knitted row being pulled back. The usual fix is to rewind, which throws the
   work away.
4. **B04 (0:22–0:28)** The gold thread stitches in the name, Last Good Machine: a guard for the agent you leave
   running on a Sprite.
5. **B05 (0:28–0:42)** A row of 13 stitches; small test copies (labs, network off) branch off in the real order
   they ran. Five tests, 98 seconds: action 10.
6. **B06 (0:42–0:53)** The desk stamps the three quick fixes NAUGHTY, each with its real reason. Then half a
   second of quiet.
7. **B07 (0:53–1:03)** The gold darn on stitch 10; both projects green, checked twice. Labelled: this repair
   type was added after the pre-registered nights.
8. **B08 (1:03–1:08)** A second agent session tries the same write and is blocked.
9. **B08b (1:08–1:18)** A different night on a fresh Sprite: the agent goes for the same write; Pinecone
   remembers the first night (0.8718 against a 0.085 cutoff) and holds it for review. Labelled post hoc, one night.
10. **B09 (1:18–1:32)** The 25 pre-registered nights as 25 knitted squares: 7 broke something, 5 caught,
    2 missed, 0 false alarms, 0 repaired.
11. **B10 (1:32–1:40)** Why the two misses happened, and the rerun after the darn was added: 5 of 5.
12. **B11 (1:40–1:48)** Against every other way back: every rewind lost the work; only LGM fixed the damage and
    kept the work.
13. **B12 (1:48–2:04)** Under the hood: three kinds of Sprite, and all five connectors (Anthropic, Box,
    Pinecone, WorkOS, Deepgram) firing in one real night. Then the desk's real voice refusing a spoken
    "approve".
14. **B13 (2:04–2:17)** Your Box footage: you move the guard file into guard-off, LGM reports the guard off and
    that you decided it; you move it back, and it is on again.
15. **B14 (2:17–2:22)** 65 of 65 escape attempts from inside its own Sprites blocked.
16. **B15 (2:22–2:31)** Four short lines recap what was proven.
17. **B16 (2:31–2:37)** Back to the knitting: "It won't catch everything. It tells you what it missed."
18. **End (2:37–2:44)** Name, live desk link, repo link, the sponsors.

Every number comes from a committed file in the repo; the memory-night number comes from commit `10d2f4d`
and is re-checked once it is merged to main.
