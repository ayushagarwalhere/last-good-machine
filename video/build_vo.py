"""Voice-first timeline: trims each Deepgram take, places them with planned pauses, writes
narration/vo_full.wav (48 kHz mono), narration/timeline.json (chunk + beat times) and narration/script.txt.

  python build_vo.py
Beat = one storyboard row; a beat's picture starts LEAD s before its first word. Gaps are the pause *before* a chunk.
"""
import json, subprocess
import numpy as np, soundfile as sf, librosa

SR = 48000
LEAD = 0.3
# (chunk id, pause before it in s). Longer gaps at the four gold-thread section changes and the planned silence.
PLAN = [("B01", 1.0), ("B02", 0.55), ("B03", 0.6), ("B04", 1.1),
        ("B05_1", 0.7), ("B05_2", 0.3), ("B06_1", 1.1), ("B06_2", 0.3),
        ("B07_1", 1.2), ("B07_2", 0.25), ("B08", 0.7), ("B08b_1", 0.65), ("B08b_2", 0.3),
        ("B09_1", 1.1), ("B09_2", 0.25), ("B09_3", 0.3), ("B10", 0.7), ("B11", 0.6),
        ("B12_1", 1.1), ("B12_2", 0.3), ("B12_3", 0.25), ("B12_4", 0.35), ("REFUSAL", 0.5),
        ("B13_1", 0.8), ("B13_2", 0.3), ("B13_3", 0.35), ("B14", 0.7), ("B15", 0.8), ("B16", 1.0)]
TAIL = 7.0
MAXGAP = {"B09_3": 0.55, "B02": 0.5, "B06_2": 0.4}  # end card after the last word

nar = json.load(open("narration.json"))
text = {l["id"]: l["text"] for l in nar["lines"]}

def load(cid):
    if cid == "REFUSAL":
        y, _ = librosa.load("narration/refusal.mp3", sr=SR, mono=True)
    else:
        y, _ = librosa.load(f"narration/takes/{cid}.wav", sr=SR, mono=True)
    yt, (a, b) = librosa.effects.trim(y, top_db=42, frame_length=1024, hop_length=256)
    a, b = max(0, a - int(0.03 * SR)), min(len(y), b + int(0.08 * SR))
    seg = y[a:b].copy()
    if cid != "REFUSAL":  # cap the take's own internal pauses so the read keeps moving
        iv = librosa.effects.split(seg, top_db=38, frame_length=1024, hop_length=256)
        keep, cap = [], int(MAXGAP.get(cid, 0.36) * SR)
        for k, (s0, e0) in enumerate(iv):
            if k: keep.append(seg[iv[k-1][1]:iv[k-1][1] + min(cap, s0 - iv[k-1][1])])
            keep.append(seg[s0:e0])
        seg = np.concatenate(keep)
    f = int(0.01 * SR); seg[:f] *= np.linspace(0, 1, f); seg[-f:] *= np.linspace(1, 0, f)
    return seg

t, chunks, parts = 0.0, [], []
for cid, gap in PLAN:
    seg = load(cid)
    t += gap
    chunks.append({"id": cid, "beat": "B12" if cid == "REFUSAL" else cid.split("_")[0], "start": round(t, 3), "end": round(t + len(seg) / SR, 3)})
    parts.append((int(round(t * SR)), seg))
    t += len(seg) / SR
total = t + TAIL
out = np.zeros(int(total * SR) + 1, dtype=np.float32)
for s, seg in parts: out[s:s + len(seg)] += seg
sf.write("narration/vo_full.wav", out, SR, subtype="PCM_24")

beats, order = {}, []
for c in chunks:
    if c["beat"] not in beats: beats[c["beat"]] = {"first": c["start"], "last": c["end"]}; order.append(c["beat"])
    beats[c["beat"]]["last"] = c["end"]
scenes = []
for i, bid in enumerate(order):
    s = 0.0 if i == 0 else beats[bid]["first"] - LEAD
    scenes.append({"id": bid, "start": round(s, 3), "voiceStart": beats[bid]["first"], "voiceEnd": beats[bid]["last"]})
scenes.append({"id": "End", "start": round(chunks[-1]["end"] + 1.2, 3), "voiceStart": None, "voiceEnd": None})
for i, s in enumerate(scenes): s["end"] = scenes[i + 1]["start"] if i + 1 < len(scenes) else round(total, 3)
json.dump({"duration": round(total, 3), "chunks": chunks, "scenes": scenes}, open("narration/timeline.json", "w"), indent=1)
with open("narration/script.txt", "w", encoding="utf-8") as f:
    for b in order: f.write(text[b] + "\n")
words = sum(len(text[l].split()) for l in text)
print(f"total {total:.2f}s; voice words {words}; ", " ".join(f"{s['id']}@{s['start']:.1f}" for s in scenes))
