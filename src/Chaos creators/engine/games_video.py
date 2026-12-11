"""Chaos Creators game videos (ideas.md "Chosen: first batch", 7 Dec 2026): Make the Target, Speed
Maths, Memory Chain, Guess the Country, The Slow Change and Broken Mirror.

Landscape YouTube videos of about 4 minutes, at most 10 rounds, a level-up every 2 rounds, a small
interacting question every 4 rounds, a subscribe ask in the middle, and a short ending (comment
question + subscribe). The intro is a 2-3 s hook. Shares the narrator, sounds, fonts, backgrounds
and render pipeline with quiz_video.py / flags_video.py (imported, never changed).

Run:  python games_video.py <job-dir>                       make the video (job.json + content.json)
      python games_video.py sample <game> <job-dir> [seed]  write a sample's content, then make it
      python games_video.py still <job-dir> <t> [<t>..]     single frames (stills/<t>.jpg), for checks
job.json: {"kind": "game", "game": "target|speed|memory|country|slow|mirror", "format": "youtube",
           "settings": {...}, "rage": bool}
content.json: {"hook": {...}, "rounds": [...], "small": {round index: question}, "ending": "..."}
Pictures: games/emoji (Noto Emoji, Apache 2.0), games/geo (Natural Earth, public domain),
flags/<code>.png, country photos in <job>/photos/<code>.jpg (+ CREDITS.json).
"""
import json
import math
import os
import pathlib
import random
import subprocess
import sys
import time
import traceback
from multiprocessing import get_context

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

import quiz_video as qv
import flags_video as fv
import games_content as gc
from quiz_video import FPS, SR
from flags_video import S, text_sprite, wrap_sprite, pill_sprite, paste_c, ease, pop, clamp01, fade, gf

WHITE = (255, 255, 255)
INKC = (27, 16, 53)
GREEN, GREEN2 = (46, 204, 113), (22, 163, 74)
RED = (229, 57, 53)
GOLD = (255, 201, 60)
ACC = [(255, 179, 0), (0, 194, 255), (255, 92, 141), (124, 220, 92)]
LOGO = qv.ENGINE.parent / "chaos_creators_logo.png"
GAMES = {
    "target": dict(title="MAKE THE TARGET", look="sunset"),
    "speed": dict(title="SPEED MATHS", look="neon"),
    "memory": dict(title="MEMORY CHAIN", look="cc"),
    "country": dict(title="GUESS THE COUNTRY", look="sky"),
    "slow": dict(title="THE SLOW CHANGE", look="sea"),
    "mirror": dict(title="BROKEN MIRROR", look="cc"),
}
LETTERS = "ABCD"


# ============================== sounds + timeline ==============================
def buzz():
    L = int(0.35 * SR)
    t = np.arange(L) / SR
    y = np.sign(np.sin(2 * np.pi * 140 * t)) * 0.5 + np.sin(2 * np.pi * 70 * t) * 0.5
    return (y * np.exp(-t * 4) * 0.22).astype(np.float32)


class TL:
    """Builds the event list and the sound: narrator lines, sound effects, then a ducked mix."""

    def __init__(self, voice):
        self.voice = voice
        self.t = 0.0
        self.events, self.voices, self.audio = [], [], []
        self.snd = dict(tick=qv.tick(), tick_hi=qv.tick(True), whoosh=qv.whoosh(), chime=qv.chime(), pop=qv.popsnd(),
                        impact=qv.impact(), riser=qv.riser(0.6), applause=qv.applause(2.2), buzz=buzz())
        try:
            cheer = qv.decode_sound(qv.SOUNDS_DIR / "applause" / "mixkit-birthday-crowd-party-cheer-531.wav", 6)
            self.snd["cheer"] = qv.fit_sound(cheer, 0.5, 4.0)
        except Exception:
            self.snd["cheer"] = qv.applause(3.0)

    def say(self, at, text):
        s = self.voice.say(text)
        self.voices.append((at, s))
        return len(s) / SR

    def sfx(self, at, name, gain=1.0):
        self.audio.append((at, self.snd[name] * gain))

    def ticks(self, t0, secs):
        for s in range(int(secs)):
            self.sfx(t0 + s, "tick_hi" if secs - s <= 3 else "tick", 0.8)

    def ev(self, kind, start, end, **kw):
        e = dict(kind=kind, start=start, end=end, **kw)
        self.events.append(e)
        self.t = end
        return e

    def mix(self, total):
        def track(items):
            out = np.zeros(int((total + 3) * SR), np.float32)
            for at, s in items:
                i = max(0, int(at * SR))
                out[i:i + len(s)] += s[:len(out) - i]
            return out[:int(total * SR)]
        speech, rest = track(self.voices), track(self.audio) * 0.8
        DUCK, fade_n = 0.35, int(0.15 * SR)
        gain = np.ones(len(rest), np.float32)
        for at, s in self.voices:
            i0, i1 = max(0, int(at * SR)), min(len(rest), int(at * SR) + len(s))
            if i1 <= i0:
                continue
            orms, vrms = qv.active_rms(rest[i0:i1]), qv.active_rms(s)
            if orms <= 1e-6 or orms <= DUCK * vrms:
                continue
            g = DUCK * vrms / orms
            lo, hi = max(0, i0 - fade_n), min(len(rest), i1 + fade_n)
            env = np.full(hi - lo, g, np.float32)
            env[:i0 - lo] = np.linspace(1, g, i0 - lo)
            env[i1 - lo:] = np.linspace(g, 1, hi - i1)
            gain[lo:hi] = np.minimum(gain[lo:hi], env)
        m = speech + rest * gain
        return m / max(1.0, np.abs(m).max() / 0.95)


W_ = gc.words


def spoken_eq(eq):
    out = []
    for tok in eq.replace("% of", " percent of").split():
        if tok in ("+", "−", "×", "÷"):
            out.append({"+": "plus", "−": "minus", "×": "times", "÷": "divided by"}[tok])
            continue
        pre = "square root of " if tok.startswith("√") else ""
        tok = tok.lstrip("√")
        suf = ""
        if tok.endswith("²"):
            tok, suf = tok[:-1], " squared"
        elif tok.endswith("³"):
            tok, suf = tok[:-1], " cubed"
        elif tok.endswith("!"):
            tok, suf = tok[:-1], " factorial"
        out.append(pre + (W_(int(tok)) if tok.isdigit() else tok) + suf)
    return " ".join(out)


# ---- shared segments
# The 10-second intro (Rahul, 8 Dec): logo + title + hook, then "how to play" in three cards.
INTRO_STEPS = {
    "target": [("1f3af", "SEE THE TARGET", "Look at the target number."), ("1f9e0", "PICK THE EQUATION", "Pick the one equation that makes it."),
               ("23f1", "BEAT THE TIMER", "And beat the timer!")],
    "speed": [("1f440", "WATCH & CALCULATE IN YOUR MIND", "Watch the numbers, and calculate in your mind."), ("1f9e0", "NUMBERS FLY BY FAST", "The numbers fly by fast!"),
              ("23f1", "10 SECONDS TO ANSWER", "Then pick the answer in ten seconds!")],
    "memory": [("1f3a8", "REMEMBER THE COLOURS", "Remember the colours, in order."), ("1f50d", "FIND THE CHAIN IN THE GRID", "Then find the same chain in the grid."),
               ("1f525", "THE CHAIN KEEPS GROWING", "The chain grows in every round!")],
    "country": [("1f4ac", "READ THE CLUES", "Read the three clues."), ("1f524", "LETTERS HELP YOU", "Letters will help you."),
                ("1f30d", "GUESS THE COUNTRY", "Guess the country before the answer!")],
    "slow": [("1f575", "WATCH CLOSELY", "Watch the picture closely."), ("1f40c", "SOMETHING CHANGES", "Something changes, very slowly."),
             ("1f50d", "SPOT IT", "Spot it before the replay!")],
    "mirror": [("1fa9e", "IT'S A MIRROR", "The right side is a mirror of the left."), ("1f50d", "ONE PIECE IS BROKEN", "But one piece is broken."),
               ("23f1", "15 SECONDS", "Find it in fifteen seconds!")],
}


GAME_NAMES = {"target": "Make the Target", "speed": "Speed Maths", "memory": "Memory Chain", "country": "Guess the Country",
              "slow": "The Slow Change", "mirror": "Broken Mirror"}
WELCOME_LINE = "Welcome to Chaos Creators!"   # Rahul, 8 Dec: every game starts with this


def seg_intro(tl, hook, game):
    tl.sfx(0.05, "impact", 0.8)
    dw = tl.say(0.3, WELCOME_LINE)
    sh = max(0.0, 0.3 + dw + 0.15 - 1.1)     # the big logo waits for the welcome line, then shrinks into place
    tl.sfx(1.15 + sh, "pop")
    dn = tl.say(1.25 + sh, f"This is {GAME_NAMES[game]}!")      # the game's name as its logo pops in (Rahul, 8 Dec)
    hk = 1.25 + sh + dn + 0.25                                    # then its tagline
    d = tl.say(hk, hook["voice"])
    r0 = max(4.2 + sh, hk + d + 0.4)
    tl.sfx(r0, "whoosh")
    cues = []
    at = r0 + 0.5
    for emo, lab, line in INTRO_STEPS[game]:
        cues.append(at)
        tl.sfx(at, "pop")
        at += tl.say(at + 0.05, line) + 0.3
    tl.sfx(at, "riser", 0.6)
    dg = tl.say(at + 0.1, "Let's go!")
    tl.ev("intro", 0.0, max(10.0, at + 0.1 + dg + 0.5), text=hook["text"], r0=r0, cues=cues, go=at, game=game, sh=sh, hk=hk)


# Spoken level-ups (Rahul, 8 Dec: "mention it with narration, about 3-5 seconds"; the first one says it was easy so far)
MATH_LEVEL_LINES = {2: "Level two! The numbers get bigger.", 3: "Level three! Now we add times.", 4: "Level four! Now we add divide.",
                    5: "Level five! Powers are coming in.", 6: "Level six! Square roots join in.", 7: "Level seven! Factorials. Get ready!",
                    8: "Level eight! Percentages. The last level!"}
EASY_LINE = "Till now, it has been very easy for you. Now, the level is about to increase!"
SPEED_LEVEL_LINES = {**{k: v.replace("Powers", "Squares") for k, v in MATH_LEVEL_LINES.items()},
                     8: "Level eight! Percentages are coming in.", 9: "Level nine! Cubes are coming in.",
                     10: "Level ten! Everything mixed together. The final level!"}


def seg_levelup(tl, level, name, line=None, first=False, pill=None):
    t = tl.t
    t1 = t + 0.2
    if first:
        tl.sfx(t, "whoosh")
        t1 = t + 0.2 + tl.say(t + 0.2, EASY_LINE) + 0.3
    tl.sfx(t1, "riser", 0.8)
    tl.sfx(t1 + 0.45, "pop")
    d = tl.say(t1 + 0.4, line or f"Level {W_(level)}!")
    tl.ev("levelup", t, max(t1 + 3.0, t1 + 0.4 + d + 0.5), level=level, name=name, t1=t1, first=first, pill=pill)


def seg_small(tl, q):
    t = tl.t
    tl.sfx(t, "whoosh")
    tl.sfx(t + 0.25, "pop")
    d = tl.say(t + 0.4, q["voice"])
    e = dict(q=q, q0=t + 0.4 + d)
    if q.get("countdown"):
        secs = int(q.get("seconds") or 3)
        c0 = t + 0.4 + d + 0.2
        tl.ticks(c0, secs)
        tl.sfx(c0 + secs, "chime")
        da = tl.say(c0 + secs + 0.15, q["answer_voice"])
        e.update(c0=c0, a0=c0 + secs)
        if q.get("steps"):     # the trick's steps appear one by one while the narrator explains them
            n_ = len(q["steps"])
            e["steps_at"] = [c0 + secs + 0.3 + da * (i + 0.6) / (n_ + 0.6) for i in range(n_)]
            tl.sfx(e["steps_at"][-1], "chime")
        end = c0 + secs + 0.15 + da + (1.6 if q.get("steps") else 0.6)
    else:
        tl.sfx(t + 0.4 + d + 0.1, "cheer", 0.55)      # kids cheering under the poll (Rahul, 8 Dec)
        dc = tl.say(t + 0.4 + d + 0.3, "Comment below!")
        end = t + 0.4 + d + 0.3 + dc + 1.0
    tl.ev("small", t, max(end, t + 7.5), **e)


def seg_subscribe(tl):
    t = tl.t
    tl.sfx(t + 0.2, "pop")
    d = tl.say(t + 0.4, "Enjoying this? Subscribe to see more fun quizzes like this, regularly!")
    tl.ev("sub", t, t + max(4.2, 0.4 + d + 0.6))


def seg_ending(tl, question, rage):
    t = tl.t
    tl.sfx(t, "whoosh")
    tl.sfx(t + 0.2, "applause", 0.6)
    d1 = tl.say(t + 0.4, question)
    t3 = t + 0.4 + d1 + 0.25          # no "you're lying" line (Rahul, 8 Dec: looks negative)
    tl.sfx(t3, "pop")
    d3 = tl.say(t3, "Subscribe, and see you in the next puzzle!")
    tl.ev("end", t, t3 + d3 + 1.4, question=question, sub=t3)


def plan_extras(n):
    """Small questions after every 4th round (not after the last), the subscribe ask near the middle."""
    small = [i for i in range(n) if (i + 1) % 4 == 0 and i < n - 1]
    sub = max(1, math.ceil(n * 0.6) - 1)
    while sub in small:
        sub += 1
    return small, (sub if sub < n - 1 else None)


