"""Music gain automation from the voice timeline (cleaner than a compressor on short gaps):
DUCK dB under every spoken chunk and the refusal clip, 0.35 s ramps, back to full only in gaps >= 1.0 s.
  python duck_music.py -> audio/music_final_ducked.wav"""
import json
import numpy as np, soundfile as sf
DUCK, RAMP, MINGAP = -11.0, 0.35, 1.0
tl = json.load(open("narration/final/timeline.json"))
y, sr = sf.read("audio/music_final.wav")
n = len(y); t = np.arange(n) / sr
iv = sorted((c["start"], c["end"]) for c in tl["chunks"])
merged = [list(iv[0])]
for a, b in iv[1:]:
    if a - merged[-1][1] < MINGAP: merged[-1][1] = max(merged[-1][1], b)
    else: merged.append([a, b])
g = np.zeros(n)
for a, b in merged:  # trapezoid in dB: ramp down before the word, up after the last
    g = np.minimum(g, np.interp(t, [a - RAMP - 0.1, a - 0.1, b + 0.1, b + 0.1 + RAMP], [0, DUCK, DUCK, 0], left=0, right=0))
y = y * (10 ** (g / 20))[:, None] if y.ndim > 1 else y * 10 ** (g / 20)
sf.write("audio/music_final_ducked.wav", y, sr, subtype="PCM_24")
print(len(merged), "ducked spans")
