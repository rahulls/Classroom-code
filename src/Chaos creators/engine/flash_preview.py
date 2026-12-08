"""A standalone preview of super-fast flashing numbers for Speed Maths (Rahul, 8 Dec 2026: "more fun if you
do it super fast instead of 1 number per second. Prepare a separate animation first for preview").

Three runs, faster each time (3, 5 and 8 numbers a second): a 3-2-1 countdown, the numbers blink on an
empty card with a click each, "= ?" for a moment, then the total pops up. Only plus and minus: at this speed
you keep a running total in your head. Uses the games engine's look (games_video.py).

Run:  python flash_preview.py <out-dir>      (writes flash-preview.mp4)
"""
import math
import os
import pathlib
import random
import subprocess
import sys

import numpy as np
from PIL import Image

import quiz_video as qv
import games_video as g
from games_video import S, paste_c, pill_sprite, big_text, ink_text, rich_box, confetti, emoji, logo_sprite, clamp01, pop, ease
from quiz_video import FPS, SR

RUNS = [(3, 8), (5, 10), (8, 12)]          # (numbers a second, how many numbers)


def make_runs(seed=11):
    r = random.Random(seed)
    out = []
    for rate, n in RUNS:
        total, nums = 0, []
        for i in range(n):
            while True:
                v = r.randint(1, 9) * (1 if i == 0 or r.random() < 0.62 else -1)
                if total + v >= 0 and (not nums or v != nums[-1]):
                    break
            nums.append(v)
            total += v
        out.append(dict(rate=rate, nums=nums, total=total))
    return out


def build(voice, runs):
    tl = g.TL(voice)
    events = []
    t = 0.3
    d = tl.say(t, "Super fast numbers! Add them up in your head.")
    events.append(dict(kind="title", start=0, end=t + d + 0.6))
    t += d + 0.6
    for i, run in enumerate(runs):
        t0 = t
        tl.sfx(t0, "whoosh")
        d = tl.say(t0 + 0.2, f"{g.W_(run['rate']).capitalize()} numbers a second. Ready?")
        c0 = t0 + 0.2 + d + 0.3
        for k in range(3):
            tl.sfx(c0 + k * 0.7, "tick_hi" if k == 2 else "tick")
        f0 = c0 + 2.1
        per = 1.0 / run["rate"]
        flashes = [f0 + k * per for k in range(len(run["nums"]))]
        for f in flashes:
            tl.sfx(f, "tick_hi", 0.9)
        q0 = flashes[-1] + per + 0.2
        dq = tl.say(q0 + 0.1, "What's the total?")
        a0 = q0 + 0.1 + dq + 1.6
        tl.sfx(a0, "chime")
        da = tl.say(a0 + 0.15, f"It's {g.W_(run['total'])}!")
        end = a0 + 0.15 + da + 1.2
        events.append(dict(kind="run", start=t0, end=end, i=i, c0=c0, flashes=flashes, on=min(0.12, per * 0.6), q0=q0, a0=a0, **run))
        t = end
    tl.sfx(t, "applause", 0.5)
    dd = tl.say(t + 0.2, "How many did you get? Comment below!")
    events.append(dict(kind="bye", start=t, end=t + 0.2 + dd + 1.0))
    total = events[-1]["end"]
    return events, tl.mix(total), total


