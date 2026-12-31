#!/usr/bin/env python
"""Synthesise the film's small SFX kit -> sfx/*.wav (48 kHz mono, 24-bit). All subtle; levels are set in the mix.

  python sfx.py

yarn_pull   soft filtered friction swell (~0.9 s) for the gold-thread transition
needle_click muted wooden click          soft_tick  lab test tick
stamp       soft felt thud (rejection tag)  toast_click light UI click
lift_hit    soft low piano + sub hit (recap lines)   room_tone 30 s loopable quiet room
"""
import os
import numpy as np
import soundfile as sf

import compose as C
from compose import SR, butter, peq, smoothstep

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "sfx")
rng = np.random.default_rng(11)


def t_(dur):
    return np.arange(int(dur * SR)) / SR


def norm(x, peak_db=-6.0):
    return x / (np.max(np.abs(x)) + 1e-12) * 10 ** (peak_db / 20)


def resonator(x, f, tau):
    r = np.exp(-1 / (SR * tau))
    from scipy import signal
    return signal.lfilter([1 - r], [1, -2 * r * np.cos(2 * np.pi * f / SR), r * r], x)


def yarn_pull():
    t = t_(0.95); n = len(t)
    # stick-slip of fibre over fibre: noise grains at a wandering rate, through a band that rises with speed
    speed = smoothstep(t / 0.55) * (1 - smoothstep((t - 0.62) / 0.33))
    grains = np.abs(butter(rng.standard_normal(n), 140, "low", 2)) ** 1.5
    grains /= grains.max()
    base = rng.standard_normal(n)
    lo = butter(base, [350, 1300], "band", 2)
    hi = butter(base, [1300, 3200], "band", 2)
    x = (lo * (1 - 0.6 * speed) + hi * 0.5 * speed) * (0.35 + 0.65 * grains) * speed
    x += 0.25 * butter(rng.standard_normal(n), 220, "low", 2) * speed  # soft body of the pull
    x = butter(x, 3500, "low", 4)
    return norm(x, -9)


def needle_click():
    t = t_(0.18); n = len(t)
    exc = rng.standard_normal(n) * np.exp(-t / 0.0012)
    x = sum(a * resonator(exc, f, tau) for f, tau, a in ((1450, 0.010, 1.0), (2380, 0.006, 0.6), (3900, 0.004, 0.25), (640, 0.012, 0.25)))
    x = butter(x, 5000, "low", 2) + 0.15 * butter(exc, 3000, "low", 2)
    return norm(x, -8)


def soft_tick():
    t = t_(0.08); n = len(t)
    exc = rng.standard_normal(n) * np.exp(-t / 0.0006)
    x = resonator(exc, 2900, 0.004) + 0.4 * resonator(exc, 5200, 0.002)
    return norm(butter(x, 7000, "low", 2), -12)


def stamp():
    t = t_(0.45); n = len(t)
    f = 95 - 35 * smoothstep(t / 0.12)
    thud = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.07) * smoothstep(t / 0.004)
    felt = butter(rng.standard_normal(n), [120, 600], "band", 2) * np.exp(-t / 0.03)
    paper = butter(rng.standard_normal(n), [900, 2500], "band", 2) * np.exp(-t / 0.012) * 0.25
    x = thud + 0.9 * felt / (np.abs(felt).max() + 1e-9) + paper / (np.abs(paper).max() + 1e-9) * 0.2
    return norm(butter(x, 30, "high", 2), -6)


def toast_click():
    t = t_(0.12); n = len(t)
    def click(at, f, a):
        e = np.zeros(n); i = int(at * SR)
        e[i:] = rng.standard_normal(n - i) * np.exp(-(t[i:] - at) / 0.0008)
        return a * resonator(e, f, 0.003)
    x = click(0.0, 2200, 1.0) + click(0.032, 1800, 0.55)
    return norm(butter(x, 6000, "low", 2), -12)


def lift_hit():
    lo = 38  # D2: the tonic, under the D-major recap
    a, b = C.piano_note(lo, 0.5, 2.5, rng).astype(float), C.piano_note(lo + 12, 0.42, 2.5, rng)
    x = np.pad(a, (0, max(0, len(b) - len(a))))
    x[:len(b)] += 0.8 * b
    t = t_(len(x) / SR)
    x += 0.35 * np.sin(2 * np.pi * C.mtof(lo) * t) * np.exp(-t / 0.6) * smoothstep(t / 0.012) * np.max(np.abs(x))
    ir = C.make_ir(rng, 2.5)[0]
    from scipy import signal
    wet = signal.oaconvolve(x, ir)[:len(x) + int(1.5 * SR)]
    y = np.pad(x, (0, len(wet) - len(x))) + 0.25 * wet * np.sqrt(np.mean(x ** 2) / np.mean(wet ** 2))
    y[-int(0.3 * SR):] *= np.linspace(1, 0, int(0.3 * SR))
    return norm(butter(y, 30, "high", 2), -6)


def room_tone():
    n = int(30 * SR); xf = int(2 * SR)
    x = C.room_tone(n + xf, rng)
    # loopable: crossfade the extra tail into the head (equal power)
    a = np.sin(np.linspace(0, np.pi / 2, xf))
    y = x[:n].copy()
    y[:xf] = x[:xf] * a + x[n:n + xf] * np.cos(np.linspace(0, np.pi / 2, xf))
    return y / np.sqrt(np.mean(y ** 2)) * 10 ** (-50 / 20)  # RMS -50 dBFS


KIT = dict(yarn_pull=yarn_pull, needle_click=needle_click, soft_tick=soft_tick, stamp=stamp,
           toast_click=toast_click, lift_hit=lift_hit, room_tone=room_tone)

if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for name, fn in KIT.items():
        x = fn()
        sf.write(os.path.join(OUT, name + ".wav"), x.astype(np.float32), SR, subtype="PCM_24")
        rms = 20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-12)
        print(f"{name:13s} {len(x) / SR:5.2f} s  peak {20 * np.log10(np.max(np.abs(x))):6.1f} dBFS  rms {rms:6.1f} dBFS")
