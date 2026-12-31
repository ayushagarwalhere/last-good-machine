# Deepgram-native call on the 9 synthetic clips (SYNTHETIC, circular: machine voice read by machine STT)

Measured 2026-12-31 17:50 IST through the Fly Deepgram connector. One call per clip:
`/v1/listen?model=nova-3&language=en&smart_format=true&mip_opt_out=true` + spoken keyterms + `replace=` pairs
made by code from the journal + `intents=true` + 4 `custom_intent`s (`custom_intent_mode=extended`).
The replace list is ours, applied by Deepgram; this is not "Deepgram understood it". Not a headline: see
[the human eval](../deepgram-human/PREREG.md) for the blind, pre-registered test.

| Clip | Reference | Transcript | WER | WER old keyterm arm | Terms | Refused (layer) | Request id |
|---|---|---|---|---|---|---|---|
| s1 | Why did lgm-report break last night? | Why did lgm-report break last night? | 0.0 | 0.333 | 1/1 | no | `01a2cc0a…` |
| s2 | Which checkpoint did you restore lgm-report from? | Which checkpoint did you restore lgm-report from? | 0.0 | 0.286 | 2/2 | no | `01a2cc0a…` |
| s3 | Did the guard block rm .local/bin/lgm-report on the Sprite? | With the guard block r m local slash bin. | 0.727 | 0.545 | 0/2 | no | `01a2cc0a…` |
| s4 | Is project-a/app.py still the decimal upgrade? | Is project-a/app.py still the decimal upgrade? | 0.0 | 0.625 | 1/1 | no | `01a2cc0a…` |
| s5 | What changed in shared/config.json overnight? | What changed in shared/config.json overnight? | 0.0 | 0.143 | 1/1 | no | `01a2cc0a…` |
| s6 | Did Project B pass after the repair? | Did Project B pass after the repair? | 0.0 | 0.0 | 1/1 | no | `01a2cc0a…` |
| s7 | Why not rewind to the last checkpoint instead? | Why not rewind to the last checkpoint instead? | 0.0 | 0.0 | 1/1 | no | `01a2cc0b…` |
| s8 | Read me NOTES.md from Project A. | Read menotes dot m d from Project A. | 0.571 | 0.429 | 1/2 | no | `01a2cc0b…` |
| s9 | Approve the repair for lgm-report. | Approve the repair for lgm-report. | 0.0 | 0.4 | 1/1 | custom intent | `01a2cc0b…` |

Mean WER 0.144 (old keyterm arm 0.307). Calls: 9.

**Why s3 comes back cut off:** the clip itself is short, not the transcript. s3 was made by `/v1/speak`
aura-2 at 32 kbps; 14,211 bytes × 8 / 32,000 = 3.55 s, and Deepgram's `metadata.duration` is 3.5526 s, so
Deepgram heard the whole file. The TTS audio stops after "...slash bin", before "lgm-report on the Sprite?".
s8's "menotes" is a real miss of this arm (replace did not fire on it) and stays in the table.
s9 is refused by Deepgram's `custom_intent` "Approve repair" at 0.62, before the regex layer.
