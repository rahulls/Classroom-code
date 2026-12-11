"""Original sound for the cubic sweep: a soft electronic background that builds up, and one hit at each crossing.

Everything is synthesised here (sine waves and decays), so there is no copyrighted or recognisable music.
The hit times come from cubic_sweep.EVENTS, so each sound lands on the frame where the point reaches the axis.
"""

import wave

import numpy as np

import importlib
import os

_scene = importlib.import_module(os.environ.get("CUBIC_MODULE", "cubic_sweep"))
EVENTS, TOTAL = _scene.EVENTS, _scene.TOTAL

SR = 44100


def _env_exp(t, rate):
    return np.exp(-t * rate)


def _hit(length_s, t_local):
    """One impact: a low thump with a bright glassy chime layered over it, quick decay, no echo."""
    t = t_local
    # thump: a sine that falls from 90 Hz to 45 Hz
    freq = 45 + 45 * _env_exp(t, 14)
    phase = 2 * np.pi * np.cumsum(freq) / SR
    thump = np.sin(phase) * _env_exp(t, 9) * 0.75
    # chime: three partials, gone in about a second
    chime = (
        np.sin(2 * np.pi * 1568 * t) * 0.55
        + np.sin(2 * np.pi * 2349 * t) * 0.30
        + np.sin(2 * np.pi * 3136 * t) * 0.15
    ) * _env_exp(t, 6.5)
    out = thump + 0.45 * chime
    out[t > length_s] = 0
    return out


def build_mix(path):
    n = int((TOTAL + 0.5) * SR)
    t = np.arange(n) / SR
    mix = np.zeros(n)

    # background: a soft pulse that is always there, a sustained pad that joins at 6 s, and a high arpeggio at 14 s
    pulse_notes = [220.0, 261.63, 329.63, 440.0]  # A3 C4 E4 A4
    step = 0.25
    for k in range(int(TOTAL / step) + 1):
        t0 = k * step
        i0 = int(t0 * SR)
        if i0 >= n:
            break
        seg = np.arange(min(int(0.35 * SR), n - i0)) / SR
        f0 = pulse_notes[k % len(pulse_notes)]
        mix[i0 : i0 + len(seg)] += np.sin(2 * np.pi * f0 * seg) * _env_exp(seg, 9) * 0.10

    pad_on = t >= 6.0
    pad = (np.sin(2 * np.pi * 110 * t) + np.sin(2 * np.pi * 138.59 * t) + np.sin(2 * np.pi * 164.81 * t)) / 3
    pad_env = np.clip((t - 6.0) / 3.0, 0, 1) * pad_on
    mix += pad * pad_env * 0.07

    arp_notes = [880.0, 1046.5, 1318.5, 1046.5]
    for k in range(int(TOTAL / 0.5) + 1):
        t0 = 14.0 + k * 0.5
        i0 = int(t0 * SR)
        if i0 >= n or t0 > TOTAL:
            break
        seg = np.arange(min(int(0.4 * SR), n - i0)) / SR
        f0 = arp_notes[k % len(arp_notes)]
        mix[i0 : i0 + len(seg)] += np.sin(2 * np.pi * f0 * seg) * _env_exp(seg, 8) * 0.05

    # the background builds up slowly and fades in at the start and out at the end
    build = 0.7 + 0.3 * (t / TOTAL)
    fade = np.clip(t / 1.5, 0, 1) * np.clip((TOTAL + 0.5 - t) / 2.5, 0, 1)
    mix = mix * build * fade

    # the four hits, one at each crossing arrival
    for ev in EVENTS:
        i0 = int(ev * SR)
        length = 1.4
        seg_n = min(int(length * SR), n - i0)
        local = np.arange(seg_n) / SR
        mix[i0 : i0 + seg_n] += _hit(length, local)[:seg_n] * 0.55

    peak = np.max(np.abs(mix))
    mix = mix / peak * 0.85
    pcm = (mix * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return path


if __name__ == "__main__":
    import sys

    print(build_mix(sys.argv[1] if len(sys.argv) > 1 else "cubic_sound.wav"), "events", [round(e, 3) for e in EVENTS])
