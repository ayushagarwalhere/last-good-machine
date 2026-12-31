"""One SFX track, every cue taken from the voice timeline and the spoken words (same cues the picture uses).
  python build_sfx.py  -> audio/sfx_track.wav (48 kHz mono)
"""
import json
import numpy as np, soundfile as sf

SR = 48000
tl = json.load(open("narration/timeline.json"))
words = json.load(open("film/public/captions/captions.json"))
S = {s["id"]: s for s in tl["scenes"]}
CH = {c["id"]: c for c in tl["chunks"]}

def at(w, after=0.0):
    for x in words:
        if x["startMs"] / 1000 >= after - 0.05 and x["text"].strip().lower().strip(".,:;!?").startswith(w): return x["startMs"] / 1000
    raise SystemExit("cue word not found: " + w)

cues = []  # (time, sfx, gain dB)
for b in ("B04", "B06", "B09", "B12"): cues.append((S[b]["start"] - 0.05, "yarn_pull", -6))   # gold thread
cues += [(5.0, "needle_click", -8), (S["B01"]["start"] + 6.6 + 0.35, "needle_click", -11)]    # ladder cut, desk drop
b5 = S["B05"]["start"]
cues += [(at("bisects", b5) + 0.1, "soft_tick", -12), (at("bisects", b5) + 0.45, "soft_tick", -13), (at("replays", b5) + 0.2, "soft_tick", -12),
         (at("five", b5 + 8), "soft_tick", -12), (at("action", b5 + 12), "needle_click", -10)]
b6 = S["B06"]["start"]
r1 = at("rewind", b6); r2 = at("rewind", r1 + 0.5); r3 = at("restore", b6)
cues += [(r1, "stamp", -9), (r2, "stamp", -9), (r3, "stamp", -9)]
cues += [(at("blocked", S["B08"]["start"]), "stamp", -6)]
cues += [(at("held", S["B08b"]["start"]), "soft_tick", -10)]
b9 = S["B09"]["start"]
cues += [(at("caught", b9), "soft_tick", -12), (at("missed", b9), "soft_tick", -12), (at("repaired", b9), "needle_click", -10)]
cues += [(at("post", S["B10"]["start"]) + 0.4, "soft_tick", -12), (at("fixed", S["B11"]["start"]), "soft_tick", -12)]
b12 = S["B12"]["start"]
for w in ("haiku", "box", "pinecone", "workos", "deepgram"): cues.append((at(w, b12 + 5), "soft_tick", -14))
b13 = S["B13"]["start"]; mv = at("move", b13); back = at("move", b13 + 8)
cues += [(mv - 0.1, "toast_click", -10), (mv + 1.7 + 0.4, "toast_click", -10), (back - 0.25 + 0.3, "toast_click", -10)]
cues += [(at("none", S["B14"]["start"]), "soft_tick", -10)]
b15 = S["B15"]["start"]
for w in ("one", "three", "every"): cues.append((at(w, b15), "lift_hit", -12))
cues.append((at("five", b15), "lift_hit", -8))

out = np.zeros(int(tl["duration"] * SR) + SR, np.float32)
lib = {}
for t, name, g in cues:
    if name not in lib:
        y, sr = sf.read(f"audio/sfx/{name}.wav", dtype="float32"); lib[name] = y if y.ndim == 1 else y.mean(1)
    y = lib[name] * 10 ** (g / 20); i = int(t * SR)
    out[i:i + len(y)] += y[: len(out) - i]
# room tone under the planned near-silence after "said no"
rt, _ = sf.read("audio/sfx/room_tone.wav", dtype="float32"); rt = rt if rt.ndim == 1 else rt.mean(1)
a = CH["B06_2"]["end"]; b = S["B07"]["start"] + 0.5; i, j = int(a * SR), int(b * SR)
seg = rt[: j - i] * 10 ** (-20 / 20); env = np.minimum(1, np.minimum(np.arange(len(seg)), len(seg) - np.arange(len(seg))) / (0.15 * SR))
out[i:i + len(seg)] += seg * env
sf.write("audio/sfx_track.wav", out, SR, subtype="PCM_24")
print(len(cues), "cues; peak", float(np.abs(out).max()))
json.dump([[round(t, 3), n, g] for t, n, g in cues], open("audio/sfx_cues.json", "w"), indent=0)
