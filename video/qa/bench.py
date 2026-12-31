"""Benchmark numbers for final.mp4, measured the way the winner films were: cuts (scene score > 0.25) per minute by
quarter, longest stretch with no visual change (freezedetect -60 dB, 1.5 s), voice wpm.  python qa/bench.py final.mp4"""
import json, re, subprocess, sys
f = sys.argv[1]
dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f], capture_output=True, text=True).stdout)
out = subprocess.run(["ffmpeg", "-hide_banner", "-i", f, "-vf", "scale=480:-1,select='gt(scene,0.25)',showinfo", "-an", "-f", "null", "-"], capture_output=True, text=True).stderr
cuts = [float(x) for x in re.findall(r"pts_time:([\d.]+)", out)]
q = [sum(1 for c in cuts if dur * i / 4 <= c < dur * (i + 1) / 4) / (dur / 4 / 60) for i in range(4)]
fr = subprocess.run(["ffmpeg", "-hide_banner", "-i", f, "-vf", "scale=480:-1,freezedetect=n=-60dB:d=1.5", "-an", "-f", "null", "-"], capture_output=True, text=True).stderr
fd = [float(x) for x in re.findall(r"freeze_duration: ([\d.]+)", fr)]
tl = json.load(open("narration/timeline.json")); words = sum(len(l["text"].split()) for l in json.load(open("narration.json"))["lines"])
spoken = sum(c["end"] - c["start"] for c in tl["chunks"] if c["id"] != "REFUSAL")
print(f"duration {dur:.1f}s; cuts {len(cuts)} (avg shot {dur / max(1, len(cuts) + 1):.1f}s); cuts/min by quarter {[round(x, 1) for x in q]}")
print(f"frozen stretches >=1.5s: {len(fd)}, longest {max(fd) if fd else 0:.1f}s at {re.findall(r'freeze_start: ([\d.]+)', fr)[:6]}")
print(f"voice: {words} words, {spoken:.0f}s of speech -> {words / spoken * 60:.0f} wpm while speaking; {words / dur * 60:.0f} wpm over the film")
