"""Measure the mix from its stems (same gains as mix.json): voice vs music under it, music in the gaps; master LUFS/TP.
  python qa/audio_check.py"""
import json, subprocess, re
import numpy as np, soundfile as sf
mix = json.load(open("mix_final.json")); tl = json.load(open("narration/final/timeline.json"))
v, sr = sf.read(mix["vo"]); v = v.mean(1) if v.ndim > 1 else v
mu, _ = sf.read(mix["music"][0]["file"]); mu = (mu.mean(1) if mu.ndim > 1 else mu) * 10 ** (mix["music"][0]["gain_db"] / 20)
n = min(len(v), len(mu)); v, mu = v[:n], mu[:n]
sp = np.zeros(n, bool)
for c in tl["chunks"]: sp[int(c["start"] * sr): int(c["end"] * sr)] = True
gap = ~sp; gap[: int(1.5 * sr)] = False
db = lambda x: 10 * np.log10(np.mean(x ** 2) + 1e-12)
print(f"music under voice: {db(v[sp]) - db(mu[sp]):.1f} dB below the voice (target 8-12); music in pauses/intro/end is {db(mu[gap]) - db(mu[sp]):.1f} dB above its ducked level")
out = subprocess.run(["ffmpeg", "-hide_banner", "-i", "master.wav", "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True).stderr
print("master", re.findall(r"I:\s+(-?[\d.]+) LUFS", out)[-1], "LUFS; true peak", re.findall(r"Peak:\s+(-?[\d.]+) dBFS", out)[-1], "dBTP")
