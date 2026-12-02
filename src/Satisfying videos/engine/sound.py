"""Sound for the Satisfying videos: every bounce, pop and click in a scene calls Mixer.add() with
the exact simulation time it happened at, so the audio lines up with the picture to the sample.

All sounds are synthesised here (no recordings, no music library, nothing that Content ID can
claim). Notes come from a pentatonic scale, so any number of overlapping bounces sounds musical.
"""
import math
from collections import deque

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, oaconvolve, sosfilt

SR = 48000

# Soothing master (Rahul, 2 Dec 2026: "reduce volume a bit so that this feels soothing"):
# about 4 dB quieter than before, gentler limiting, and the sharp top end of clicks/pops softened.
MASTER_PEAK = 0.40      # was 0.62
SATURATION = 1.1        # was 1.3 (less squashing = softer, more natural hits)
TREBLE_SOFTEN = 0.45    # share of the signal low-passed at 6 kHz (0 = untouched)
KEYS = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4, "F": 5, "F#": 6, "Gb": 6, "G": 7, "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11}
PENTA = [0, 2, 4, 7, 9]
C3 = 130.8128


def note(key, idx):
    """Frequency of scale step idx (0 = the key's root around C3; 5 steps per octave)."""
    o, d = divmod(int(idx), len(PENTA))
    semis = KEYS.get(key, 0) + PENTA[d] + 12 * o
    return C3 * 2 ** (semis / 12)


def _t(dur):
    return np.arange(int(dur * SR)) / SR


def _attack(y, ms=2.0):
    a = max(1, int(ms * SR / 1000))
    y[:a] *= np.linspace(0, 1, a)
    return y


def _partials(f, spec, dur, base_tau):
    t = _t(dur)
    y = np.zeros_like(t)
    for ratio, amp, tau_k in spec:
        fr = f * ratio
        if fr > SR * 0.45:
            continue
        y += amp * np.sin(2 * math.pi * fr * t) * np.exp(-t / (base_tau * tau_k))
    return y


def marimba(f):
    tau = 0.16 * (330 / f) ** 0.4
    y = _partials(f, [(1, 1.0, 1.0), (3.93, 0.22, 0.18), (9.2, 0.05, 0.06)], min(1.4, tau * 7), tau)
    return _attack(y, 1.5)


def bell(f):
    y = _partials(f, [(1, 1.0, 1.0), (2.0, 0.42, 0.7), (2.76, 0.3, 0.45), (5.4, 0.12, 0.25), (8.93, 0.05, 0.12)], 2.6, 1.1)
    return _attack(y, 3)


def pluck(f):
    y = _partials(f, [(n, 1 / n, 1 / (1 + 0.6 * n)) for n in range(1, 8)], 0.9, 0.28)
    return _attack(y, 1)


def glass(f):
    y = _partials(f * 2, [(1, 1.0, 1.0), (2.32, 0.35, 0.5), (4.25, 0.1, 0.3)], 1.4, 0.45)
    return _attack(y, 1)


_noise = np.random.default_rng(7).standard_normal(SR * 2)


def pop(f):
    t = _t(0.13)
    sweep = f * (1 + 1.8 * np.exp(-t / 0.012))
    phase = 2 * math.pi * np.cumsum(sweep) / SR
    y = np.sin(phase) * np.exp(-t / 0.032)
    n = int(0.006 * SR)
    click = np.diff(_noise[:n + 1]) * np.linspace(1, 0, n) * 0.25
    y[:n] += click
    return _attack(y, 0.4)


def tick(f):
    t = _t(0.035)
    y = np.sin(2 * math.pi * f * t) * np.exp(-t / 0.005)
    n = int(0.003 * SR)
    y[:n] += np.diff(_noise[100:100 + n + 1]) * 0.3
    return y


def thud(f):
    t = _t(0.25)
    fr = f * (1 + 0.6 * np.exp(-t / 0.02))
    y = np.sin(2 * math.pi * np.cumsum(fr) / SR) * np.exp(-t / 0.08)
    return _attack(y, 1)


def whoosh(_f):
    t = _t(1.0)
    n = _noise[:len(t)].copy()
    k = np.ones(40) / 40  # a soft low-pass
    n = np.convolve(n, k, mode="same")
    env = np.sin(math.pi * t / t[-1]) ** 2
    return n * env * 0.9


INSTRUMENTS = {"marimba": marimba, "bell": bell, "pluck": pluck, "glass": glass, "pop": pop, "tick": tick, "thud": thud, "whoosh": whoosh}
LOUDNESS = {"marimba": 0.55, "bell": 0.42, "pluck": 0.5, "glass": 0.32, "pop": 0.6, "tick": 0.35, "thud": 0.8, "whoosh": 0.22}