# ============================== the six games: timelines ==============================
def tl_target(tl, c):
    rounds = c["rounds"]
    small, sub = plan_extras(len(rounds))
    for i, rd in enumerate(rounds):
        if i and i % 2 == 0:
            seg_levelup(tl, rd["level"], gc.TARGET_LEVELS[rd["level"]]["name"], MATH_LEVEL_LINES.get(rd["level"]), first=i == 2)
        t0 = tl.t
        tl.sfx(t0, "whoosh")
        tl.sfx(t0 + 0.1, "pop")
        tl.sfx(t0 + ENTRY + 0.75, "pop")
        d0 = tl.say(t0 + 0.3, f"Round {W_(i + 1)}. Your target number is {W_(rd['target'])}, and your time starts now!")
        th0 = max(t0 + ENTRY + 1.0, t0 + 0.3 + d0 + 0.1)
        th1 = th0 + rd["time"]
        tl.ticks(th0, rd["time"])
        tl.sfx(th1, "impact", 0.5)
        tl.sfx(th1 + 0.1, "chime")
        ok = rd["options"][rd["answer"]]
        d = tl.say(th1 + 0.25, f"{LETTERS[rd['answer']]}! {spoken_eq(ok['eq'])} makes {W_(rd['target'])}.")
        end = th1 + 0.25 + d + 0.5
        # encouragement (Rahul, 8 Dec): every round, and "congratulations" when a level is done
        if i % 2 == 1:
            enc = f"Congratulations on passing level {W_(rd['level'])}!"
        else:
            enc = ["Nice one!", "Great job if you got it!", "Well done if you got that one!", "Brilliant!"][i // 2 % 4]
        end += tl.say(end - 0.2, enc) + 0.1
        trap = [k for k, o in enumerate(rd["options"]) if o.get("trap")]
        if trap and c.get("rage"):
            d2 = tl.say(end - 0.2, f"Picked {LETTERS[trap[0]]}? Careful! Times comes before plus.")
            end += d2 + 0.2
        tl.ev("target", t0, max(end, th1 + 3.0), r=i, n=len(rounds), th0=th0, th1=th1, level=rd["level"])
        if i in small:
            seg_small(tl, c["small"][str(i)])
        if i == sub:
            seg_subscribe(tl)


def encourage(tl, at, i, level):
    """A short encouraging line after each round; after a level's second round, congratulations (Rahul, 8 Dec)."""
    line = f"Congratulations on passing level {W_(level)}!" if i % 2 == 1 else ["Nice one!", "Great job if you got it!", "Well done if you got that one!", "Brilliant!"][i // 2 % 4]
    return tl.say(at, line) + 0.1


def tl_speed(tl, c):
    rounds = c["rounds"]
    small, sub = plan_extras(len(rounds))
    for i, rd in enumerate(rounds):
        if i and i % 2 == 0:
            seg_levelup(tl, rd["level"], gc.SPEED_LEVELS[rd["level"]]["name"], SPEED_LEVEL_LINES.get(rd["level"]), first=i == 2)
        t0 = tl.t
        tl.sfx(t0, "whoosh")
        tl.sfx(t0 + 0.1, "pop")
        d = tl.say(t0 + 0.3, f"Round {W_(i + 1)}. Watch the numbers!")
        f0 = max(t0 + ENTRY + 0.4, t0 + 0.3 + d + 0.3)
        st = rd["step_seconds"]
        flashes = [f0 + k * st for k in range(len(rd["steps"]) + 1)]
        if rd.get("flash_on"):
            # flash mode (Rahul, 8 Dec, a try): every number blinks on screen and is gone; too fast to read out, so only a click each
            for f_ in flashes:
                tl.sfx(f_, "tick_hi")
        else:
            tl.sfx(flashes[0], "pop")
            tl.say(flashes[0] + 0.05, W_(rd["start"]))
            for k, s_ in enumerate(rd["steps"]):
                tl.sfx(flashes[k + 1], "pop")
                tl.say(flashes[k + 1] + 0.05, s_["say"])
        q0 = flashes[-1] + st
        tl.sfx(q0, "whoosh")
        dq = tl.say(q0 + 0.15, "What's the answer? Your time starts now!")
        th0 = q0 + 0.15 + dq + 0.1
        th1 = th0 + rd["time"]
        tl.ticks(th0, rd["time"])
        tl.sfx(th1, "impact", 0.5)
        tl.sfx(th1 + 0.1, "chime")
        d = tl.say(th1 + 0.25, f"{LETTERS[rd['answer']]}! The answer is {W_(rd['answer_value'])}.")
        end = th1 + 0.25 + d + 0.5
        end += encourage(tl, end - 0.2, i, rd["level"])
        trap = [o["value"] for o in rd["options"] if o.get("trap")]
        if trap and c.get("rage") and i % 2 == 1:
            end += tl.say(end - 0.2, f"If you said {W_(trap[0])}, you missed a step!") + 0.2
        tl.ev("speed", t0, max(end, th1 + 3.2), r=i, n=len(rounds), flashes=flashes, q0=q0, th0=th0, th1=th1, level=rd["level"])
        if i in small:
            seg_small(tl, c["small"][str(i)])
        if i == sub:
            seg_subscribe(tl)


def tl_memory(tl, c):
    """Each step: CHAIN OF k splash, the colours pop in one by one (2 s each, named), the grid flips over,
    the search with its timer, then the chain is traced. A bigger grid is a spoken level-up (Rahul, 8 Dec)."""
    m = c["chain"]
    steps = m["steps"]
    small, sub = plan_extras(len(steps))
    names = [gc.PALETTE[k][0] for k in m["seq"]]
    prev_n, grew, known = None, 0, 0
    for i, st in enumerate(steps):
        k, n = st["k"], st["n"]
        if prev_n is not None and n > prev_n:
            seg_levelup(tl, m["level"], f"{n} × {n} grid", f"The grid is getting bigger! {W_(n).capitalize()} by {W_(n)} now.", first=grew == 0,
                        pill=f"BIGGER GRID · {n} × {n}")
            grew += 1
        t0 = tl.t
        tl.sfx(t0, "whoosh")
        tl.sfx(t0 + 0.1, "pop")
        d = tl.say(t0 + 0.3, f"Chain of {W_(k)}!")
        sh0 = max(t0 + ENTRY + 0.2, t0 + 0.3 + d + 0.2)
        # the colours from earlier steps are already there ("existing colours", not said again); each new colour is
        # added on its own and gets 3 seconds (Rahul, 8 Dec)
        pops = [sh0 - 0.6] * known
        for j_ in range(known, k):
            pt = sh0 + (j_ - known) * 3.0
            pops.append(pt)
            tl.sfx(pt, "pop")
            tl.say(pt + 0.05, f"{names[0].capitalize()} is the first colour of the chain." if j_ == 0 else f"Adding {names[j_]}.")
        s0 = pops[-1] + 3.0
        tl.sfx(s0, "whoosh")
        d = tl.say(s0 + 0.1, "Find the chain! Your time starts now!")
        g0 = s0 + 0.1 + d + 0.1
        s1 = g0 + m["search"]
        tl.ticks(g0, m["search"])
        tl.sfx(s1, "impact", 0.5)
        tl.sfx(s1 + 0.3, "chime")
        d = tl.say(s1 + 0.4, "There it is!")
        end = s1 + max(2.6, 0.4 + d + 0.4)
        end += tl.say(end - 0.2, ["Nice one!", "Great memory!", "Well done if you found it!", "Brilliant!"][i % 4]) + 0.1
        tl.ev("memory", t0, end, step=i, n=len(steps), k=k, pops=pops, known=known, s0=s0, g0=g0, s1=s1, level=m["level"])
        prev_n = n
        known = k
        if i in small:
            seg_small(tl, c["small"][str(i)])
        if i == sub:
            seg_subscribe(tl)


def tl_country(tl, c):
    cs = c["countries"]
    small, sub = plan_extras(len(cs))
    for i, ct in enumerate(cs):
        t0 = tl.t
        tl.sfx(t0, "whoosh")
        d = tl.say(t0 + 0.25, f"Country number {W_(i + 1)}!")
        at = t0 + max(ENTRY + 0.6, 0.25 + d + 0.15)     # the COUNTRY n splash, then the tiles drop in
        marks = []
        plan = ["clue", "letter", "clue", "letter", "clue"] if len(ct["letters"]) == 2 else ["clue", "clue", "letter", "clue"]
        ci = li = 0
        for p in plan:
            tl.sfx(at, "pop" if p == "clue" else "chime")
            if p == "clue":
                dd = tl.say(at + 0.15, ct["clues"][ci])
                marks.append(("clue", ci, at))
                ci += 1
            else:
                dd = tl.say(at + 0.15, "Here's a letter!")
                marks.append(("letter", li, at))
                li += 1
            seg = max(5.0, 0.15 + dd + 0.5)
            tl.ticks(at, seg)                 # tick-tock while the clock runs (Rahul, 8 Dec)
            at += seg
        tl.sfx(at, "impact", 0.6)
        tl.sfx(at + 0.1, "applause", 0.5)
        d = tl.say(at + 0.3, f"It's {ct['name'].title()}!")
        tl.ev("country", t0, at + max(4.0, 0.3 + d + 1.2), c=i, n=len(cs), marks=marks, rev=at)
        if i in small:
            seg_small(tl, c["small"][str(i)])
        if i == sub:
            seg_subscribe(tl)


CHANGE_SAY = {"tint": "changed colour", "colour": "changed colour", "size": "grew bigger", "fade": "disappeared", "turn": "turned", "move": "moved"}
CHANGE_TAG = {"tint": "CHANGED COLOUR!", "colour": "CHANGED COLOUR!", "size": "GREW BIGGER!", "fade": "DISAPPEARED!", "turn": "TURNED!", "move": "MOVED!"}


def tl_slow(tl, c):
    rounds = c["rounds"]
    small, sub = plan_extras(len(rounds))
    for i, rd in enumerate(rounds):
        if i and i % 2 == 0:
            if rd.get("picture"):
                seg_levelup(tl, rd["level"], "even slower changes", f"Level {W_(rd['level'])}! The changes will be even slower to catch. Watch closely!", first=i == 2,
                            pill=f"LEVEL {rd['level']}")
            else:
                nobj = gc.SLOW_LEVELS[rd["level"]]["n"]
                seg_levelup(tl, rd["level"], f"{nobj} objects", f"Level {W_(rd['level'])}! {W_(nobj).capitalize()} objects now. Watch even closer!", first=i == 2)
        t0 = tl.t
        tl.sfx(t0, "whoosh")
        tl.say(t0 + 0.3, f"Round {W_(i + 1)}. Something will change. Watch closely!")
        w0 = t0 + ENTRY                                   # the scene comes in after the ROUND splash
        tl.ticks(w0, 15)                                  # a tick every second while you watch (Rahul, 8 Dec)
        n0 = w0 + 15.0
        tl.sfx(n0, "whoosh", 0.5)
        tl.sfx(n0 + 0.35, "impact", 0.5)
        d = tl.say(n0 + 0.45, "Did you notice?")          # the scene blurs first, then the words (Rahul, 8 Dec)
        rp = n0 + max(1.9, 0.45 + d + 0.25)
        ch = rd["change"]
        name = ch.get("name") or rd["objects"][ch["index"]]["name"]
        tl.sfx(rp, "whoosh")
        tl.sfx(rp + 1.2, "chime")
        d = tl.say(rp + 0.3, f"There it is! The {name} {CHANGE_SAY[ch['type']]}!")
        tl.sfx(rp + 2.2, "whoosh", 0.5)                  # BEFORE / AFTER slide in
        tl.sfx(rp + 2.9, "riser", 0.4)                    # the AFTER card wipes
        tl.sfx(rp + 3.9, "chime")                         # and its thing is circled
        tl.ev("slow", t0, rp + max(5.6, 0.3 + d + 0.8), r=i, n=len(rounds), w0=w0, c0=w0 + 2.0, c1=w0 + 13.0, n0=n0, rp=rp, level=rd["level"])
        if i in small:
            seg_small(tl, c["small"][str(i)])
        if i == sub:
            seg_subscribe(tl)


FAULT_SAY = {"swap": "is a different object", "colour": "changed colour", "facing": "isn't flipped", "move": "has moved", "bigger": "is bigger"}
FAULT_TAG = {"swap": "WRONG OBJECT!", "colour": "WRONG COLOUR!", "facing": "NOT FLIPPED!", "move": "MOVED!", "bigger": "TOO BIG!"}


def tl_mirror(tl, c):
    rounds = c["rounds"]
    small, sub = plan_extras(len(rounds))
    for i, rd in enumerate(rounds):
        if i and i % 2 == 0:
            spec = gc.MIRROR_LEVELS[rd["level"]]
            nobj = spec["cols"] * spec["rows"]
            seg_levelup(tl, rd["level"], f"{nobj} objects", f"Level {W_(rd['level'])}! {W_(nobj).capitalize()} objects, and sneakier mistakes!", first=i == 2)
        t0 = tl.t
        tl.sfx(t0, "whoosh")
        tl.say(t0 + 0.3, f"Round {W_(i + 1)}. Find the broken piece!")
        s0 = t0 + ENTRY + 0.3                              # after the ROUND splash and the panels popping in
        s1 = s0 + 15
        tl.ticks(s0, 15)
        tl.sfx(s1, "impact", 0.7)                          # the glass cracks
        tl.sfx(s1 + 0.15, "chime")
        f = rd["fault"]
        name = gc.NAMES.get(rd["cells"][f["index"]], "object")
        d = tl.say(s1 + 0.3, f"There it is! The {name} {FAULT_SAY[f['type']]}.")
        cmp0 = s1 + max(1.8, 0.3 + d + 0.2)
        tl.sfx(cmp0, "whoosh", 0.5)
        tl.ev("mirror", t0, cmp0 + 2.8, r=i, n=len(rounds), s0=s0, s1=s1, cmp0=cmp0, level=rd["level"])
        if i in small:
            seg_small(tl, c["small"][str(i)])
        if i == sub:
            seg_subscribe(tl)


TIMELINES = dict(target=tl_target, speed=tl_speed, memory=tl_memory, country=tl_country, slow=tl_slow, mirror=tl_mirror)


def build_timeline(game, c, voice):
    tl = TL(voice)
    seg_intro(tl, c["hook"], game)
    TIMELINES[game](tl, c)
    seg_ending(tl, c["ending"], c.get("rage"))
    total = tl.events[-1]["end"]
    return tl.events, tl.mix(total), total


# ============================== drawing helpers ==============================
def CACHE():
    return S.setdefault("GCACHE", {})


def box_sprite(w, h, radius, fill, outline=None, ow=0, shadow=True):
    """A rounded box (with a soft shadow) as a cached sprite; returns (sprite, margin)."""
    key = ("box", int(w), int(h), radius, fill, outline, ow, shadow)
    c = CACHE()
    if key not in c:
        m = 30 if shadow else 4
        spr = Image.new("RGBA", (int(w) + 2 * m, int(h) + 2 * m), (0, 0, 0, 0))
        if shadow:
            sh = Image.new("RGBA", spr.size, (0, 0, 0, 0))
            ImageDraw.Draw(sh).rounded_rectangle([m, m + 10, m + w, m + h + 10], radius, fill=(0, 0, 0, 110))
            spr.alpha_composite(sh.filter(ImageFilter.GaussianBlur(12)))
        lay = Image.new("RGBA", spr.size, (0, 0, 0, 0))
        ImageDraw.Draw(lay).rounded_rectangle([m, m, m + w, m + h], radius, fill=fill, outline=outline, width=ow)
        spr.alpha_composite(lay)
        if len(c) > 500:
            c.clear()
        c[key] = (spr, m)
    return c[key]


def draw_box(img, x0, y0, x1, y1, radius=32, fill=(255, 255, 255, 240), outline=None, ow=0, shadow=True, scale=1.0, alpha=1.0, dx=0, dy=0):
    spr, m = box_sprite(x1 - x0, y1 - y0, radius, fill, outline, ow, shadow)
    paste_c(img, spr, (x0 + x1) / 2 + dx, (y0 + y1) / 2 + dy, scale, alpha)


def ink_text(text, size, color=INKC, maxw=None):
    return text_sprite([(text, color)], size, 0, "t", maxw, shadow=False)


def big_text(text, size, color=WHITE, maxw=None):
    return text_sprite([(text, color)], size, size * 0.075, "t", maxw)     # thin outline (Rahul, 8 Dec: less border)


def ring_timer(img, cx, cy, R, left, total):
    frac = clamp01(left / total)
    secs = max(0, math.ceil(left))
    col = (16, 185, 129) if frac > 0.5 else (249, 115, 22) if secs > 3 else (225, 29, 72)
    k = 2
    s = int(2 * R + 16)
    lay = Image.new("RGBA", (s * k, s * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    c = s * k / 2
    d.ellipse([c - R * k, c - R * k + 6 * k, c + R * k, c + R * k + 6 * k], fill=(0, 0, 0, 90))
    d.ellipse([c - R * k, c - R * k, c + R * k, c + R * k], fill=WHITE)
    w = int(R * 0.22 * k)
    d.arc([c - R * k + w / 2 + 4, c - R * k + w / 2 + 4, c + R * k - w / 2 - 4, c + R * k - w / 2 - 4], -90, -90 + 360 * frac, fill=col, width=w)
    d.text((c, c + R * 0.04 * k), str(secs), font=gf("t", R * 0.95 * k), anchor="mm", fill=INKC if secs > 3 else (225, 29, 72))
    lay = lay.resize((s, s), Image.LANCZOS)
    pul = 1 + (0.07 * abs(math.sin(left * math.pi * 2)) if secs <= 3 and left > 0 else 0)
    paste_c(img, lay, cx, cy, pul)


def tick_mark(size, color=WHITE):
    key = ("tick", int(size), color)
    c = CACHE()
    if key not in c:
        k = 3
        s = int(size)
        lay = Image.new("RGBA", (s * k, s * k), (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        d.ellipse([0, 0, s * k - 1, s * k - 1], fill=GREEN)
        d.line([(s * k * 0.27, s * k * 0.52), (s * k * 0.43, s * k * 0.68), (s * k * 0.74, s * k * 0.34)], fill=color, width=int(s * k * 0.12), joint="curve")
        c[key] = lay.resize((s, s), Image.LANCZOS)
    return c[key]


def logo_sprite(size):
    key = ("logo", int(size))
    c = CACHE()
    if key not in c:
        im = Image.open(LOGO).convert("RGBA").resize((int(size), int(size)), Image.LANCZOS)
        m = Image.new("L", im.size, 0)
        ImageDraw.Draw(m).ellipse([0, 0, im.width - 1, im.height - 1], fill=255)
        im.putalpha(m)
        ring = Image.new("RGBA", (im.width + 8, im.height + 8), (0, 0, 0, 0))
        ImageDraw.Draw(ring).ellipse([0, 0, ring.width - 1, ring.height - 1], fill=WHITE)
        ring.alpha_composite(im, (4, 4))
        c[key] = ring
    return c[key]


def emoji(code, size, flip=False, hue=0, angle=0.0):
    key = ("emo", code, int(size), flip, hue, round(angle, 1))
    c = CACHE()
    if key not in c:
        im = Image.open(gc.EMOJI_DIR / f"{code}.png").convert("RGBA").resize((int(size), int(size)), Image.LANCZOS)
        if flip:
            im = ImageOps.mirror(im)
        if hue:
            im = hue_shift(im, hue)
        if angle:
            im = im.rotate(angle, resample=Image.BICUBIC, expand=True)
        if len(c) > 800:
            c.clear()
        c[key] = im
    return c[key]


def hue_shift(im, deg):
    a = im.getchannel("A")
    hsv = np.array(im.convert("RGB").convert("HSV"))
    hsv[..., 0] = (hsv[..., 0].astype(np.int32) + int(deg / 360 * 255)) % 256
    hsv[..., 1] = np.clip(hsv[..., 1].astype(np.int32) * 1.15, 0, 255)
    out = Image.fromarray(hsv, "HSV").convert("RGBA")
    out.putalpha(a)
    return out


def asymmetric(code):
    im = Image.open(gc.EMOJI_DIR / f"{code}.png").convert("RGBA").resize((96, 96))
    a = np.asarray(im, np.float32)
    b = np.asarray(ImageOps.mirror(im), np.float32)
    return float(np.abs(a - b).mean()) > 22


def slide(lt, at=0.0, dur=0.45):
    return ease((lt - at) / dur)


# ============================== drawing: shared screens ==============================
# ============================== look v2 (Rahul's review, 8 Dec): calm nerdy background, game logo, word pops ==============================
SYM_CHARS = list("+−×÷=√%π∑∞½≈≠∆") + list("0123456789") + ["x²", "a+b", "3²", "√9", "7×8", "½"]


class NerdBack:
    """Calm and nerdy: deep navy with graph-paper lines and faint maths symbols drifting slowly upwards."""

    def __init__(self, W, H, seed=3, inner=(30, 54, 98), outer=(9, 17, 38), grid=(150, 190, 255)):
        self.W, self.H = W, H
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        d = np.sqrt(((xx - W * 0.5) / (W * 0.75)) ** 2 + ((yy - H * 0.42) / (H * 0.85)) ** 2)
        k = np.clip(d, 0, 1)[..., None]
        arr = np.array(inner, np.float32) * (1 - k) + np.array(outer, np.float32) * k
        arr += np.random.default_rng(7).uniform(-1.6, 1.6, arr.shape)
        base = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).convert("RGBA")
        g = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gd = ImageDraw.Draw(g)
        for x in range(0, W + 1, 40):
            major = x % 200 == 0
            gd.line([(x, 0), (x, H)], fill=grid + (30 if major else 13,), width=2 if major else 1)
        for y in range(0, H + 1, 40):
            major = y % 200 == 0
            gd.line([(0, y), (W, y)], fill=grid + (30 if major else 13,), width=2 if major else 1)
        base.alpha_composite(g)
        base.alpha_composite(fv.vignette(W, H, 0.5))
        self.base = base
        r = random.Random(seed)
        self.syms = []
        for _ in range(30):
            ch = r.choice(SYM_CHARS)
            size = r.randint(40, 120)
            f = fv.gfont("po", "t", size)
            w = int(f.getlength(ch) + 20)
            spr = Image.new("RGBA", (w, int(size * 1.5)), (0, 0, 0, 0))
            ImageDraw.Draw(spr).text((w / 2, size * 0.75), ch, font=f, anchor="mm", fill=tuple(min(255, c_ + 20) for c_ in grid) + (r.randint(24, 52),))
            spr = spr.rotate(r.uniform(-18, 18), resample=Image.BICUBIC, expand=True)
            self.syms.append((spr, r.uniform(0, W), r.uniform(0, H + 240), r.uniform(6, 15), r.uniform(0, 6.28), r.uniform(0.15, 0.4)))

    def frame(self, tt):
        img = self.base.copy()
        span = self.H + 240
        for spr, x, y0, v, ph, w in self.syms:
            y = (y0 - tt * v) % span - 120
            img.alpha_composite(spr, (int(x + math.sin(tt * w + ph) * 18 - spr.width / 2), int(y - spr.height / 2)))
        return img


JOY_LOOKS = {
    # (diagonal gradient stops, colours of the big soft blobs that drift around)
    "candy": ([(255, 94, 170), (255, 150, 70), (255, 214, 72)], [(64, 224, 208), (168, 85, 247), (255, 255, 255)]),
    "rainbow": ([(124, 58, 237), (236, 72, 153), (251, 146, 60)], [(56, 189, 248), (253, 224, 71), (52, 211, 153)]),
    "sunny": ([(14, 190, 210), (74, 222, 128), (250, 204, 21)], [(244, 114, 182), (251, 146, 60), (255, 255, 255)]),
}


class JoyBack:
    """A joyful, colourful background (Rahul, 8 Dec: "very colorful gradient, not nerdy, joyful"): a bright diagonal
    gradient, big soft colour blobs drifting slowly, bubbles rising and a few twinkling sparkles."""

    def __init__(self, W, H, look="candy", seed=4):
        self.W, self.H = W, H
        stops, blobs = JOY_LOOKS[look]
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        t = np.clip((xx / W) * 0.6 + (yy / H) * 0.4, 0, 1)[..., None]
        c0, c1, c2 = (np.array(c, np.float32) for c in stops)
        arr = np.where(t < 0.5, c0 * (1 - t / 0.5) + c1 * (t / 0.5), c1 * (1 - (t - 0.5) / 0.5) + c2 * ((t - 0.5) / 0.5))
        arr += np.random.default_rng(7).uniform(-1.5, 1.5, arr.shape)
        self.base = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).convert("RGBA")
        r = random.Random(seed)
        self.blobs = []
        for i in range(7):
            rad = r.randint(260, 460)
            col = blobs[i % len(blobs)]
            spr = Image.new("RGBA", (rad * 2 + 200, rad * 2 + 200), (0, 0, 0, 0))
            ImageDraw.Draw(spr).ellipse([100, 100, 100 + rad * 2, 100 + rad * 2], fill=col + (r.randint(70, 110),))
            spr = spr.filter(ImageFilter.GaussianBlur(90))
            self.blobs.append((spr, r.uniform(0, W), r.uniform(0, H), r.uniform(60, 160), r.uniform(0.04, 0.09), r.uniform(0, 6.28)))
        self.bubbles = []
        for _ in range(26):
            rad = r.randint(10, 46)
            spr = Image.new("RGBA", (rad * 2 + 8, rad * 2 + 8), (0, 0, 0, 0))
            d = ImageDraw.Draw(spr)
            d.ellipse([4, 4, 4 + rad * 2, 4 + rad * 2], fill=(255, 255, 255, r.randint(28, 60)), outline=(255, 255, 255, 110), width=2)
            d.ellipse([4 + rad * 0.45, 4 + rad * 0.35, 4 + rad * 0.85, 4 + rad * 0.7], fill=(255, 255, 255, 120))
            self.bubbles.append((spr, r.uniform(0, W), r.uniform(0, H + 200), r.uniform(18, 45), r.uniform(0, 6.28)))
        self.sparks = [(r.uniform(0, W), r.uniform(0, H), r.uniform(0, 6.28), r.uniform(1.2, 2.6)) for _ in range(18)]

    def frame(self, tt):
        img = self.base.copy()
        W, H = self.W, self.H
        for spr, x, y, amp, w, ph in self.blobs:
            img.alpha_composite(spr, (int(x + math.sin(tt * w + ph) * amp - spr.width / 2), int(y + math.cos(tt * w * 0.8 + ph) * amp - spr.height / 2)))
        span = H + 200
        for spr, x, y0, v, ph in self.bubbles:
            y = (y0 - tt * v) % span - 100
            img.alpha_composite(spr, (int(x + math.sin(tt * 0.8 + ph) * 22 - spr.width / 2), int(y - spr.height / 2)))
        d = ImageDraw.Draw(img)
        for x, y, ph, sp in self.sparks:
            a = max(0.0, math.sin(tt * sp + ph))
            if a > 0.05:
                rr = 4 + 10 * a
                d.line([(x - rr, y), (x + rr, y)], fill=(255, 255, 255, int(230 * a)), width=3)
                d.line([(x, y - rr), (x, y + rr)], fill=(255, 255, 255, int(230 * a)), width=3)
        return img


CONTINENTS = [("NORTH AMERICA", -102, 47), ("SOUTH AMERICA", -60, -14), ("EUROPE", 16, 53), ("AFRICA", 19, 4),
              ("ASIA", 92, 47), ("AUSTRALIA", 134, -25)]


class AtlasBack:
    """Guess the Country (Rahul, 8 Dec: "since the background is a world map, it can move slowly throughout the video;
    add continent names"): a deep ocean-blue gradient, and over it the whole world map (Natural Earth, public domain)
    in faint land shapes with its grid and the continent names, panning slowly from right to left and wrapping round."""

    MW = 3300                    # the map's width for 360 degrees (the screen shows about 210 degrees)
    LAT_TOP = 76
    SPEED = 9.0                  # pixels a second

    def __init__(self, W, H, inner=(30, 128, 178), outer=(8, 40, 84)):
        self.W, self.H = W, H
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        d = np.sqrt(((xx - W * 0.5) / (W * 0.72)) ** 2 + ((yy - H * 0.45) / (H * 0.85)) ** 2)
        k = np.clip(d, 0, 1)[..., None]
        arr = np.array(inner, np.float32) * (1 - k) + np.array(outer, np.float32) * k
        arr += np.random.default_rng(7).uniform(-1.6, 1.6, arr.shape)
        self.base = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).convert("RGBA")
        self.vig = fv.vignette(W, H, 0.5)
        MW = self.MW
        sc = MW / 360.0
        X = lambda lon: (lon + 180) * sc
        Y = lambda lat: (self.LAT_TOP - lat) * sc
        kk = 2
        m = Image.new("RGBA", (MW * kk, H * kk), (0, 0, 0, 0))
        d = ImageDraw.Draw(m)
        for lon in range(-180, 180, 15):                       # the grid, moving with the map
            d.line([(X(lon) * kk, 0), (X(lon) * kk, H * kk)], fill=(200, 235, 255, 30 if lon % 45 == 0 else 15), width=2 * kk if lon % 45 == 0 else kk)
        for lat in range(-60, 90, 15):
            d.line([(0, Y(lat) * kk), (MW * kk, Y(lat) * kk)], fill=(200, 235, 255, 34 if lat == 0 else 15), width=2 * kk if lat == 0 else kk)
        data = json.loads((gc.GAMES_DIR / "geo" / "ne_50m_admin_0_countries.geojson").read_text(encoding="utf-8"))
        land = Image.new("RGBA", m.size, (0, 0, 0, 0))
        ld = ImageDraw.Draw(land)
        for f in data["features"]:
            g = f["geometry"]
            if not g:
                continue
            polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
            for poly in polys:
                pts = [(X(x) * kk, Y(y) * kk) for x, y in poly[0]]
                if len(pts) > 2:
                    ld.polygon(pts, fill=(225, 245, 255, 44), outline=(235, 250, 255, 90))
        m.alpha_composite(land)
        m = m.resize((MW, H), Image.LANCZOS)
        for name, lon, lat in CONTINENTS:                      # the continent names, spaced out and faint
            f = gf("t", 64)
            spaced = " ".join(name)
            tw = int(f.getlength(spaced)) + 40
            spr = Image.new("RGBA", (tw, 110), (0, 0, 0, 0))
            ImageDraw.Draw(spr).text((tw / 2, 55), spaced, font=f, anchor="mm", fill=(240, 250, 255, 70))
            m.alpha_composite(spr, (int(X(lon) - tw / 2), int(Y(lat) - 55)))
        self.strip = Image.new("RGBA", (MW + W, H), (0, 0, 0, 0))     # the map, plus its start again, so it wraps without a seam
        self.strip.alpha_composite(m, (0, 0))
        self.strip.alpha_composite(m.crop((0, 0, W, H)), (MW, 0))
        self.x0 = X(40) - W / 2                                # starts over Africa, Europe and Asia

    def frame(self, tt):
        img = self.base.copy()
        x = int(self.x0 + tt * self.SPEED) % self.MW
        img.alpha_composite(self.strip.crop((x, 0, x + self.W, self.H)))
        img.alpha_composite(self.vig)
        return img


class AuroraBack:
    """The Slow Change: a deep night-blue sky with soft green, teal and violet aurora ribbons waving very slowly,
    and a few faint twinkling stars. Calm, so the eye stays on the scene."""

    def __init__(self, W, H, seed=8):
        self.W, self.H = W, H
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        t = (yy / H)[..., None]
        top, bot = np.array((10, 16, 46), np.float32), np.array((18, 44, 70), np.float32)
        arr = top * (1 - t) + bot * t + np.random.default_rng(7).uniform(-1.4, 1.4, (H, W, 3))
        self.base = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).convert("RGBA")
        r = random.Random(seed)
        st = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sd = ImageDraw.Draw(st)
        self.stars = []
        for _ in range(70):
            x, y, rr = r.uniform(0, W), r.uniform(0, H), r.uniform(1, 2.6)
            self.stars.append((x, y, rr, r.uniform(0, 6.28), r.uniform(0.6, 1.6)))
        self.ribbons = []
        for i, col in enumerate([(64, 255, 170), (40, 210, 230), (170, 110, 255)]):
            spr = Image.new("RGBA", (W + 400, 520), (0, 0, 0, 0))
            d = ImageDraw.Draw(spr)
            for x in range(0, W + 400, 6):
                yc = 260 + math.sin(x / 260 + i * 1.7) * 90 + math.sin(x / 97 + i) * 26
                hgt = 110 + 60 * math.sin(x / 180 + i * 2.3)
                d.line([(x, yc - hgt), (x, yc + hgt * 0.35)], fill=col + (60,), width=6)
            spr = spr.filter(ImageFilter.GaussianBlur(38))
            self.ribbons.append((spr, 120 + i * 210, r.uniform(0, 6.28), r.uniform(0.05, 0.09)))

    def frame(self, tt):
        img = self.base.copy()
        for spr, y, ph, w in self.ribbons:
            x = -200 + math.sin(tt * w + ph) * 160
            img.alpha_composite(spr, (int(x), int(y + math.sin(tt * w * 1.3 + ph) * 30 - spr.height / 2)))
        d = ImageDraw.Draw(img)
        for x, y, rr, ph, sp in self.stars:
            a = int(110 + 110 * math.sin(tt * sp + ph))
            d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=(255, 255, 255, max(30, a)))
        return img


class ShardBack:
    """Broken Mirror: a deep violet room full of floating mirror shards. Each shard is a pale glassy polygon with a
    bright edge, drifting and turning slowly; a soft gleam sweeps across the screen every few seconds."""

    def __init__(self, W, H, seed=21):
        self.W, self.H = W, H
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        d = np.sqrt(((xx - W * 0.5) / (W * 0.7)) ** 2 + ((yy - H * 0.45) / (H * 0.85)) ** 2)
        k = np.clip(d, 0, 1)[..., None]
        arr = np.array((72, 44, 138), np.float32) * (1 - k) + np.array((16, 8, 40), np.float32) * k
        arr += np.random.default_rng(7).uniform(-1.5, 1.5, arr.shape)
        self.base = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).convert("RGBA")
        r = random.Random(seed)
        self.shards = []
        for _ in range(16):
            sz = r.randint(90, 260)
            n = r.choice([3, 4, 4, 5])
            pts = sorted(((r.uniform(0, 6.28), r.uniform(0.55, 1.0)) for _ in range(n)))
            poly = [(sz + math.cos(a) * sz * rr, sz + math.sin(a) * sz * rr) for a, rr in pts]
            spr = Image.new("RGBA", (sz * 2, sz * 2), (0, 0, 0, 0))
            dd = ImageDraw.Draw(spr)
            dd.polygon(poly, fill=(210, 220, 255, r.randint(18, 34)))
            dd.line(poly + [poly[0]], fill=(235, 240, 255, r.randint(70, 120)), width=3)
            dd.line([poly[0], poly[len(poly) // 2]], fill=(255, 255, 255, 40), width=2)        # a crack line inside
            self.shards.append((spr, r.uniform(0, W), r.uniform(0, H), r.uniform(0, 360), r.uniform(-6, 6), r.uniform(10, 26), r.uniform(0, 6.28)))
        self.sparks = [(r.uniform(0, W), r.uniform(0, H), r.uniform(0, 6.28), r.uniform(1.0, 2.2)) for _ in range(22)]

    def frame(self, tt):
        img = self.base.copy()
        for spr, x, y, a0, w, amp, ph in self.shards:
            im = spr.rotate(a0 + w * tt, resample=Image.BICUBIC)
            img.alpha_composite(im, (int(x + math.sin(tt * 0.15 + ph) * amp - im.width / 2), int(y + math.cos(tt * 0.12 + ph) * amp - im.height / 2)))
        ph = (tt % 7.0) / 7.0                                   # the gleam
        if ph < 0.35:
            g = Image.new("RGBA", img.size, (0, 0, 0, 0))
            x = -400 + (self.W + 800) * ph / 0.35
            ImageDraw.Draw(g).polygon([(x, 0), (x + 120, 0), (x - 280, self.H), (x - 400, self.H)], fill=(255, 255, 255, 26))
            img.alpha_composite(g.filter(ImageFilter.GaussianBlur(30)))
        d = ImageDraw.Draw(img)
        for x, y, p_, sp in self.sparks:
            a = max(0.0, math.sin(tt * sp + p_))
            if a > 0.1:
                rr = 3 + 8 * a
                d.line([(x - rr, y), (x + rr, y)], fill=(255, 255, 255, int(200 * a)), width=2)
                d.line([(x, y - rr), (x, y + rr)], fill=(255, 255, 255, int(200 * a)), width=2)
        return img


class ImageBack:
    """A picture Rahul chose as a game's background (11 Dec, The Slow Change: a rainbow umbrella). It zooms in and
    out very slowly so the screen never looks frozen, with a soft darkening towards the edges so the yellow titles
    and white cards on top stay easy to read."""

    def __init__(self, W, H, path, dim=0.22, zoom=0.05, period=40.0):
        self.W, self.H, self.zoom, self.period = W, H, zoom, period
        im = Image.open(path).convert("RGB")
        sc = max(W / im.width, H / im.height) * (1 + zoom)
        self.big = im.resize((int(im.width * sc + 1), int(im.height * sc + 1)), Image.LANCZOS)
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        d = np.sqrt(((xx - W / 2) / (W * 0.62)) ** 2 + ((yy - H / 2) / (H * 0.62)) ** 2)
        a = np.clip(dim + 0.35 * np.clip(d - 0.55, 0, 1), 0, 0.6) * 255
        self.shade = Image.new("RGBA", (W, H), (12, 8, 30, 0))
        self.shade.putalpha(Image.fromarray(a.astype(np.uint8)))

    def frame(self, tt):
        k = (1 - math.cos(2 * math.pi * tt / self.period)) / 2            # 0 -> 1 -> 0, very slowly
        sc = 1 / (1 + self.zoom) * (1 + self.zoom * k)
        w, h = int(self.W / sc / (1 + self.zoom) * (1 + self.zoom)), 0
        cw, ch = self.big.width / (1 + self.zoom * k), self.big.height / (1 + self.zoom * k)
        x0, y0 = (self.big.width - cw) / 2, (self.big.height - ch) / 2
        img = self.big.crop((int(x0), int(y0), int(x0 + cw), int(y0 + ch))).resize((self.W, self.H), Image.BILINEAR).convert("RGBA")
        img.alpha_composite(self.shade)
        return img


class ArcadeBack:
    """Game look 1, "arcade": a retro neon night. A deep purple sky, a glowing striped sun on the horizon and a neon
    grid floor rolling slowly towards you, like an old arcade racing game."""

    def __init__(self, W, H):
        self.W, self.H = W, H
        hz = int(H * 0.56)
        self.hz = hz
        sky = Image.fromarray(np.clip(np.array((22, 6, 52), np.float32) * (1 - np.linspace(0, 1, hz)[:, None, None])
                                      + np.array((120, 30, 120), np.float32) * np.linspace(0, 1, hz)[:, None, None], 0, 255).repeat(W, 1).astype(np.uint8)).convert("RGBA")
        base = Image.new("RGBA", (W, H), (14, 4, 34, 255))
        base.alpha_composite(sky, (0, 0))
        r = random.Random(4)
        d = ImageDraw.Draw(base)
        for _ in range(120):
            x, y, rr = r.uniform(0, W), r.uniform(0, hz - 60), r.uniform(0.8, 2.2)
            d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=(255, 255, 255, r.randint(90, 220)))
        sun = Image.new("RGBA", (520, 520), (0, 0, 0, 0))
        ys = np.linspace(0, 1, 520)[:, None, None]
        grad = (np.array((255, 220, 90), np.float32) * (1 - ys) + np.array((255, 60, 160), np.float32) * ys).repeat(520, 1)
        g = Image.fromarray(grad.astype(np.uint8)).convert("RGBA")
        m = Image.new("L", (520, 520), 0)
        dm = ImageDraw.Draw(m)
        dm.ellipse([0, 0, 519, 519], fill=255)
        for i, yb in enumerate(range(270, 520, 34)):
            dm.rectangle([0, yb, 520, yb + 6 + i * 2], fill=0)
        g.putalpha(m)
        glow = Image.new("RGBA", (800, 800), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse([100, 100, 700, 700], fill=(255, 80, 170, 110))
        base.alpha_composite(glow.filter(ImageFilter.GaussianBlur(60)), (W // 2 - 400, hz - 520))
        base.alpha_composite(g, (W // 2 - 260, hz - 330))
        d = ImageDraw.Draw(base)
        d.rectangle([0, hz, W, H], fill=(18, 4, 40))
        for i in range(-14, 15):                                 # the floor's lines towards the sun
            d.line([(W / 2 + i * 34, hz), (W / 2 + i * 260, H)], fill=(0, 230, 255, 200), width=3)
        d.line([(0, hz), (W, hz)], fill=(255, 120, 220), width=4)
        self.base = base

    def frame(self, tt):
        img = self.base.copy()
        d = ImageDraw.Draw(img)
        hz, H = self.hz, self.H
        ph = (tt * 0.35) % 1.0
        for j in range(14):                                       # the grid's cross lines roll towards you
            u = (j + ph) / 14
            y = hz + (H - hz) * u ** 2.2
            d.line([(0, y), (self.W, y)], fill=(0, 230, 255, int(80 + 150 * u)), width=2 + int(3 * u))
        return img


class PixelBack:
    """Game look 2, "pixel": a bright 8-bit sky. Blocky clouds drift, pixel hills, and gold coins and stars float in
    the air like in a platform game."""

    def __init__(self, W, H, px=12):
        self.W, self.H, self.px = W, H, px
        base = Image.new("RGBA", (W // px, H // px), (92, 148, 252, 255))
        d = ImageDraw.Draw(base)
        w, h = base.size
        for i, (col, top, amp) in enumerate([((60, 168, 80), 0.64, 6), ((40, 140, 60), 0.74, 5)]):
            for x in range(w):
                y = int(h * top + amp * math.sin(x / (9 + i * 4) + i))
                d.line([(x, y), (x, h)], fill=col)
        d.rectangle([0, int(h * 0.88), w, h], fill=(176, 110, 60))
        for x in range(0, w, 2):
            d.point((x, int(h * 0.88)), fill=(120, 200, 90))
        self.base = base.resize((W, H), Image.NEAREST)
        r = random.Random(6)
        self.clouds = []
        for _ in range(6):
            c = Image.new("RGBA", (16, 6), (0, 0, 0, 0))
            dc = ImageDraw.Draw(c)
            dc.rectangle([3, 0, 12, 5], fill=(255, 255, 255, 255)); dc.rectangle([0, 2, 15, 5], fill=(255, 255, 255, 255))
            c = c.resize((16 * px, 6 * px), Image.NEAREST)
            self.clouds.append((c, r.uniform(0, W), r.uniform(40, H * 0.4), r.uniform(10, 22)))
        coin = Image.new("RGBA", (7, 7), (0, 0, 0, 0))
        dco = ImageDraw.Draw(coin)
        dco.rectangle([2, 0, 4, 6], fill=(255, 200, 40)); dco.rectangle([1, 1, 5, 5], fill=(255, 200, 40)); dco.rectangle([3, 1, 3, 5], fill=(255, 240, 150))
        self.coin = coin.resize((7 * px, 7 * px), Image.NEAREST)
        self.coins = [(r.uniform(80, W - 80), r.uniform(H * 0.2, H * 0.55), r.uniform(0, 6.28)) for _ in range(9)]

    def frame(self, tt):
        img = self.base.copy()
        for c, x, y, v in self.clouds:
            img.alpha_composite(c, (int((x + tt * v) % (self.W + 200) - 200), int(y)))
        for x, y, ph in self.coins:
            img.alpha_composite(self.coin, (int(x), int(y + math.sin(tt * 2 + ph) * 12) // self.px * self.px))
        return img


class IconsBack:
    """Game look 3, "game icons": a deep blue game-lobby with a fine dot pattern, and game icons (controllers,
    joysticks, dice, trophies, puzzle pieces, coins) drifting slowly upwards."""

    ICONS = ["1f3ae", "1f579", "1f3b2", "1f3c6", "1f9e9", "1fa99", "2b50", "1f47e", "1f3af", "1f48e"]

    def __init__(self, W, H, seed=12):
        self.W, self.H = W, H
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        dd = np.sqrt(((xx - W * 0.5) / (W * 0.7)) ** 2 + ((yy - H * 0.45) / (H * 0.85)) ** 2)
        k = np.clip(dd, 0, 1)[..., None]
        arr = np.array((40, 52, 150), np.float32) * (1 - k) + np.array((12, 14, 52), np.float32) * k
        base = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).convert("RGBA")
        d = ImageDraw.Draw(base)
        for y in range(0, H, 36):
            for x in range((y // 36 % 2) * 18, W, 36):
                d.ellipse([x - 2, y - 2, x + 2, y + 2], fill=(140, 160, 255, 40))
        self.base = base
        r = random.Random(seed)
        self.icons = []
        for i in range(24):
            code = self.ICONS[i % len(self.ICONS)]
            sz = r.randint(70, 140)
            im = Image.open(gc.EMOJI_DIR / f"{code}.png").convert("RGBA").resize((sz, sz), Image.LANCZOS).rotate(r.uniform(-20, 20), expand=True)
            im = fade(im, r.uniform(0.22, 0.38))
            self.icons.append((im, r.uniform(0, W), r.uniform(0, H + 240), r.uniform(8, 16), r.uniform(0, 6.28)))

    def frame(self, tt):
        img = self.base.copy()
        span = self.H + 240
        for im, x, y0, v, ph in self.icons:
            y = (y0 - tt * v) % span - 120
            img.alpha_composite(im, (int(x + math.sin(tt * 0.4 + ph) * 20 - im.width / 2), int(y - im.height / 2)))
        return img


def bullseye(d, number=None):
    """A target board (red and white rings); with a number in a white centre for the how-to card."""
    key = ("bull", int(d), number)
    c = CACHE()
    if key in c:
        return c[key]
    k = 3
    s = int(d * k)
    m = int(s * 0.12)
    out = Image.new("RGBA", (s + 2 * m, s + 2 * m), (0, 0, 0, 0))
    sh = Image.new("RGBA", out.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([m, m + s * 0.05, m + s, m + s * 1.05], fill=(0, 0, 0, 120))
    out.alpha_composite(sh.filter(ImageFilter.GaussianBlur(s * 0.04)))
    dd = ImageDraw.Draw(out)
    cols = [(229, 57, 53), WHITE, (229, 57, 53), WHITE, (229, 57, 53)]
    for i, col in enumerate(cols):
        r_ = s / 2 * (1 - i * 0.18)
        dd.ellipse([m + s / 2 - r_, m + s / 2 - r_, m + s / 2 + r_, m + s / 2 + r_], fill=col)
    dd.ellipse([m, m, m + s, m + s], outline=(140, 20, 24), width=int(s * 0.02))
    if number is not None:
        r_ = s * 0.27
        dd.ellipse([m + s / 2 - r_, m + s / 2 - r_, m + s / 2 + r_, m + s / 2 + r_], fill=WHITE, outline=(140, 20, 24), width=int(s * 0.015))
        txt = str(number)
        f = gf("t", s * (0.30 if len(txt) <= 2 else 0.22))
        dd.text((m + s / 2, m + s / 2 + s * 0.01), txt, font=f, anchor="mm", fill=INKC)
    out = out.resize((out.width // k, out.height // k), Image.LANCZOS)
    c[key] = out
    return out


def game_logo(h, number=None):
    """The Make the Target logo (Rahul, 8 Dec: the game's own logo instead of its name in a pill): a target
    board beside "MAKE THE / TARGET" on a dark plate with a gold rim. The board's centre shows a number
    (Rahul: numbers changing in random order in the intro, instead of a dart)."""
    game = S.get("GAME", "target")
    key = ("glogo", game, int(h), number)
    c = CACHE()
    if key in c:
        return c[key]
    k = 2
    H = int(h * k)
    top_word, big_word = {"speed": ("SPEED", "MATHS"), "memory": ("MEMORY", "CHAIN"), "country": ("GUESS THE", "COUNTRY"), "slow": ("THE SLOW", "CHANGE"), "mirror": ("BROKEN", "MIRROR")}.get(game, ("MAKE THE", "TARGET"))
    f1, f2 = gf("t", H * 0.24), gf("t", H * 0.46)
    tw = max(f1.getlength(top_word), f2.getlength(big_word))
    Wp = int(H * 1.05 + tw + H * 0.35)
    plate_cols = {"speed": ((74, 40, 128), (28, 12, 58)), "memory": ((22, 96, 108), (8, 36, 44)), "country": ((22, 104, 160), (8, 40, 80)), "slow": ((24, 110, 100), (8, 42, 44)), "mirror": ((92, 62, 168), (34, 20, 74))}.get(game, ((34, 58, 104), (14, 26, 56)))
    plate = rich_box(Wp, H, H // 2, plate_cols[0], plate_cols[1], GOLD, max(4, int(H * 0.05)))
    out = plate.copy()
    m = 46
    tb = (bolt_disc(H * 0.92) if game == "speed" else chain_disc(H * 0.92) if game == "memory" else globe_disc(H * 0.92) if game == "country" else snail_disc(H * 0.92) if game == "slow" else mirror_disc(H * 0.92) if game == "mirror"
          else bullseye(H * 0.92, number))
    out.alpha_composite(tb, (int(m + H * 0.52 - tb.width / 2), int(m + H / 2 - tb.height / 2)))
    x = m + H * 1.08
    d = ImageDraw.Draw(out)
    sw = max(2, int(H * 0.035))
    d.text((x, m + H * 0.30), top_word, font=f1, anchor="lm", fill=GOLD, stroke_width=sw, stroke_fill=(11, 24, 48))
    d.text((x, m + H * 0.66), big_word, font=f2, anchor="lm", fill=WHITE, stroke_width=sw + 2, stroke_fill=(11, 24, 48))
    out = out.resize((out.width // k, out.height // k), Image.LANCZOS)
    c[key] = out
    return out


def logo_number(tt):
    """A random number that changes about 6 times a second (the intro's logo)."""
    return random.Random(int(tt * 6) * 7919).randint(1, 99)


def has_game_logo():
    return S.get("GAME") in ("target", "speed", "memory", "country", "slow", "mirror")


def chain_disc(d):
    """Memory Chain's badge (Rahul, 8 Dec: its own icon, not a brain): three glossy colour tiles, red, blue and
    green, linked by a chain line, in a white disc with a gold rim."""
    key = ("chaindisc", int(d))
    c = CACHE()
    if key not in c:
        k = 2
        s_ = int(d * k)
        m_ = int(s_ * 0.12)
        out = Image.new("RGBA", (s_ + 2 * m_, s_ + 2 * m_), (0, 0, 0, 0))
        sh = Image.new("RGBA", out.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).ellipse([m_, m_ + s_ * 0.05, m_ + s_, m_ + s_ * 1.05], fill=(0, 0, 0, 120))
        out.alpha_composite(sh.filter(ImageFilter.GaussianBlur(s_ * 0.04)))
        dd = ImageDraw.Draw(out)
        dd.ellipse([m_, m_, m_ + s_, m_ + s_], fill=WHITE, outline=GOLD, width=int(s_ * 0.06))
        cx, cy = m_ + s_ / 2, m_ + s_ / 2
        pts = [(cx - s_ * 0.25, cy + s_ * 0.13), (cx, cy - s_ * 0.15), (cx + s_ * 0.25, cy + s_ * 0.13)]
        dd.line(pts, fill=(40, 30, 70), width=int(s_ * 0.07), joint="curve")
        for p_ in pts:
            dd.ellipse([p_[0] - s_ * 0.05, p_[1] - s_ * 0.05, p_[0] + s_ * 0.05, p_[1] + s_ * 0.05], outline=(40, 30, 70), width=int(s_ * 0.025))
        for p_, col in zip(pts, [(229, 57, 53), (30, 136, 229), (67, 160, 71)]):
            t = rich_cell(col, s_ * 0.3)
            out.alpha_composite(t, (int(p_[0] - t.width / 2), int(p_[1] - t.height / 2)))
        c[key] = out.resize((out.width // k, out.height // k), Image.LANCZOS)
    return c[key]


def globe_disc(d):
    """Guess the Country's badge: the globe with a magnifying glass over it, in a white disc with a gold rim."""
    key = ("globedisc", int(d))
    c = CACHE()
    if key not in c:
        out = bolt_disc(d, "1f30d").copy()
        k = out.width / (d * 1.24)
        mg = Image.open(gc.EMOJI_DIR / "1f50d.png").convert("RGBA").resize((int(d * 0.5), int(d * 0.5)), Image.LANCZOS)
        out.alpha_composite(mg, (int(out.width * 0.56), int(out.height * 0.52)))
        c[key] = out
    return c[key]


def mirror_disc(d):
    """Broken Mirror's badge: a hand mirror with a crack across its glass, in a white disc with a gold rim."""
    key = ("mirrordisc", int(d))
    c = CACHE()
    if key not in c:
        out = bolt_disc(d, "1fa9e").copy()
        dd = ImageDraw.Draw(out)
        cx, cy, k = out.width * 0.47, out.height * 0.40, d / 100
        for a, ln in ((-30, 26), (40, 22), (150, 24), (220, 18), (95, 15)):
            ex, ey = cx + math.cos(math.radians(a)) * ln * k, cy + math.sin(math.radians(a)) * ln * k
            dd.line([(cx, cy), (ex, ey)], fill=(40, 30, 70), width=max(2, int(2.6 * k)))
            dd.line([(cx, cy), (ex, ey)], fill=(255, 255, 255), width=max(1, int(1.2 * k)))
        c[key] = out
    return c[key]


def snail_disc(d):
    """The Slow Change's badge: a snail, with a pair of watching eyes above it, in a white disc with a gold rim."""
    key = ("snaildisc", int(d))
    c = CACHE()
    if key not in c:
        out = bolt_disc(d, "1f40c").copy()
        ey = Image.open(gc.EMOJI_DIR / "1f440.png").convert("RGBA").resize((int(d * 0.46), int(d * 0.46)), Image.LANCZOS)
        out.alpha_composite(ey, (int(out.width * 0.52), int(out.height * 0.08)))
        c[key] = out
    return c[key]


def bolt_disc(d, code="26a1"):
    """A game's badge: an emoji (Speed Maths: a lightning bolt) in a white disc with a gold rim."""
    key = ("bolt", int(d), code)
    c = CACHE()
    if key not in c:
        k = 2
        s_ = int(d * k)
        m_ = int(s_ * 0.12)
        out = Image.new("RGBA", (s_ + 2 * m_, s_ + 2 * m_), (0, 0, 0, 0))
        sh = Image.new("RGBA", out.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).ellipse([m_, m_ + s_ * 0.05, m_ + s_, m_ + s_ * 1.05], fill=(0, 0, 0, 120))
        out.alpha_composite(sh.filter(ImageFilter.GaussianBlur(s_ * 0.04)))
        ImageDraw.Draw(out).ellipse([m_, m_, m_ + s_, m_ + s_], fill=WHITE, outline=GOLD, width=int(s_ * 0.06))
        b = Image.open(gc.EMOJI_DIR / f"{code}.png").convert("RGBA").resize((int(s_ * 0.72), int(s_ * 0.72)), Image.LANCZOS)
        out.alpha_composite(b, (int(m_ + s_ / 2 - b.width / 2), int(m_ + s_ / 2 - b.height / 2)))
        c[key] = out.resize((out.width // k, out.height // k), Image.LANCZOS)
    return c[key]


def pop_words(img, text, size, color, cx, cy, t0, tt, maxw, stagger=0.07, line_h=1.22, alpha=1.0, ink=False):
    """Text whose words pop in one after another (Rahul, 8 Dec: "make texts pop animation")."""
    lines = _wrap_lines(text, size, maxw)
    f = gf("t", size)
    space = f.getlength(" ")
    y = cy - (len(lines) - 1) * size * line_h / 2
    i = 0
    for ln in lines:
        words_ = ln.split()
        widths = [f.getlength(w) for w in words_]
        x = cx - (sum(widths) + space * (len(words_) - 1)) / 2
        for w, wd in zip(words_, widths):
            k = clamp01((tt - t0 - i * stagger) / 0.32)
            if k > 0:
                spr = ink_text(w, size, color) if ink else big_text(w, size, color)
                paste_c(img, spr, x + wd / 2, y + (1 - ease(k)) * 34, max(0.05, pop(k)), alpha * clamp01(k * 3))
            x += wd + space
            i += 1
        y += size * line_h


def big_text_f(text, size, color, fid):
    """big_text in another of the engine's fonts ("fr" Fredoka, "ls" League Spartan, "po" Poppins)."""
    old = S.get("FONT")
    S["FONT"] = fid
    try:
        return big_text(text, size, color)
    finally:
        S["FONT"] = old


def letter_wave(img, text, size, color, cx, cy, t0, tt, stagger=0.045, fid=None, alpha=1.0, scale=1.0, tilt=0.0):
    """Big title whose letters drop (and pop) in one by one, then keep a gentle wave."""
    fid = fid or S.get("FONT", "po")
    f = fv.gfont(fid, "t", size)
    total = f.getlength(text) * scale
    x = cx - total / 2
    for i, ch in enumerate(text):
        wd = f.getlength(ch) * scale
        if ch != " ":
            k = clamp01((tt - t0 - i * stagger) / 0.35)
            if k > 0:
                wave = math.sin((tt - t0) * 5 - i * 0.55) * 7 if k >= 1 else 0
                paste_c(img, big_text_f(ch, size, color, fid), x + wd / 2, cy - (1 - ease(k)) * 90 + wave, max(0.05, pop(k)) * scale,
                        clamp01(k * 3) * alpha, (1 - ease(k)) * tilt)
        x += wd


def round_splash(img, e, tt, pill_text, title=None):
    """ROUND n: its letters pop in one by one in the rounded Fredoka font, tilting into place (Rahul, 8 Dec),
    with the level underneath; then it all grows a little and fades as the round comes in."""
    lt = tt - e["start"]
    if lt >= 1.1:
        return
    W = S["W"]
    kout = clamp01((lt - 0.8) / 0.3)
    letter_wave(img, title or f"ROUND {e['r'] + 1}", 200, S["HI"], W / 2, 470, e["start"], tt, stagger=0.05, fid="fr", alpha=1 - kout, scale=1 + 0.25 * kout, tilt=-30)
    paste_c(img, pill_sprite(pill_text, 44), W / 2, 650, max(0.05, pop(clamp01((lt - 0.35) / 0.35))), 1 - kout)


def lets_go(img, cx, cy, tt, t0):
    """LET'S GO!: a big glossy green button that bounces in with a rocket and a burst of confetti."""
    k = clamp01((tt - t0) / 0.4)
    if k <= 0:
        return
    key = ("letsgo",)
    c = CACHE()
    if key not in c:
        b = rich_box(600, 150, 75, (90, 232, 150), (20, 150, 70), WHITE, 8, GREEN).copy()
        paste_c(b, text_sprite([("LET'S GO!", WHITE)], 92, 12, "t"), b.width / 2, b.height / 2)
        c[key] = b
    paste_c(img, c[key], cx, cy, max(0.05, pop(k)) * (1 + 0.035 * math.sin(tt * 8)), 1.0, math.sin(tt * 6) * 2.5 * k)
    kr = ease(clamp01((tt - t0) / 0.6))
    paste_c(img, emoji("1f680", 130), cx - 560 + kr * 150, cy + math.sin(tt * 9) * 6, max(0.05, pop(k)), 1.0, 0)
    confetti(img, cx, cy - 20, tt - t0 - 0.05, seed=21, n=60, power=0.9)


def draw_hud(img, e, tt):
    if has_game_logo():
        rds = S["CONTENT"].get("rounds") or []
        gl = game_logo(78, rds[e["r"]].get("target") if e.get("kind") == "target" and e.get("r", 99) < len(rds) else None)
        paste_c(img, gl, 140 - 23 + gl.width / 2, 70)
    else:
        spr = pill_sprite(S["TITLE"], 30)
        paste_c(img, spr, 140 + spr.width / 2, 70)
    parts = []
    if e.get("level"):
        parts.append(f"LEVEL {e['level']}")
    if e.get("n"):
        idx = e.get("r", e.get("step", e.get("c", 0))) + 1
        lab = {"memory": "STEP", "country": "COUNTRY"}.get(e["kind"], "ROUND")
        parts.append(f"{lab} {idx}/{e['n']}")
    x = S["W"] - 46
    for p in reversed(parts):
        spr = pill_sprite(p, 42, fill=S["HI"] if p.startswith("LEVEL") else WHITE)
        paste_c(img, spr, x - spr.width / 2, 72)
        x -= spr.width + 18


def draw_logo(img, tt):
    """The channel logo in the top-left corner of every screen (Rahul, 8 Dec), with a slow gentle sway."""
    paste_c(img, logo_sprite(96), 78, 70, 1.0, 1.0, math.sin(tt * 1.3) * 3)


def rich_box(w, h, radius, top, bottom, border=WHITE, bw=6, glow=None):
    """A glossy card: vertical gradient, white rim, a soft shine on the top half, a deep shadow; cached."""
    key = ("rich", int(w), int(h), radius, top, bottom, border, bw, glow)
    c = CACHE()
    if key in c:
        return c[key]
    m = 46
    W2, H2 = int(w) + 2 * m, int(h) + 2 * m
    spr = Image.new("RGBA", (W2, H2), (0, 0, 0, 0))
    sh = Image.new("RGBA", spr.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    if glow:
        sd.rounded_rectangle([m - 6, m - 6, m + w + 6, m + h + 6], radius + 6, fill=glow + (150,))
    sd.rounded_rectangle([m, m + 16, m + w, m + h + 16], radius, fill=(0, 0, 0, 120))
    spr.alpha_composite(sh.filter(ImageFilter.GaussianBlur(16)))
    ys = np.linspace(0, 1, int(h))[:, None, None]
    grad = (np.array(top, np.float32) * (1 - ys) + np.array(bottom, np.float32) * ys)
    body = Image.fromarray(np.repeat(grad, int(w), axis=1).astype(np.uint8)).convert("RGBA")
    mask = Image.new("L", (int(w), int(h)), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, int(w) - 1, int(h) - 1], radius, fill=255)
    shine = Image.new("RGBA", body.size, (0, 0, 0, 0))
    ImageDraw.Draw(shine).rounded_rectangle([bw + 4, bw + 4, int(w) - bw - 5, int(h * 0.46)], max(4, radius - bw), fill=(255, 255, 255, 46))
    body.alpha_composite(shine)
    body.putalpha(mask)
    spr.alpha_composite(body, (m, m))
    if bw:
        ImageDraw.Draw(spr).rounded_rectangle([m, m, m + w - 1, m + h - 1], radius, outline=border + (255,), width=bw)
    c[key] = spr
    return spr


def confetti(img, cx, cy, t, seed=1, n=46, power=1.0):
    """A burst of confetti from (cx, cy), t seconds after it starts (gone after ~1.6 s)."""
    if t < 0 or t > 1.7:
        return
    r = random.Random(seed)
    d = ImageDraw.Draw(img)
    cols = [GOLD, GREEN, (0, 194, 255), (255, 92, 141), WHITE, (255, 140, 0)]
    a = int(255 * clamp01((1.7 - t) / 0.5))
    for _ in range(n):
        ang = r.uniform(-math.pi * 0.95, -math.pi * 0.05)
        sp = r.uniform(500, 1100) * power
        x = cx + math.cos(ang) * sp * t
        y = cy + math.sin(ang) * sp * t + 900 * t * t
        s = r.uniform(9, 17)
        rot = r.uniform(0, 6.28) + t * r.uniform(-9, 9)
        col = r.choice(cols)
        pts = [(x + math.cos(rot + k * math.pi / 2 + (0.5 if k % 2 else 0)) * s * (1 if k % 2 == 0 else 0.55),
                y + math.sin(rot + k * math.pi / 2 + (0.5 if k % 2 else 0)) * s * (1 if k % 2 == 0 else 0.55)) for k in range(4)]
        d.polygon(pts, fill=col + (a,))


def intro_visual(img, i, emo, cx, cy, tt, cue):
    """What sits on each how-to card. Make the Target (Rahul, 8 Dec): a target board with round 1's number,
    then round 1's right equation; other games: their emoji."""
    k = max(0.05, pop(clamp01((tt - cue - 0.15) / 0.4)))
    bob = math.sin(tt * 4 + i) * 6
    if S["GAME"] == "target" and i < 2:
        rd = S["CONTENT"]["rounds"][0]
        if i == 0:
            paste_c(img, bullseye(210, rd["target"]), cx, cy + bob, k, 1.0, math.sin(tt * 2) * 3)
            return
        ok = rd["options"][rd["answer"]]
        card = rich_box(380, 150, 28, (255, 255, 255), (232, 255, 240), GREEN, 6)
        paste_c(img, card, cx, cy + bob, k)
        paste_c(img, ink_text(ok["eq"], 56, INKC, 330), cx, cy - 22 + bob, k)
        paste_c(img, ink_text(f"= {rd['target']}", 46, GREEN2), cx, cy + 36 + bob, k)
        return
    if S["GAME"] == "slow" and i == 1:
        # the snail slowly changes colour and grows and shrinks, so viewers see what "slowly changes" means
        ph = max(0.0, tt - cue)
        hue = int((ph * 40) % 360)
        sz = int(170 * (1 + 0.22 * math.sin(ph * 1.3)))
        paste_c(img, emoji("1f40c", sz, hue=hue // 10 * 10), cx, cy + bob, k)
        return
    if S["GAME"] == "slow" and i == 2:
        # the same snail twice, in two colours; the changed one is circled
        paste_c(img, emoji("1f40c", 120), cx - 85, cy + bob, k)
        paste_c(img, emoji("1f40c", 120, hue=150), cx + 85, cy + bob, k)
        kr = clamp01((tt - cue - 0.7) / 0.35)
        if kr > 0:
            ring = Image.new("RGBA", img.size, (0, 0, 0, 0))
            rr = 82 + 5 * math.sin(tt * 6)
            ImageDraw.Draw(ring).ellipse([cx + 85 - rr, cy + bob - rr, cx + 85 + rr, cy + bob + rr], outline=RED + (int(255 * kr),), width=9)
            img.alpha_composite(ring)
        return
    if S["GAME"] == "memory" and i == 0:
        # three colours popping in, one after another, again and again
        seq = [(229, 57, 53), (30, 136, 229), (67, 160, 71)]
        ph = max(0.0, tt - cue) % 2.4
        for j_, col in enumerate(seq):
            kk = clamp01((ph - j_ * 0.5) / 0.25)
            if kk > 0:
                paste_c(img, rich_cell(col, 100), cx + (j_ - 1) * 115, cy + bob, max(0.05, pop(kk)) * k)
        return
    if S["GAME"] == "memory" and i == 1:
        # a little grid where a chain lights up
        cols3 = [(229, 57, 53), (67, 160, 71), (253, 216, 53), (30, 136, 229), (142, 36, 170), (229, 57, 53), (67, 160, 71), (30, 136, 229), (251, 140, 0)]
        chain = [0, 3, 4]
        ph = max(0.0, tt - cue) % 2.4
        for idx, col in enumerate(cols3):
            r_, c_ = divmod(idx, 3)
            x, y = cx + (c_ - 1) * 78, cy + (r_ - 1) * 78 + bob
            paste_c(img, rich_cell(col, 64), x, y, k)
        lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        dd = ImageDraw.Draw(lay)
        for o, idx in enumerate(chain):
            if ph >= 0.4 + o * 0.35:
                r_, c_ = divmod(idx, 3)
                x, y = cx + (c_ - 1) * 78, cy + (r_ - 1) * 78 + bob
                dd.rounded_rectangle([x - 38, y - 38, x + 38, y + 38], 14, outline=GOLD + (255,), width=6)
        img.alpha_composite(lay)
        return
    if S["GAME"] == "speed" and i == 0:
        # a flash card that keeps flipping to a new random step (Rahul, 8 Dec)
        per = 0.75
        n_ = int(max(0.0, tt - cue) / per)
        r_ = random.Random(n_ * 31 + 7)
        op = r_.choice(["+", "-", "x", "/"])
        txt = {"+": "+", "-": "−", "x": "×", "/": "÷"}[op] + f" {r_.randint(2, 12)}"
        ph = (max(0.0, tt - cue) % per) / per
        card = rich_box(300, 170, 30, (255, 255, 255), (234, 228, 255), S["HI"], 6)
        paste_c(img, card, cx, cy + bob, k)
        spr = ink_text(txt, 96, OP_COLOUR[op], 260)
        sy = clamp01(ph / 0.16)                      # flips open
        if sy < 1:
            spr = spr.resize((spr.width, max(1, int(spr.height * sy))), Image.BILINEAR)
        paste_c(img, spr, cx, cy + bob, k)
        return
    if S["GAME"] == "speed" and i == 1:
        # numbers surfacing and disappearing in random places
        for j in range(10):
            r0_ = random.Random(j * 97)
            per = r0_.uniform(1.0, 1.7)
            off = r0_.uniform(0, per)
            cyc = int((tt + off) / per)
            ph = ((tt + off) % per) / per
            r2 = random.Random(j * 1000 + cyc)
            paste_c(img, ink_text(str(r2.randint(0, 99)), r2.choice([44, 58, 72]), ACC[r2.randrange(4)]),
                    cx + r2.uniform(-170, 170), cy + r2.uniform(-95, 95), (0.6 + 0.6 * ph) * k, math.sin(math.pi * ph))
        return
    paste_c(img, emoji(emo, 190), cx, cy + bob, k)


def draw_intro(img, e, tt):
    lt = tt - e["start"]
    W, H = S["W"], S["H"]
    r0 = e["r0"]
    if lt < r0:
        # A: the big channel logo with "welcome to Chaos Creators", then it shrinks; the game's logo bounces in, the hook pops in
        sh = e.get("sh", 0.0)
        if lt < sh + 0.25:
            pop_words(img, WELCOME_LINE.upper(), 76, S["HI"], W / 2, 985, 0.3, lt, W - 240, alpha=clamp01((sh + 0.25 - lt) / 0.25))
        lt = lt - sh
        u_ = clamp01(lt / 1.2)
        kl = u_ * u_ * (3 - 2 * u_)          # stays big a moment, then shrinks into place
        size = int(720 - 570 * kl)
        if kl < 1:
            paste_c(img, logo_sprite(max(150, size)), W / 2, (S["H"] / 2) * (1 - kl) + 150 * kl, 1.0, clamp01((lt + sh) / 0.15), (1 - kl) * -360)
        else:
            paste_c(img, logo_sprite(150), W / 2, 150)
        if 1.15 <= lt < 1.65:     # a ring of light where it lands
            kr = clamp01((lt - 1.15) / 0.5)
            ring = Image.new("RGBA", img.size, (0, 0, 0, 0))
            rr = 80 + 220 * kr
            ImageDraw.Draw(ring).ellipse([W / 2 - rr, 150 - rr, W / 2 + rr, 150 + rr], outline=S["HI"] + (int(200 * (1 - kr)),), width=10)
            img.alpha_composite(ring)
        kt = clamp01((lt - 1.1) / 0.45)
        if kt > 0:
            if has_game_logo():
                if S["GAME"] != "slow":           # no spinning rays for The Slow Change (Rahul, 8 Dec)
                    rays = Image.new("RGBA", img.size, (0, 0, 0, 0))
                    rd_ = ImageDraw.Draw(rays)
                    for i in range(16):
                        a0 = i * 22.5 + lt * 20
                        rd_.pieslice([W / 2 - 520, 460 - 520, W / 2 + 520, 460 + 520], a0, a0 + 8, fill=S["HI"] + (int(34 * kt),))
                    img.alpha_composite(rays.filter(ImageFilter.GaussianBlur(8)))
                paste_c(img, game_logo(230, logo_number(tt) if S["GAME"] == "target" else None), W / 2, 460 + math.sin(lt * 2.2) * 6, max(0.05, pop(kt)), 1.0, (1 - kt) * 10)
            else:
                paste_c(img, big_text(S["TITLE"], 150, S["HI"], W - 160), W / 2, 470, max(0.05, pop(kt)), kt)
        pop_words(img, e["text"], 68, WHITE, W / 2, 790, e.get("hk", 1.5 + sh) - sh, lt, W - 320)
        return
    # B: how to play, three cards
    kb = slide(lt, r0, 0.45)
    if has_game_logo():
        paste_c(img, game_logo(96, logo_number(tt) if S["GAME"] == "target" else None), W / 2, 110 - (1 - kb) * 40, max(0.05, pop(kb)))
    else:
        paste_c(img, big_text(S["TITLE"], 90, S["HI"], W - 400), W / 2, 110 - (1 - kb) * 40)
    letter_wave(img, "HOW TO PLAY", 118, S["HI"], W / 2, 275, e["start"] + r0 + 0.1, tt)
    steps = INTRO_STEPS[e["game"]]
    for i, ((emo, lab, _), cue) in enumerate(zip(steps, e["cues"])):
        k = clamp01((tt - cue) / 0.45)
        if k <= 0:
            continue
        cx, cy = W / 2 + (i - 1) * 560, 650
        bob = math.sin(tt * 2.4 + i) * 6
        card = rich_box(480, 420, 44, (255, 255, 255), (232, 224, 255), WHITE, 8, S["HI"] if tt - cue < 0.8 else None)
        paste_c(img, card, cx, cy + (1 - ease(k)) * 200 + bob, max(0.05, pop(k)), clamp01(k * 2), (1 - ease(k)) * (8 if i % 2 else -8))
        badge, _ = box_sprite(78, 78, 39, S["HI"] + (255,), WHITE, 5, True)
        paste_c(img, badge, cx - 200, cy - 175 + bob, max(0.05, pop(k)))
        paste_c(img, ink_text(str(i + 1), 46), cx - 200, cy - 175 + bob, max(0.05, pop(k)))
        intro_visual(img, i, emo, cx, cy - 50 + bob, tt, cue)
        lsz = 46 if len(_wrap_lines(lab, 46, 420)) <= 2 else 38
        lines_ = _wrap_lines(lab, lsz, 420)
        y_ = cy + 118 - max(0, len(lines_) - 2) * 26       # a 3-line label starts higher so it stays on the card
        for j, ln in enumerate(lines_):
            paste_c(img, ink_text(ln, lsz), cx, y_ + j * (lsz + 8) + bob, 1, k)
    if tt >= e["go"]:
        lets_go(img, W / 2, 975, tt, e["go"])


def draw_levelup(img, e, tt):
    lt = tt - e["start"]
    W = S["W"]
    img.alpha_composite(Image.new("RGBA", img.size, (0, 0, 0, int(120 * clamp01(lt / 0.25)))))
    if tt < e["t1"]:
        # an appreciation sticker (Rahul, 8 Dec: not fire), stars around it, the words popping in
        k = clamp01(lt / 0.45)
        paste_c(img, emoji("1f44f", 240), W / 2, 300 + math.sin(tt * 6) * 8, max(0.05, pop(k)), 1.0, math.sin(tt * 5) * 8)
        for j in range(3):
            a = tt * 1.6 + j * 2.09
            paste_c(img, emoji("1f31f", 90), W / 2 + math.cos(a) * 230, 300 + math.sin(a) * 120, max(0.05, pop(clamp01((lt - 0.2 - j * 0.1) / 0.4))))
        pop_words(img, "WELL DONE! THAT WAS THE EASY PART", 92, WHITE, W / 2, 610, e["start"] + 0.3, tt, W - 260)
        pop_words(img, "NOW THE LEVEL GOES UP…", 72, S["HI"], W / 2, 840, e["start"] + 1.6, tt, W - 300)
        return
    k = clamp01((tt - e["t1"]) / 0.4)
    if False:                          # no spinning rays on the level-up screen in any game (Rahul, 9 Dec)
        rays = Image.new("RGBA", img.size, (0, 0, 0, 0))
        rd_ = ImageDraw.Draw(rays)
        for i in range(18):
            a0 = i * 20 + tt * 30
            rd_.pieslice([W / 2 - 700, 470 - 700, W / 2 + 700, 470 + 700], a0, a0 + 8, fill=S["HI"] + (int(60 * k),))
        img.alpha_composite(rays.filter(ImageFilter.GaussianBlur(5)))
    letter_wave(img, "LEVEL UP!", 190, S["HI"], W / 2, 450, e["t1"], tt)
    k2 = slide(tt - e["t1"], 0.4, 0.45)
    paste_c(img, pill_sprite(e.get("pill") or f"LEVEL {e['level']} · {e['name'].upper()}", 54), W / 2, 690 + (1 - k2) * 60, max(0.05, pop(k2)), k2)
    confetti(img, W / 2, 470, tt - e["t1"] - 0.1, seed=e["level"] * 7, n=60, power=1.2)


def chip(img, text, cx, cy, size=54, fill=WHITE, ink=None, scale=1.0, alpha=1.0):
    paste_c(img, pill_sprite(text, size, fill=fill, ink=ink), cx, cy, scale, alpha)


SMALL_ICON = {"QUICK QUESTION!": "26a1", "POP QUIZ!": "26a1", "MEMORY CHECK!": "1f9e0", "QUICK POLL!": "1f4ac", "BONUS!": "1f3c6",
              "PREDICTION!": "1f525"}
CARD_TOP, CARD_BOT = (255, 247, 222), (255, 206, 216)     # the small-question card's warm gradient (Rahul, 8 Dec)


def _shade(col, d):
    return tuple(int(max(0, min(255, v + d))) for v in col)


def rich_cell(col, size, radius_k=0.22):
    """A glossy colour tile: gradient body, a shine on top, a darker bottom edge and a soft shadow (cached)."""
    key = ("cell", tuple(col), int(size), radius_k)
    c = CACHE()
    if key in c:
        return c[key]
    k = 2
    s = int(size)
    m = int(s * 0.18)
    S2 = (s + 2 * m) * k
    out = Image.new("RGBA", (S2, S2), (0, 0, 0, 0))
    sh = Image.new("RGBA", out.size, (0, 0, 0, 0))
    r = int(s * radius_k * k)
    ImageDraw.Draw(sh).rounded_rectangle([m * k, (m + s * 0.07) * k, (m + s) * k, (m + s * 1.07) * k], r, fill=(0, 0, 0, 130))
    out.alpha_composite(sh.filter(ImageFilter.GaussianBlur(s * 0.06 * k)))
    ys = np.linspace(0, 1, s * k)[:, None, None]
    top, mid, bot = np.array(_shade(col, 55), np.float32), np.array(col, np.float32), np.array(_shade(col, -45), np.float32)
    grad = np.where(ys < 0.55, top * (1 - ys / 0.55) + mid * (ys / 0.55), mid * (1 - (ys - 0.55) / 0.45) + bot * ((ys - 0.55) / 0.45))
    body = Image.fromarray(np.repeat(grad, s * k, axis=1).astype(np.uint8)).convert("RGBA")
    gl = Image.new("RGBA", body.size, (0, 0, 0, 0))
    ImageDraw.Draw(gl).ellipse([s * k * 0.12, s * k * 0.05, s * k * 0.88, s * k * 0.40], fill=(255, 255, 255, 60))
    body.alpha_composite(gl.filter(ImageFilter.GaussianBlur(s * k * 0.03)))
    mask = Image.new("L", body.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, s * k - 1, s * k - 1], r, fill=255)
    body.putalpha(mask)
    out.alpha_composite(body, (m * k, m * k))
    ImageDraw.Draw(out).rounded_rectangle([m * k, m * k, (m + s) * k - 1, (m + s) * k - 1], r, outline=_shade(col, -70) + (200,), width=max(2, int(s * 0.03 * k)))
    out = out.resize((s + 2 * m, s + 2 * m), Image.LANCZOS)
    c[key] = out
    return out


def rich_pill(text, size=56):
    f = gf("t", size)
    w = int(f.getlength(text) + size * 1.6)
    spr = rich_box(max(w, int(size * 2.6)), int(size * 1.9), int(size * 0.95), (255, 255, 255), (228, 226, 245), WHITE, 6).copy()
    paste_c(spr, ink_text(text, size), spr.width / 2, spr.height / 2)
    return spr


def comment_prompt(img, cx, cy, tt, t0, alpha=1.0):
    """A bright COMMENT BELOW! button with two hands pointing down (Rahul, 8 Dec: make it more visible)."""
    ka = clamp01((tt - t0) / 0.35)
    if ka <= 0:
        return
    key = ("cprompt",)
    c = CACHE()
    if key not in c:
        f = gf("t", 70)
        w = int(f.getlength("COMMENT BELOW!") + 140)
        spr = rich_box(w, 140, 70, (255, 110, 90), (214, 36, 92), WHITE, 7).copy()
        paste_c(spr, text_sprite([("COMMENT BELOW!", WHITE)], 70, 9, "t"), spr.width / 2, spr.height / 2)
        c[key] = spr
    spr = c[key]
    sc = max(0.05, pop(ka)) * (1 + 0.04 * math.sin(tt * 7))
    paste_c(img, spr, cx, cy, sc, alpha)
    for side in (-1, 1):
        paste_c(img, emoji("1f447", 120), cx + side * (spr.width / 2 - 10), cy - 20 + abs(math.sin(tt * 6)) * 22,
                max(0.05, pop(clamp01((tt - t0 - 0.2) / 0.35))), alpha)


def draw_small(img, e, tt):
    """The small interacting question between rounds: a warm gradient card, an icon, chips that pop in and bob."""
    lt = tt - e["start"]
    W = S["W"]
    q = e["q"]
    ke = clamp01((tt - (e["end"] - 0.45)) / 0.45)
    img.alpha_composite(Image.new("RGBA", img.size, (0, 0, 0, int(110 * clamp01(lt / 0.3) * (1 - ke)))))
    k = slide(lt, 0, 0.45)
    al = k * (1 - ke)
    dy = (1 - k) * 140 - ease(ke) * 60
    card = rich_box(1440, 780, 56, CARD_TOP, CARD_BOT, WHITE, 10, S["HI"])
    paste_c(img, card, W / 2, 565 + dy, 0.92 + 0.08 * ease(k), al)
    tag = q.get("tag", "QUICK QUESTION!")
    pill = pill_sprite(tag, 50, fill=S["HI"])
    kp = pop(clamp01((lt - 0.15) / 0.4))
    paste_c(img, pill, W / 2 + 50, 185 + dy, max(0.05, kp), al)
    paste_c(img, emoji(SMALL_ICON.get(tag, "26a1"), 130), W / 2 + 50 - pill.width / 2 - 60, 175 + dy + math.sin(tt * 4) * 6,
            max(0.05, kp), al, math.sin(tt * 3) * 8)
    pop_words(img, q["text"], 66, INKC, W / 2, 340 + dy, e["start"] + 0.35, tt, 1200, ink=True, alpha=al)
    lines = _wrap_lines(q["text"], 66, 1200)
    y0 = 340 + (len(lines) - 1) * 40 + 210
    ans_at = e.get("a0")
    answered = ans_at is not None and tt >= ans_at
    if q.get("flag"):
        f = fv.flag_fit(q["flag"], 380, 250) if (fv.FLAGS_DIR / f"{q['flag']}.png").is_file() else None
        if f is not None:
            kf = pop(clamp01((lt - 0.5) / 0.4))
            wf = wavy_flag(f, tt)           # waving (Rahul, 8 Dec)
            paste_c(img, wf, W / 2, y0 + 10 + dy, max(0.05, kf), al)
    if q.get("chips"):
        n = len(q["chips"])
        gap = min(380, 1100 / max(1, n - 1)) if n > 1 else 0
        xs = [W / 2 + (j - (n - 1) / 2) * gap for j in range(n)]
        if not isinstance(q["chips"][0], list):          # text chips: even gaps between pills of different widths
            ws = [rich_pill(ch_, 60).width - 60 for ch_ in q["chips"]]
            tot = sum(ws) + 70 * (n - 1)
            x = W / 2 - tot / 2
            xs = []
            for w_ in ws:
                xs.append(x + w_ / 2)
                x += w_ + 70
        for j, ch_ in enumerate(q["chips"]):
            cx = xs[j]
            kk = clamp01((lt - 0.6 - j * 0.12) / 0.4)
            bob = math.sin(tt * 2.6 + j * 1.1) * 6
            ok = answered and j == q.get("answer_index")
            sc = max(0.05, pop(kk))
            a_ = al * clamp01(kk * 2)
            if answered and not ok and q.get("answer_index") is not None:
                a_ *= 0.4
                sc *= 0.92
            if ok:
                ra = tt - ans_at
                sc *= 1 + 0.12 * math.sin(math.pi * clamp01(ra / 0.5)) + 0.03 * math.sin(ra * 6) * (ra > 0.5)
            if isinstance(ch_, list):
                spr = rich_cell(tuple(ch_), 160)
                paste_c(img, spr, cx, y0 + 20 + dy + bob, sc, a_)
                badge, _ = box_sprite(56, 56, 28, INKC + (255,), WHITE, 4, False)
                paste_c(img, badge, cx, y0 + 140 + dy + bob, sc, a_)
                paste_c(img, text_sprite([(LETTERS[j], WHITE)], 32, 5, "t"), cx, y0 + 140 + dy + bob, sc, a_)
            else:
                spr = rich_pill(ch_, 60)
                paste_c(img, spr, cx, y0 + 10 + dy + bob, sc, a_)
            if ok:
                lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
                rr = 120
                ImageDraw.Draw(lay).ellipse([cx - rr, y0 + 20 + dy - rr, cx + rr, y0 + 20 + dy + rr], outline=GREEN + (255,), width=10)
                img.alpha_composite(lay)
                paste_c(img, tick_mark(76), cx + 90, y0 - 70 + dy, max(0.05, pop(clamp01((tt - ans_at) / 0.3))))
                confetti(img, cx, y0 + dy, tt - ans_at, seed=j + 3)
    if q.get("countdown"):
        secs = int(q.get("seconds") or 3)
        if e.get("c0") and e["c0"] - 0.2 <= tt < ans_at:
            if q.get("chips") or q.get("flag"):
                ring_timer(img, W / 2 + 600, 330 + dy, 74, ans_at - tt, secs)
            else:
                ring_timer(img, W / 2, 700 + dy, 110, ans_at - tt, secs)
        if answered and q.get("steps"):
            # the trick, line by line; the last line (the answer) big and green, with confetti. Laid out under the
            # question and scaled so everything stays inside the card (Rahul, 8 Dec: make sure they fit in the box)
            sts = e["steps_at"]
            for_lines = _wrap_lines(q["text"], 66, 1200)
            top_ = 340 + (len(for_lines) - 1) * 40 + 40 + 24
            bottom_ = 925
            rows = [("q", q["question"])] + [("s", l_) for l_ in q["steps"][:-1]] + [("a", q["steps"][-1])]
            base_h = {"q": 78, "s": 72, "a": 128}
            tot_ = sum(base_h[r_[0]] for r_ in rows)
            k_ = min(1.2, (bottom_ - top_) / tot_)
            y_ = top_ + ((bottom_ - top_) - tot_ * k_) / 2      # centred in the space left in the card
            for i_, (kind_, line) in enumerate(rows):
                h_ = base_h[kind_] * k_
                at = ans_at if kind_ == "q" else sts[i_ - 1]
                if tt >= at:
                    ki = pop(clamp01((tt - at) / 0.35))
                    if kind_ == "a":
                        spr = big_text(line, min(104 * k_, 120), GREEN, 1280)
                    else:
                        spr = ink_text(line, (64 if kind_ == "q" else 58) * k_, INKC if kind_ == "q" else (70, 60, 110), 1280)
                    paste_c(img, spr, W / 2, y_ + h_ / 2 + dy, max(0.05, ki), al)
                    if kind_ == "a":
                        confetti(img, W / 2, y_ + h_ / 2 + dy, tt - at, seed=11, n=70)
                y_ += h_
        elif answered and q.get("answer_text"):
            ka = pop(clamp01((tt - ans_at) / 0.35))
            ya = 720 if not q.get("flag") else y0 + 230
            paste_c(img, big_text(q["answer_text"], 150, GREEN, 1300), W / 2, ya + dy, max(0.05, ka), al)
            confetti(img, W / 2, ya + dy, tt - ans_at, seed=11, n=70)
    elif tt >= e["q0"]:
        comment_prompt(img, W / 2, 850 + dy, tt, e["q0"], al)


def _wrap_lines(text, size, maxw):
    f = gf("t", size)
    words_, lines, cur = text.split(), [], ""
    for w_ in words_:
        t_ = (cur + " " + w_).strip()
        if f.getlength(t_) > maxw and cur:
            lines.append(cur)
            cur = w_
        else:
            cur = t_
    if cur:
        lines.append(cur)
    return lines


def bubble(img, text, cx, cy, k=1.0):
    """A white speech bubble with dark text (the comment prompt)."""
    key = ("bubble", text)
    c = CACHE()
    if key not in c:
        f = gf("t", 64)
        w = int(f.getlength(text) + 110)
        h = 140
        spr = Image.new("RGBA", (w + 40, h + 70), (0, 0, 0, 0))
        sh = Image.new("RGBA", spr.size, (0, 0, 0, 0))
        sd = ImageDraw.Draw(sh)
        sd.rounded_rectangle([20, 20 + 10, 20 + w, 20 + h + 10], 60, fill=(0, 0, 0, 120))
        spr.alpha_composite(sh.filter(ImageFilter.GaussianBlur(10)))
        d = ImageDraw.Draw(spr)
        d.rounded_rectangle([20, 20, 20 + w, 20 + h], 60, fill=WHITE)
        d.polygon([(20 + w * 0.22, 20 + h - 2), (20 + w * 0.18, 20 + h + 44), (20 + w * 0.34, 20 + h - 2)], fill=WHITE)
        d.text((20 + w / 2, 20 + h / 2), text, font=f, anchor="mm", fill=INKC)
        c[key] = spr
    paste_c(img, c[key], cx, cy, max(0.05, pop(k)) if k < 1 else 1.0)


def draw_sub(img, e, tt):
    lt = tt - e["start"]
    W, H = S["W"], S["H"]
    img.alpha_composite(Image.new("RGBA", img.size, (0, 0, 0, int(100 * clamp01(lt / 0.25)))))
    pop_words(img, "ENJOYING THIS?", 112, S["HI"], W / 2, 330, e["start"], tt, W - 200)
    draw_subscribe_hd(img, W / 2, 640, lt - 0.3, style=int(S["CONTENT"].get("sub_style") or 0))


def draw_end(img, e, tt):
    lt = tt - e["start"]
    W, H = S["W"], S["H"]
    if S["GAME"] == "slow" and S["CONTENT"].get("end_picture"):
        key = ("endpic",)
        c = CACHE()
        if key not in c:
            a = Image.open(_pic_dir() / S["CONTENT"]["end_picture"]).convert("RGBA")
            sc = max(W / a.width, H / a.height)
            a = a.resize((int(a.width * sc + 1), int(a.height * sc + 1)), Image.LANCZOS)
            c[key] = a.crop(((a.width - W) // 2, (a.height - H) // 2, (a.width - W) // 2 + W, (a.height - H) // 2 + H))
        img.alpha_composite(c[key])
        img.alpha_composite(Image.new("RGBA", img.size, (8, 10, 30, 90)))
    elif S["GAME"] == "slow" and S["CONTENT"].get("end_scene"):
        back, front = scene_layers(S["CONTENT"]["end_scene"], "end")
        img.alpha_composite(back)
        img.alpha_composite(front)
        img.alpha_composite(Image.new("RGBA", img.size, (8, 10, 30, 70)))
    k = slide(lt, 0, 0.45)
    lines = _wrap_lines(e["question"], 74, W - 420)
    hgt = len(lines) * 92 + 110
    card = rich_box(W - 300, hgt, 48, CARD_TOP, CARD_BOT, WHITE, 8)
    paste_c(img, card, W / 2, 330 + (1 - k) * 80, 1, k)
    pop_words(img, e["question"], 74, INKC, W / 2, 330 + (1 - k) * 80, e["start"] + 0.3, tt, W - 420, ink=True, line_h=1.24)
    if S["GAME"] == "country":      # a thinking face on the card's corner (Rahul, 8 Dec)
        kt = clamp01((lt - 0.5) / 0.4)
        if kt > 0:
            paste_c(img, emoji("1f914", 170), 230, 330 - hgt / 2 + (1 - k) * 80 + math.sin(tt * 2.4) * 8, max(0.05, pop(kt)), 1.0, -12 + math.sin(tt * 1.6) * 6)
    if tt >= e["sub"] - 0.1:
        # a calm subscribe button: no glow, no hand (Rahul, 8 Dec)
        ks = clamp01((tt - e["sub"] + 0.1) / 0.5)
        paste_c(img, subscribe_hd(108, False, int(S["CONTENT"].get("sub_style") or 0)), W / 2, 700 + (1 - ease(ks)) * 40, 1.0, ks)
        pop_words(img, "SEE YOU IN THE NEXT PUZZLE!", 62, WHITE, W / 2, 900, e["sub"] + 0.4, tt, W - 200)
    if tt > e["end"] - 0.6:
        img.alpha_composite(Image.new("RGBA", img.size, (0, 0, 0, int(255 * clamp01((tt - e["end"] + 0.6) / 0.6)))))


# ============================== drawing: the games ==============================
OPT_BOXES = [(770, 245, 1290, 480), (1330, 245, 1850, 480), (770, 525, 1290, 760), (1330, 525, 1850, 760)]
ENTRY = 0.95          # the answer cards fly in after the round splash


def card_sprite(j, text, state, sub, w, h, size=66):
    """An answer card (glossy, letter badge, text, its value after the reveal) as one sprite, so it can fly,
    tilt and pulse as a whole. state: None, "ok" or "no"."""
    key = ("card", j, text, state, sub, int(w), int(h), size)
    c = CACHE()
    if key in c:
        return c[key]
    if state == "no":
        base = rich_box(w, h, 34, (228, 224, 238), (206, 200, 222), WHITE, 6)
    elif state == "ok":
        base = rich_box(w, h, 34, (240, 255, 245), (205, 245, 220), GREEN, 10, GREEN)
    else:
        base = rich_box(w, h, 34, (255, 255, 255), (234, 228, 255), WHITE, 6)
    spr = base.copy()
    m = 46
    cy = m + h / 2
    paste_c(spr, rich_cell(ACC[j], 88, 0.5), m + 72, cy)
    paste_c(spr, text_sprite([(LETTERS[j], WHITE)], 52, 9, "t"), m + 72, cy)
    ty = cy - (22 if sub else 0)
    paste_c(spr, ink_text(text, size, INKC if state != "no" else (125, 115, 145), w - 170), m + w / 2 + 50, ty)
    if sub:
        paste_c(spr, ink_text(sub, 46, GREEN2 if state == "ok" else RED), m + w / 2 + 50, ty + 64)
    if len(c) > 500:
        c.clear()
    c[key] = spr
    return spr


def card_motion(j, lt, tt, th0, th1, end, e0=ENTRY):
    """Entry (fly up from below, tilted, with a bounce), a gentle bob while thinking, exit (up and away)."""
    k = clamp01((lt - e0 - j * 0.1) / 0.5)
    dy = (1 - ease(k)) * 300
    rot = (1 - ease(k)) * (10 if j % 2 else -10)
    sc = max(0.05, pop(k))
    al = clamp01(k * 2.5)
    if th0 <= tt < th1:
        dy += math.sin(tt * 2.2 + j * 1.3) * 5
    ke = clamp01((tt - (end - 0.5)) / 0.5)
    dy -= ease(ke) * 700
    rot += ke * (8 if j % 2 else -8)
    return 0.0, dy, rot, sc, al * (1 - ke)


def reveal_motion(ok, tt, th1):
    """Wrong answers shake and shrink a little; the right one swells, then pulses."""
    rv = tt - th1
    if rv < 0:
        return 0.0, 1.0
    if ok:
        return 0.0, 1 + 0.1 * math.sin(math.pi * clamp01(rv / 0.5)) + (0.025 * math.sin((rv - 0.5) * 6) if rv > 0.5 else 0)
    return math.sin(rv * 45) * 16 * max(0.0, 1 - rv / 0.4), 1 - 0.05 * clamp01(rv / 0.4)


def spin_ring(d):
    key = ("ring", int(d))
    c = CACHE()
    if key not in c:
        k = 2
        s = int(d * k)
        im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
        dd = ImageDraw.Draw(im)
        for i in range(24):
            a0 = i * 15
            dd.arc([8, 8, s - 8, s - 8], a0, a0 + 8, fill=S["HI"] + (220,), width=int(s * 0.025))
        c[key] = im.resize((int(d), int(d)), Image.LANCZOS)
    return c[key]


def draw_target(img, e, tt):
    lt = tt - e["start"]
    W = S["W"]
    rd = S["CONTENT"]["rounds"][e["r"]]
    end = e["end"]
    # the round splash: ROUND n zooms in, then makes room for the cards
    round_splash(img, e, tt, f"LEVEL {rd['level']} · {gc.TARGET_LEVELS[rd['level']]['name'].upper()}")
    k = clamp01((lt - ENTRY + 0.15) / 0.5)
    ke = clamp01((tt - (end - 0.5)) / 0.5)
    dx = -(1 - ease(k)) * 800 - ease(ke) * 900
    if k > 0:
        thinking = e["th0"] <= tt < e["th1"]
        tcard = rich_box(610, 515, 44, (255, 255, 255), (234, 228, 255), WHITE, 8, S["HI"] if thinking else None)
        paste_c(img, tcard, 395 + dx, 502, 1.0, 1 - ke, (1 - ease(k)) * -8)
        if thinking or tt < e["th1"] + 2:
            paste_c(img, spin_ring(430), 395 + dx, 545, 1.0, 0.55 * (1 - ke), tt * 25)
        paste_c(img, pill_sprite("MAKE", 44, fill=S["HI"]), 395 + dx, 330, max(0.05, pop(clamp01((lt - ENTRY) / 0.4))), 1 - ke)
        # the number rolls like a slot machine, lands with a bounce, then breathes
        land = ENTRY + 0.75
        if lt < land:
            num = random.Random(int(tt * 15)).randint(1, gc.TARGET_LEVELS[rd["level"]]["tmax"])
            scn = 1.0
        else:
            num = rd["target"]
            left = e["th1"] - tt
            scn = pop(clamp01((lt - land) / 0.35)) * (1 + 0.035 * math.sin(tt * 3.2))
            if 0 < left <= 3:
                scn *= 1 + 0.06 * abs(math.sin(tt * math.pi * 2))
        paste_c(img, ink_text(str(num), 250), 395 + dx, 545, max(0.05, scn), 1 - ke)
    rev = tt >= e["th1"]
    for j, o in enumerate(rd["options"]):
        x0, y0, x1, y1 = OPT_BOXES[j]
        st = ("ok" if o["ok"] else "no") if rev else None
        sub = f"= {o['value']}" if rev else None
        spr = card_sprite(j, o["eq"], st, sub, x1 - x0, y1 - y0)
        mx, my, rot, sc, al = card_motion(j, lt, tt, e["th0"], e["th1"], end)
        if al <= 0:
            continue
        sx, rs = reveal_motion(o["ok"], tt, e["th1"]) if rev else (0.0, 1.0)
        cx, cy = (x0 + x1) / 2 + mx + sx, (y0 + y1) / 2 + my
        paste_c(img, spr, cx, cy, sc * rs, al, rot)
        if rev and o["ok"]:
            paste_c(img, tick_mark(80), x1 - 10 + mx, y0 + 10 + my, max(0.05, pop(clamp01((tt - e["th1"]) / 0.3))), al)
            confetti(img, cx, cy, tt - e["th1"] - 0.05, seed=e["r"] + 1)
        if rev and o.get("trap") and S["CONTENT"].get("rage"):
            chip(img, "TRAP!", x1 - 70 + mx, y0 + 4 + my, 30, fill=RED, ink=WHITE, alpha=al)
    if e["th0"] - 0.2 <= tt < e["th1"] + 0.4:
        fv.timer_bar(img, max(0.0, min(e["th1"] - e["th0"], e["th1"] - tt)), e["th1"] - e["th0"], 905, tt)
    # TIME'S UP! stamp
    su = tt - e["th1"]
    if 0 <= su < 0.9:
        a = clamp01(su / 0.12) * clamp01((0.9 - su) / 0.25)
        paste_c(img, big_text("TIME'S UP!", 150, (255, 80, 80)), W / 2 + 160, 505, (1.6 - 0.6 * ease(clamp01(su / 0.2))), a, -8)


SPEED_OPT = [(170 + j * 410, 560, 170 + j * 410 + 370, 760) for j in range(4)]
OP_COLOUR = {"+": (22, 163, 74), "-": (229, 57, 53), "x": (30, 136, 229), "/": (234, 110, 10)}


def speed_token(rd, j):
    """(text, colour) of flash j: the start number, then each step coloured by its sign."""
    if j == 0:
        return str(rd["start"]), INKC
    s = rd["steps"][j - 1]
    return s["show"], OP_COLOUR.get(s["op"], (142, 36, 170))


def speed_replay_tokens(rd):
    """The question split into its pieces for the fast replay: 8, +, 3, −, 6, +, 7 (signs coloured)."""
    out = [(str(rd["start"]), WHITE)]
    for st in rd["steps"]:
        col = OP_COLOUR.get(st["op"], (180, 120, 255))
        parts = st["show"].split(" ", 1)
        if len(parts) == 2:
            out += [(parts[0], col), (parts[1], WHITE)]
        else:
            out.append((st["show"], col))
    return out


def draw_speed(img, e, tt):
    lt = tt - e["start"]
    W = S["W"]
    rd = S["CONTENT"]["rounds"][e["r"]]
    fl = e["flashes"]
    end = e["end"]
    # the round splash
    round_splash(img, e, tt, f"LEVEL {rd['level']} · {gc.SPEED_LEVELS[rd['level']]['name'].upper()}")
    if tt < e["q0"]:
        if lt < ENTRY - 0.15:
            return
        kc = clamp01((lt - ENTRY + 0.15) / 0.45)
        paste_c(img, pill_sprite("PAY CLOSE ATTENTION!", 44, fill=S["HI"]), W / 2, 200, max(0.05, pop(kc)))
        card = rich_box(820, 470, 56, (255, 255, 255), (234, 228, 255), WHITE, 8, S["HI"])
        paste_c(img, card, W / 2, 520, 0.9 + 0.1 * ease(kc), kc)
        j = max([i for i, f in enumerate(fl) if tt >= f] or [-1])
        if j >= 0 and rd.get("flash_on"):
            # flash mode: the number blinks on for flash_on seconds, then the card stays empty until the next one
            if tt - fl[j] < rd["flash_on"]:
                txt, col = speed_token(rd, j)
                paste_c(img, ink_text(txt, 250, col, 740), W / 2, 520)
            n = len(fl)
            paste_c(img, pill_sprite(f"STEP {j + 1} OF {n}", 34), W / 2, 805)
            for i in range(n):
                on = i <= j
                b, _ = box_sprite(30, 30, 15, (S["HI"] if on else (255, 255, 255)) + ((255,) if on else (90,)), None, 0, False)
                paste_c(img, b, W / 2 + (i - (n - 1) / 2) * 56, 870, 1.25 if i == j else 1.0)
        elif j >= 0:
            # the old step slides out to the left while the new one pops in with a little twist
            if j > 0 and tt - fl[j] < 0.3:
                ko = clamp01((tt - fl[j]) / 0.3)
                txt, col = speed_token(rd, j - 1)
                paste_c(img, ink_text(txt, 230, col, 740), W / 2 - ease(ko) * 380, 520, 1 - 0.3 * ko, 1 - ko)
            kk = clamp01((tt - fl[j]) / 0.28)
            txt, col = speed_token(rd, j)
            paste_c(img, ink_text(txt, 230, col, 740), W / 2 + (1 - ease(kk)) * 300, 520, max(0.05, pop(kk)), clamp01(kk * 2.5), (1 - ease(kk)) * -10)
            n = len(fl)
            paste_c(img, pill_sprite(f"STEP {j + 1} OF {n}", 34), W / 2, 805)
            for i in range(n):
                on = i <= j
                b, _ = box_sprite(30, 30, 15, (S["HI"] if on else (255, 255, 255)) + ((255,) if on else (90,)), None, 0, False)
                paste_c(img, b, W / 2 + (i - (n - 1) / 2) * 56, 870, 1.25 if i == j else 1.0)
        return
    rev = tt >= e["th1"]
    if not rev:
        # = ? pops up, then the question itself replays super fast and on repeat while the viewer thinks:
        # 8, +, 3, −, 6, +, 7, 8, +, 3, … (Rahul, 8 Dec)
        kq = clamp01((tt - e["q0"]) / 0.4)
        if tt < e["th0"] + 0.3:
            paste_c(img, big_text("= ?", 210, S["HI"]), W / 2, 340, max(0.05, pop(kq)))
        else:
            toks = speed_replay_tokens(rd)
            per, gap = 0.12, 0.36                            # each piece 0.12 s, a short pause before it starts again
            loop = len(toks) * per + gap
            ph = (tt - e["th0"] - 0.3) % loop
            k_ = int(ph / per)
            # the piece before fades away (and grows a little) while the new one comes in (Rahul, 8 Dec)
            for back in (2, 1):
                kb = k_ - back
                if 0 <= kb < len(toks):
                    age = ph - kb * per - per                   # time since it was replaced
                    a_ = clamp01(1 - age / (2 * per))
                    if a_ > 0:
                        txt, col = toks[kb]
                        paste_c(img, big_text(txt, 220, col), W / 2, 340, 1.0 + 0.25 * (1 - a_), a_ * 0.55)
            if k_ < len(toks):
                txt, col = toks[k_]
                kk = clamp01((ph - k_ * per) / 0.05)
                paste_c(img, big_text(txt, 220, col), W / 2, 340, 1.1 - 0.1 * kk)
    else:
        parts = [str(rd["start"])] + [f"{s['show']} = {s['value']}" for s in rd["steps"]]
        n = len(parts)
        widths = [ink_text(p, 46).width + 60 for p in parts]
        total = sum(widths) + 30 * (n - 1)
        sc = min(1.0, (W - 200) / total)
        x = W / 2 - total * sc / 2
        for i, (p, w) in enumerate(zip(parts, widths)):
            ki = clamp01((tt - e["th1"] - 0.2 - i * 0.14) / 0.3)
            b, _ = box_sprite(w, 90, 45, (255, 255, 255, 240), None, 0, True)
            paste_c(img, b, x + w * sc / 2, 330, sc * max(0.05, pop(ki)), clamp01(ki * 3))
            paste_c(img, ink_text(p, 46, GREEN2 if i == n - 1 else INKC), x + w * sc / 2, 330, sc * max(0.05, pop(ki)), clamp01(ki * 3))
            x += (w + 30) * sc
    e0 = e["q0"] - e["start"] + 0.05
    for j, o in enumerate(rd["options"]):
        x0, y0, x1, y1 = SPEED_OPT[j]
        st = ("ok" if o["ok"] else "no") if rev else None
        spr = card_sprite(j, str(o["value"]), st, None, x1 - x0, y1 - y0, size=96)
        mx, my, rot, sc_, al = card_motion(j, lt, tt, e["th0"], e["th1"], end, e0)
        if al <= 0:
            continue
        sx, rs = reveal_motion(o["ok"], tt, e["th1"]) if rev else (0.0, 1.0)
        cx, cy = (x0 + x1) / 2 + mx + sx, (y0 + y1) / 2 + my
        paste_c(img, spr, cx, cy, sc_ * rs, al, rot)
        if rev and o["ok"]:
            paste_c(img, tick_mark(76), x1 - 10 + mx, y0 + 10 + my, max(0.05, pop(clamp01((tt - e["th1"]) / 0.3))), al)
            confetti(img, cx, cy, tt - e["th1"] - 0.05, seed=e["r"] + 1)
        if rev and o.get("trap") and S["CONTENT"].get("rage"):
            chip(img, "MISSED A STEP", (x0 + x1) / 2 + mx, y1 + 30 + my, 26, fill=RED, ink=WHITE, alpha=al)
    if e["th0"] - 0.2 <= tt < e["th1"] + 0.4:
        fv.timer_bar(img, max(0.0, min(e["th1"] - e["th0"], e["th1"] - tt)), e["th1"] - e["th0"], 905, tt)
    su = tt - e["th1"]
    if 0 <= su < 0.9:
        a = clamp01(su / 0.12) * clamp01((0.9 - su) / 0.25)
        paste_c(img, big_text("TIME'S UP!", 150, (255, 80, 80)), W / 2, 520, (1.6 - 0.6 * ease(clamp01(su / 0.2))), a, -8)


# ---- memory chain
MEM_GRID = (680, 150, 1840, 1000)   # x0, y0, x1, y1 of the grid area
SW_X, SW_Y0, SW_Y1 = 300, 215, 1000
MEM_GX, MEM_GY, MEM_SIZE = 1260, 612, 760
MID_X = 615                          # the space between the colour column and the grid
COVER = (74, 52, 136)


def mem_geom(n):
    gap = 16
    cell = (MEM_SIZE - gap * (n + 1)) / n
    ox, oy = MEM_GX - MEM_SIZE / 2, MEM_GY - MEM_SIZE / 2
    return [(ox + gap + c_ * (cell + gap) + cell / 2, oy + gap + r_ * (cell + gap) + cell / 2) for r_ in range(n) for c_ in range(n)], cell


def mem_board():
    """The board: dark glass with a soft shadow and a light rim (cached)."""
    key = ("mboard",)
    c = CACHE()
    if key not in c:
        w = MEM_SIZE + 24
        m = 46
        spr = Image.new("RGBA", (w + 2 * m, w + 2 * m), (0, 0, 0, 0))
        sh = Image.new("RGBA", spr.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle([m, m + 18, m + w, m + w + 18], 42, fill=(0, 0, 0, 150))
        spr.alpha_composite(sh.filter(ImageFilter.GaussianBlur(18)))
        ys = np.linspace(0, 1, w)[:, None, None]
        grad = np.array((36, 32, 74), np.float32) * (1 - ys) + np.array((14, 12, 34), np.float32) * ys
        body = Image.fromarray(np.repeat(grad, w, axis=1).astype(np.uint8)).convert("RGBA")
        mask = Image.new("L", (w, w), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, w - 1], 42, fill=255)
        body.putalpha(mask)
        spr.alpha_composite(body, (m, m))
        ImageDraw.Draw(spr).rounded_rectangle([m, m, m + w - 1, m + w - 1], 42, outline=(255, 255, 255, 200), width=4)
        c[key] = spr
    return c[key]


def covered_tile(size):
    key = ("mcover", int(size))
    c = CACHE()
    if key not in c:
        t = rich_cell(COVER, size).copy()
        paste_c(t, text_sprite([("?", WHITE)], size * 0.58, size * 0.05, "t"), t.width / 2, t.height / 2)
        c[key] = t
    return c[key]


def mem_colour_board(st):
    """The board with all its glossy colour tiles, drawn once per step."""
    key = ("mcolours", id(st))
    c = CACHE()
    if key not in c:
        lay = Image.new("RGBA", (S["W"], S["H"]), (0, 0, 0, 0))
        b = mem_board()
        lay.alpha_composite(b, (int(MEM_GX - b.width / 2), int(MEM_GY - b.height / 2)))
        pts, cell = mem_geom(st["n"])
        for (x, y), col in zip(pts, st["grid"]):
            t = rich_cell(gc.PALETTE[col][1], cell)
            lay.alpha_composite(t, (int(x - t.width / 2), int(y - t.height / 2)))
        c[key] = lay
    return c[key]


def squash_x(spr, k):
    if k >= 0.999:
        return spr
    return spr.resize((max(1, int(spr.width * max(0.02, k))), spr.height), Image.BILINEAR)


def draw_mem_board(img, e, st, tt):
    """Covered "?" tiles that wave while the colours are shown; at the search they flip over one after another
    (a diagonal wave) to show their colours (Rahul, 8 Dec: the blurred grid still showed its colours)."""
    pts, cell = mem_geom(st["n"])
    n = st["n"]
    flip0 = e["s0"]
    if tt >= flip0 + 0.3 + 0.07 * 2 * (n - 1) + 0.05:
        img.alpha_composite(mem_colour_board(st))
        return
    b = mem_board()
    paste_c(img, b, MEM_GX, MEM_GY)
    cov = covered_tile(cell)
    for idx, ((x, y), col) in enumerate(zip(pts, st["grid"])):
        r_, c_ = divmod(idx, n)
        t_i = flip0 + 0.07 * (r_ + c_)
        u = (tt - t_i) / 0.3
        if u < 0.5:
            wave = 1 + 0.05 * math.sin(tt * 3.2 - (r_ + c_) * 0.6)
            k = 1 - 2 * u if u > 0 else 1.0
            paste_c(img, squash_x(cov, k), x, y + math.sin(tt * 2.4 + idx) * 2, wave if u <= 0 else 1.0)
        else:
            paste_c(img, squash_x(rich_cell(gc.PALETTE[col][1], cell), min(1.0, 2 * u - 1)), x, y)


def mem_swatches(img, cols, tt, pops=None, hidden=False):
    """The colours in a column on the left, numbered; they pop in one by one at their times."""
    n = len(cols)
    step = min(96, (SW_Y1 - SW_Y0) / max(1, n))
    sz = step * 0.8
    for i, col in enumerate(cols):
        y = SW_Y0 + step / 2 + i * step
        if hidden:
            paste_c(img, covered_tile(sz), SW_X, y)
        else:
            at = pops[i] if pops else None
            if at is not None and tt < at:
                continue
            k = clamp01((tt - at) / 0.3) if at is not None else 1.0
            paste_c(img, rich_cell(gc.PALETTE[col][1], sz), SW_X - (1 - ease(k)) * 120, y, max(0.05, pop(k)))
        paste_c(img, ink_text(str(i + 1), int(sz * 0.42), WHITE), SW_X - sz * 1.0, y)


def draw_memory(img, e, tt):
    lt = tt - e["start"]
    m = S["CONTENT"]["chain"]
    st = m["steps"][e["step"]]
    cols = st["seq"]
    W = S["W"]
    round_splash(img, e, tt, f"{st['n']} × {st['n']} GRID", title=f"CHAIN OF {e['k']}")
    if lt < ENTRY - 0.15:
        return
    kin = clamp01((lt - ENTRY + 0.15) / 0.45)
    phase = "show" if tt < e["s0"] else "search" if tt < e["s1"] else "reveal"
    if kin < 1:
        paste_c(img, mem_board(), MEM_GX, MEM_GY, 0.9 + 0.1 * ease(kin), kin)
    else:
        draw_mem_board(img, e, st, tt)
    if phase == "show":
        paste_c(img, pill_sprite("REMEMBER THE COLOURS!", 38, fill=S["HI"]), MEM_GX, 168, max(0.05, pop(kin)))
        if e.get("known"):
            paste_c(img, pill_sprite("EXISTING COLOURS", 28, fill=WHITE), SW_X - 20, 168, max(0.05, pop(kin)))
        mem_swatches(img, cols, tt, e["pops"])
        # the newest colour, big, with its number and name, in the space between (Rahul, 8 Dec: use the space)
        j = max([i for i, p_ in enumerate(e["pops"]) if tt >= p_] or [-1])
        if j >= 0:
            kk = clamp01((tt - e["pops"][j]) / 0.3)
            col = gc.PALETTE[cols[j]]
            paste_c(img, pill_sprite("FIRST COLOUR" if j == 0 else f"ADDING #{j + 1}", 40, fill=S["HI"]), MID_X, 330, max(0.05, pop(kk)))
            paste_c(img, rich_cell(col[1], 230), MID_X, 530, max(0.05, pop(kk)), 1.0, (1 - ease(kk)) * 12)
            paste_c(img, big_text(col[0].upper() if j == 0 else f"+ {col[0].upper()}", 58, WHITE), MID_X, 705, max(0.05, pop(kk)))
        # a timer for the colours too (Rahul, 8 Dec)
        first_new = e["pops"][e.get("known", 0)] if len(e["pops"]) > e.get("known", 0) else e["s0"] - 3
        if tt >= first_new:
            ring_timer(img, MID_X, 860, 58, max(0.0, e["s0"] - tt), e["s0"] - first_new)
        return
    if phase == "search":
        paste_c(img, pill_sprite("FIND THE CHAIN!", 40, fill=S["HI"]), MEM_GX, 168, max(0.05, pop(clamp01((tt - e["s0"]) / 0.35))))
        mem_swatches(img, cols, tt, hidden=True)
        if tt >= e["g0"] - 0.2:
            ring_timer(img, MID_X, 590, 90, max(0.0, min(e["s1"] - e["g0"], e["s1"] - tt)), e["s1"] - e["g0"])
        su = tt - e["s1"]
        return
    mem_swatches(img, cols, tt)
    su = tt - e["s1"]
    if 0 <= su < 0.9:
        a = clamp01(su / 0.12) * clamp01((0.9 - su) / 0.25)
        paste_c(img, big_text("TIME'S UP!", 140, (255, 80, 80)), MID_X + 60, 590, (1.6 - 0.6 * ease(clamp01(su / 0.2))), a, -8)
    # trace the path: gold rings on the cells, a glowing line through them, numbers
    pts, cell = mem_geom(st["n"])
    kr = clamp01((tt - e["s1"] - 0.3) / 0.9)
    path = [pts[r_ * st["n"] + c_] for r_, c_ in st["path"]]
    upto = max(1, int(round(kr * len(path))))
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    for (x, y) in path[:upto]:
        d.rounded_rectangle([x - cell / 2 - 7, y - cell / 2 - 7, x + cell / 2 + 7, y + cell / 2 + 7], int(cell * 0.22), outline=GOLD + (255,), width=9)
    if upto > 1:
        d.line(path[:upto], fill=WHITE + (255,), width=14, joint="curve")
    img.alpha_composite(lay)
    for i, (x, y) in enumerate(path[:upto]):
        b, _ = box_sprite(46, 46, 23, INKC + (255,), WHITE, 3, False)
        paste_c(img, b, x, y)
        paste_c(img, ink_text(str(i + 1), 28, WHITE), x, y)
    if kr > 0 and not S.get("NO_HUD"):
        paste_c(img, pill_sprite("THERE IT IS!", 40, fill=GREEN, ink=WHITE), MEM_GX, 168, max(0.05, pop(clamp01((tt - e["s1"] - 0.3) / 0.35))))
        confetti(img, path[-1][0], path[-1][1], tt - e["s1"] - 1.2, seed=e["step"] + 5)


# ---- guess the country
def country_outline(code, size):
    key = ("outline", code, size)
    c = CACHE()
    if key in c:
        return c[key]
    feats = S.get("GEO")
    if feats is None:
        data = json.loads((gc.GAMES_DIR / "geo" / "ne_50m_admin_0_countries.geojson").read_text(encoding="utf-8"))
        feats = {}
        for f in data["features"]:
            p = f["properties"]
            for k_ in ("ISO_A2_EH", "ISO_A2"):
                v = str(p.get(k_) or "").lower()
                if len(v) == 2 and v not in feats:
                    feats[v] = f["geometry"]
        S["GEO"] = feats
    g = feats.get(code)
    if not g:
        c[key] = None
        return None
    polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
    rings = [np.array(p[0], np.float64) for p in polys]
    area = lambda a: abs(np.sum(a[:-1, 0] * a[1:, 1] - a[1:, 0] * a[:-1, 1])) / 2
    main = max(rings, key=area)
    mx0, my0, mx1, my1 = main[:, 0].min(), main[:, 1].min(), main[:, 0].max(), main[:, 1].max()
    diag = math.hypot(mx1 - mx0, my1 - my0)
    cx_, cy_ = (mx0 + mx1) / 2, (my0 + my1) / 2
    keep = [r for r in rings if math.hypot(r[:, 0].mean() - cx_, r[:, 1].mean() - cy_) < diag * 0.9 and area(r) > area(main) * 0.002]
    allp = np.concatenate(keep)
    lat = math.radians(allp[:, 1].mean())
    xs, ys = allp[:, 0] * math.cos(lat), -allp[:, 1]
    x0, y0, x1, y1 = xs.min(), ys.min(), xs.max(), ys.max()
    sc = (size - 40) / max(x1 - x0, y1 - y0)
    k = 2
    im = Image.new("RGBA", (size * k, size * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    offx = (size - (x1 - x0) * sc) / 2
    offy = (size - (y1 - y0) * sc) / 2
    for r in keep:
        pts = [((x * math.cos(lat) - x0) * sc * k + offx * k, (-y - y0) * sc * k + offy * k) for x, y in r]
        d.polygon(pts, fill=WHITE + (255,), outline=INKC + (255,))
        d.line(pts + [pts[0]], fill=INKC + (255,), width=6)
    im = im.resize((size, size), Image.LANCZOS)
    c[key] = im
    return im


def photo(code, w, h):
    key = ("photo", code, w, h)
    c = CACHE()
    if key not in c:
        p = pathlib.Path(S["JOB_DIR"]) / "photos" / f"{code}.jpg"
        if not p.is_file():
            c[key] = None
            return None
        im = Image.open(p).convert("RGBA")
        sc_ = max(w / im.width, h / im.height)
        im = im.resize((int(im.width * sc_ + 1), int(im.height * sc_ + 1)), Image.LANCZOS)
        im = im.crop(((im.width - w) // 2, (im.height - h) // 2, (im.width - w) // 2 + w, (im.height - h) // 2 + h))
        m = Image.new("L", (w, h), 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], 26, fill=255)
        im.putalpha(m)
        fr = Image.new("RGBA", (w + 16, h + 16), (0, 0, 0, 0))
        ImageDraw.Draw(fr).rounded_rectangle([0, 0, w + 15, h + 15], 32, fill=WHITE)
        fr.alpha_composite(im, (8, 8))
        c[key] = fr
    return c[key]


def shimmer(spr, k):
    """A soft diagonal band of light crossing a card from left to right (k from 0 to 1), only on the card itself."""
    a = np.asarray(spr, np.float32)
    h, w = a.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    pos = -0.25 * w + k * 1.5 * w
    band = np.exp(-(((xx + (yy - h / 2) * 0.6) - pos) / (w * 0.045)) ** 2) * 0.8
    band *= (a[..., 3] > 200)
    out = a.copy()
    glint = np.array([255, 214, 110], np.float32)      # a warm golden gleam, so it shows on a white card
    out[..., :3] = out[..., :3] * (1 - band[..., None]) + glint * band[..., None]
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGBA")


TILE_LOOK = {"blank": ((40, 92, 150), (14, 44, 88), (150, 205, 255)), "hint": ((255, 255, 255), (222, 230, 246), GOLD),
             "done": ((84, 214, 120), (24, 150, 74), WHITE)}


def letter_tile(w, h, look, ch=None):
    key = ("ltile", int(w), int(h), look, ch)
    c = CACHE()
    if key not in c:
        top, bot, rim = TILE_LOOK[look]
        t = rich_box(int(w), int(h), int(w * 0.18), top, bot, rim, max(3, int(w * 0.04))).copy()
        m = 46
        d = ImageDraw.Draw(t)
        if look == "blank":                      # the blank: a gold line, like "_"
            d.rounded_rectangle([m + w * 0.24, m + h * 0.74, m + w * 0.76, m + h * 0.80], 4, fill=GOLD)
        if ch:
            col = (196, 36, 118) if look == "hint" else WHITE
            f = gf("t", h * 0.62)
            d.text((m + w / 2, m + h * 0.52), ch, font=f, anchor="mm", fill=col,
                   stroke_width=max(2, int(h * 0.03)) if look == "done" else 0, stroke_fill=(10, 70, 40))
        c[key] = t
    return c[key]


def draw_country(img, e, tt):
    lt = tt - e["start"]
    W = S["W"]
    ct = S["CONTENT"]["countries"][e["c"]]
    name = ct["name"]
    rev = tt >= e["rev"]
    lmarks = {ct["letters"][li]: at for kind, li, at in e["marks"] if kind == "letter"}
    FLY = 0.9
    landed = {i for i, at in lmarks.items() if tt >= at + FLY}
    letters_ = len(name.replace(" ", ""))
    round_splash(img, e, tt, f"{letters_} LETTERS", title=f"COUNTRY {e['c'] + 1}")
    if lt < ENTRY - 0.15:
        return
    lt -= ENTRY - 0.15
    # the tiles
    n = len(name)
    tw = min(120, (W - 360) / n - 14)
    th = tw * 1.18
    x0 = W / 2 - (n * (tw + 14) - 14) / 2 + tw / 2
    ytile = 300 if S.get("NO_HUD") else 240
    slots = [x0 + i * (tw + 14) for i in range(n)]
    for i, ch in enumerate(name):
        if ch == " ":
            continue
        ki = slide(lt, 0.05 + i * 0.05, 0.35)
        bob = math.sin(tt * 2.2 + i * 0.6) * 4
        if rev:
            kf = clamp01((tt - e["rev"] - i * 0.07) / 0.3)       # a flip, left to right, into green
            if kf < 0.5:
                look_, sx = ("hint" if i in landed else "blank"), 1 - kf * 2
            else:
                look_, sx = "done", (kf - 0.5) * 2
            t_ = letter_tile(tw, th, look_, ch if (look_ == "done" or i in landed) else None)
            t_ = t_.resize((max(2, int(t_.width * max(0.04, sx))), t_.height), Image.LANCZOS) if sx < 0.999 else t_
            paste_c(img, t_, slots[i], ytile + bob - (16 * math.sin(math.pi * kf) if kf < 1 else 0))
        else:
            paste_c(img, letter_tile(tw, th, "hint" if i in landed else "blank", ch if i in landed else None), slots[i], ytile + bob, max(0.05, pop(ki)), clamp01(ki * 2))
    if rev:
        confetti(img, W / 2, ytile + 40, tt - e["rev"] - 0.3, seed=e["c"] + 3, n=70)
    if not rev:
        cur = [m for m in e["marks"] if tt >= m[2]]
        if cur:
            nxt = [m[2] for m in e["marks"] if m[2] > tt] + [e["rev"]]
            ring_timer(img, W - 110, 120 if slots[-1] + tw / 2 > W - 200 else ytile, 50, nxt[0] - tt, nxt[0] - cur[-1][2])
        tags = [("CLUE 1", RED), ("CLUE 2", (249, 115, 22)), ("CLUE 3", GREEN2)]     # no hard/medium/easy (Rahul, 8 Dec)
        for kind, ci, at in e["marks"]:
            if kind != "clue" or tt < at:
                continue
            y = 450 + ci * 200
            kc = slide(tt - at, 0, 0.4)
            dx = (1 - kc) * -1300
            card = rich_box(W - 400, 156, 40, (255, 255, 255), (232, 238, 250), tags[ci][1] if tt - at < 1.0 else WHITE, 6)
            u_ = tt - at - 0.35
            if 0 < u_ < 0.9:              # a shimmer sweeps across the new clue (Rahul, 8 Dec)
                card = shimmer(card, u_ / 0.9)
            paste_c(img, card, W / 2 + dx, y + math.sin(tt * 1.8 + ci) * 3)
            paste_c(img, pill_sprite(tags[ci][0], 26, fill=tags[ci][1], ink=WHITE), 200 + 170 + dx, y - 78)
            pop_words(img, ct["clues"][ci], 50, INKC, W / 2 + dx, y + 4, at + 0.25, tt, W - 540, stagger=0.06, ink=True)
        # a revealed letter: a big tile pops in the middle, then flies up into its place
        for i, at in lmarks.items():
            u = tt - at
            if not 0 <= u < FLY:
                continue
            k1 = clamp01(u / 0.3)
            k2 = ease(clamp01((u - 0.4) / (FLY - 0.4)))
            size = 230 * (1 - k2) + tw * k2
            cx = W / 2 * (1 - k2) + slots[i] * k2
            cy = 600 * (1 - k2) + ytile * k2
            if k2 < 0.3:
                glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
                rr = 200 * pop(k1)
                ImageDraw.Draw(glow).ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=GOLD + (int(110 * (1 - k2 / 0.3)),))
                img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(40)))
            paste_c(img, letter_tile(size, size * 1.18, "hint", name[i]), cx, cy, max(0.05, pop(k1)), 1.0, (1 - k2) * math.sin(u * 14) * 6)
        return
    kr = clamp01((tt - e["rev"]) / 0.5)
    PY = 650                                   # the three panels: outline, photo and flag, all about 440 high (Rahul, 8 Dec)
    o = country_outline(ct["code"], 400)
    if o is not None:
        b, _ = box_sprite(450, 450, 225, (255, 255, 255, 50), (255, 255, 255, 160), 4, False)
        paste_c(img, b, 330, PY, max(0.05, pop(kr)))
        paste_c(img, o, 330, PY, max(0.05, pop(kr)))
    ph = photo(ct["code"], 640, 440)
    if ph is not None:
        paste_c(img, ph, 960, PY, max(0.05, pop(clamp01((tt - e["rev"] - 0.15) / 0.5))))
        cr = S["CONTENT"].get("credits", {}).get(ct["code"])
        if cr:
            paste_c(img, text_sprite([(f"Photo: {cr['artist'][:40]}, {cr['license']}", WHITE)], 22, 3, "s"), 960, PY + 250, 1, kr)
        if ct.get("photo"):
            paste_c(img, pill_sprite(ct["photo"].upper()[:44], 24), 960, PY - 250, 1, kr)
    f = fv.flag_fit(ct["code"], 500, 440)
    kf = pop(clamp01((tt - e["rev"] - 0.3) / 0.5))
    fb, _ = box_sprite(f.width + 20, f.height + 20, 14, (255, 255, 255, 255), None, 0, True)
    paste_c(img, fb, 1590, PY, max(0.05, kf))
    paste_c(img, wavy_flag(f, tt), 1590, PY, max(0.05, kf))
    # confetti as the pictures land (Rahul, 8 Dec: "have some confetti at this point")
    for j, cx in enumerate((330, 960, 1590)):
        confetti(img, cx, PY - 120, tt - e["rev"] - 0.75 - j * 0.12, seed=e["c"] * 7 + j, n=50, power=0.85)


def wavy_flag(f, tt, amp=None, waves=1.6, speed=3.2):
    """A flag waving in the wind (Rahul, 8 Dec): each column moves up and down along a travelling wave,
    with light and shade where the cloth bends. The left edge stays still, like at a pole."""
    a = np.asarray(f, np.float32)
    h, w = a.shape[:2]
    amp = amp if amp is not None else h * 0.045
    pad = int(amp * 2) + 2
    out = np.zeros((h + 2 * pad, w, 4), np.float32)
    xs = np.arange(w, dtype=np.float32)
    ph = xs / w * waves * 2 * math.pi - tt * speed
    grip = np.clip(xs / (w * 0.18), 0, 1)          # still at the pole, free further out
    dy = (np.sin(ph) * amp * grip).astype(np.int32)
    light = 1 + np.cos(ph) * 0.13 * grip
    for x in range(w):
        out[pad + dy[x]: pad + dy[x] + h, x, :3] = a[:, x, :3] * light[x]
        out[pad + dy[x]: pad + dy[x] + h, x, 3] = a[:, x, 3]
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGBA")


# ---- the slow change (v3, Rahul 8 Dec: a real scene, a place with people, on a backdrop that looks like scenery)
SCENE = (140, 140, 1780, 1000)
CW, CH = SCENE[2] - SCENE[0], SCENE[3] - SCENE[1]
GROUNDISH = {"ground", "sand", "back", "road", "front", "moon", "floor"}       # things standing here cast a shadow


def _vgrad(w, h, top, bot):
    ys = np.linspace(0, 1, max(1, int(h)))[:, None, None]
    g = np.array(top, np.float32) * (1 - ys) + np.array(bot, np.float32) * ys
    return Image.fromarray(np.repeat(g, int(w), axis=1).astype(np.uint8)).convert("RGBA")


def _wave(y, amp, per, ph, w, k=1):
    return [(x * k, (y + amp * math.sin(x / per + ph) + amp * 0.4 * math.sin(x / (per * 0.37) + ph * 2)) * k) for x in range(0, w + 21, 20)]


def _emo_decor(lay, code, size, x, y, k, alpha=1.0):
    im = Image.open(gc.EMOJI_DIR / f"{code}.png").convert("RGBA").resize((int(size * k), int(size * k)), Image.LANCZOS)
    if alpha < 1:
        im = fade(im, alpha)
    lay.alpha_composite(im, (int(x * k - im.width / 2), int(y * k - im.height / 2)))


def _sky(lay, k, horizon, top=(112, 190, 245), bot=(208, 236, 255), sun=True, clouds=3, seed=1):
    lay.alpha_composite(_vgrad(CW * k, horizon * k, top, bot), (0, 0))
    r = random.Random(seed)
    if sun:
        _emo_decor(lay, "2600", 150, CW - 170, 105, k)
    for i in range(clouds):
        _emo_decor(lay, "2601", r.randint(150, 220), 220 + i * (CW - 520) / max(1, clouds - 1) + r.uniform(-60, 60), r.uniform(70, 150), k, 0.95)


def _hills(d, k, base, amp, per, ph, col, w=CW, h=CH):
    pts = _wave(base, amp, per, ph, w, k)
    d.polygon(pts + [(w * k + 20, h * k), (0, h * k)], fill=col)


def bd_park(lay, k):
    hz = 330
    _sky(lay, k, hz + 40, seed=2)
    d = ImageDraw.Draw(lay)
    _hills(d, k, hz - 30, 22, 160, 0.5, (150, 205, 135))
    _hills(d, k, hz, 16, 230, 2.0, (118, 188, 104))
    r = random.Random(5)
    for x in range(30, CW, 64):
        if r.random() < 0.75:
            _emo_decor(lay, r.choice(["1f333", "1f332"]), r.randint(46, 62), x + r.uniform(-14, 14), hz + 8 + r.uniform(-6, 6), k)
    lay.alpha_composite(_vgrad(CW * k, (CH - hz - 25) * k, (128, 206, 94), (82, 166, 58)), (0, int((hz + 25) * k)))
    d = ImageDraw.Draw(lay)
    for _ in range(520):                                          # tufts of grass
        x, y = r.uniform(0, CW), r.uniform(hz + 40, CH)
        ln = 5 + (y - hz) / CH * 12
        d.line([(x * k, y * k), ((x - 2) * k, (y - ln) * k)], fill=(66, 140, 46), width=int(2 * k))
    path = [(700, CH), (760, 700), (800, 520), (812, hz + 30), (826, hz + 30), (850, 520), (930, 700), (1010, CH)]
    d.polygon([(x * k, y * k) for x, y in path], fill=(228, 208, 160), outline=(198, 176, 128))
    d.ellipse([170 * k, 470 * k, 560 * k, 590 * k], fill=(106, 186, 232), outline=(74, 152, 206), width=int(6 * k))
    d.arc([230 * k, 500 * k, 420 * k, 540 * k], 200, 330, fill=(220, 245, 255), width=int(4 * k))


def bd_beach(lay, k):
    hz = 290
    _sky(lay, k, hz, top=(100, 186, 245), bot=(214, 240, 255), seed=3)
    lay.alpha_composite(_vgrad(CW * k, (500 - hz) * k, (36, 140, 204), (82, 196, 232)), (0, int(hz * k)))
    d = ImageDraw.Draw(lay)
    d.polygon([(1180 * k, hz * k), (1260 * k, (hz - 34) * k), (1330 * k, (hz - 20) * k), (1420 * k, hz * k)], fill=(92, 156, 110))   # an island
    r = random.Random(7)
    for _ in range(70):                                           # little waves
        x, y = r.uniform(0, CW), r.uniform(hz + 12, 490)
        w = 14 + (y - hz) / 210 * 30
        d.arc([(x - w) * k, (y - 5) * k, (x + w) * k, (y + 5) * k], 200, 340, fill=(230, 248, 255), width=int(2 * k))
    lay.alpha_composite(_vgrad(CW * k, (CH - 500) * k, (226, 200, 146), (236, 207, 150)), (0, int(500 * k)))
    d = ImageDraw.Draw(lay)
    d.polygon(_wave(512, 6, 70, 1, CW, k) + [(CW * k + 20, 530 * k), (0, 530 * k)], fill=(246, 224, 172))
    lay2 = Image.new("RGBA", lay.size, (0, 0, 0, 0))
    d2 = ImageDraw.Draw(lay2)
    d2.line(_wave(502, 7, 70, 1, CW, k), fill=(255, 255, 255, 230), width=int(12 * k))
    lay.alpha_composite(lay2)
    d = ImageDraw.Draw(lay)
    for _ in range(900):
        x, y = r.uniform(0, CW), r.uniform(535, CH)
        d.ellipse([x * k, y * k, (x + 2) * k, (y + 2) * k], fill=(214, 186, 128))


def bd_city(lay, k):
    hz = 380
    _sky(lay, k, hz, top=(140, 202, 250), bot=(226, 240, 255), sun=False, clouds=3, seed=4)
    d = ImageDraw.Draw(lay)
    r = random.Random(9)
    x = 0
    while x < CW:                                                 # far buildings with windows
        w, h = r.randint(90, 170), r.randint(130, 300)
        col = r.choice([(156, 172, 200), (140, 158, 190), (170, 184, 208)])
        d.rectangle([x * k, (hz - h) * k, (x + w) * k, hz * k], fill=col)
        for wy in range(int(hz - h + 16), int(hz - 10), 26):
            for wx in range(int(x + 12), int(x + w - 12), 22):
                d.rectangle([wx * k, wy * k, (wx + 10) * k, (wy + 14) * k], fill=(214, 228, 245))
        x += w + r.randint(4, 18)
    for i, code in enumerate(["1f3e2", "1f3eb", "1f3e6", "1f3e8", "1f3ec", "1f3e5", "1f3e2"]):
        sz = r.randint(150, 190)
        _emo_decor(lay, code, sz, 120 + i * (CW - 240) / 6, hz - sz * 0.42, k)
    d = ImageDraw.Draw(lay)
    d.rectangle([0, hz * k, CW * k, 520 * k], fill=(206, 206, 214))                     # back pavement
    for tx in range(0, CW, 60):
        d.line([(tx * k, hz * k), ((tx - 30) * k, 520 * k)], fill=(188, 188, 198), width=int(2 * k))
    d.rectangle([0, 514 * k, CW * k, 522 * k], fill=(160, 160, 170))
    d.rectangle([0, 522 * k, CW * k, 690 * k], fill=(72, 76, 88))                       # the road
    for dx in range(20, CW, 120):
        d.rectangle([dx * k, 602 * k, (dx + 64) * k, 610 * k], fill=(245, 245, 245))
    for zx in range(1180, 1330, 30):
        d.rectangle([zx * k, 530 * k, (zx + 16) * k, 682 * k], fill=(232, 232, 236))
    d.rectangle([0, 690 * k, CW * k, 698 * k], fill=(160, 160, 170))
    d.rectangle([0, 698 * k, CW * k, CH * k], fill=(214, 214, 222))                     # front pavement
    for ty in range(720, CH, 46):
        d.line([(0, ty * k), (CW * k, ty * k)], fill=(196, 196, 206), width=int(2 * k))


def bd_farm(lay, k):
    hz = 420
    _sky(lay, k, hz, seed=6)
    d = ImageDraw.Draw(lay)
    _hills(d, k, hz - 40, 26, 200, 1.2, (148, 202, 128))
    _hills(d, k, hz - 8, 18, 260, 3.0, (120, 184, 100))
    _emo_decor(lay, "1f3e0", 150, 1360, hz - 48, k)
    _emo_decor(lay, "1f333", 110, 1480, hz - 36, k)
    _emo_decor(lay, "1f333", 90, 1240, hz - 28, k)
    d = ImageDraw.Draw(lay)
    y, i = hz, 0
    while y < CH:                                                 # crop rows, wider nearer
        h = 10 + (y - hz) * 0.12
        d.rectangle([0, y * k, CW * k, (y + h) * k], fill=[(132, 196, 84), (110, 180, 70), (196, 200, 92), (120, 186, 76)][i % 4])
        y += h
        i += 1
    for fx in range(10, CW, 92):                                  # a wooden fence
        d.rectangle([fx * k, 448 * k, (fx + 10) * k, 500 * k], fill=(150, 104, 62))
    for fy in (458, 482):
        d.rectangle([0, fy * k, CW * k, (fy + 7) * k], fill=(170, 120, 74))


def bd_space(lay, k):
    lay.alpha_composite(_vgrad(CW * k, CH * k, (6, 6, 28), (34, 18, 72)), (0, 0))
    r = random.Random(11)
    neb = Image.new("RGBA", lay.size, (0, 0, 0, 0))
    dn = ImageDraw.Draw(neb)
    for col in [(140, 60, 200), (40, 110, 220), (200, 70, 150)]:
        cx, cy, rr = r.uniform(200, CW - 200), r.uniform(100, 500), r.uniform(160, 280)
        dn.ellipse([(cx - rr) * k, (cy - rr * 0.6) * k, (cx + rr) * k, (cy + rr * 0.6) * k], fill=col + (60,))
    lay.alpha_composite(neb.filter(ImageFilter.GaussianBlur(70 * k)))
    d = ImageDraw.Draw(lay)
    for _ in range(320):
        x, y, rr = r.uniform(0, CW), r.uniform(0, 640), r.uniform(0.8, 2.4)
        d.ellipse([(x - rr) * k, (y - rr) * k, (x + rr) * k, (y + rr) * k], fill=(255, 255, 255, r.randint(120, 255)))
    pts = _wave(660, 18, 300, 0.8, CW, k)
    lay.alpha_composite(_vgrad(CW * k, (CH - 630) * k, (178, 178, 192), (118, 118, 134)), (0, int(630 * k)))
    mask = Image.new("L", lay.size, 0)
    ImageDraw.Draw(mask).polygon([(0, 0), (CW * k + 20, 0)] + pts[::-1], fill=255)
    top = _vgrad(CW * k, CH * k, (6, 6, 28), (34, 18, 72)).crop((0, 0, lay.width, lay.height))
    sky_part = lay.copy()
    lay.paste(sky_part, (0, 0), mask)
    d = ImageDraw.Draw(lay)
    for _ in range(14):                                           # craters
        x, y = r.uniform(40, CW - 40), r.uniform(700, CH - 20)
        w = r.uniform(30, 90) * (0.6 + (y - 660) / 400)
        d.ellipse([(x - w) * k, (y - w * 0.3) * k, (x + w) * k, (y + w * 0.3) * k], fill=(132, 132, 148), outline=(196, 196, 208), width=int(3 * k))


def bd_sea(lay, k):
    lay.alpha_composite(_vgrad(CW * k, CH * k, (66, 194, 232), (12, 70, 140)), (0, 0))
    r = random.Random(13)
    rays = Image.new("RGBA", lay.size, (0, 0, 0, 0))
    dr = ImageDraw.Draw(rays)
    for i in range(7):
        x = 120 + i * 230 + r.uniform(-40, 40)
        dr.polygon([(x * k, 0), ((x + 70) * k, 0), ((x + 260) * k, 700 * k), ((x + 120) * k, 700 * k)], fill=(255, 255, 255, 34))
    lay.alpha_composite(rays.filter(ImageFilter.GaussianBlur(18 * k)))
    d = ImageDraw.Draw(lay)
    for _ in range(40):
        x, y, rr = r.uniform(0, CW), r.uniform(20, 660), r.uniform(4, 13)
        d.ellipse([(x - rr) * k, (y - rr) * k, (x + rr) * k, (y + rr) * k], outline=(220, 245, 255, 150), width=int(2 * k))
    pts = _wave(690, 12, 180, 0.3, CW, k)
    floor = _vgrad(CW * k, CH * k, (234, 214, 160), (206, 184, 130))
    mask = Image.new("L", lay.size, 0)
    ImageDraw.Draw(mask).polygon(pts + [(CW * k + 20, CH * k), (0, CH * k)], fill=255)
    lay.paste(floor, (0, 0), mask)
    d = ImageDraw.Draw(lay)
    for _ in range(26):                                           # ripples in the sand
        x, y = r.uniform(0, CW), r.uniform(720, CH - 10)
        d.arc([(x - 40) * k, (y - 6) * k, (x + 40) * k, (y + 6) * k], 200, 340, fill=(190, 166, 116), width=int(2 * k))
    for i in range(12):                                           # seaweed
        x0 = 60 + i * 140 + r.uniform(-30, 30)
        hgt = r.uniform(120, 230)
        pts2 = [((x0 + 14 * math.sin(t / 22 + i)) * k, (700 - t) * k) for t in range(0, int(hgt), 6)]
        d.line(pts2, fill=r.choice([(46, 160, 92), (30, 130, 80), (70, 180, 100)]), width=int(10 * k), joint="curve")
    for _ in range(5):
        x, y = r.uniform(80, CW - 80), r.uniform(720, 760)
        d.ellipse([(x - 60) * k, (y - 26) * k, (x + 60) * k, (y + 26) * k], fill=(120, 130, 140), outline=(90, 100, 110), width=int(3 * k))


def bd_classroom(lay, k):
    lay.alpha_composite(_vgrad(CW * k, 600 * k, (252, 240, 216), (240, 224, 196)), (0, 0))
    d = ImageDraw.Draw(lay)
    d.rectangle([0, 540 * k, CW * k, 600 * k], fill=(214, 180, 140))
    d.rectangle([470 * k, 30 * k, 1170 * k, 250 * k], fill=(150, 100, 60))               # the blackboard
    d.rectangle([486 * k, 46 * k, 1154 * k, 234 * k], fill=(40, 92, 70))
    f = gf("t", 54 * k)
    d.text((820 * k, 110 * k), "2 + 3 = 5", font=f, anchor="mm", fill=(240, 244, 236))
    d.text((820 * k, 185 * k), "A  B  C", font=gf("t", 46 * k), anchor="mm", fill=(240, 244, 236))
    d.rectangle([60 * k, 40 * k, 320 * k, 250 * k], fill=(240, 240, 240))                 # a window with sky
    lay.alpha_composite(_vgrad(240 * k, 190 * k, (130, 200, 250), (210, 236, 255)), (int(70 * k), int(50 * k)))
    d = ImageDraw.Draw(lay)
    d.rectangle([186 * k, 50 * k, 194 * k, 240 * k], fill=(240, 240, 240))
    d.rectangle([70 * k, 141 * k, 310 * k, 149 * k], fill=(240, 240, 240))
    lay.alpha_composite(_vgrad(CW * k, (CH - 600) * k, (206, 156, 104), (176, 124, 78)), (0, int(600 * k)))
    d = ImageDraw.Draw(lay)
    y = 600
    while y < CH:                                                 # floor boards
        d.line([(0, y * k), (CW * k, y * k)], fill=(150, 104, 64), width=int(2 * k))
        y += 22 + (y - 600) * 0.1


BACKDROPS = {"park": bd_park, "beach": bd_beach, "city": bd_city, "farm": bd_farm, "space": bd_space, "under the sea": bd_sea, "classroom": bd_classroom}


def scene_card(theme):
    """The scene's backdrop on a card with a white rim and a deep shadow (cached per theme)."""
    key = ("scard", theme)
    c = CACHE()
    if key not in c:
        k = 2
        lay = Image.new("RGBA", (CW * k, CH * k), (0, 0, 0, 255))
        BACKDROPS.get(theme, bd_park)(lay, k)
        lay = lay.resize((CW, CH), Image.LANCZOS)
        mask = Image.new("L", (CW, CH), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, CW - 1, CH - 1], 44, fill=255)
        lay.putalpha(mask)
        card = rich_box(CW, CH, 44, (255, 255, 255), (255, 255, 255), WHITE, 0).copy()
        card.alpha_composite(lay, (46, 46))
        ImageDraw.Draw(card).rounded_rectangle([46, 46, 46 + CW - 1, 46 + CH - 1], 44, outline=WHITE + (255,), width=8)
        full = Image.new("RGBA", (S["W"], S["H"]), (0, 0, 0, 0))
        full.alpha_composite(card, (SCENE[0] - 46, SCENE[1] - 46))
        c[key] = full
    return c[key]


def obj_sprite(o, size=None, hue=0, extra_angle=0.0):
    return emoji(o["code"], int(size or o["size"]), flip=o.get("flip", False), hue=hue, angle=o.get("rot", 0) + extra_angle)


def paste_scene_obj(lay, o, im, cx, cy):
    """An object in the scene, with a soft shadow on the ground under it when it stands on something."""
    if o["zone"] in GROUNDISH:
        sz = o["size"]
        sh = Image.new("RGBA", (int(sz * 1.2), int(sz * 0.4)), (0, 0, 0, 0))
        ImageDraw.Draw(sh).ellipse([sz * 0.2, sz * 0.12, sz * 1.0, sz * 0.28], fill=(20, 20, 30, 90))
        sh = sh.filter(ImageFilter.GaussianBlur(max(2, sz / 18)))
        lay.alpha_composite(sh, (int(o["x"] - sh.width / 2), int(o["y"] + sz * 0.5 - sh.height / 2 - sz * 0.08)))
    lay.alpha_composite(im, (int(cx - im.width / 2), int(cy - im.height / 2)))


def scene_layers(rd, key_):
    """(back, front): the card with every object behind the changing one, and every object in front of it."""
    key = ("slayers", key_)
    c = CACHE()
    if key not in c:
        back = scene_card(rd["theme"]).copy()
        front = Image.new("RGBA", back.size, (0, 0, 0, 0))
        ci = rd["change"]["index"] if rd.get("change") else -1
        for i, o in enumerate(rd["objects"]):
            if i == ci:
                continue
            paste_scene_obj(back if i < ci or ci < 0 else front, o, obj_sprite(o), o["x"], o["y"])
        c[key] = (back, front)
    return c[key]


def changed_obj(rd, k):
    """The changing object at progress k (0..1): (sprite, cx, cy)."""
    if rd.get("picture"):
        _, _, cx, cy = pic_frame(rd, k)
        return pic_closeup(rd, k), cx, cy
    ch = rd["change"]
    o = rd["objects"][ch["index"]]
    cx, cy, sz = o["x"], o["y"], o["size"]
    t_ = ch["type"]
    if t_ == "colour":
        a = obj_sprite(o)
        b = obj_sprite(o, hue=ch["hue"])
        k2 = round(k * 40) / 40
        im = Image.blend(a, b, k2) if k2 > 0 else a
    elif t_ == "size":
        ns = sz * (1 + (ch["scale"] - 1) * round(k * 60) / 60)
        im = obj_sprite(o, ns)
        if o["zone"] in GROUNDISH:
            cy -= (ns - sz) / 2                 # it grows upwards from where it stands
    elif t_ == "fade":
        im = fade(obj_sprite(o), 1 - k)
    elif t_ == "turn":
        im = obj_sprite(o, extra_angle=ch["angle"] * round(k * 60) / 60)
    else:
        im = obj_sprite(o)
        cx += ch["dx"] * k
        cy += ch["dy"] * k
    return im, cx, cy


# ---- The Slow Change from a picture (Rahul, 8 Dec): the picture stays still; one object in it slowly changes colour
# or disappears. Masks and "after" pictures come from picture_changes.py, in the job's pictures/ folder.
def _pic_dir():
    return pathlib.Path(S["JOB_DIR"]) / "pictures"


def pic_assets(rd):
    """(picture, after, mask, (x, y) of the picture on screen), all scaled to fit the scene card (cached)."""
    ch = rd["change"]
    key = ("pic", rd["picture"], ch["mask"])
    c = CACHE()
    if key not in c:
        a = Image.open(_pic_dir() / rd["picture"]).convert("RGB")
        sc = min(CW / a.width, CH / a.height)
        size = (int(a.width * sc), int(a.height * sc))
        A = a.resize(size, Image.LANCZOS)
        B = Image.open(_pic_dir() / ch["after"]).convert("RGB").resize(size, Image.LANCZOS)
        M = Image.open(_pic_dir() / ch["mask"]).convert("L").resize(size, Image.LANCZOS).filter(ImageFilter.GaussianBlur(0.8))
        bbox = M.point(lambda v: 255 if v > 40 else 0).getbbox()
        ox, oy = SCENE[0] + (CW - size[0]) // 2, SCENE[1] + (CH - size[1]) // 2
        c[key] = (A, B, M, (ox, oy), bbox)
    return c[key]


def pic_card(rd):
    """The picture on a card with a white rim and a shadow (cached)."""
    key = ("piccard", rd["picture"])
    c = CACHE()
    if key not in c:
        A, B, M, (ox, oy), _ = pic_assets(rd)
        w, h = A.size
        card = rich_box(w, h, 40, (255, 255, 255), (255, 255, 255), WHITE, 0).copy()
        im = A.convert("RGBA")
        m = Image.new("L", (w, h), 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], 40, fill=255)
        im.putalpha(m)
        card.alpha_composite(im, (46, 46))
        ImageDraw.Draw(card).rounded_rectangle([46, 46, 46 + w - 1, 46 + h - 1], 40, outline=WHITE + (255,), width=8)
        full = Image.new("RGBA", (S["W"], S["H"]), (0, 0, 0, 0))
        full.alpha_composite(card, (ox - 46, oy - 46))
        c[key] = full
    return c[key]


def pic_region(rd, k):
    """The changed part of the picture at progress k: (patch RGBA over the bbox, x, y on screen)."""
    A, B, M, (ox, oy), (x0, y0, x1, y1) = pic_assets(rd)
    ch = rd["change"]
    box = (x0, y0, x1, y1)
    a = A.crop(box)
    if ch["type"] == "colour":
        hsv = np.asarray(a.convert("HSV")).copy()
        tot = (ch.get("hue", 150) + 180) % 360 - 180            # the short way round the colour wheel (red to blue via purple, not via green)
        deg = tot * k                                           # the hue turns step by step (no muddy blend)
        hsv[..., 0] = (hsv[..., 0].astype(int) + int(round(deg / 360 * 255))) % 256
        hsv[..., 1] = (hsv[..., 1] * (1 - 0.15 * k)).astype(np.uint8)       # a little softer than the full shift
        b = Image.fromarray(hsv, "HSV").convert("RGB")
        patch = b.convert("RGBA")
        patch.putalpha(M.crop(box))
    elif ch["type"] == "tint":                                # a white thing slowly takes on a colour (white flowers -> pink)
        col = Image.new("RGB", a.size, tuple(ch.get("tint", (255, 120, 180))))
        patch = Image.blend(a, col, 0.55 * k).convert("RGBA")
        patch.putalpha(M.crop(box))
    else:                                                     # fade: the filled-in picture shows through
        patch = B.crop(box).convert("RGBA")
        patch.putalpha(M.crop(box).point(lambda v: int(v * k)))
    return patch, ox + x0, oy + y0


def pic_frame(rd, k):
    lay = pic_card(rd).copy()
    patch, px, py = pic_region(rd, k)
    lay.alpha_composite(patch, (int(px), int(py)))
    _, _, _, (ox, oy), (x0, y0, x1, y1) = pic_assets(rd)
    cx, cy = ox + (x0 + x1) / 2, oy + (y0 + y1) / 2
    ring = Image.new("RGBA", (max(1, x1 - x0), max(1, y1 - y0)), (0, 0, 0, 0))
    return lay, ring, cx, cy


def pic_closeup(rd, k):
    """A close-up of the changed part (with some of its surroundings) at progress k, for BEFORE / AFTER."""
    A, B, M, (ox, oy), (x0, y0, x1, y1) = pic_assets(rd)
    lay, *_ = pic_frame(rd, k)
    w, h = x1 - x0, y1 - y0
    side = max(w, h) * 1.5 + 40
    cx, cy = ox + (x0 + x1) / 2, oy + (y0 + y1) / 2
    return lay.crop((int(cx - side / 2), int(cy - side / 2), int(cx + side / 2), int(cy + side / 2)))


def scene_frame(rd, key_, k):
    """The whole scene at change progress k, as a frame-sized layer."""
    if rd.get("picture"):
        return pic_frame(rd, k)
    back, front = scene_layers(rd, key_)
    lay = back.copy()
    im, cx, cy = changed_obj(rd, k)
    o = dict(rd["objects"][rd["change"]["index"]])
    o["x"], o["y"] = cx, cy
    paste_scene_obj(lay, o, im, cx, cy)
    lay.alpha_composite(front)
    return lay, im, cx, cy


def change_box(rd):
    """The changed thing's box on screen: (x0, y0, x1, y1)."""
    if rd.get("picture"):
        _, _, _, (ox, oy), (x0, y0, x1, y1) = pic_assets(rd)
        return ox + x0, oy + y0, ox + x1, oy + y1
    o = rd["objects"][rd["change"]["index"]]
    h = o["size"] * (rd["change"].get("scale", 1.0) if rd["change"]["type"] == "size" else 1.0)
    dx, dy = rd["change"].get("dx", 0), rd["change"].get("dy", 0)
    return (o["x"] - h / 2 + min(0, dx), o["y"] - h / 2 + min(0, dy), o["x"] + h / 2 + max(0, dx), o["y"] + h / 2 + max(0, dy))


def closeup(rd, key_, k, w, h):
    """A close-up of the scene around the changed thing at progress k, w x h, with some of its surroundings."""
    ck = ("closeup", key_, round(k, 3), w, h)
    c = CACHE()
    if ck not in c:
        lay, *_ = scene_frame(rd, key_, k)
        x0, y0, x1, y1 = change_box(rd)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        cw = max((x1 - x0) * 1.9, (y1 - y0) * 1.9 * w / h, 220)
        ch_ = cw * h / w
        cx = min(max(cx, SCENE[0] + cw / 2), SCENE[2] - cw / 2) if cw < SCENE[2] - SCENE[0] else cx
        cy = min(max(cy, SCENE[1] + ch_ / 2), SCENE[3] - ch_ / 2) if ch_ < SCENE[3] - SCENE[1] else cy
        crop = lay.crop((int(cx - cw / 2), int(cy - ch_ / 2), int(cx + cw / 2), int(cy + ch_ / 2))).resize((w, h), Image.LANCZOS)
        bg = Image.new("RGBA", (w, h), (255, 255, 255, 255))
        bg.alpha_composite(crop)
        m = Image.new("L", (w, h), 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], 26, fill=255)
        bg.putalpha(m)
        # where the changed thing sits inside the close-up (for its ring)
        sc = w / cw
        bg.info["box"] = ((x0 - (cx - cw / 2)) * sc, (y0 - (cy - ch_ / 2)) * sc, (x1 - (cx - cw / 2)) * sc, (y1 - (cy - ch_ / 2)) * sc)
        if len(c) > 600:
            c.clear()
        c[ck] = bg
    return c[ck]


def draw_before_after(img, rd, tt, t0, key_):
    W = S["W"]
    lt = tt - t0
    kd = clamp01(lt / 0.3)
    img.alpha_composite(Image.new("RGBA", img.size, (10, 6, 30, int(170 * kd))))       # the scene steps back
    cw, chh = 640, 480
    for j in range(2):
        ks = ease(clamp01((lt - j * 0.15) / 0.45))
        if ks <= 0:
            continue
        bx = W / 2 + (j - 0.5) * 760 + (1 - ks) * (-500 if j == 0 else 500)
        by = 600
        col = (40, 70, 160) if j == 0 else RED
        frame = rich_box(cw + 28, chh + 28, 40, (255, 255, 255), (236, 240, 250), col, 8, col if j else None)
        paste_c(img, frame, bx, by, 1.0, ks)
        if j == 0:
            pic = closeup(rd, key_, 0.0, cw, chh)
        else:                                                  # the AFTER card wipes from before to after
            kw = ease(clamp01((lt - 0.7) / 0.9))
            a_ = closeup(rd, key_, 0.0, cw, chh)
            b_ = closeup(rd, key_, 1.0, cw, chh)
            pic = a_.copy()
            if kw > 0:
                m = Image.new("L", (cw, chh), 0)
                xw = kw * (cw + chh * 0.5)
                ImageDraw.Draw(m).polygon([(0, 0), (xw, 0), (xw - chh * 0.5, chh), (0, chh)], fill=255)
                bm = Image.composite(b_, a_, m)
                bm.putalpha(a_.getchannel("A"))
                pic = bm
                if kw < 1:                                     # a bright edge where the wipe is
                    ln = Image.new("RGBA", (cw, chh), (0, 0, 0, 0))
                    ImageDraw.Draw(ln).line([(xw, 0), (xw - chh * 0.5, chh)], fill=(255, 255, 255, 220), width=10)
                    pic.alpha_composite(ln.filter(ImageFilter.GaussianBlur(3)))
            kr = clamp01((lt - 1.7) / 0.35)
            if kr > 0:                                         # then the changed thing is circled
                x0, y0, x1, y1 = b_.info.get("box", (0, 0, cw, chh))
                cx_, cy_ = (x0 + x1) / 2, (y0 + y1) / 2
                rx, ry = (x1 - x0) * 0.62 + 18 + 6 * math.sin(tt * 6), (y1 - y0) * 0.66 + 18 + 6 * math.sin(tt * 6)
                ring = Image.new("RGBA", (cw, chh), (0, 0, 0, 0))
                ImageDraw.Draw(ring).ellipse([cx_ - rx, cy_ - ry, cx_ + rx, cy_ + ry], outline=RED + (int(255 * kr),), width=9)
                pic = pic.copy()
                pic.alpha_composite(ring)
        paste_c(img, pic, bx, by, 1.0, ks)
        tab = pill_sprite(("BEFORE" if j == 0 else "AFTER"), 46, fill=col, ink=WHITE)
        paste_c(img, tab, bx, by - chh / 2 - 22, max(0.05, pop(ks)), ks)
    kb = clamp01((lt - 0.4) / 0.35)
    if kb > 0:                                                 # the round arrow badge between the cards
        bd = Image.new("RGBA", (150, 150), (0, 0, 0, 0))
        d = ImageDraw.Draw(bd)
        d.ellipse([6, 10, 144, 148], fill=(0, 0, 0, 90))
        d.ellipse([4, 4, 140, 140], fill=S["HI"], outline=WHITE, width=7)
        d.polygon([(38, 60), (78, 60), (78, 38), (116, 72), (78, 106), (78, 84), (38, 84)], fill=INKC)
        paste_c(img, bd, W / 2, 600, max(0.05, pop(kb)) * (1 + 0.05 * math.sin(tt * 5)))
    paste_c(img, pill_sprite(CHANGE_TAG[rd["change"]["type"]], 40, fill=RED, ink=WHITE), W / 2, SCENE[1] - 8)     # the tag stays bright


def draw_slow(img, e, tt):
    rd = S["CONTENT"]["rounds"][e["r"]]
    W = S["W"]
    w0 = e.get("w0", e["start"])
    round_splash(img, e, tt, f"LEVEL {rd['level']}" + ("" if rd.get("picture") else f" · {len(rd['objects'])} OBJECTS"))
    if tt < w0 - 0.15:
        return
    kin = clamp01((tt - w0 + 0.15) / 0.45)
    if tt < e["n0"]:
        k = clamp01((tt - e["c0"]) / (e["c1"] - e["c0"]))
        k = k * k * (3 - 2 * k)
    elif tt < e["rp"]:
        k = 1.0
    else:
        k = clamp01((tt - e["rp"] - 0.3) / 1.6)            # the fast replay
    lay, im, cx, cy = scene_frame(rd, e["r"], k)
    if kin < 1:                                           # the scene grows into place
        sc = 0.85 + 0.15 * ease(kin)
        l2 = lay.resize((int(lay.width * sc), int(lay.height * sc)), Image.LANCZOS)
        paste_c(img, l2, W / 2, S["H"] / 2 + (1 - ease(kin)) * 60, 1.0, clamp01(kin * 2))
        return
    # Rahul, 8 Dec: blur the scene first, then DID YOU NOTICE?; the blur goes away for the replay
    blur = 0.0
    if e["n0"] <= tt < e["rp"]:
        blur = clamp01((tt - e["n0"]) / 0.35)
    elif e["rp"] <= tt < e["rp"] + 0.4:
        blur = 1 - clamp01((tt - e["rp"]) / 0.4)
    if blur > 0.01:
        lay = lay.filter(ImageFilter.GaussianBlur(14 * blur))
    img.alpha_composite(lay)
    x0, y0, x1, y1 = SCENE
    if tt < e["n0"]:
        f = clamp01((tt - w0) / 15.0)                       # the 15-second bar, with the seconds left
        bw = x1 - x0 - 200
        b, _ = box_sprite(bw, 16, 8, (255, 255, 255, 80), None, 0, False)
        paste_c(img, b, (x0 + x1) / 2 - 50, y1 + 36)
        if f > 0.01:
            b2, _ = box_sprite(max(16, bw * f), 16, 8, S["HI"] + (255,), None, 0, False)
            paste_c(img, b2, x0 + 50 + max(16, bw * f) / 2, y1 + 36)
        left = max(0, math.ceil(15 - (tt - w0)))
        paste_c(img, pill_sprite(f"{left} s", 30, fill=S["HI"] if left > 3 else RED, ink=INKC if left > 3 else WHITE), x1 - 40, y1 + 36)
        if tt - w0 < 2.4:
            ka = clamp01((tt - w0) / 0.3) * clamp01((w0 + 2.4 - tt) / 0.3)
            paste_c(img, pill_sprite("WATCH CLOSELY…", 40, fill=S["HI"]), W / 2, y0 - 8, max(0.05, pop(ka)), ka)
    elif tt < e["rp"]:
        img.alpha_composite(Image.new("RGBA", img.size, (8, 10, 30, int(110 * blur))))
        t_txt = e["n0"] + 0.35
        if tt >= t_txt:
            letter_wave(img, "DID YOU NOTICE?", 150, S["HI"], W / 2, 500, t_txt, tt, stagger=0.04, fid="fr")
            paste_c(img, emoji("1f914", 150), W / 2, 700 + math.sin(tt * 3) * 8, max(0.05, pop(clamp01((tt - t_txt - 0.3) / 0.35))), 1.0, math.sin(tt * 2) * 8)
    else:
        kr = clamp01((tt - e["rp"]) / 0.4)
        pulse = 10 * math.sin((tt - e["rp"]) * 6)
        if rd.get("picture"):                     # an oval that fits the object's own shape
            _, _, _, _, (bx0, by0, bx1, by1) = pic_assets(rd)
            rx, ry = (bx1 - bx0) * 0.62 + 24 + pulse, (by1 - by0) * 0.66 + 24 + pulse
        else:
            rx = ry = max(im.width, im.height) * 0.68 + pulse
        ring = Image.new("RGBA", img.size, (0, 0, 0, 0))
        dl = ImageDraw.Draw(ring)
        dl.ellipse([cx - rx - 8, cy - ry - 8, cx + rx + 8, cy + ry + 8], outline=S["HI"] + (int(120 * kr),), width=26)
        ring = ring.filter(ImageFilter.GaussianBlur(10))
        ImageDraw.Draw(ring).ellipse([cx - rx, cy - ry, cx + rx, cy + ry], outline=RED + (int(255 * kr),), width=10)
        img.alpha_composite(ring)
        ch = rd["change"]
        paste_c(img, pill_sprite(CHANGE_TAG[ch["type"]], 40, fill=RED, ink=WHITE), W / 2, y0 - 8, max(0.05, pop(kr)))
        if tt - e["rp"] < 2.0:
            paste_c(img, pill_sprite("FAST REPLAY ×8", 28), 300, y1 + 36, 1, kr)
        if tt - e["rp"] >= 2.2:
            draw_before_after(img, rd, tt, e["rp"] + 2.2, e["r"])


# ---- broken mirror (v2, 8 Dec: a real picture and its mirror; the broken piece cracks like glass)
MIR_L, MIR_R = (110, 175, 900, 990), (1020, 175, 1810, 990)
SQUARE_EMOJI = {"1f320", "1f5bc", "1f4c5", "1f39e", "1f3b4"}          # emojis drawn as a square picture: no use in a mirror


def mirror_panel_box(side):
    """A panel: the real side is a white card; the mirror side is silver glass with streaks of light, in a thick
    silver frame."""
    key = ("mpanel", side)
    c = CACHE()
    if key not in c:
        x0, y0, x1, y1 = MIR_L if side == "L" else MIR_R
        w, h = x1 - x0, y1 - y0
        if side == "L":
            spr = rich_box(w, h, 40, (255, 255, 255), (238, 240, 250), WHITE, 8)
        else:
            spr = rich_box(w, h, 40, (226, 236, 250), (176, 194, 222), (236, 240, 250), 14, (190, 210, 255)).copy()
            streak = Image.new("RGBA", spr.size, (0, 0, 0, 0))
            dd = ImageDraw.Draw(streak)
            for xs, wd in ((0.18, 70), (0.32, 26), (0.62, 90), (0.8, 30)):
                x = 46 + w * xs
                dd.polygon([(x, 46), (x + wd, 46), (x + wd - h * 0.45, 46 + h), (x - h * 0.45, 46 + h)], fill=(255, 255, 255, 46))
            m = Image.new("L", spr.size, 0)
            ImageDraw.Draw(m).rounded_rectangle([46, 46, 46 + w - 1, 46 + h - 1], 40, fill=255)
            spr.alpha_composite(Image.composite(streak, Image.new("RGBA", spr.size, (0, 0, 0, 0)), m))
        c[key] = spr
    return c[key]


def mirror_panels(rd, ri):
    key = ("mirror", ri)
    c = CACHE()
    if key in c:
        return c[key]
    W, H = S["W"], S["H"]
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    cols, rows = rd["cols"], rd["rows"]
    f = rd["fault"]
    cells = {}
    for side, (x0, y0, x1, y1) in (("L", MIR_L), ("R", MIR_R)):
        lay.alpha_composite(mirror_panel_box(side), (int(x0 - 46), int(y0 - 46)))
        cw, ch = (x1 - x0) / cols, (y1 - y0) / rows
        sz = int(min(cw, ch) * 0.62)
        tile = int(min(cw, ch) * 0.86)
        for i, code in enumerate(rd["cells"]):
            r_, c_ = divmod(i, cols)
            if side == "R":
                c_ = cols - 1 - c_
            cx, cy = x0 + (c_ + 0.5) * cw, y0 + (r_ + 0.5) * ch
            t = rich_cell((248, 248, 255) if side == "L" else (236, 242, 255), tile, 0.24)
            lay.alpha_composite(t, (int(cx - t.width / 2), int(cy - t.height / 2)))
            flip = side == "R"
            hue, scl, ox, oy = 0, 1.0, 0.0, 0.0
            if side == "R" and i == f["index"]:
                if f["type"] == "swap":
                    code = f["code"]
                elif f["type"] == "colour":
                    hue = f["hue"]
                elif f["type"] == "facing":
                    flip = False
                elif f["type"] == "move":
                    ox, oy = f["dx"] * tile * 0.7, f["dy"] * tile * 0.7
                elif f["type"] == "bigger":
                    scl = f["scale"]
            im = emoji(code, int(sz * scl), flip=flip, hue=hue)
            lay.alpha_composite(im, (int(cx + ox - im.width / 2), int(cy + oy - im.height / 2)))
            if i == f["index"]:
                cells[side] = (cx, cy, tile)
    c[key] = (lay, cells)
    return c[key]


def crack(img, cx, cy, size, k, seed=3):
    """Glass cracks spreading out from (cx, cy), k from 0 (none) to 1 (all)."""
    r = random.Random(seed)
    lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    for j in range(9):
        a = j * 40 + r.uniform(-14, 14)
        ln = size * r.uniform(0.35, 0.62) * k
        pts = [(cx, cy)]
        x, y = cx, cy
        for seg in range(3):
            a2 = a + r.uniform(-18, 18)
            x += math.cos(math.radians(a2)) * ln / 3
            y += math.sin(math.radians(a2)) * ln / 3
            pts.append((x, y))
        d.line(pts, fill=(30, 20, 60, 230), width=6, joint="curve")
        d.line(pts, fill=(255, 255, 255, 255), width=2, joint="curve")
    for rr in (size * 0.16, size * 0.3):                       # rings of the break
        rr *= k
        d.arc([cx - rr, cy - rr, cx + rr, cy + rr], r.uniform(0, 60), r.uniform(200, 330), fill=(255, 255, 255, 200), width=2)
    img.alpha_composite(lay)


def draw_mirror(img, e, tt):
    rd = S["CONTENT"]["rounds"][e["r"]]
    W = S["W"]
    round_splash(img, e, tt, f"LEVEL {rd['level']} · {rd['cols'] * rd['rows']} PIECES")
    s0 = e["s0"]
    ent = s0 - 0.3
    if tt < ent - 0.15:
        return
    lay, cells = mirror_panels(rd, e["r"])
    k = clamp01((tt - ent + 0.15) / 0.45)
    if k < 1:
        paste_c(img, lay, W / 2, S["H"] / 2 + (1 - ease(k)) * 50, 0.9 + 0.1 * ease(k), clamp01(k * 2))
        return
    img.alpha_composite(lay)
    for side, x in (("L", (MIR_L[0] + MIR_L[2]) / 2), ("R", (MIR_R[0] + MIR_R[2]) / 2)):
        paste_c(img, pill_sprite("REAL" if side == "L" else "MIRROR", 34, fill=S["HI"] if side == "L" else (200, 214, 240), ink=INKC), x, MIR_L[1] - 6)
    if tt < e["s1"]:
        ring_timer(img, W / 2, 1018, 50, max(0.0, e["s1"] - tt), e["s1"] - s0)
        return
    kr = clamp01((tt - e["s1"]) / 0.4)
    cx, cy, sz = cells["R"]
    crack(img, cx, cy, sz * 1.1, ease(clamp01((tt - e["s1"]) / 0.3)), seed=e["r"] + 1)
    lay2 = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay2)
    r_ = sz * 0.62 + 8 * math.sin((tt - e["s1"]) * 7)
    d.ellipse([cx - r_, cy - r_, cx + r_, cy + r_], outline=RED + (int(255 * kr),), width=12)
    lx, ly, lsz = cells["L"]
    r2 = lsz * 0.6
    d.ellipse([lx - r2, ly - r2, lx + r2, ly + r2], outline=GREEN + (int(255 * kr),), width=8)
    img.alpha_composite(lay2)
    paste_c(img, pill_sprite(FAULT_TAG[rd["fault"]["type"]], 40, fill=RED, ink=WHITE), (MIR_R[0] + MIR_R[2]) / 2, 1030, max(0.05, pop(kr)))
    # then REAL and MIRROR close up, side by side
    lt2 = tt - e.get("cmp0", 1e9)
    if lt2 > 0:
        kd = clamp01(lt2 / 0.3)
        img.alpha_composite(Image.new("RGBA", img.size, (10, 6, 30, int(170 * kd))))
        for j, (side, lab, col) in enumerate((("L", "REAL", (40, 70, 160)), ("R", "MIRROR", RED))):
            ks = ease(clamp01((lt2 - j * 0.15) / 0.45))
            if ks <= 0:
                continue
            x_, y_, s_ = cells[side]
            box = (int(x_ - s_ * 0.75), int(y_ - s_ * 0.75), int(x_ + s_ * 0.75), int(y_ + s_ * 0.75))
            pic = Image.new("RGBA", (540, 540), (244, 245, 252, 255) if side == "L" else (222, 232, 248, 255))   # no black past the panel's edge
            pic.alpha_composite(lay.crop(box).resize((540, 540), Image.LANCZOS))
            if side == "R":
                tmp = Image.new("RGBA", lay.size, (0, 0, 0, 0))
                crack(tmp, x_, y_, s_ * 1.1, 1.0, seed=e["r"] + 1)
                pic.alpha_composite(fade(tmp.crop(box).resize((540, 540), Image.LANCZOS), 0.55))                  # lighter, so the piece shows
            m = Image.new("L", (540, 540), 0)
            ImageDraw.Draw(m).rounded_rectangle([0, 0, 539, 539], 34, fill=255)
            pic.putalpha(m)
            bx = W / 2 + (j - 0.5) * 720 + (1 - ks) * (-500 if j == 0 else 500)
            frame = rich_box(568, 568, 44, (255, 255, 255), (236, 240, 250), col, 8)
            paste_c(img, frame, bx, 590, 1.0, ks)
            paste_c(img, pic, bx, 590, 1.0, ks)
            paste_c(img, pill_sprite(lab, 46, fill=col, ink=WHITE), bx, 590 - 296, max(0.05, pop(ks)), ks)
        kb = clamp01((lt2 - 0.4) / 0.35)
        if kb > 0:
            bd = Image.new("RGBA", (150, 150), (0, 0, 0, 0))
            dd = ImageDraw.Draw(bd)
            dd.ellipse([4, 4, 140, 140], fill=S["HI"], outline=WHITE, width=7)
            dd.text((72, 74), "≠", font=gf("t", 90), anchor="mm", fill=INKC)
            paste_c(img, bd, W / 2, 590, max(0.05, pop(kb)))
        paste_c(img, pill_sprite(FAULT_TAG[rd["fault"]["type"]], 40, fill=RED, ink=WHITE), W / 2, 150)


# ============================== HD subscribe button (approved by Rahul 8 Dec; 4 varieties used at random) ==============================
SUB_STYLES = {
    0: dict(top=(255, 86, 72), bot=(190, 14, 26), rim=(120, 6, 14), icon="bell", bell=True, like=False),
    1: dict(top=(255, 86, 72), bot=(190, 14, 26), rim=(120, 6, 14), icon="logo", bell=False, like=False),
    2: dict(top=(255, 86, 72), bot=(190, 14, 26), rim=(120, 6, 14), icon="bell", bell=False, like=True),
    3: dict(top=(255, 128, 72), bot=(214, 26, 95), rim=(130, 10, 60), icon="bell", bell=True, like=False),
}


def _pill_button(label, h, top, bot, rim, ink, disc_fill, icon_img, done_tick=False):
    """A glossy pill button drawn at 3x: shadow, rim, gradient body, fading shine, a disc with an icon, the label."""
    k = 3
    f = gf("t", h * 0.40 * k)
    tw = f.getlength(label)
    H = int(h * k)
    disc = H * 0.70
    Wb = int(tw + disc + H * 0.95)
    m = int(H * 0.35)
    out = Image.new("RGBA", (Wb + 2 * m, H + 2 * m), (0, 0, 0, 0))
    sh = Image.new("RGBA", out.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([m, m + H * 0.12, m + Wb, m + H * 1.1], H // 2, fill=(20, 0, 10, 140))
    out.alpha_composite(sh.filter(ImageFilter.GaussianBlur(H * 0.09)))
    ys = np.linspace(0, 1, H)[:, None, None]
    grad = np.array(top, np.float32) * (1 - ys) + np.array(bot, np.float32) * ys
    body = Image.fromarray(np.repeat(grad, Wb, axis=1).astype(np.uint8)).convert("RGBA")
    gy = np.linspace(1, 0, int(H * 0.42))[:, None]
    band = Image.new("RGBA", (int(Wb - H * 0.5), int(H * 0.42)), (255, 255, 255, 0))
    band.putalpha(Image.fromarray(np.repeat((gy ** 1.5 * 80).astype(np.uint8), band.width, axis=1)))
    bm = Image.new("L", band.size, 0)
    ImageDraw.Draw(bm).rounded_rectangle([0, 0, band.width - 1, band.height - 1], int(H * 0.2), fill=255)
    band.putalpha(Image.fromarray(np.minimum(np.asarray(band.getchannel("A")), np.asarray(bm))))
    body.alpha_composite(band, (int(H * 0.25), int(H * 0.06)))
    mask = Image.new("L", (Wb, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, Wb - 1, H - 1], H // 2, fill=255)
    body.putalpha(mask)
    rimL = Image.new("RGBA", out.size, (0, 0, 0, 0))
    ImageDraw.Draw(rimL).rounded_rectangle([m, m + H * 0.06, m + Wb, m + H + H * 0.06], H // 2, fill=rim + (255,))
    out.alpha_composite(rimL)
    out.alpha_composite(body, (m, m))
    d = ImageDraw.Draw(out)
    d.rounded_rectangle([m + 3, m + 3, m + Wb - 4, m + H - 4], H // 2, outline=(255, 255, 255, 110), width=int(H * 0.025))
    dx, dy_ = m + H * 0.5, m + H / 2
    d.ellipse([dx - disc / 2, dy_ - disc / 2, dx + disc / 2, dy_ + disc / 2], fill=disc_fill)
    if done_tick:
        d.line([(dx - disc * 0.22, dy_ + disc * 0.02), (dx - disc * 0.05, dy_ + disc * 0.2), (dx + disc * 0.25, dy_ - disc * 0.18)],
               fill=WHITE, width=int(disc * 0.12), joint="curve")
    elif icon_img is not None:
        ic = icon_img.resize((int(disc * 0.86), int(disc * 0.86)), Image.LANCZOS)
        out.alpha_composite(ic, (int(dx - ic.width / 2), int(dy_ - ic.height / 2)))
    tx = m + disc + H * 0.42
    shadow = (0, 0, 0, 90) if ink == WHITE else (255, 255, 255, 160)
    d.text((tx + tw / 2, m + H / 2 + H * 0.04), label, font=f, anchor="mm", fill=shadow)
    d.text((tx + tw / 2, m + H / 2), label, font=f, anchor="mm", fill=ink)
    return out.resize((out.width // k, out.height // k), Image.LANCZOS)


def subscribe_hd(h=150, done=False, style=0):
    key = ("subhd", int(h), done, style)
    c = CACHE()
    if key in c:
        return c[key]
    st = SUB_STYLES[style]
    if done:
        spr = _pill_button("SUBSCRIBED", h, (250, 250, 252), (196, 198, 210), (150, 152, 165), (70, 72, 90), GREEN, None, True)
    else:
        if st["icon"] == "logo":
            icon = Image.open(LOGO).convert("RGBA")
            m_ = Image.new("L", icon.size, 0)
            ImageDraw.Draw(m_).ellipse([0, 0, icon.width - 1, icon.height - 1], fill=255)
            icon.putalpha(m_)
        else:
            icon = Image.open(gc.EMOJI_DIR / "1f514.png").convert("RGBA")
        spr = _pill_button("SUBSCRIBE", h, st["top"], st["bot"], st["rim"], WHITE, WHITE, icon)
    c[key] = spr
    return spr


def like_button(h=150, done=False):
    key = ("like", int(h), done)
    c = CACHE()
    if key not in c:
        icon = Image.open(gc.EMOJI_DIR / "1f44d.png").convert("RGBA")
        if done:
            c[key] = _pill_button("LIKED", h, (90, 160, 255), (25, 90, 200), (14, 52, 130), WHITE, WHITE, icon)
        else:
            c[key] = _pill_button("LIKE", h, (255, 255, 255), (214, 218, 232), (150, 156, 175), (40, 44, 70), (232, 240, 255), icon)
    return c[key]


def bell_button(h=150, rot=0.0):
    key = ("bellbtn", int(h))
    c = CACHE()
    if key not in c:
        k = 3
        s = int(h * k)
        m = int(s * 0.3)
        out = Image.new("RGBA", (s + 2 * m, s + 2 * m), (0, 0, 0, 0))
        sh = Image.new("RGBA", out.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).ellipse([m, m + s * 0.1, m + s, m + s * 1.1], fill=(0, 0, 0, 120))
        out.alpha_composite(sh.filter(ImageFilter.GaussianBlur(s * 0.08)))
        d = ImageDraw.Draw(out)
        d.ellipse([m, m, m + s, m + s], fill=WHITE, outline=(230, 33, 23), width=int(s * 0.05))
        c[key] = out.resize((out.width // k, out.height // k), Image.LANCZOS)
    base = c[key].copy()
    b = emoji("1f514", int(h * 0.62), angle=rot)
    base.alpha_composite(b, (int(base.width / 2 - b.width / 2), int(base.height / 2 - b.height / 2)))
    return base


def draw_subscribe_hd(img, cx, cy, lt, h=150, style=0):
    """The subscribe moment, in one of 4 varieties (Rahul, 8 Dec: keep 3-4 and use them at random):
    0 bell disc + bell button; 1 channel-logo disc; 2 LIKE then SUBSCRIBE; 3 coral-pink button that slides up
    with a glint. A hand taps each button: it squishes, turns to its done state, sparkles burst."""
    st = SUB_STYLES[style]
    if lt < 0:
        return
    taps = []
    btn_up = subscribe_hd(h, False, style)
    like_w = like_button(h).width if st["like"] else 0
    bx = cx - (70 if st["bell"] else 0) + (like_w / 2 + 10 if st["like"] else 0)
    lx = bx - btn_up.width / 2 - like_w / 2 + 40
    bell_x = bx + btn_up.width / 2 + 40
    if st["like"]:
        taps = [("like", 1.2, lx), ("sub", 2.2, bx)]
    else:
        taps = [("sub", 1.5, bx)] + ([("bell", 2.6, bell_x)] if st["bell"] else [])
    tap_at = {n: t for n, t, _ in taps}
    k = clamp01(lt / 0.5)
    rise = (1 - ease(clamp01(lt / 0.6))) * 260 if style == 3 else 0
    # LIKE
    if st["like"]:
        ld = lt >= tap_at["like"] + 0.05
        pl = 1 - 0.08 * max(0.0, 1 - abs(lt - tap_at["like"]) / 0.12)
        paste_c(img, like_button(h, ld), lx, cy, max(0.05, pop(k)) * pl)
    # SUBSCRIBE (with a breathing glow until it's tapped)
    done = lt >= tap_at["sub"] + 0.05
    if not done:
        glow_k = 0.5 + 0.5 * math.sin(lt * 4)
        g = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(g).rounded_rectangle([bx - btn_up.width / 2 + 40, cy + rise - h / 2 - 10, bx + btn_up.width / 2 - 40, cy + rise + h / 2 + 10], h // 2,
                                            fill=st["top"] + (int(90 * glow_k * k),))
        img.alpha_composite(g.filter(ImageFilter.GaussianBlur(28)))
    press = 1 - 0.08 * max(0.0, 1 - abs(lt - tap_at["sub"]) / 0.12)
    sub_spr = subscribe_hd(h, done, style)
    paste_c(img, sub_spr, bx, cy + rise, max(0.05, pop(k)) * press, clamp01(lt / 0.3) if style == 3 else 1.0)
    if style == 3 and 0.6 <= lt < 1.3 and not done:
        # a glint sweeping across the button
        gx = bx - sub_spr.width / 2 + (lt - 0.6) / 0.7 * sub_spr.width
        gl = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(gl).polygon([(gx - 30, cy - h / 2), (gx + 10, cy - h / 2), (gx - 20, cy + h / 2), (gx - 60, cy + h / 2)], fill=(255, 255, 255, 120))
        mask = Image.new("L", img.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle([bx - sub_spr.width / 2 + 50, cy - h / 2, bx + sub_spr.width / 2 - 50, cy + h / 2], h // 2, fill=255)
        gl.putalpha(Image.fromarray(np.minimum(np.asarray(gl.getchannel("A")), np.asarray(mask))))
        img.alpha_composite(gl.filter(ImageFilter.GaussianBlur(4)))
    # BELL
    if st["bell"]:
        t2 = tap_at.get("bell", 99)
        ring = math.sin((lt - t2) * 22) * 22 * max(0.0, 1 - (lt - t2) / 1.0) if lt >= t2 else 0
        press2 = 1 - 0.1 * max(0.0, 1 - abs(lt - t2) / 0.12)
        paste_c(img, bell_button(h, ring), bell_x, cy + rise, max(0.05, pop(clamp01((lt - 0.2) / 0.5))) * press2)
        if lt >= t2:
            lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
            d = ImageDraw.Draw(lay)
            a = int(255 * clamp01(1 - (lt - t2) / 1.2))
            for rr in (h * 0.7, h * 0.9):
                d.arc([bell_x - rr, cy - rr, bell_x + rr, cy + rr], -40, 40, fill=S["HI"] + (a,), width=8)
                d.arc([bell_x - rr, cy - rr, bell_x + rr, cy + rr], 140, 220, fill=S["HI"] + (a,), width=8)
            img.alpha_composite(lay)
    # sparkles when SUBSCRIBE is tapped
    if done:
        t = lt - tap_at["sub"]
        r = random.Random(4 + style)
        for i in range(18):
            ang = i / 18 * 2 * math.pi + r.uniform(-0.1, 0.1)
            dist = 80 + t * 520
            sz = int(46 * clamp01(1 - t / 0.9))
            if sz > 4:
                paste_c(img, emoji("2728", sz), bx + math.cos(ang) * dist * 1.6, cy + math.sin(ang) * dist * 0.7)
        if style == 1:
            confetti(img, bx, cy, t, seed=9)
    # the hand: glides from the corner to each button in turn and taps it
    last = taps[-1][1] + 0.8
    if lt < last:
        pts = [(None, 0.45, cx + 520, cy + 380)] + [(n, tm, x + 40, cy + 70) for n, tm, x in taps]
        hx, hy = pts[0][2], pts[0][3]
        for (_, ta, xa, ya), (_, tb, xb, yb) in zip(pts, pts[1:]):
            if lt >= ta:
                u = ease(clamp01((lt - ta - 0.05) / max(0.2, tb - ta - 0.25)))
                hx, hy = xa + (xb - xa) * u, ya + (yb - ya) * u
        tap = 0.88 if any(abs(lt - tm) < 0.1 for _, tm, _ in taps) else 1.0
        paste_c(img, emoji("1f446", 150), hx + 30, hy + 60, tap, clamp01((lt - 0.4) / 0.3) * clamp01((last - lt) / 0.3))


def subscribe_preview(out_dir):
    """Stills of the 4 subscribe varieties (for the review page)."""
    out_dir = pathlib.Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    W, H = 1920, 1080
    S.clear()
    S.update(W=W, H=H, TALL=False, GAME="target", FONT="po", HI=(255, 201, 60), INK=(11, 24, 48), TITLE="", CONTENT={})
    back = NerdBack(W, H)
    for style in range(4):
        for name, lt in (("a", 1.0), ("b", 3.0 if style == 2 else 2.1)):
            img = back.frame(lt)
            img.alpha_composite(Image.new("RGBA", img.size, (0, 0, 0, 100)))
            paste_c(img, big_text("ENJOYING THIS?", 112, S["HI"]), W / 2, 330)
            draw_subscribe_hd(img, W / 2, 640, lt, style=style)
            paste_c(img, logo_sprite(96), 78, 70)
            img.convert("RGB").resize((1280, 720), Image.LANCZOS).save(out_dir / f"subscribe-style{style + 1}-{name}.jpg", quality=86)


DRAW = dict(intro=draw_intro, levelup=draw_levelup, small=draw_small, sub=draw_sub, end=draw_end, target=draw_target,
            speed=draw_speed, memory=draw_memory, country=draw_country, slow=draw_slow, mirror=draw_mirror)
HUD_KINDS = {"target", "speed", "memory", "country", "slow", "mirror"}


# ============================== frames + render ==============================
def init_render(state):
    S.clear()
    S.update(state)
    S["TALL"] = False
    look = GAMES[S["GAME"]]["look"]
    S["HI"], S["INK"] = fv.LOOKS[look]["hi"], fv.LOOKS[look]["ink"]
    S["FONT"] = "po"
    S["TITLE"] = GAMES[S["GAME"]]["title"]
    if S["GAME"] == "target":   # calm, nerdy (Rahul, 8 Dec)
        S["HI"], S["INK"] = (255, 201, 60), (11, 24, 48)
        S["BACK"] = NerdBack(S["W"], S["H"])
    elif S["GAME"] == "memory":  # joyful and colourful (Rahul, 8 Dec: picked "candy")
        S["HI"], S["INK"] = (255, 214, 64), (54, 14, 66)
        S["BACK"] = JoyBack(S["W"], S["H"], "candy")
    elif S["GAME"] == "speed":  # the same calm graph paper, in deep violet
        S["HI"], S["INK"] = (255, 201, 60), (24, 10, 48)
        S["BACK"] = NerdBack(S["W"], S["H"], seed=5, inner=(60, 32, 108), outer=(16, 8, 36), grid=(205, 175, 255))
    elif S["GAME"] == "mirror":   # its own look: floating mirror shards on deep violet
        S["HI"], S["INK"] = (255, 214, 80), (24, 12, 54)
        S["BACK"] = ShardBack(S["W"], S["H"])
    elif S["GAME"] == "slow":     # its own look: a calm night sky with slow aurora ribbons
        S["HI"], S["INK"] = (255, 201, 60), (10, 20, 44)
        bg = gc.GAMES_DIR / "slow" / "pictures" / "_background.png"        # Rahul's rainbow umbrella (11 Dec)
        if S["CONTENT"].get("look", "image") == "image" and bg.is_file():
            S["BACK"] = ImageBack(S["W"], S["H"], bg)
        else:
            S["BACK"] = {"arcade": ArcadeBack, "pixel": PixelBack, "icons": IconsBack}.get(S["CONTENT"].get("look", "arcade"), ArcadeBack)(S["W"], S["H"])
    elif S["GAME"] == "country":  # its own look: an ocean-blue globe with drifting country shapes
        S["HI"], S["INK"] = (255, 201, 60), (8, 30, 60)
        S["BACK"] = AtlasBack(S["W"], S["H"])
    else:
        S["BACK"] = fv.Backdrop(look, S["W"], S["H"])


def _segment(tt):
    for e in S["events"]:
        if e["start"] <= tt < e["end"]:
            return e
    return S["events"][-1]


def frame(tt):
    e = _segment(tt)
    img = S["BACK"].frame(tt)
    DRAW[e["kind"]](img, e, tt)
    if not S.get("NO_HUD"):
        if e["kind"] in HUD_KINDS:
            draw_hud(img, e, tt)
        if e["kind"] != "intro":
            draw_logo(img, tt)
    if tt < 0.2:
        img = Image.blend(Image.new("RGBA", img.size, (0, 0, 0, 255)), img, tt / 0.2)
    return img.convert("RGB")


def render_part(args):
    idx, f0, f1, out, counter = args
    W, H = S["W"], S["H"]
    ff = subprocess.Popen([S["FFMPEG"], "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-tune", "animation",
                           "-pix_fmt", "yuv420p", "-threads", "2", str(out)],
                          stdin=subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    for i in range(f0, f1):
        ff.stdin.write(frame(i / FPS).tobytes())
        if (i - f0) % 15 == 14:
            with counter.get_lock():
                counter.value += 15
    ff.stdin.close()
    if ff.wait() != 0:
        raise RuntimeError(f"ffmpeg failed on part {idx}")
    return str(out)


_COUNTER = None


def _pool_init(state, counter):
    global _COUNTER
    _COUNTER = counter
    init_render(state)


def _render_part_pooled(args):
    return render_part((*args, _COUNTER))


def thumbnail(job_dir, events, total):
    """A frame from the game (the first reveal), the game's title, the logo, and for Make the Target a
    challenge line (Rahul, 8 Dec: "most people reach till level # only"). No Canva."""
    games_ = [e for e in events if e["kind"] in HUD_KINDS]
    pick = games_[-1] if S["GAME"] in ("target", "speed", "memory", "slow", "mirror") and games_ else (games_[0] if games_ else events[0])
    if S["GAME"] == "slow":
        def _vis(e):              # the change stays visible and sits above the banner
            rd_ = S["CONTENT"]["rounds"][e["r"]]
            if rd_.get("picture"):
                return rd_["change"]["type"] != "fade"
            return rd_["change"]["type"] != "fade" and rd_["objects"][rd_["change"]["index"]]["y"] < 700
        seen = [e for e in games_ if _vis(e)]
        pick = seen[-1] if seen else pick
    S["NO_HUD"] = True
    tt = {"target": pick.get("th1", 0) + 2.2, "speed": pick.get("th1", 0) + 1.2, "memory": pick.get("s1", 0) + 2.6,
          "country": pick.get("rev", 0) + 3.4, "slow": pick.get("rp", 0) + 2.0, "mirror": pick.get("s1", 0) + 1.5}.get(pick["kind"], 1.0)
    img = frame(min(tt, total - 0.1)).convert("RGBA")
    S["NO_HUD"] = False
    W, H = img.size
    shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(shade)
    for y in range(0, 320):
        d.line([(0, y), (W, y)], fill=(0, 0, 0, int(210 * (1 - y / 320))))
    for y in range(H - 300, H):
        d.line([(0, y), (W, y)], fill=(0, 0, 0, int(220 * (y - (H - 300)) / 300)))
    img.alpha_composite(shade)
    if has_game_logo():
        paste_c(img, game_logo(190, max(r["target"] for r in S["CONTENT"]["rounds"]) if S["GAME"] == "target" else None), W / 2 + 90, 140)
    else:
        paste_c(img, big_text(S["TITLE"], 150, S["HI"], W - 420), W / 2 + 90, 140)
    paste_c(img, logo_sprite(220), 160, 150)
    banner = S["CONTENT"].get("thumbnail")
    if not banner and S["GAME"] == "target":
        top = max(r["level"] for r in S["CONTENT"]["rounds"])
        banner = f"MOST PEOPLE GET STUCK AT LEVEL {max(2, top - 1)}!"
    if banner:
        txt = big_text(banner, 76, WHITE, 1400)
        b = rich_box(min(1500, max(760, txt.width + 170)), 150, 75, (255, 72, 66), (196, 18, 28), WHITE, 8)   # fits its line
        paste_c(img, b, W / 2, H - 140, 1.0, 1.0, -2)
        paste_c(img, txt, W / 2, H - 140, 1.0, 1.0, -2)
    out = img.convert("RGB").resize((1280, 720), Image.LANCZOS)
    out.save(pathlib.Path(job_dir) / "thumbnail.jpg", quality=90)


def setup(job_dir):
    job = qv.Job(job_dir)
    spec = job.spec
    game = spec["game"]
    content = json.loads((job.dir / "content.json").read_text(encoding="utf-8"))
    content["rage"] = bool(spec.get("rage"))
    lay = qv.LAYOUTS[spec.get("format", "youtube")]
    state = dict(W=lay["W"], H=lay["H"], GAME=game, CONTENT=content, JOB_DIR=str(job.dir))
    return job, spec, game, content, state


def main(job_dir):
    job, spec, game, content, state = setup(job_dir)
    cfg = qv.load_cfg(dict(format="youtube", settings=spec.get("settings") or {}))
    home = pathlib.Path(os.environ.get("CHAOS_HOME") or pathlib.Path(os.environ.get("LOCALAPPDATA", pathlib.Path.home())) / "RSC Classroom" / "chaos")
    t0 = time.time()
    job.progress("voice", 0, 1, "Recording the narration", force=True)
    voice = qv.Voice(cfg, home / "models")
    init_render(state)
    events, mix, total = build_timeline(game, content, voice)
    print(f"[time] narration in {time.time() - t0:.1f}s, video {total:.1f}s ({total / 60:.1f} min)", flush=True)
    import soundfile as sf
    wav = job.dir / "audio.wav"
    sf.write(str(wav), mix, SR)
    FF = qv.ffmpeg_exe()
    state.update(events=events, FFMPEG=FF)
    nf = int(total * FPS)
    workers = max(1, min(int(spec.get("workers") or 0) or (os.cpu_count() or 2) - 1, 12))
    nparts = max(1, min(workers * 3, nf // (FPS * 4) or 1))
    bounds = [round(nf * i / nparts) for i in range(nparts + 1)]
    parts_dir = job.dir / "parts"
    parts_dir.mkdir(exist_ok=True)
    tasks = [(i, bounds[i], bounds[i + 1], parts_dir / f"part{i:04d}.mp4") for i in range(nparts)]
    ctx = get_context("spawn")
    counter = ctx.Value("i", 0)
    job.progress("render", 0, nf, f"Drawing {nf} frames on {workers} cores", force=True)
    with ctx.Pool(workers, initializer=_pool_init, initargs=(state, counter)) as pool:
        res = pool.map_async(_render_part_pooled, tasks)
        while not res.ready():
            res.wait(1.0)
            job.progress("render", min(counter.value, nf), nf, f"Drawing frames on {workers} cores")
        parts = res.get()
    print(f"[time] frames drawn in {time.time() - t0:.1f}s", flush=True)
    lst = job.dir / "parts.txt"
    lst.write_text("".join(f"file '{pathlib.Path(p).as_posix()}'\n" for p in parts), encoding="utf-8")
    out_tmp = job.dir / "video.tmp.mp4"
    r = subprocess.run([FF, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-i", str(wav),
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(out_tmp)],
                       capture_output=True, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0:
        raise RuntimeError("ffmpeg could not join the video: " + r.stderr[-500:])
    os.replace(out_tmp, job.dir / "video.mp4")
    for p in parts:
        pathlib.Path(p).unlink(missing_ok=True)
    parts_dir.rmdir()
    lst.unlink(missing_ok=True)
    wav.unlink(missing_ok=True)
    init_render(state)
    try:
        thumbnail(job.dir, events, total)
    except Exception:
        print("[thumbnail] " + traceback.format_exc(), flush=True)
    chapters = [dict(t=round(e["start"], 1), kind=e["kind"]) for e in events if e["kind"] in ("hook", "levelup", "small", "end")]
    (job.dir / "result.json").write_text(json.dumps(dict(duration=round(total, 1), width=state["W"], height=state["H"], game=game,
                                                         render_seconds=round(time.time() - job.started, 1), chapters=chapters,
                                                         events=[dict(kind=e["kind"], start=round(e["start"], 1), end=round(e["end"], 1)) for e in events])),
                                         encoding="utf-8")
    if spec.get("export_dir") and spec.get("export_name"):
        try:
            import shutil
            out = pathlib.Path(spec["export_dir"])
            out.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(job.dir / "video.mp4", out / f"{spec['export_name']}.mp4")
            if (job.dir / "thumbnail.jpg").exists():
                shutil.copyfile(job.dir / "thumbnail.jpg", out / f"{spec['export_name']}.jpg")
        except Exception:
            print("[export] " + traceback.format_exc(), flush=True)
    job.progress("done", nf, nf, "Video ready", force=True)


def stills(job_dir, times):
    job, spec, game, content, state = setup(job_dir)

    class Quiet:
        def say(self, text):
            return np.zeros(int(SR * (0.4 + 0.075 * len(text))), np.float32)
    init_render(state)
    events, _, total = build_timeline(game, content, Quiet())
    state.update(events=events)
    init_render(state)
    out = job.dir / "stills"
    out.mkdir(exist_ok=True)
    for t in times:
        if str(t).startswith("@"):
            kind, _, frac = str(t)[1:].partition(":")
            kind, _, nth = kind.partition("#")
            ev = [e for e in events if e["kind"] == kind][int(nth or 0)]
            tt = ev["start"] + (ev["end"] - ev["start"]) * float(frac or 0.5) if not frac.startswith("+") else ev["start"] + float(frac[1:])
        else:
            tt = float(t)
        frame(tt).save(out / f"{str(t).replace('@', 'at-').replace(':', '-').replace('#', 'n')}.jpg", quality=88)
    print(json.dumps(dict(total=round(total, 1), events=[dict(kind=e["kind"], start=round(e["start"], 1), end=round(e["end"], 1)) for e in events])))


# ============================== samples ==============================
HOOKS = {
    "target": (dict(text="Kids do this faster than adults. Prove them wrong!", voice="Kids do this faster than adults. Prove them wrong!"), True),
    "speed": (dict(text="Can you keep up? No calculator. No pausing!", voice="Can you keep up? No calculator. No pausing!"), False),
    "memory": (dict(text="Bet a kid beats you at this!", voice="Bet a kid beats you at this!"), True),
    "country": (dict(text="Only geography geniuses can answer this!", voice="Only geography geniuses can answer this!"), True),
    "slow": (dict(text="Blink and you'll miss it!", voice="Blink and you'll miss it!"), False),
    "mirror": (dict(text="Your eyes will lie to you!", voice="Your eyes will lie to you. Find the broken piece!"), False),
}
ENDINGS = {
    "target": "How many did you get right out of ten? Comment your score!",
    "speed": "What was your score out of eight? Comment below!",
    "memory": "How far did you get? Comment your number!",
    "country": "How many countries did you guess? Comment your score!",
    "slow": "How many changes did you spot? Comment your score!",
    "mirror": "How many broken pieces did you find? Comment below!",
}


def quick(text, voice, answer_text, answer_voice, **kw):
    return dict(text=text, voice=voice, countdown=True, answer_text=answer_text, answer_voice=answer_voice, **kw)


def poll(text, voice, chips, tag="QUICK POLL!"):
    return dict(text=text, voice=voice, chips=chips, tag=tag)


def make_sample(game, job_dir, seed=7):
    job_dir = pathlib.Path(job_dir)
    job_dir.mkdir(parents=True, exist_ok=True)
    r = random.Random(seed)
    hook, rage = HOOKS[game]
    c = dict(hook=hook, ending=ENDINGS[game], small={}, sub_style=r.randrange(4))
    if game == "target":
        c["rounds"] = [gc.target_round(L, r, trap=rage and i % 2 == 1) for i, L in enumerate([1, 1, 2, 2, 3, 3, 4, 4, 5, 5])]
        c["small"] = {"3": quick("Pop quiz! What is 6 × 7?", "Pop quiz! What is six times seven? Three seconds!", "6 × 7 = 42",
                                 "Six times seven is forty-two!", tag="POP QUIZ!"),
                      "7": poll("Are you faster than a kid?", "Are you faster than a kid? Comment yes, no, or I'm a kid!",
                                ["YES", "NO", "I'M A KID"])}
    elif game == "speed":
        v = gc.speed_series(1)[0]          # the first video of the series, as it will be made
        c.update(rounds=v["rounds"], small=v["small"], hook=v["hook"], ending=v["ending"], sub_style=v["sub_style"], thumbnail=v["thumbnail"])
        rage = v["rage"]
    elif game == "memory":
        v = gc.memory_series(1)[0]            # the first video of the series, as it will be made
        c.update(chain=v["chain"], small=v["small"], hook=v["hook"], ending=v["ending"], sub_style=v["sub_style"], thumbnail=v["thumbnail"])
        rage = v["rage"]
    elif game == "country":
        cs = [dict(x) for x in gc.SAMPLE_COUNTRIES]
        for ct in cs:
            ct["letters"] = gc.country_letters(ct["name"], r)
        c["countries"] = cs
        c["thumbnail"] = "ONLY GEOGRAPHY GENIUSES GET ALL 7!"
        c["small"] = {"3": quick("Bonus! Which country's flag is this?", "Bonus! Which country's flag is this? Three seconds!", "NEPAL", "Nepal!", flag="np", tag="BONUS!")}
        src = job_dir / "photos" / "CREDITS.json"
        c["credits"] = json.loads(src.read_text(encoding="utf-8")) if src.is_file() else {}
    elif game == "slow":
        themes = sorted(gc.SLOW_SCENES)
        r.shuffle(themes)
        c["rounds"] = [gc.slow_round(L, r, themes[i % len(themes)]) for i, L in enumerate([1, 1, 2, 2, 3, 3, 4, 4, 5, 5])]
        c["thumbnail"] = "DID YOU SPOT THE CHANGE?"
        c["end_scene"] = dict(gc.slow_round(6, r, "park", n=40), change=None)
        c["small"] = {"3": poll("Did you spot it before the replay?", "Did you spot it before the replay? Comment yes or no!", ["YES", "NO"]),
                      "7": poll("Which round was the hardest?", "Which round was the hardest? Comment a number from one to eight!",
                                ["1", "2", "3", "4", "5", "6", "7", "8"])}
    elif game == "mirror":
        c["rounds"] = [gc.mirror_round(L, r, asymmetric) for L in [1, 1, 2, 2, 3, 3, 4, 4, 5, 5]]
        c["thumbnail"] = "SPOT THE BROKEN PIECE!"
        c["small"] = {"3": poll("How many have you found so far?", "How many have you found so far? Comment your score!", ["0", "1", "2", "3", "4"]),
                      "7": poll("The next one is harder. Will you get it?", "The next one is harder. Will you get it? Comment yes or no!",
                                ["YES", "NO"], tag="PREDICTION!")}
    (job_dir / "content.json").write_text(json.dumps(c, ensure_ascii=False, indent=1), encoding="utf-8")
    (job_dir / "job.json").write_text(json.dumps(dict(kind="game", game=game, format="youtube", rage=rage,
                                                      settings={"voice_pack": "off"})), encoding="utf-8")
    return job_dir


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) >= 4 and sys.argv[1] == "sample":
        make_sample(sys.argv[2], sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else 7)
        if "--content-only" in sys.argv:
            sys.exit(0)
        d = pathlib.Path(sys.argv[3])
    elif len(sys.argv) >= 3 and sys.argv[1] == "subscribe-preview":
        subscribe_preview(sys.argv[2])
        sys.exit(0)
    elif len(sys.argv) >= 3 and sys.argv[1] == "thumb":
        job, spec, game, content, state = setup(sys.argv[2])

        class _Q:
            def say(self, text):
                return np.zeros(int(SR * (0.4 + 0.075 * len(text))), np.float32)
        init_render(state)
        ev, _, tot = build_timeline(game, content, _Q())
        state.update(events=ev)
        init_render(state)
        thumbnail(job.dir, ev, tot)
        sys.exit(0)
    elif len(sys.argv) >= 4 and sys.argv[1] == "still":
        stills(pathlib.Path(sys.argv[2]), sys.argv[3:])
        sys.exit(0)
    else:
        d = pathlib.Path(sys.argv[1])
    try:
        main(d)
    except Exception as e:
        msg = str(e) if isinstance(e, ValueError) else f"{type(e).__name__}: {e}"
        (d / "error.txt").write_text(msg + "\n\n" + traceback.format_exc(), encoding="utf-8")
        try:
            qv.Job(d).progress("error", 0, 0, msg, force=True)
        except Exception:
            pass
        print(msg, flush=True)
        sys.exit(1)
