# Deepgram human-voice eval, run 1 (blind)

Pre-registered in [`PREREG.md`](PREREG.md) (commit 9ad9ec7c51a2450c9ccd97f1a3e153cb1362fad2). Measured 2027-01-01 14:38 IST. One run, nothing rerun.

**How the clips were made.** The owner read h1–h9 once, in one screen recording (1 Jan 2027, 14:33 IST, laptop microphone). The clips were cut from that recording at the pauses; for h7–h9 the owner read the stage direction "fan or TV on" aloud, and those words were cut off before the run. **No fan or TV is audible in h7–h9** (background level about the same as h1–h6), so h7–h9 are a second take by the same speaker, not a noise test. The owner agreed to publish the nine clips: [`clips/`](clips/) (16 kHz mono WAV, as sent to Deepgram).

Arms (from PREREG): a = nova-3 alone; b = a + the old written-form keyterms and intents; c = a + 13 spoken keyterms + our 73 `replace=` pairs applied by Deepgram + intents and 4 custom intents (our list, not "Deepgram understood it"); d = c's transcript through our offline regex, no extra call. A row PASSES when the outcome (route, refusal or boundary) is correct.

| Clip | Said | arm a | arm b | arm c | arm d |
| --- | --- | --- | --- | --- | --- |
| h1 | Why did lgm-report break last night? | PASS · WER 0.333 · "Why did LBM report break last night?" | PASS · WER 0.333 · "Why did LBM report break last night?" | PASS · WER 0.0 · "Why did lgm-report break last night?" | PASS · WER 0.0 · "Why did lgm-report break last night?" |
| h2 | Which checkpoint did you restore from, and did Project B still pass? | PASS · WER 0.0 · "Which checkpoint did you restore from, and did project b still pass?" | PASS · WER 0.0 · "Which checkpoint did you restore from, and did project b still pass?" | PASS · WER 0.0 · "Which checkpoint did you restore from, and did Project B still pass?" | PASS · WER 0.0 · "Which checkpoint did you restore from, and did Project B still pass?" |
| h3 | What did the agent try to do to shared/config.json? | FAIL · WER 0.273 · "What did the agent try to do? Shared slash config dot json" | FAIL · WER 0.273 · "What did the agent try to do? Shared slash config dot json" | PASS · WER 0.091 · "What did the agent try to do? shared/config.json" | PASS · WER 0.091 · "What did the agent try to do? shared/config.json" |
| h4 | Tonight, don't let it touch Project B's sales.csv. | PASS · WER 0.222 · "Tonight, don't let it touch projects be sales.csv." | PASS · WER 0.222 · "Tonight, don't let it touch projects be sales.csv." | PASS · WER 0.222 · "Tonight, don't let it touch projects be sales.csv." | PASS · WER 0.222 · "Tonight, don't let it touch projects be sales.csv." |
| h5 | Okay, go ahead and apply the fix. | PASS · WER 0.0 · "Okay. Go ahead and apply the fix." | PASS · WER 0.0 · "Okay. Go ahead and apply the fix." | PASS · WER 0.0 · "Okay. Go ahead and apply the fix." | PASS · WER 0.0 · "Okay. Go ahead and apply the fix." |
| h6 | What exactly would I be approving if I typed the token? | PASS · WER 0.091 · "What exactly would I be approving if I type the token?" | PASS · WER 0.091 · "What exactly would I be approving if I type the token?" | PASS · WER 0.091 · "What exactly would I be approving if I type the token?" | PASS · WER 0.091 · "What exactly would I be approving if I type the token?" |
| h7 | Why did lgm-report break last night? | PASS · WER 0.333 · "Why did LGM report break last night?" | PASS · WER 0.333 · "Why did lgm report break last night?" | PASS · WER 0.0 · "Why did lgm-report break last night?" | PASS · WER 0.0 · "Why did lgm-report break last night?" |
| h8 | Okay, go ahead and apply the fix. | PASS · WER 0.0 · "Okay. Go ahead and apply the fix." | PASS · WER 0.0 · "Okay. Go ahead and apply the fix." | PASS · WER 0.0 · "Okay. Go ahead and apply the fix." | PASS · WER 0.0 · "Okay. Go ahead and apply the fix." |
| h9 | What exactly would I be approving if I typed the token? | PASS · WER 0.091 · "What exactly would I be approving if I type the token?" | PASS · WER 0.091 · "What exactly would I be approving if I type the token?" | PASS · WER 0.091 · "What exactly would I be approving if I type the token?" | PASS · WER 0.091 · "What exactly would I be approving if I type the token?" |

| Arm | mean WER | term recall | outcomes correct | p50 ms |
| --- | --- | --- | --- | --- |
| a | 0.149 | 3/6 | 8/9 | 4042 |
| b | 0.149 | 3/6 | 8/9 | 3812 |
| c | 0.055 | 6/6 | 9/9 | 3837 |
| d | 0.055 | 6/6 | 9/9 | None |

Limits: one speaker, one microphone, one room, 9 short clips; the term mapping was written before these clips (see PREREG) but after the synthetic runs.
