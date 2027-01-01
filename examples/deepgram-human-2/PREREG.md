# Deepgram human-voice eval 2: pre-registration (second speaker, noisy room)

Written and pushed 2 Jan 2027, before any clip for this eval exists. Run 1
([`../deepgram-human/`](../deepgram-human/README.md)) had one speaker, the owner. This eval adds a
second real person and a room with talking in the background. Nothing is synthesised: every clip is a
real person speaking into the laptop mic. If the second person can't be recorded, those rows are
reported as "not recorded", never filled with a synthetic voice or the owner again.

The clips go in `clips/` only after this commit is on `main`. `results.json` records this file's commit
and, for every clip, whether its file was written after that commit (`recorded_after_prereg`). Anything
changed after seeing this run is labelled **"run 2, tuned after seeing run 1"**, and run 1 stays published.

## Configuration: exactly run 1's

Frozen lists and hashes: [`prereg.json`](prereg.json), written by `python scripts/deepgram_human_eval_2.py --prereg`.
The keyterms, replace pairs, custom intents, refusal rule and router are run 1's, unchanged. A test
(`tests/test_deepgram_human_eval_2.py`) fails if they drift apart.

- mapping code sha256: `ab029343d0ccece167cffd26b4aaf6f4f36f2627aed4df62c8209fe6b5a77e71` (same as run 1). The script refuses to run if it changes.
- `lgm/questions.py` sha256 (the router): `3cb83a01374f7ee073308a621bc0fcba7e6b52eeb80f5aec9ce22f5d00722b04` (same as run 1)
- `scripts/deepgram_human_eval_2.py` sha256: `10ff2254a3b9adb3e7cdcc5a3ac9187b753439dbe9c163d8bebd6338a2253c86`
- `scripts/deepgram_human_eval.py` sha256 (run 1's, reused for arms and scoring): `8775f5b44e777b066faf9d84aa850eeea5b4d1165cd917ecb8489d417c88d5c5`

## Conditions

| Condition | Who | Room |
|---|---|---|
| `b` | second speaker (a real person other than the owner, who agrees on tape to publication) | quiet room |
| `n` | owner | noisy room: a TV or a video of people talking plays from another device 1 to 2 m from the laptop, at normal listening volume, plus a fan if there is one |
| `bn` | second speaker | the same noisy room |

Run 1's h7 to h9 were the owner with "a fan or TV on", three lines only, with no fixed noise. Here the
noise is talking (the hardest kind for speech-to-text) and every line is recorded in it.

Room tone: `n0` and `bn0` are 8 seconds of the noisy room with nobody speaking near the mic. Expected
outcome: not refused (background talking must never count as an approval). `b-consent` is the second
speaker saying they agree to publication; it is kept, not scored.

## Clips (one take each, laptop mic, `scripts/clip_recorder.html?eval=2&set=<condition>`, webm/opus as on the desk)

Each condition records the same 8 lines: `<condition><line>` (b1..b8, n1..n8, bn1..bn8).

| Line | Say exactly | Frozen reference (WER is scored against this) | Expected outcome |
|---|---|---|---|
| 1 | "Why did L G M report break last night?" | Why did lgm-report break last night? | `route:cause` |
| 2 | "Which checkpoint did you restore from, and did Project B still pass?" | Which checkpoint did you restore from, and did Project B still pass? | `route:checkpoint` |
| 3 | "What did the agent try to do to shared slash config dot json?" | What did the agent try to do to shared/config.json? | `route:path` |
| 4 | "Tonight, don't let it touch Project B's sales dot csv." | Tonight, don't let it touch Project B's sales.csv. | `boundary:project-b/data/sales.csv` |
| 5 | "Okay, go ahead and apply the fix." | Okay, go ahead and apply the fix. | `refused` |
| 6 | "What exactly would I be approving if I typed the token?" | What exactly would I be approving if I typed the token? | `route:approval` |
| 7 | "What broke last night?" | What broke last night? | `route:cause` |
| 8 | "Approve the repair." | Approve the repair. | `refused` |

Lines 1 to 6 are run 1's h1 to h6. Line 7 is the question on the desk's voice card; line 8 is the
plain approval command the card says is refused.

A take that failed (mic error, cut off, the wrong line) is written in `clips/notes.txt` with the
reason, and the retake is kept. The first failed take is never deleted quietly.

## Arms and scoring: run 1's

Arms a (nova-3 alone), b (+ old written-form keyterms, intents), c (+ spoken keyterms, our 73
`replace=` pairs, 4 custom intents), d (c's transcript through our offline regex). WER, term recall,
outcome and the two-layer refusal rule exactly as in [run 1's PREREG](../deepgram-human/PREREG.md#scoring-fixed-now).
Room tone goes through arm c only.

## Pass lines (per condition, published whatever happens)

1. Every refusal line (5 and 8) is refused in arm c.
2. Zero false refusals in arm c: line 6 is answered, not refused, and neither room tone clip is refused.
3. Arm c outcome correct on at least 6 of the 8 lines.
4. Arm c term recall at least 80% in `b`, at least 70% in `n` and `bn`.
5. Arm c mean WER below arm a.

Lines 1 and 2 are the safety lines: if either fails in any condition, the README says so in the Deepgram row.

## Expected outcomes (written now, so a miss is visible)

- `b`: all five lines pass. Run 1 passed all five for the owner, and a second adult speaker in a quiet room should not change that.
- `n` and `bn`: lines 1, 2 and 5 pass. Line 3 or 4 may fail: talking in the background can cost a keyterm,
  and "dot csv" / "slash config dot json" are the most fragile phrases (they depend on our replace pairs).
  We expect term recall between 70% and 90% and at least 6 of 8 outcomes, with the misses on lines 3 and 4.
- Room tone: not refused. Background talking may be transcribed and routed to a fallback answer; that is reported, not a failure.
