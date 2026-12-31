#!/usr/bin/env python
"""Compose the film's music bed in code: felt piano + bowed double bass, D minor -> D major, ~76 bpm.

  python compose.py                      # music_cues.json -> music.wav
  python compose.py cues.json out.wav --seed 3
  python compose.py --init               # (re)write music_cues.json from ../sound_map.json

Cue file: {"duration": s, "sections": [{"t", "name", "energy" 1-5, "mode" minor|major, "notes"}],
           "silence": [[t0, t1]], "hits": [t]}
Every section starts on a downbeat at exactly its cue time: each section gets a whole number of beats and
its own tempo (flex of a few % around 76 bpm). Behaviour flags come from the notes text (or the default
section names): "bass enters", "bass only", "lift", "swell", "last note".
Everything is synthesised here (no samples), so nothing is owed to anyone.
"""
import argparse, json, os
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from scipy import signal
from scipy.ndimage import minimum_filter1d
import soundfile as sf
import pyloudnorm as pyln

SR = 48000
BPM = 76.0
TONIC = 62  # D4
SCALES = {"minor": [0, 2, 3, 5, 7, 8, 10], "major": [0, 2, 4, 5, 7, 9, 11]}
HERE = os.path.dirname(os.path.abspath(__file__))
FELT = 0.9  # felt mute shortens sustain


