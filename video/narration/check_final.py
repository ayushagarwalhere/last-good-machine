"""Whisper check of the final takes: match ratio vs the 'say' text, pitch range, wpm, tail silence.
  python narration/check_final.py [takes_dir]"""
import json, sys, re, difflib, glob, os
import numpy as np, soundfile as sf, librosa
from faster_whisper import WhisperModel
d = sys.argv[1] if len(sys.argv) > 1 else "narration/takes_final"
L = {l["id"]: l["say"] for l in json.load(open("narration_final.json"))["lines"]}
m = WhisperModel("small.en", device="cpu", compute_type="int8")
n = lambda s: re.sub(r"[^a-z0-9 ]", "", s.lower().replace("-", " ")).split()
for p in sorted(glob.glob(d + "/*.wav")):
    i = os.path.basename(p)[:-4]
    y, sr = sf.read(p); segs, _ = m.transcribe(librosa.resample(y.astype(np.float32), orig_sr=sr, target_sr=16000), word_timestamps=True)
    w = [x for s in segs for x in s.words]; heard = " ".join(x.word for x in w)
    r = difflib.SequenceMatcher(None, n(L[i]), n(heard)).ratio()
    f0, _, _ = librosa.pyin(librosa.resample(y.astype(float), orig_sr=sr, target_sr=16000), fmin=70, fmax=400, sr=16000); f0 = f0[~np.isnan(f0)]
    st = 12 * np.log2(np.percentile(f0, 95) / np.percentile(f0, 5)) if len(f0) else 0
    sp = w[-1].end - w[0].start if w else 1
    print(i, f"dur {len(y)/sr:.2f} match {r:.3f} range {st:.1f}st wpm {len(n(L[i]))/sp*60:.0f} tail {len(y)/sr - w[-1].end:.2f} |", heard.strip())
