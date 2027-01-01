"""film.srt for upload from captions_local.py output: each cue clamped inside its scene's spoken span, no overlaps.
  python finish_srt_final.py -> film.srt"""
import json
tl = json.load(open("narration/final/timeline.json")); sp = [(c["start"], c["end"]) for c in tl["chunks"]]
def ts(t): h, m, s = int(t // 3600), int(t % 3600 // 60), t % 60; return f"{h:02d}:{m:02d}:{s:06.3f}".replace(".", ",")
def sec(x): h, m, s = x.replace(",", ".").split(":"); return int(h) * 3600 + int(m) * 60 + float(s)
cues = []
for blk in open("film/public/captions_final/film.srt", encoding="utf-8").read().strip().split("\n\n"):
    l = blk.splitlines(); a, b = l[1].split(" --> "); a, b = sec(a), sec(b)
    mid = (a + b) / 2; s0, s1 = min(sp, key=lambda c: 0 if c[0] - 0.6 <= mid <= c[1] + 0.6 else min(abs(mid - c[0]), abs(mid - c[1])))
    cues.append([max(a, s0), min(max(b, a + 0.6), s1 + 0.4), "\n".join(l[2:])])
for i in range(len(cues) - 1): cues[i][1] = min(cues[i][1], cues[i + 1][0] - 0.02)
with open("film.srt", "w", encoding="utf-8") as f:
    for i, (a, b, t) in enumerate(cues, 1): f.write(f"{i}\n{ts(a)} --> {ts(b)}\n{t}\n\n")
print(len(cues), "cues; first", ts(cues[0][0]), "last ends", ts(cues[-1][1]))
