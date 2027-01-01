"""SFX track for the final film, every cue from the voice timeline and spoken words (same cues the picture uses).
  python build_sfx_final.py -> audio/sfx_final.wav (48 kHz mono)"""
import json
import numpy as np, soundfile as sf
SR = 48000
tl = json.load(open("narration/final/timeline.json")); S = {s["id"]: s for s in tl["scenes"]}
words = json.load(open("film/public/captions_final/captions.json"))
def at(w, after=0.0):
    for x in words:
        if x["startMs"] / 1000 >= after - 0.05 and x["text"].strip().lower().strip(".,:;!?").startswith(w): return x["startMs"] / 1000
    raise SystemExit("cue word not found: " + w)
cues = [(S[b]["start"] - 0.05, "yarn_pull", -6) for b in ("S3", "S5", "S7", "S9")]       # gold thread
s2 = S["S2"]["start"]; cues += [(at("took", s2) + 0.5, "needle_click", -9), (at("dark", s2), "soft_tick", -11)]  # stitch 9 drops
s3 = S["S3"]["start"]; cues += [(at("forked", s3) + 0.6, "soft_tick", -13), (at("found", s3) + 0.5, "needle_click", -10), (at("verified", s3) + 0.2, "soft_tick", -12)]
s4 = S["S4"]["start"]; cues += [(at("stopped", s4), "soft_tick", -12)]
s5 = S["S5"]["start"]; cues += [(at("refused", s5) + 1.0, "stamp", -10), (at("approved", s5), "toast_click", -10)]
s6 = S["S6"]["start"]; cues += [(at("refused", s6), "stamp", -9), (at("applied", s6) - 0.2, "toast_click", -10)]
s7 = S["S7"]["start"]; cues += [(at("task", s7), "soft_tick", -12)]
s8 = S["S8"]["start"]; cues += [(at("blocked", s8), "stamp", -6), (at("pinecone", s8) + 0.2, "soft_tick", -12)]
s9 = S["S9"]["start"]; cues += [(s9 + 1.3, "lift_hit", -13), (s9 + 3.1, "lift_hit", -13), (s9 + 4.9, "lift_hit", -12), (at("misses", s9), "lift_hit", -9)]
out = np.zeros(int(tl["duration"] * SR) + SR, np.float32); lib = {}
for t, name, g in cues:
    if name not in lib:
        y, _ = sf.read(f"audio/sfx/{name}.wav", dtype="float32"); lib[name] = y if y.ndim == 1 else y.mean(1)
    y = lib[name] * 10 ** (g / 20); i = int(t * SR); out[i:i + len(y)] += y[: len(out) - i]
sf.write("audio/sfx_final.wav", out, SR, subtype="PCM_24")
json.dump([[round(t, 3), n, g] for t, n, g in cues], open("audio/sfx_cues_final.json", "w"), indent=0)
print(len(cues), "cues; peak", float(np.abs(out).max()))
