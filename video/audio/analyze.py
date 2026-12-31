#!/usr/bin/env python
"""Judge the audio by analysis (never by a player).

  python analyze.py piano            -> analysis/piano_attack.png, piano_partials.png + decay table
  python analyze.py mix [music.wav]  -> levels, analysis/spectrum.png, energy.png, similarity report
"""
import json, os, sys
import numpy as np
import soundfile as sf
import pyloudnorm as pyln
from scipy import signal

import compose as C
from plot import plot

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "analysis")
os.makedirs(OUT, exist_ok=True)
SR = C.SR


def db(x):
    return 20 * np.log10(np.abs(x) + 1e-9)


def piano():
    rng = np.random.default_rng(1)
    att, part = [], []
    for m in (36, 60, 84):
        for v in (0.35, 0.75):
            x = C.piano_note(m, v, 4.0, rng).astype(float)
            x = x / (np.max(np.abs(x)) + 1e-12)
            e = np.sqrt(signal.lfilter(np.ones(96) / 96, 1, x ** 2))
            n = int(0.3 * SR)
            att.append((np.arange(n) / SR * 1000, db(e[:n]), f"midi {m} vel {v}"))
            # partial tracks
            f0 = C.mtof(m + (m - 60) * 0.0008); B = 10 ** (-4.0 + 0.026 * (m - 21))
            f, t, Z = signal.stft(x, SR, nperseg=8192, noverlap=8192 - 480)
            A = np.abs(Z)
            rows = []
            for k in range(1, 9):
                fk = k * f0 * np.sqrt(1 + B * k * k)
                if fk > 9000:
                    break
                band = (f > fk * 0.985) & (f < fk * 1.015)
                if not band.any():
                    continue
                trk = db(A[band].max(axis=0))
                trk -= trk.max()
                i1 = (t > 0.15) & (t < 0.6); i2 = (t > 1.5) & (t < 3.2)
                r1 = -np.polyfit(t[i1], trk[i1], 1)[0]; r2 = -np.polyfit(t[i2], trk[i2], 1)[0]
                fpk = f[band][np.argmax(A[band][:, 5])]
                rows.append((k, fk, fpk / (k * f0), r1, r2))
                if v == 0.75 and m == 60:
                    part.append((t, trk, f"n={k} {fk:.0f} Hz"))
            # spectral centroid early vs late
            sp = lambda a, b: np.sum(f[:, None] * A[:, (t > a) & (t < b)]) / np.sum(A[:, (t > a) & (t < b)])
            print(f"midi {m} vel {v}: centroid 0-0.1s {sp(0, .1):.0f} Hz, 1-2s {sp(1, 2):.0f} Hz")
            for k, fk, ratio, r1, r2 in rows:
                print(f"   n={k} {fk:7.1f} Hz  f/(n f0)={ratio:.4f}  decay prompt {r1:5.1f} dB/s  after {r2:5.1f} dB/s")
    plot(os.path.join(OUT, "piano_attack.png"), att, (0, 300), (-40, 0), title="Piano attack envelope (2 ms RMS)",
         xlabel="ms", ylabel="dB")
    plot(os.path.join(OUT, "piano_partials.png"), part, (0, 4), (-80, 0), title="Partial decays, midi 60 vel 0.75",
         xlabel="s", ylabel="dB")