def draw(img, e, tt):
    W, H = S["W"], S["H"]
    lt = tt - e["start"]
    paste_c(img, logo_sprite(96), 78, 70)
    gl = g.game_logo(78)
    paste_c(img, gl, 140 - 23 + gl.width / 2, 70)
    if e["kind"] == "title":
        g.pop_words(img, "SUPER FAST NUMBERS!", 120, S["HI"], W / 2, 430, e["start"] + 0.1, tt, W - 200)
        g.pop_words(img, "Add them up in your head", 64, (255, 255, 255), W / 2, 600, e["start"] + 0.6, tt, W - 300)
        return
    if e["kind"] == "bye":
        g.pop_words(img, "HOW MANY DID YOU GET?", 110, S["HI"], W / 2, 450, e["start"] + 0.1, tt, W - 200)
        g.comment_prompt(img, W / 2, 680, tt, e["start"] + 0.6)
        return
    run = e
    paste_c(img, pill_sprite(f"{run['rate']} NUMBERS A SECOND", 46, fill=S["HI"]), W / 2, 175, max(0.05, pop(clamp01(lt / 0.35))))
    card = rich_box(820, 470, 56, (255, 255, 255), (234, 228, 255), (255, 255, 255), 8, S["HI"])
    paste_c(img, card, W / 2, 520, 0.9 + 0.1 * ease(clamp01(lt / 0.4)), clamp01(lt / 0.4))
    n = len(run["nums"])
    if tt < run["flashes"][0]:
        # the countdown: 3, 2, 1
        if tt >= run["c0"]:
            k = min(2, int((tt - run["c0"]) / 0.7))
            kk = clamp01((tt - run["c0"] - k * 0.7) / 0.25)
            paste_c(img, big_text(str(3 - k), 240, S["HI"]), W / 2, 520, max(0.05, pop(kk)))
    elif tt < run["q0"]:
        j = max(i for i, f in enumerate(run["flashes"]) if tt >= f)
        if tt - run["flashes"][j] < run["on"]:
            v = run["nums"][j]
            txt = str(v) if j == 0 else (f"+ {v}" if v > 0 else f"− {-v}")
            col = g.INKC if j == 0 else ((22, 163, 74) if v > 0 else (229, 57, 53))
            paste_c(img, ink_text(txt, 260, col, 760), W / 2, 520)
        for i in range(n):
            on = i <= j
            b, _ = g.box_sprite(24, 24, 12, (S["HI"] if on else (255, 255, 255)) + ((255,) if on else (90,)), None, 0, False)
            paste_c(img, b, W / 2 + (i - (n - 1) / 2) * 42, 830)
    elif tt < run["a0"]:
        paste_c(img, big_text("= ?", 230, S["HI"]), W / 2, 520, max(0.05, pop(clamp01((tt - run["q0"]) / 0.35))) * (1 + 0.03 * math.sin(tt * 4)))
    else:
        ka = clamp01((tt - run["a0"]) / 0.35)
        paste_c(img, big_text(str(run["total"]), 260, (46, 204, 113)), W / 2, 500, max(0.05, pop(ka)))
        seq = " ".join([str(run["nums"][0])] + [(f"+{v}" if v > 0 else f"−{-v}") for v in run["nums"][1:]])
        paste_c(img, ink_text(seq, 44, (90, 80, 120), 760), W / 2, 680, 1, clamp01((tt - run["a0"] - 0.3) / 0.4))
        confetti(img, W / 2, 500, tt - run["a0"], seed=run["i"] + 3, n=70)


def main(out_dir):
    out_dir = pathlib.Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    home = pathlib.Path(os.environ.get("CHAOS_HOME") or pathlib.Path(os.environ["LOCALAPPDATA"]) / "RSC Classroom" / "chaos")
    cfg = qv.load_cfg(dict(format="youtube", settings={}))
    voice = qv.Voice(cfg, home / "models")
    W, H = 1920, 1080
    runs = make_runs()
    g.init_render(dict(W=W, H=H, GAME="speed", CONTENT={"rounds": []}, JOB_DIR=str(out_dir)))
    events, mix, total = build(voice, runs)
    import soundfile as sf
    wav = out_dir / "flash.wav"
    sf.write(str(wav), mix, SR)
    FF = qv.ffmpeg_exe()
    tmp = out_dir / "flash-video.mp4"
    p = subprocess.Popen([FF, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                          "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p", str(tmp)], stdin=subprocess.PIPE)
    for i in range(int(total * FPS)):
        tt = i / FPS
        e = next((x for x in events if x["start"] <= tt < x["end"]), events[-1])
        img = S["BACK"].frame(tt)
        draw(img, e, tt)
        p.stdin.write(img.convert("RGB").tobytes())
    p.stdin.close()
    p.wait()
    subprocess.run([FF, "-y", "-loglevel", "error", "-i", str(tmp), "-i", str(wav), "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest",
                    "-movflags", "+faststart", str(out_dir / "flash-preview.mp4")], check=True)
    tmp.unlink(missing_ok=True)
    wav.unlink(missing_ok=True)
    print(f"{total:.1f}s", [(r["rate"], r["nums"], r["total"]) for r in runs])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1])
