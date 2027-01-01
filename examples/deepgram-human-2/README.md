# Deepgram human-voice eval 2: second speaker, noisy room

**Status: pre-registered, not recorded yet.** The plan, lines, pass lines and expected outcomes are in
[`PREREG.md`](PREREG.md), frozen in [`prereg.json`](prereg.json). The clips need a real second person,
so the owner records them later with `scripts/clip_recorder.html?eval=2&set=b` (then `set=n`, `set=bn`).
Then: `python scripts/deepgram_human_eval_2.py` runs every clip once and writes `results.json`.

No clip here is synthesised, and no condition is filled in with another voice.