def mix(path):
    x, sr = sf.read(path); assert sr == SR
    D = len(x) / SR
    cues = json.load(open(os.path.join(HERE, "music_cues.json")))
    meter = pyln.Meter(SR)
    lufs = meter.integrated_loudness(x)
    tp = C.true_peak(x.T)
    print(f"duration {D:.2f} s, integrated {lufs:.2f} LUFS, true peak {tp:.2f} dBTP, sample peak {db(np.max(np.abs(x))):.2f} dBFS")
    # spectrum
    f, P = signal.welch(x.mean(axis=1), SR, nperseg=16384)
    Pd = 10 * np.log10(P + 1e-20); Pd -= Pd.max()
    band = lambda a, b: 10 * np.log10(np.sum(P[(f >= a) & (f < b)]) + 1e-20)
    tot = 10 * np.log10(np.sum(P))
    for a, b in ((20, 80), (80, 200), (200, 500), (500, 1000), (1000, 4000), (4000, 8000), (8000, 20000)):
        print(f"  band {a:5d}-{b:5d} Hz: {band(a, b) - tot:6.1f} dB of total")
    plot(os.path.join(OUT, "spectrum.png"), [(f[1:], Pd[1:], "long-term spectrum (mono)")], (20, 20000), (-100, 0),
         logx=True, vlines=[(200, "200"), (1000, "1k"), (4000, "4k")], shade=[(1000, 4000)],
         title="Music bed: average spectrum (shaded = voice band)", xlabel="Hz", ylabel="dB")
    # short-term loudness, 3 s windows
    hop = 0.25; ts, st, mom = [], [], []
    for i in range(0, int((D - 3) / hop)):
        seg = x[int(i * hop * SR):int((i * hop + 3) * SR)]
        ts.append(i * hop + 1.5); st.append(meter.integrated_loudness(seg) if np.max(np.abs(seg)) > 1e-5 else -70)
    ms = int(0.4 * SR)
    mt = np.arange(0, len(x) - ms, int(0.1 * SR))
    mom = [10 * np.log10(np.mean(x[i:i + ms] ** 2) + 1e-12) - 3 for i in mt]
    secs = sorted(cues["sections"], key=lambda s: s["t"])
    tgt_t, tgt = [], []
    for i, s in enumerate(secs):
        t1 = secs[i + 1]["t"] if i + 1 < len(secs) else D
        tgt_t += [s["t"], t1 - 1e-3]; tgt += [-34 + 4 * s["energy"]] * 2
    st = np.array(st)
    plot(os.path.join(OUT, "energy.png"),
         [(np.array(ts), st, "short-term loudness (3 s)"), (mt / SR + 0.2, np.array(mom), "RMS 400 ms (dBFS-3)"),
          (np.array(tgt_t), np.array(tgt), "sound-map energy (scaled)")],
         (0, D), (-70, -10), vlines=[(s["t"], s["name"]) for s in secs] + [(h, "*") for h in cues.get("hits", [])],
         shade=[tuple(a) for a in cues.get("silence", [])], title="Energy over time vs cue map",
         xlabel="s", ylabel="LUFS", size=(2000, 650))
    # empty stretches outside planned silences
    sil = cues.get("silence", [])
    quiet = [(t, v) for t, v in zip(mt / SR, mom) if v < -50 and not any(a - 0.5 <= t <= b for a, b in sil)]
    print(f"  400 ms windows below -50 dBFS outside planned silences: {len(quiet)}"
          + (f" (first at {quiet[0][0]:.1f} s)" if quiet else ""))
    for a, b in sil:
        m = (mt / SR >= a + 0.1) & (mt / SR <= b - 0.45)
        print(f"  silence {a}-{b}: RMS {np.max(np.array(mom)[m]) if m.any() else float('nan'):.1f} dBFS (max)")
    # repetition check: 2-bar windows of chroma (a loop scores ~0.99), flag near-identical pairs far apart
    import librosa
    y = x.mean(axis=1)[::2]
    M = librosa.feature.chroma_stft(y=y, sr=SR // 2, n_fft=4096, hop_length=1200)
    w = int(6.3 * (SR // 2) / 1200)
    segs = [M[:, i:i + w].ravel() for i in range(0, M.shape[1] - w, w // 2)]
    S = np.corrcoef(np.array(segs))
    pairs = [(S[i, j], i, j) for i in range(len(segs)) for j in range(i + 3, len(segs))]
    pairs.sort(reverse=True)
    print("  most similar 6.3 s windows (corr, t1, t2):", [(round(c, 3), i * w / 2 * 1200 / (SR // 2), j * w / 2 * 1200 / (SR // 2)) for c, i, j in pairs[:4]])


if __name__ == "__main__":
    if sys.argv[1] == "piano":
        piano()
    else:
        mix(sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "music.wav"))