class Mixer:
    """Collects timed sound events into a stereo buffer. Busy moments are thinned out (at most
    `max_per_100ms` sounds start in any 100 ms, and each gets quieter the more there are), so a
    scene with hundreds of collisions stays pleasant instead of turning into noise."""

    def __init__(self, seconds, max_per_100ms=22):
        self.buf = np.zeros((int((seconds + 4) * SR), 2), np.float32)
        self.cache = {}
        self.recent = deque()
        self.max = max_per_100ms
        self.count = 0
        self.dropped = 0

    def _sample(self, kind, f):
        key = (kind, round(float(f), 1))
        s = self.cache.get(key)
        if s is None:
            s = (INSTRUMENTS[kind](float(f)) * LOUDNESS[kind]).astype(np.float32)
            self.cache[key] = s
        return s

    def add(self, t, kind, f=440.0, gain=1.0, pan=0.0, limit=True):
        if kind not in INSTRUMENTS or t < 0:
            return
        if limit:
            while self.recent and self.recent[0] < t - 0.1:
                self.recent.popleft()
            n = len(self.recent)
            if n >= self.max:
                self.dropped += 1
                return
            self.recent.append(t)
            gain = gain / math.sqrt(1 + n / 6)
        s = self._sample(kind, f)
        i = int(t * SR)
        if i >= len(self.buf):
            return
        seg = s[: len(self.buf) - i]
        th = (max(-1.0, min(1.0, pan)) + 1) * math.pi / 4
        self.buf[i:i + len(seg), 0] += seg * (gain * math.cos(th))
        self.buf[i:i + len(seg), 1] += seg * (gain * math.sin(th))
        self.count += 1

    def finish(self, path, seconds, reverb=0.22, segments=None):
        y = self.buf[: int(seconds * SR)].astype(np.float64)
        if segments:
            y = level_segments(y, segments)
        if reverb > 0 and len(y) > SR:
            rng = np.random.default_rng(11)
            n = int(1.7 * SR)
            t = np.arange(n) / SR
            wet = np.zeros_like(y)
            for c in range(2):
                ir = rng.standard_normal(n) * np.exp(-t / 0.42)
                ir[: int(0.012 * SR)] = 0  # a short pre-delay keeps the hits crisp
                ir /= math.sqrt(np.sum(ir ** 2))
                wet[:, c] = oaconvolve(y[:, c], ir)[: len(y)]
            y = y + reverb * wet
        if TREBLE_SOFTEN > 0 and len(y) > SR:
            sos = butter(2, 6000, "lowpass", fs=SR, output="sos")
            y = (1 - TREBLE_SOFTEN) * y + TREBLE_SOFTEN * sosfilt(sos, y, axis=0)
        peak = np.percentile(np.abs(y), 99.95) if len(y) else 0
        if peak > 1e-6:
            y = y * (MASTER_PEAK / peak)
        y = np.tanh(y * SATURATION) / math.tanh(SATURATION) * 0.92
        # fade the very end
        f = min(len(y), int(0.5 * SR))
        if f:
            y[-f:] *= np.linspace(1, 0, f)[:, None]
        wavfile.write(path, SR, (y * 32767).astype(np.int16))


def level_segments(y, segments, target_db=-20.0, max_change_db=9.0, ramp=0.4):
    """Brings every scene to about the same loudness (RMS of its louder half), so a quiet bubble
    scene and a ringing bell scene sit at the same level. Gains change with a short ramp."""
    gains = np.ones(len(y))
    for a, b in segments:
        i, j = int(a * SR), min(len(y), int(b * SR))
        if j - i < SR:
            continue
        w = y[i:j].mean(1)
        blk = SR // 10
        n = (len(w) // blk) * blk
        if not n:
            continue
        rms = np.sqrt((w[:n].reshape(-1, blk) ** 2).mean(1))
        loud = np.sort(rms)[len(rms) // 2:]
        level = np.sqrt((loud ** 2).mean()) if len(loud) else 0
        if level < 1e-6:
            continue
        db = max(-max_change_db, min(max_change_db, target_db - 20 * math.log10(level)))
        gains[i:j] = 10 ** (db / 20)
    r = int(ramp * SR)
    g = np.pad(gains, (r // 2, r - r // 2), mode="edge")
    c = np.cumsum(g)
    gains = (c[r:] - c[:-r])[: len(y)] / r  # moving average = a smooth ramp between scenes
    return y * gains[:, None]
