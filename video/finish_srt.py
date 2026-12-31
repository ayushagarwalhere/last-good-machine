"""film.srt for upload: captions.py output, first cue clamped to the first spoken word, plus the desk's own
spoken refusal (product audio) as its own cue. python finish_srt.py -> film.srt"""
import json, re
tl = json.load(open("narration/timeline.json")); CH = {c["id"]: c for c in tl["chunks"]}
def ts(t): h, m, s = int(t // 3600), int(t % 3600 // 60), t % 60; return f"{h:02d}:{m:02d}:{s:06.3f}".replace(".", ",")
def sec(x): h, m, s = x.replace(",", ".").split(":"); return int(h) * 3600 + int(m) * 60 + float(s)
cues = []
for blk in open("film/public/captions/film.srt", encoding="utf-8").read().strip().split("\n\n"):
    l = blk.splitlines(); a, b = l[1].split(" --> "); cues.append([sec(a), sec(b), "\n".join(l[2:])])
cues[0][0] = max(cues[0][0], CH["B01"]["start"])
r = CH["REFUSAL"]
cues += [[r["start"], r["start"] + 1.9, "[the desk] I can't approve repairs by voice."], [r["start"] + 2.0, r["end"], "Type the repair token on the desk."]]
cues.sort()
for i in range(len(cues) - 1): cues[i][1] = min(cues[i][1], cues[i + 1][0] - 0.02)
with open("film.srt", "w", encoding="utf-8") as f:
    for i, (a, b, t) in enumerate(cues, 1): f.write(f"{i}\n{ts(a)} --> {ts(b)}\n{t}\n\n")
print(len(cues), "cues")
