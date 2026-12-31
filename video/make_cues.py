"""Music cues from the voice timeline: python make_cues.py  -> audio/music_cues.json (then audio/compose.py)."""
import json
tl = json.load(open("narration/timeline.json"))
S = {s["id"]: s for s in tl["scenes"]}
plan = [("B01", "moment", 1, "minor", "solo piano, sparse, no riser"), ("B02", "pain", 1, "minor", ""), ("B03", "rewind", 2, "minor", ""),
        ("B04", "turn", 3, "minor", "the drop: minor, fuller"), ("B05", "bisect", 3, "minor", "bass enters"), ("B06", "refusal", 3, "minor", "thins toward the silence"),
        ("B07", "darn", 4, "major", "turns major"), ("B08", "blocked", 3, "major", ""), ("B08b", "memory", 3, "major", ""),
        ("B09", "scoreboard", 2, "minor", "bass only"), ("B10", "misses", 2, "minor", ""), ("B11", "baselines", 3, "major", ""),
        ("B12", "hood", 3, "major", ""), ("B13", "box", 3, "major", ""), ("B14", "attack", 3, "major", ""),
        ("B15", "recap", 4, "major", "lift"), ("B16", "close", 3, "major", "swell"), ("End", "end", 1, "major", "last note")]
said_no_end = [c for c in tl["chunks"] if c["id"] == "B06_2"][0]["end"]
cues = {"duration": tl["duration"],
        "sections": [{"t": round(S[b]["start"], 3), "name": n, "energy": e, "mode": m, "notes": no} for b, n, e, m, no in plan],
        "silence": [[round(said_no_end + 0.1, 3), round(S["B07"]["start"], 3)]],
        "hits": []}
json.dump(cues, open("audio/music_cues.json", "w"), indent=1)
print("sections", len(cues["sections"]), "silence", cues["silence"], "duration", cues["duration"])
