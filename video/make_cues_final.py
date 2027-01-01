"""Music cues for the final film from narration/final/timeline.json -> audio/music_cues_final.json
  python make_cues_final.py && python audio/compose.py audio/music_cues_final.json audio/music_final.wav"""
import json
tl = json.load(open("narration/final/timeline.json")); S = {s["id"]: s for s in tl["scenes"]}
plan = [("S1", "moment", 1, "minor", "solo piano, sparse, no riser"), ("S2", "pain", 2, "minor", ""),
        ("S3", "bisect", 3, "minor", "bass enters"), ("S4", "hold", 2, "minor", ""), ("S5", "owner", 3, "minor", ""),
        ("S6", "refusal", 3, "minor", ""), ("S7", "darn", 4, "major", "turns major"), ("S8", "blocked", 3, "major", ""),
        ("S9", "scoreboard", 4, "major", "lift"), ("S10", "end", 2, "major", "swell, last note")]
cues = {"duration": tl["duration"], "sections": [{"t": round(S[b]["start"], 3), "name": n, "energy": e, "mode": m, "notes": no} for b, n, e, m, no in plan],
        "silence": [], "hits": []}
json.dump(cues, open("audio/music_cues_final.json", "w"), indent=1)
print(len(cues["sections"]), "sections,", tl["duration"], "s")
