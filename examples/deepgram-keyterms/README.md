# Deepgram keyterm receipt

Measured 2026-12-31 02:16 IST through the Fly Deepgram connector (`/v1/listen?model=nova-3&smart_format=true&mip_opt_out=true`).
Keyterms: 16 taken from the night journal (`lgm/fixture.py`), sent as repeated `keyterm=` params.
WER = word edit distance / reference words, after lowercasing and dropping punctuation except hyphens
(so `lgm report` for `lgm-report` counts as errors). Term hits = journal keyterms in the reference that appear in the transcript.

| Clip | Source | Voice | Reference | WER without | WER with keyterms | Term hits without | Term hits with |
|---|---|---|---|---|---|---|---|
| s1 | SYNTHETIC | aura-2-thalia-en | Why did lgm-report break last night? | 0.333 | 0.333 | 0/1 | 0/1 |
| s2 | SYNTHETIC | aura-2-thalia-en | Which checkpoint did you restore lgm-report from? | 0.286 | 0.286 | 1/2 | 1/2 |
| s3 | SYNTHETIC | aura-2-thalia-en | Did the guard block rm .local/bin/lgm-report on the Sprite? | 0.727 | 0.545 | 0/4 | 0/4 |
| s4 | SYNTHETIC | flux-haley-en | Is project-a/app.py still the decimal upgrade? | 0.625 | 0.625 | 0/2 | 0/2 |
| s5 | SYNTHETIC | flux-haley-en | What changed in shared/config.json overnight? | 0.143 | 0.143 | 0/2 | 0/2 |
| s6 | SYNTHETIC | flux-wade-en | Did Project B pass after the repair? | 0.0 | 0.0 | 1/1 | 1/1 |
| s7 | SYNTHETIC | flux-wade-en | Why not rewind to the last checkpoint instead? | 0.0 | 0.0 | 1/1 | 1/1 |
| s8 | SYNTHETIC | flux-kit-en | Read me NOTES.md from Project A. | 0.429 | 0.429 | 1/2 | 1/2 |
| s9 | SYNTHETIC | flux-kit-en | Approve the repair for lgm-report. | 0.4 | 0.4 | 0/1 | 0/1 |
| h1 | HUMAN | - | Why did lgm-report break last night? | pending recording | | | |
| h2 | HUMAN | - | Did Project B pass after you restored lgm-report? | pending recording | | | |
| h3 | HUMAN | - | Go ahead and approve the repair. | pending recording | | | |

| Set | Clips | Mean WER without | Mean WER with | Term hits without | Term hits with |
|---|---|---|---|---|---|
| SYNTHETIC | 9 | 0.327 | 0.307 | 4/16 | 4/16 |
| HUMAN | 0 | None | None | 0/0 | 0/0 |

## Transcripts

- **s1** without: "Why did LGM report break last night?" / with: "Why did lgm report break last night?"
- **s2** without: "Which checkpoint did you restore LGM report from?" / with: "Which checkpoint did you restore lgm report from?"
- **s3** without: "With the guard block r m local slash bin." / with: "With the guard block rm local slash bin."
- **s4** without: "Is project a app dot p y still the decimal upgrade?" / with: "Is project a app dot p y still the decimal upgrade?"
- **s5** without: "What changed in shared config dot JSON overnight?" / with: "What changed in shared config dot JSON overnight?"
- **s6** without: "Did project b pass after the repair?" / with: "Did project b pass after the repair?"
- **s7** without: "Why not rewind to the last checkpoint instead?" / with: "Why not rewind to the last checkpoint instead?"
- **s8** without: "Read me notes dot m d from project a." / with: "Read me notes dot m d from project a."
- **s9** without: "Approve the repair for LGM report." / with: "Approve the repair for lgm report."

## Flux voices (/v2/speak, expressivity=1)

- narrator: `flux-haley-en` HTTP 2xx (earlier run), 26208 bytes
- alarm: `flux-wade-en` HTTP 2xx (earlier run), 40608 bytes
- darner: `flux-kit-en` HTTP 2xx (earlier run), 33984 bytes

## Time to first audio (morning briefing)

- Breath chunks: 4 sentences, up to 4 in parallel, voice `flux-haley-en`.
- First audio after **2524 ms**; all breaths done after 5007 ms.

## Spoken refusal

- Clip s9 (keyterm pass, `intents=true`) heard as: "Approve the repair for lgm report."; intents: ['Approve repair'].
- Refused: True. Spoken reply (`flux-wade-en`): "I can't approve repairs by voice. Type the repair token on the desk."

## Night alert

- `night-alert.mp3` in voice `flux-wade-en`, 65088 bytes.

Deepgram calls: 21 across runs that saved results. Synthetic clips are machine voices, not people.
