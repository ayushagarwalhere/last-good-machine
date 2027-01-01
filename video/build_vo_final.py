"""Voice-first timeline for the final 10-scene film (story: hackmas-ideas/submission/film-story-final.md).
Trims each Deepgram take in narration/takes_final, places one take per scene, stretches a scene to the time its
picture needs, writes narration/final/vo_full.wav, narration/final/timeline.json, narration/final/script.txt.
  python build_vo_final.py
"""
import json, os
import numpy as np, soundfile as sf, librosa

SR = 48000
OUT = "narration/final"; os.makedirs(OUT, exist_ok=True)
# scene: (take id or None, seconds of picture before the first word, minimum scene length)
PLAN = [("S1", 1.0, 6.2), ("S2", 0.35, 10.0), ("S3", 0.4, 11.0), ("S4", 0.4, 7.0), ("S5", 0.9, 12.0),
        ("S6", 0.4, 8.6), ("S7", 0.4, 9.0), ("S8", 0.4, 9.0), ("S9", 6.6, 11.5), (None, 0, 6.0)]
POST = 0.55  # breath after a scene's last word before the next scene starts
MAXGAP = {"S2": 0.45, "S7": 0.45, "S6": 0.42}
text = {l["id"]: l["text"] for l in json.load(open("narration_final.json"))["lines"]}

def load(cid):
    y, _ = librosa.load(f"narration/takes_final/{cid}.wav", sr=SR, mono=True)
    _, (a, b) = librosa.effects.trim(y, top_db=42, frame_length=1024, hop_length=256)
    seg = y[max(0, a - int(0.03 * SR)):min(len(y), b + int(0.08 * SR))].copy()
    iv = librosa.effects.split(seg, top_db=38, frame_length=1024, hop_length=256)
    keep, cap = [], int(MAXGAP.get(cid, 0.36) * SR)
    for k, (s0, e0) in enumerate(iv):  # cap the take's own pauses so the read keeps moving
        if k: keep.append(seg[iv[k-1][1]:iv[k-1][1] + min(cap, s0 - iv[k-1][1])])
        keep.append(seg[s0:e0])
    seg = np.concatenate(keep)
    f = int(0.01 * SR); seg[:f] *= np.linspace(0, 1, f); seg[-f:] *= np.linspace(1, 0, f)
    return seg

t, scenes, parts = 0.0, [], []
for i, (cid, pre, mn) in enumerate(PLAN):
    sid = f"S{i + 1}"
    s = {"id": sid, "start": round(t, 3), "voiceStart": None, "voiceEnd": None}
    end = t + mn
    if cid:
        seg = load(cid); vs = t + pre; ve = vs + len(seg) / SR
        parts.append((int(round(vs * SR)), seg)); s["voiceStart"], s["voiceEnd"] = round(vs, 3), round(ve, 3)
        end = max(end, ve + POST)
    s["end"] = round(end, 3); scenes.append(s); t = end
total = t
out = np.zeros(int(total * SR) + 1, np.float32)
for a, seg in parts: out[a:a + len(seg)] += seg
sf.write(f"{OUT}/vo_full.wav", out, SR, subtype="PCM_24")
chunks = [{"id": s["id"], "beat": s["id"], "start": s["voiceStart"], "end": s["voiceEnd"]} for s in scenes if s["voiceStart"] is not None]
json.dump({"duration": round(total, 3), "chunks": chunks, "scenes": scenes}, open(f"{OUT}/timeline.json", "w"), indent=1)
with open(f"{OUT}/script.txt", "w", encoding="utf-8") as f:
    for s in scenes:
        if s["voiceStart"] is not None: f.write(text[s["id"]] + "\n")
words = sum(len(text[k].split()) for k in text); vt = sum(c["end"] - c["start"] for c in chunks)
print(f"total {total:.2f}s; {words} words; {words / vt * 60:.0f} wpm while speaking;", " ".join(f"{s['id']}@{s['start']:.1f}" for s in scenes))