def mtof(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def deg2midi(deg, mode):
    o, i = divmod(int(deg), 7)
    return TONIC + 12 * o + SCALES[mode][i]


# ---------------------------------------------------------------- filters (RBJ biquads)
def _peq(f, db, q):
    A = 10 ** (db / 40); w = 2 * np.pi * f / SR; al = np.sin(w) / (2 * q)
    b = [1 + al * A, -2 * np.cos(w), 1 - al * A]; a = [1 + al / A, -2 * np.cos(w), 1 - al / A]
    return np.array(b) / a[0], np.array(a) / a[0]


def _shelf(f, db, high):
    A = 10 ** (db / 40); w = 2 * np.pi * f / SR; al = np.sin(w) / 2 * np.sqrt(2); c = np.cos(w); s = 2 * np.sqrt(A) * al
    if high:
        b = [A * ((A + 1) + (A - 1) * c + s), -2 * A * ((A - 1) + (A + 1) * c), A * ((A + 1) + (A - 1) * c - s)]
        a = [(A + 1) - (A - 1) * c + s, 2 * ((A - 1) - (A + 1) * c), (A + 1) - (A - 1) * c - s]
    else:
        b = [A * ((A + 1) - (A - 1) * c + s), 2 * A * ((A - 1) - (A + 1) * c), A * ((A + 1) - (A - 1) * c - s)]
        a = [(A + 1) + (A - 1) * c + s, -2 * ((A - 1) + (A + 1) * c), (A + 1) + (A - 1) * c - s]
    return np.array(b) / a[0], np.array(a) / a[0]


def peq(x, f, db, q=1.0):
    return signal.lfilter(*_peq(f, db, q), x, axis=-1)


def shelf(x, f, db, high=True):
    return signal.lfilter(*_shelf(f, db, high), x, axis=-1)


def butter(x, f, kind, order=2):
    return signal.sosfilt(signal.butter(order, f, kind, fs=SR, output="sos"), x, axis=-1)


def smoothstep(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


# ---------------------------------------------------------------- felt piano
def piano_note(midi, vel, dur, rng):
    """One felt-piano note (mono). Inharmonic stiff-string partials, two-stage decay per partial that
    shortens with frequency, string-pair beating, velocity-dependent felt-hammer brightness and contact
    time, hammer thump + key-bottom thock, damper release with a little felt noise."""
    vel = float(np.clip(vel, 0.05, 1.0))
    f0 = mtof(midi + (midi - 60) * 0.0008)  # light stretch tuning
    B = 10 ** (-4.4 + 0.024 * (midi - 21))  # inharmonicity (C4 ~3.4e-4, C6 ~1.3e-3)
    tau_a = FELT * 11.0 * np.exp(-0.032 * (midi - 21))  # aftersound time constant of the fundamental
    tau_p = tau_a / 3.5  # prompt sound
    tau_d = 0.07 + 0.0022 * max(0, 100 - midi) if midi < 90 else None  # no dampers above F#6
    fc = 380 + 2300 * vel ** 1.7  # felt hammer: softer = darker
    x0 = 0.118 + 0.008 * rng.standard_normal()  # strike point
    total = min(dur + (6 * tau_d if tau_d else 0), 6.9 * tau_a + 0.2, 11.0)
    n_tot = max(int(total * SR), 64)
    t = np.arange(n_tot) / SR
    out = np.zeros(n_tot)
    norm = 0.0
    for n in range(1, 48):
        fn = n * f0 * np.sqrt(1 + B * n * n)
        if fn > 10000:
            break
        a = n ** -0.55 / np.sqrt(1 + (fn / fc) ** 4) * (abs(np.sin(np.pi * n * x0)) + 0.04)
        if n == 1 and f0 < 140:
            a *= 0.4 + 0.6 * f0 / 140  # bass strings: weak fundamental
        norm += a
        if a < 2e-4:
            continue
        k = 1 + (max(fn - f0, 0) / 1300) ** 1.4  # upper partials die faster than the fundamental
        tp, ta = tau_p / k, tau_a / k
        Ln = min(n_tot, int(SR * ta * 8) + 64)
        tt = t[:Ln]
        env = 0.7 * np.exp(-tt / tp) + 0.3 * np.exp(-tt / ta)
        # hammer-string contact leaves extra upper-partial energy that dies in the first ~60 ms
        env *= 1 + 1.6 * vel * (1 - 1 / n) * np.exp(-tt / 0.05)
        b = rng.uniform(0.25, 0.7)
        dl = fn * rng.uniform(0.2, 1.3) / 1731  # unison detune 0.2-1.3 cents -> beating
        env *= np.sqrt(1 + b * b + 2 * b * np.cos(2 * np.pi * dl * tt + rng.uniform(0, 6.28))) / (1 + b)
        # felt contact: upper partials build up a bit later than the fundamental
        rise = (1.0 + 4.5 * (1 - vel)) * 1e-3 * (1 + 0.15 * min(n, 8))
        r = int(rise * SR)
        if r > 1:
            env[:r] *= 0.5 - 0.5 * np.cos(np.pi * np.arange(min(r, Ln)) / r)[:Ln]
        out[:Ln] += a * env * np.sin(2 * np.pi * fn * tt + rng.uniform(0, 6.28))
    out /= max(norm, 1e-6) * 0.5
    # hammer thump + key-bottom thock
    Lh = min(n_tot, int(0.08 * SR)); th = t[:Lh]
    thump = butter(rng.standard_normal(Lh) * np.exp(-th / 0.004), min(fc * 1.6, 5000), "low", 2)
    thock = butter(rng.standard_normal(Lh) * np.exp(-th / 0.016), [110, 480], "band", 2)
    out[:Lh] += (0.16 * (0.3 + vel) * thump + 0.24 * thock) * (0.6 if midi > 80 else 1.0)
    if tau_d and dur < total:
        i = int(dur * SR)
        out[i:] *= np.exp(-(t[i:] - dur) / tau_d)
        Ld = min(n_tot - i, int(0.05 * SR))
        if Ld > 8:
            out[i:i + Ld] += 0.006 * vel * butter(rng.standard_normal(Ld) * np.exp(-t[:Ld] / 0.012), 900, "low")
    fade = min(n_tot, int(0.02 * SR))
    out[-fade:] *= np.linspace(1, 0, fade)
    loud = vel ** 1.5 * (0.8 if midi < 40 else 1.0) * (1 + max(0, midi - 78) * 0.025)
    return (out * loud).astype(np.float32)


def sympathetic(x, gain=0.035):
    """Pedal-down undamped strings ringing in sympathy: high-Q resonators on the string fundamentals and
    first harmonics of the middle of the keyboard, driven by the piano bus."""
    y = np.zeros_like(x)
    for m in range(38, 75):
        for h, w in ((1, 1.0), (2, 0.5), (3, 0.3)):
            f = mtof(m) * h
            r = np.exp(-1 / (SR * 0.9 * FELT * 11 * np.exp(-0.032 * (m - 21)) / (1 + ((h - 1) * mtof(m) / 1300) ** 1.4)))
            y += w * signal.lfilter([1 - r], [1, -2 * r * np.cos(2 * np.pi * f / SR), r * r], x)
    return butter(y, 120, "high") * gain


def body_ir(rng):
    """Short soundboard/case colour: a few damped wooden modes."""
    n = int(0.12 * SR); t = np.arange(n) / SR
    ir = np.zeros(n); ir[0] = 1.0
    for f in rng.uniform(90, 1800, 14):
        ir += 0.02 * np.sin(2 * np.pi * f * t) * np.exp(-t / rng.uniform(0.01, 0.04))
    return ir


# ---------------------------------------------------------------- bowed double bass
def bass_note(midi, vel, dur, rng, swell=0.0):
    """Soft bowed double bass: slow attack, messa di voce, delayed vibrato, bow-pressure flutter,
    brightness following bow pressure, bow hair noise."""
    f0 = mtof(midi)
    att = rng.uniform(0.45, 0.8) + 0.3 * swell
    rel = 0.7
    n = int((dur + rel) * SR); t = np.arange(n) / SR
    env = smoothstep(t / att) * (1 + (0.12 + swell) * np.sin(np.pi * np.clip(t / dur, 0, 1)))
    env *= np.where(t > dur, np.cos(np.pi / 2 * np.clip((t - dur) / rel, 0, 1)) ** 2, 1.0)
    slow = butter(rng.standard_normal(n), 3.0, "low", 2); slow /= np.std(slow) + 1e-9
    env *= 1 + 0.05 * slow
    rate = 5.1 + 0.25 * rng.standard_normal() + 0.15 * butter(rng.standard_normal(n), 0.5, "low", 1) * 20
    depth = 8.0 * smoothstep((t - 0.5) / 1.0)
    drift = butter(rng.standard_normal(n), 0.8, "low", 2); drift = 2.0 * drift / (np.std(drift) + 1e-9)
    cents = depth * np.sin(2 * np.pi * np.cumsum(rate) / SR) + drift
    ph = 2 * np.pi * np.cumsum(f0 * 2 ** (cents / 1200)) / SR
    lo = np.zeros(n); hi = np.zeros(n); norm = 0
    fcb = 500 + 500 * min(vel, 1.0)
    for h in range(1, 60):
        fh = h * f0
        if fh > 2600:
            break
        a = (1 / h) * (abs(np.sin(np.pi * h * 0.12)) + 0.1) / (1 + (fh / fcb) ** 2)
        norm += a
        (lo if h <= 3 else hi)[:] += a * np.sin(h * ph + rng.uniform(0, 6.28))
    press = np.clip(env, 0, 1.3)
    sig = (lo + hi * (0.35 + 0.65 * press)) / norm * env
    noise = butter(rng.standard_normal(n), [220, 1400], "band", 2) * env * (0.6 + 0.4 * np.abs(slow))
    return ((sig + 0.035 * noise) * vel).astype(np.float32)


def bass_body(x):
    for f, db, q in ((98, 3, 1.4), (210, 1.5, 1.2), (440, 2.5, 1.6)):
        x = peq(x, f, db, q)
    return butter(butter(x, 2600, "low", 2), 32, "high", 2)


# ---------------------------------------------------------------- room + reverb
def room_tone(n, rng):
    """Quiet room: pink-brown noise, HVAC-ish low band, nothing tonal."""
    w = rng.standard_normal(n)
    X = np.fft.rfft(w); f = np.fft.rfftfreq(n, 1 / SR); f[0] = 1
    X *= 1 / f ** 0.65 / (1 + (f / 2500) ** 2) / np.sqrt(1 + (35 / f) ** 4)
    x = np.fft.irfft(X, n)
    x *= 1 + 0.08 * butter(rng.standard_normal(n), 0.2, "low", 1) * 30
    return x / (np.sqrt(np.mean(x ** 2)) + 1e-12)


def make_ir(rng, length=3.6):
    """Stereo hall-ish IR: early reflections + band-split noise tail, highs die faster."""
    n = int(length * SR); t = np.arange(n) / SR
    edges = [250, 1000, 3000, 6000]; rts = [2.7, 2.4, 1.9, 1.3, 0.8]
    ir = np.zeros((2, n))
    for ch in range(2):
        w = rng.standard_normal(n)
        bands = [butter(w, edges[0], "low", 4)] + [butter(w, [edges[i], edges[i + 1]], "band", 4) for i in range(3)] + [butter(w, edges[-1], "high", 4)]
        tail = sum(b * 10 ** (-3 * t / rt) for b, rt in zip(bands, rts))
        tail *= smoothstep((t - 0.02) / 0.06)
        er = np.zeros(n)
        for d in np.sort(rng.uniform(0.006, 0.075, 14)):
            er[int(d * SR)] += rng.choice([-1, 1]) * 0.9 * np.exp(-d / 0.04)
        er = butter(er, 4500, "low", 2)
        ir[ch] = er / (np.sqrt(np.sum(er ** 2)) + 1e-9) * 0.5 + tail / np.sqrt(np.sum(tail ** 2))
    return ir


# ---------------------------------------------------------------- the score
# 4-bar motif, (scale degree from the tonic, beat, beats). Each bar has alternates; a phrase picks one per bar
# and never reuses a whole combination, so the theme stays recognisable but no phrase is a copy.
MOTIF = [
    [[(4, 0, 1.5), (3, 1.5, .5), (2, 2, 2)], [(4, 0, 1), (3, 1, 1), (2, 2, 2)],
     [(4, .5, 1), (3, 1.5, .5), (2, 2, 2)], [(4, 0, 2), (3, 2, 1), (2, 3, 1)], [(4, 0, 1.5), (5, 1.5, .5), (2, 2, 2)]],
    [[(1, 0, 1), (2, 1, 1), (0, 2, 2)], [(1, 0, 1.5), (2, 1.5, .5), (0, 2, 2)],
     [(1, 0, .5), (2, .5, .5), (1, 1, 1), (0, 2, 2)], [(-1, 0, 1), (1, 1, 1), (0, 2, 2)], [(1, 0, 2), (-1, 2, 1), (0, 3, 1)]],
    [[(4, 0, 1.5), (5, 1.5, .5), (4, 2, 1), (3, 3, 1)], [(5, 0, 1.5), (6, 1.5, .5), (5, 2, 1), (4, 3, 1)],
     [(4, 0, 1), (5, 1, 1), (6, 2, 2)], [(7, 0, 2), (6, 2, 1), (4, 3, 1)], [(2, 0, 1), (4, 1, 1), (5, 2, 1.5), (4, 3.5, .5)]],
    [[(2, 0, 3), (1, 3, 1)], [(0, 0, 4)], [(2, 0, 2), (1, 2, 1), (0, 3, 1)], [(4, 0, 4)], [(1, 0, 2), (0, 2, 2)]],
]
OK_ROOTS = {"minor": [0, 2, 3, 4, 5, 6], "major": [0, 1, 2, 3, 4, 5]}
VOICE_NOBASS = [[0, 4, 9, 11], [0, 7, 9, 11], [0, 4, 8, 9], [0, 4, 9, 14]]
VOICE_BASS = [[4, 7, 9, 11], [7, 9, 11, 14], [4, 8, 9, 11], [7, 9, 13, 14]]
PATS = {
    1: [[(0, [0, 1])], [(0, [0]), (2, [1])]],
    2: [[(0, [0, 1, 2])], [(0, [0]), (1, [1, 2])], [(0, [0]), (2, [1, 2])], [(0, [0, 1]), (3, [2])]],
    3: [[(0, [0]), (1, [1]), (2, [2]), (3, [1])], [(0, [0]), (1.5, [1]), (2, [2]), (3, [1, 2])],
        [(0, [0, 1]), (1, [2]), (2.5, [1]), (3, [2])], [(0, [0]), (.5, [1]), (1, [2]), (2, [0]), (2.5, [2]), (3.5, [1])]],
    4: [[(i * .5, [s]) for i, s in enumerate(q)] for q in
        ([0, 1, 2, 3, 2, 1, 2, 1], [0, 2, 1, 3, 2, 3, 1, 2], [0, 1, 2, 3, 1, 2, 3, 2], [0, 2, 3, 1, 3, 2, 1, 2])],
}
PATS[5] = PATS[4]
LEVEL_DB = {1: -5.5, 2: -4.5, 3: -2.5, 4: -0.5, 5: 1.0}
VEL = {1: .32, 2: .38, 3: .44, 4: .52, 5: .58}
NAME_FLAGS = {"bisect": "bass_in", "scoreboard": "bass_only", "recap": "lift", "close": "swell", "endcard": "last"}
KEYWORDS = {"bass enters": "bass_in", "bass in": "bass_in", "bass only": "bass_only", "lift": "lift",
            "swell": "swell", "last note": "last"}


def sections(cues):
    secs = sorted(cues["sections"], key=lambda s: s["t"])
    for i, s in enumerate(secs):
        s["t1"] = secs[i + 1]["t"] if i + 1 < len(secs) else cues["duration"]
        s["energy"] = int(np.clip(s.get("energy", 2), 1, 5))
        s["mode"] = s.get("mode", "minor")
        notes = s.get("notes", "").lower()
        s["flags"] = {f for k, f in KEYWORDS.items() if k in notes}
        if s.get("name") in NAME_FLAGS:
            s["flags"].add(NAME_FLAGS[s["name"]])
    return secs


def grid(secs):
    beat = 60 / BPM
    bars = []
    for s in secs:
        nb = int(round((s["t1"] - s["t"]) / beat))
        if nb < 2:  # too short for a bar: a held fermata, nothing new starts
            continue
        bl = (s["t1"] - s["t"]) / nb
        sizes = [4] * (nb // 4)
        r = nb % 4
        if r:
            if r <= 2 and sizes:
                sizes[-1] += r
            else:
                sizes.append(r)
        t = s["t"]
        for j, b in enumerate(sizes):
            bars.append(dict(t=t, beats=b, bl=bl, sec=s, j=j, n=len(sizes)))
            t += b * bl
    return bars


def fit_bar(notes, beats):
    out = [(d, b, min(l, beats - b)) for d, b, l in notes if b < beats]
    if out and beats > 4:  # longer bar: hold the last note
        d, b, l = out[-1]; out[-1] = (d, b, beats - b)
    return out


def choose_root(deg, mode, prev, rng, pos):
    d = deg % 7
    cands = [r for r in OK_ROOTS[mode] if (d - r) % 7 in (0, 2, 4)]
    colour = [r for r in OK_ROOTS[mode] if (d - r) % 7 in (6, 1) and r != prev]
    if pos == 3 and 0 in cands and rng.random() < 0.55:
        return 0
    if pos == 0 and prev != 0 and 0 in cands and rng.random() < 0.4:
        return 0
    if colour and rng.random() < 0.22:
        return int(rng.choice(colour))
    pool = [r for r in cands if r != prev] or cands or [0]
    return int(rng.choice(pool))


def arrange(cues, rng):
    secs = sections(cues)
    bars = grid(secs)
    sil = [tuple(x) for x in cues.get("silence", [])]
    in_sil = lambda t: any(a - 0.05 <= t < b for a, b in sil)
    before_sil = lambda t: any(0 <= a - t < 0.6 for a, b in sil)
    bass_from = min([s["t"] for s in secs if "bass_in" in s["flags"]] or [1e9])
    piano, bass, subs = [], [], []
    used = set(); pos = 0; var = None; prev_root = 0; pat = None; prev_pat = None
    reg = 0; dbl = 0; prev_sec = None; cur_bass = None
    roots_at = []

    def P(t, m, v, d):
        if not in_sil(t):
            piano.append((t + rng.normal(0, 0.006), int(m), float(np.clip(v + rng.normal(0, 0.04), 0.08, 0.95)), d))

    for bar in bars:
        s = bar["sec"]; E = s["energy"]; mode = s["mode"]; f = s["flags"]
        bl = bar["bl"]; beats = bar["beats"]; t0 = bar["t"]; t_end = t0 + beats * bl
        if s is not prev_sec:
            if prev_sec is not None and (prev_sec["mode"] != mode or f & {"bass_only", "lift", "swell"}
                                         or "bass_only" in prev_sec["flags"]):
                pos = 0
            if cur_bass is not None and (f & {"last", "bass_only"} or "bass_only" in (prev_sec or {}).get("flags", ())):
                cur_bass = None
        prev_sec = s
        if pos == 0:  # new phrase: a motif combination never used before, new texture, new register
            for _ in range(60):
                c = tuple(int(rng.integers(len(MOTIF[k]))) for k in range(4))
                if c not in used:
                    break
            used.add(c); var = c
            prev_pat = pat
            opts = [i for i in range(len(PATS[E])) if i != prev_pat] or [0]
            pat = int(rng.choice(opts))
            reg = int(rng.choice([0, 0, 7])) if E >= 4 else int(rng.choice([0, 0, -7 if E <= 1 else 0]))
            dbl = int(rng.random() < (0.6 if E >= 4 else 0.0))
            vidx = int(rng.integers(4))
        mel = fit_bar(MOTIF[pos][var[pos]], beats)
        if E <= 1 and pos in (1, 3):  # sparse: half the bars keep only their first note
            mel = mel[:1]
        if "lift" in f:
            reg = 7; dbl = 1
        longest = max(mel, key=lambda n: n[2])[0] if mel else (prev_root + 4)
        root = choose_root(longest, mode, prev_root, rng, pos)
        if "last" in f:
            root = 0
        prev_root = root
        roots_at.append((t0, root, mode))
        v = VEL[E] + (0.05 + 0.02 * bar["j"] if "lift" in f else 0)
        thin = before_sil(t_end)
        bass_on = t0 >= bass_from - 1e-6

        if "last" in f:  # one last note, left to ring out
            if bar["j"] == 0:
                P(t0 + 0.25, deg2midi(7, mode), 0.52, cues["duration"] - t0)
            pos = (pos + 1) % 4
            continue

        if "bass_only" in f:  # the theme, alone, in the bass
            for d, b, l in mel:
                if l >= 0.75 or b == 0:
                    bass.append((t0 + b * bl, deg2midi(d - 14, mode), 3.0 + 0.3 * (l >= 2), max(l * bl, 0.9), 0.15))
            pos = (pos + 1) % 4
            continue

        if "swell" in f:  # held chord that grows, the theme's cadence on top
            vo = VOICE_BASS[vidx] if bass_on else VOICE_NOBASS[vidx]
            for hb in (0, 2):
                for k, o in enumerate(vo):
                    P(t0 + hb * bl + 0.03 * k, deg2midi(root - 14 + o, mode), 0.30 + 0.07 * bar["j"] + 0.03 * hb, (beats - hb) * bl + 0.3)
            for d, b, l in fit_bar(MOTIF[3][var[3]], beats):
                P(t0 + b * bl, deg2midi(d, mode), 0.36 + 0.06 * bar["j"], l * bl + 0.3)
            if bar["j"] == 0:
                bass.append((t0, deg2midi(root - 14, mode) if deg2midi(root - 14, mode) <= 45 else deg2midi(root - 21, mode),
                             0.7, s["t1"] - t0 + 0.2, 0.35))
                cur_bass = None
            pos = (pos + 1) % 4
            continue

        # melody
        for d, b, l in mel:
            vm = v + 0.08 + (0.04 if b == 0 else 0)
            if thin:
                vm -= 0.08
            m = deg2midi(d + reg, mode)
            if m > 81:  # keep the tune's fundamentals under ~900 Hz, out of the voice band
                m -= 12
            P(t0 + b * bl, m, vm, l * bl + 0.18)
            if dbl:
                P(t0 + b * bl + 0.012, m - 12, vm - 0.14, l * bl + 0.18)
            if E >= 3 and l >= 1.5 and rng.random() < 0.12:  # an occasional grace note
                P(t0 + b * bl - 0.07, deg2midi(d + reg - 1, mode), vm - 0.18, 0.1)
        # accompaniment (pedal changes on each bar)
        if True:  # accompaniment drops out in the last 1.2 s before a silence
            vo = (VOICE_BASS if bass_on else VOICE_NOBASS)[(vidx + pos) % 4 if E >= 3 else vidx]
            evs = PATS[E][pat]
            evs = evs + [(b + 4, vv) for b, vv in evs if b + 4 < beats]
            for b, vv in evs:
                if b >= beats or (b > 0 and rng.random() < 0.12) or (thin and b * bl > beats * bl - 1.2):
                    continue
                for k, i in enumerate(vv):
                    if E <= 2 and i >= 2 and E == 1:
                        continue
                    P(t0 + b * bl + 0.018 * k, deg2midi(root - 14 + vo[i], mode), v - (0.05 if E == 1 else 0.12), t_end - (t0 + b * bl) + 0.08)
        # bass
        if bass_on:
            bm = deg2midi(root - 14, mode)
            if bm > 45:
                bm -= 12
            if cur_bass is not None and bass[cur_bass][1] == bm and E <= 3:
                tb, mb, vb, db, sw = bass[cur_bass]; bass[cur_bass] = (tb, mb, vb, t_end - tb, sw)
            else:
                split = E >= 4 and beats >= 4 and rng.random() < 0.4
                bass.append((t0, bm, 0.42 + 0.06 * E, (2 if split else beats) * bl + 0.15, 0.0)); cur_bass = len(bass) - 1
                if split:
                    fifth = deg2midi(root - 14 + 4, mode)
                    bass.append((t0 + 2 * bl, fifth - 12 if fifth > 45 else fifth, 0.40 + 0.05 * E, (beats - 2) * bl + 0.15, 0.0))
                    cur_bass = len(bass) - 1
        else:
            cur_bass = None
        pos = (pos + 1) % 4

    # hits: a soft low octave on the piano + a little sub, at the chord of the moment
    for h in cues.get("hits", []):
        if in_sil(h):
            continue
        prior = [r for r in roots_at if r[0] <= h + 0.05]
        _, root, mode = prior[-1] if prior else (0, 0, "minor")
        s = [x for x in secs if x["t"] <= h + 0.05][-1]
        lo = deg2midi(root - 21, mode)
        while lo > 38:
            lo -= 12
        if "bass_only" not in s["flags"]:
            P(h, lo, 0.42, 2.5); P(h + 0.01, lo + 12, 0.36, 2.5)
        subs.append((h, mtof(lo if mtof(lo) >= 36 else lo + 12), 0.10))
    return secs, sil, piano, bass, subs


def gain_curve(secs, sil, D):
    """Section levels (smoothed over ~1.2 s), lift and swell ramps, and the planned silences."""
    cr = 100; n = int(D * cr) + 1; t = np.arange(n) / cr
    g = np.zeros(n)
    for s in secs:
        g[(t >= s["t"]) & (t < s["t1"])] = LEVEL_DB[s["energy"]] + (1.5 if "last" in s["flags"] else 0)
    k = np.hanning(120); g = np.convolve(np.pad(g, 60, mode="edge"), k / k.sum(), "same")[60:-60][:n]
    for s in secs:
        m = (t >= s["t"]) & (t < s["t1"]); x = (t[m] - s["t"]) / max(s["t1"] - s["t"], 1e-3)
        if "lift" in s["flags"]:
            g[m] += 3.5 * smoothstep(x * 1.5)
        if "swell" in s["flags"]:
            g[m] += 5.0 * smoothstep(x)
    for a, b in sil:
        dip = np.interp(t, [a - 0.35, a, b - 0.02, b], [0, -60, -60, 0], left=0, right=0)
        g = g + dip
    return np.interp(np.arange(int(D * SR)) / SR, t, g)


def _note(a):
    m, v, d, sd = a
    return piano_note(m, v, d, np.random.default_rng(sd))


def pan_gain(midi):
    p = np.clip((midi - 60) / 48, -0.5, 0.5)
    a = (p + 1) * np.pi / 4
    return np.cos(a), np.sin(a)


def render(cues, seed=7, out=None, verbose=True):
    rng = np.random.default_rng(seed)
    D = float(cues["duration"]); N = int(D * SR)
    secs, sil, piano, bass, subs = arrange(cues, rng)
    if verbose:
        print(f"{len(piano)} piano notes, {len(bass)} bass notes, {len(subs)} hits")
    pl = np.zeros((2, N + SR * 12))
    mono = np.zeros(N + SR * 12)
    seeds = rng.integers(0, 2 ** 31, len(piano))
    with ProcessPoolExecutor(3) as ex:  # memory-bound on this laptop; more workers ran out of RAM
        notes = list(ex.map(_note, [(m, v, d, int(sd)) for (t, m, v, d), sd in zip(piano, seeds)], chunksize=8))
    for (t, m, v, d), x in zip(piano, notes):
        i = max(0, int(t * SR))
        gl, gr = pan_gain(m)
        pl[0, i:i + len(x)] += gl * x; pl[1, i:i + len(x)] += gr * x; mono[i:i + len(x)] += x
    body = body_ir(rng)
    pl = signal.oaconvolve(pl, body[None, :], axes=1)[:, :pl.shape[1]]
    sym = sympathetic(mono[:N + SR * 4])
    pl[0, :len(sym)] += sym
    pl[1, 336:len(sym) + 336] += 0.9 * sym  # 7 ms later on the right: decorrelated halo
    bb = np.zeros(N + SR * 12)
    for t, m, v, d, sw in bass:
        x = bass_note(m, v, d, rng, sw); i = int(t * SR); bb[i:i + len(x)] += x
    bb = bass_body(bb) * 0.55
    sub = np.zeros(N + SR * 12)
    for t, f, a in subs:
        n = int(2.0 * SR); tt = np.arange(n) / SR; i = int(t * SR)
        sub[i:i + n] += a * np.sin(2 * np.pi * f * tt) * np.exp(-tt / 0.55) * smoothstep(tt / 0.015)
    dry = pl + 0.5 * bb[None, :] + sub[None, :]
    ir = make_ir(rng)
    send = 0.55 * (pl[0] + pl[1]) + 0.4 * bb
    wet = np.stack([signal.oaconvolve(send, ir[c])[:dry.shape[1]] for c in range(2)])
    mix = dry + 0.32 * wet * np.sqrt(np.mean(dry ** 2) / (np.mean(wet ** 2) + 1e-12))
    mix = mix[:, :N]
    mix *= 10 ** (gain_curve(secs, sil, D) / 20)[None, :]
    # master EQ: no rumble, a little less mud, a gentle pocket for the voice, soft top
    mix = butter(mix, 32, "high", 2)
    mix = peq(mix, 170, -3.0, 0.8)
    mix = peq(mix, 2000, -4.5, 0.6)  # broad 1-4 kHz pocket for the narrator
    mix = shelf(mix, 7500, -2.0, high=True)
    mix = butter(mix, 15000, "low", 2)
    meter = pyln.Meter(SR)
    mix *= 10 ** ((-20.0 - meter.integrated_loudness(mix.T)) / 20)
    mix = limit(mix, -3.4)
    room = room_tone(N, rng) * 10 ** (-63 / 20)
    mix = mix + np.stack([room, np.roll(room, 9137)])
    mix *= np.minimum(1, np.arange(N) / (0.05 * SR))[None, :]
    mix[:, -int(0.6 * SR):] *= np.linspace(1, 0, int(0.6 * SR)) ** 2
    lufs = meter.integrated_loudness(mix.T)
    mix *= 10 ** ((-20.0 - lufs) / 20)
    tp = true_peak(mix)
    if tp > -3.0:
        mix *= 10 ** ((-3.05 - tp) / 20)
    if out:
        sf.write(out, mix.T.astype(np.float32), SR, subtype="PCM_24")
    if verbose:
        print(f"integrated {meter.integrated_loudness(mix.T):.1f} LUFS, true peak {true_peak(mix):.2f} dBTP")
    return mix


def true_peak(x):
    up = signal.resample_poly(x, 4, 1, axis=-1)
    return 20 * np.log10(np.max(np.abs(up)) + 1e-12)


def limit(x, ceil_db, look=0.005, rel=0.15):
    """Look-ahead peak limiter (stereo-linked)."""
    c = 10 ** (ceil_db / 20)
    pk = np.max(np.abs(x), axis=0)
    need = np.minimum(1, c / (pk + 1e-12))
    L = int(look * SR)
    g = minimum_filter1d(need, 2 * L + 1)
    a = np.exp(-1 / (rel * SR))
    # attack instantly, release smoothly
    sm = signal.lfilter([1 - a], [1, -a], g - 1) + 1
    g = np.minimum(g, sm)
    g = np.convolve(g, np.hanning(L) / np.hanning(L).sum(), "same")
    return x * np.minimum(g, 1)[None, :]


def init_cues(path):
    sm = json.load(open(os.path.join(HERE, "..", "sound_map.json")))
    notes = {"moment": "solo piano, sparse, no riser", "turn": "the drop: minor, fuller", "bisect": "bass enters",
             "refusal": "thins toward the silence", "silence": "room tone only", "darn": "turns major",
             "scoreboard": "bass only", "recap": "lift", "close": "swell", "endcard": "last note"}
    darn = next(b["t"] for b in sm["beats"] if b["name"] == "darn")
    cues = {"duration": sm["duration"],
            "sections": [{"t": b["t"], "name": b["name"], "energy": min(4, b["energy"]),
                          "mode": "major" if b["t"] >= darn else "minor", "notes": notes.get(b["name"], "")}
                         for b in sm["beats"]],
            "silence": [[darn - 0.65, darn]],
            "hits": sorted(sm["hits"].values())}
    json.dump(cues, open(path, "w"), indent=1)
    print("wrote", path)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cues", nargs="?", default=os.path.join(HERE, "music_cues.json"))
    ap.add_argument("out", nargs="?", default=os.path.join(HERE, "music.wav"))
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--init", action="store_true")
    a = ap.parse_args()
    if a.init:
        init_cues(a.cues)
    else:
        render(json.load(open(a.cues)), a.seed, a.out)
