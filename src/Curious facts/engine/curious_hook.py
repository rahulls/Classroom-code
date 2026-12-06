"""The "hooked" style for Curious Facts videos (job.json settings "style": "hooked"), made to keep
viewers watching (Rahul, 6 Dec 2026: average view length 50 s, wants viewers hooked):
  - no logo intro: the very first frame is the hook, the most surprising fact as a big question with
    its picture, and a 3-4 s voice line ("Wait... your body glows in the dark? 3 body facts that sound fake!");
  - each fact is asked first (CSV column "question"), with a short "think" pause and ticks, then
    revealed with a ding: the picture swings in and the answer card slides in;
  - between facts a teaser ("But the next one is even weirder...", CSV column "tease" or a stock line);
  - a 2-3 s ending ("Follow for more facts that sound fake!") instead of the long goodbye.
Facts without a question come up straight away as before. Without "style": "hooked" nothing here runs.

Settings (job.json "settings"): hook_text (big text, e.g. "Your body GLOWS?!"), hook_sub (pill under it),
hook_voice, hook_fact (1-based, default the last fact), end_text, end_voice.
"""
import csv, math, random

import numpy as np
from PIL import Image, ImageDraw

import facts_video as fv
import quiz_video as qv
import curious_motion as cm
from quiz_video import G, SR, INK, font, ease, pop, wrap, fit_font, paste_logo, composite

PINK, GOLD = fv.PINK, fv.GOLD
TEASES = ["But the next one is even weirder…", "Wait till you hear the next one.", "The next one sounds fake.", "Okay, this next one is wild."]
LAST_TEASE = "And now… the craziest one."


# ============================== timeline ==============================
def csv_extras(job_dir, n):
    """The CSV rows (question, tease columns) in the same order as facts_video.load_facts."""
    rows = []
    with open(job_dir / "facts.csv", newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            row = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
            if row.get("headline"):
                rows.append(row)
    return rows[:n] + [{}] * (n - len(rows))


def build_timeline(cfg, facts, voice, job, sounds, *_unused, **_unused_kw):
    N = len(facts)
    rows = csv_extras(job.dir, N)
    events, audio, voices, spans = [], [], [], []
    add = lambda at, s: audio.append((at, s))

    def say(at, text):
        s = voice.say(text)
        voices.append((at, s))
        spans.append((at, at + len(s) / SR))
        return len(s) / SR

    whooshes = sounds.get("whoosh", 0.2, 2.0, count=3) or [qv.whoosh() for _ in range(3)]
    POP, DING = qv.popsnd(), qv.chime()
    hook_i = min(N, max(1, int(cfg.get("hook_fact") or N))) - 1
    job.progress("voice", 0, N + 2, "Recording the narration", force=True)

    # The hook: on screen from the very first frame
    add(0.0, qv.impact() * 0.8)
    hv = cfg.get("hook_voice") or f"{rows[hook_i].get('question') or facts[hook_i]['headline']} {N} facts that sound fake!"
    t = 0.15 + say(0.15, hv) + 0.35
    events.append(dict(kind="intro", hooked=True, idx=hook_i, start=0.0, end=t, slam=0.0, phase2=0.0))

    for i, f in enumerate(facts):
        job.progress("voice", i + 1, N + 2, "Recording the narration")
        q = rows[i].get("question", "")
        add(t, whooshes[i % len(whooshes)])
        ev = dict(kind="fact", idx=i, f=f, start=t, question=q, hooked=True)
        if q:
            qa = t + 0.45
            qe = qa + say(qa, q)
            ev["q_end"] = qe
            for k, at in enumerate((0.15, 0.45, 0.75)):           # think... tick, tick, tock
                add(qe + at, qv.tick(k == 2) * 0.7)
            reveal = qe + 1.0
        else:
            reveal = t + 0.3
        add(reveal, POP)
        add(reveal + 0.02, DING * 0.7)
        ev["card"] = reveal
        end = reveal + 0.35 + say(reveal + 0.35, f["spoken"])
        if i < N - 1:
            tease = rows[i].get("tease") or (LAST_TEASE if i == N - 2 else TEASES[i % len(TEASES)])
            ta = end + 0.35
            ev["tease"], ev["tease_at"] = tease, ta
            end = ta + say(ta, tease) + 0.25
        else:
            end += 1.0
        ev["end"] = max(end, reveal + 3.0)
        events.append(ev)
        t = ev["end"]

    job.progress("voice", N + 1, N + 2, "Recording the narration")
    add(t + 0.05, whooshes[0])
    end = t + 0.3 + say(t + 0.3, cfg.get("end_voice") or "Follow for more facts that sound fake!") + 0.9
    events.append(dict(kind="outro", hooked=True, start=t, end=end))
    total = end

    def track(items):
        out = np.zeros(int((total + 2) * SR), np.float32)
        for at, s in items:
            i = int(at * SR)
            out[i:i + len(s)] += s[:len(out) - i]
        return out[:int(total * SR)]
    mix = track(voices) + track(audio)
    bed = qv.music_bed(sounds, cfg, total, spans)
    if bed is not None:
        mix[:len(bed)] += bed
    mix /= max(1.0, np.abs(mix).max() / 0.95)
    return events, mix, total


# ============================== drawing ==============================
def _wide():
    return G["FORMAT"] == "youtube"


def big_text(d, text, cx, cy, size, maxw, fill, scale=1.0, max_lines=3):
    """Centred bold lines with a thick dark outline, fitted to maxw."""
    F = font("Bold", size)
    lines = wrap(d, text, F, maxw)
    while (len(lines) > max_lines or max(d.textlength(l, font=F) for l in lines) > maxw) and size > 40:
        size -= 6
        F = font("Bold", size)
        lines = wrap(d, text, F, maxw)
    F = font("Bold", size * scale)
    lh = F.size * 1.12
    y = cy - lh * len(lines) / 2
    for ln in lines:
        d.text((cx, y), ln, font=F, fill=fill, anchor="ma", stroke_width=max(4, F.size // 12), stroke_fill=(12, 8, 30))
        y += lh
    return y


def pill(d, text, cx, cy, size, fill, ink, maxw, dx=0.0, alpha=255):
    F = fit_font(d, text, "Bold", size, maxw - 60, 22)
    w, h = d.textlength(text, font=F) + 64, F.size * 1.7
    d.rounded_rectangle([cx - w / 2 + dx, cy - h / 2, cx + w / 2 + dx, cy + h / 2], int(h / 2), fill=fill[:3] + (alpha,))
    d.text((cx + dx, cy), text, font=F, fill=ink[:3] + (alpha,), anchor="mm")


def rotated(pic, scale, angle):
    if abs(scale - 1) > 1e-3:
        pic = pic.resize((max(1, int(pic.width * scale)), max(1, int(pic.height * scale))), Image.BILINEAR)
    return pic.rotate(angle, resample=Image.BICUBIC, expand=True) if abs(angle) > 0.05 else pic


def draw_hook(img, seg, tt):
    """Frame one already shows everything: the hook fact's picture and the big question, punching in."""
    W, H, CFG = G["W"], G["H"], G["CFG"]
    wide = _wide()
    qv.overlay(img, (8, 6, 20, 105))
    d = ImageDraw.Draw(img, "RGBA")
    dt = tt - seg["start"]
    punch = 1 + 0.22 * (1 - ease(dt / 0.3))
    sx, sy, size = (1450, 520, 600) if wide else (540, 640, 620)
    pic = rotated(fv.fact_sticker(seg["idx"], size), punch, 5 * math.sin(dt * 6.5))
    composite(img, pic, int(sx - pic.width / 2), int(sy + 10 * math.sin(dt * 2.4) - pic.height / 2))
    text = CFG.get("hook_text") or (seg.get("question") or "Did you know?")
    if wide:
        y = big_text(d, text, 640, 430, 120, 1050, GOLD + (255,), punch)
        pill(d, CFG.get("hook_sub") or f"{G['N']} facts that sound fake", 640, max(y + 70, 760), 44, (255, 255, 255), INK, 1100,
             dx=-(1 - cm.back((dt - 0.35) / 0.5)) * W, alpha=int(255 * min(1.0, max(0.0, (dt - 0.35) * 3))))
        paste_logo(img, "mark", 110, 92, 112)
    else:
        y = big_text(d, text, 540, 1200, 140, 980, GOLD + (255,), punch)
        pill(d, CFG.get("hook_sub") or f"{G['N']} facts that sound fake", 540, max(y + 80, 1560), 52, (255, 255, 255), INK, 1000,
             dx=-(1 - cm.back((dt - 0.35) / 0.5)) * W, alpha=int(255 * min(1.0, max(0.0, (dt - 0.35) * 3))))
        paste_logo(img, "mark", 118, 130, 128)


def draw_end(img, seg, tt):
    """2-3 s: the logo pops, "Follow for more!", the subscribe button."""
    W, H, CFG = G["W"], G["H"], G["CFG"]
    d = qv.dark_and_stripes(img, tt)
    dt = tt - seg["start"]
    qv.chaos_field(d, dt + 0.6, W / 2, H / 2)
    text = CFG.get("end_text") or "Follow for more!"
    k = (dt - 0.1) / 0.5
    lx, ly, ls = (560, 540, 520) if _wide() else (540, 640, 560)
    if dt > 0:
        paste_logo(img, "logo", lx, ly + 8 * math.sin(dt * 2), ls * min(1, pop(dt / 0.5)), alpha=ease(dt / 0.4))
    d = ImageDraw.Draw(img, "RGBA")
    if k > 0:
        tx, ty = (1360, 420) if _wide() else (540, 1130)
        big_text(d, text, tx + (1 - cm.back(k)) * W, ty, 110 if _wide() else 120, 900 if _wide() else 980,
                 (255, 255, 255, int(255 * min(1.0, k * 2))))
        sx, sy, sc = (1360, 700, 0.85) if _wide() else (540, 1420, 1.0)
        qv.subscribe(d, dt + 1.2, sx, sy, sc)


def question_layout(d, seg, wide):
    cache = G.setdefault("QLAY", {})
    idx = seg["idx"]
    if idx not in cache:
        x0, x1, size, cy = (60, 1170, 66, 640) if wide else (60, 1020, 76, 1260)
        F = font("Bold", size)
        lines = wrap(d, seg["question"], F, x1 - x0 - 100)
        while len(lines) > 4 and size > 44:
            size -= 4
            F = font("Bold", size)
            lines = wrap(d, seg["question"], F, x1 - x0 - 100)
        ch = int(len(lines) * size * 1.22 + 100)
        cache[idx] = dict(x0=x0, x1=x1, F=F, lines=lines, top=int(cy - ch / 2), ch=ch,
                          bulb=(1530, 600, 430) if wide else (540, 660, 460))
    return cache[idx]


def draw_question(img, d, seg, tt, wide, out_k=0.0):
    """The question card and a bouncing "?" (before the reveal; out_k > 0 slides them away)."""
    W = G["W"]
    idx, t0 = seg["idx"], seg["start"]
    side = -1 if idx % 2 == 0 else 1
    Q = question_layout(d, seg, wide)
    # "?" badge: bounces while the question is asked, shrinks away at the reveal
    bx, by, bs = Q["bulb"]
    bk = (tt - t0 - 0.1) / 0.45
    if bk > 0:
        cache = G.setdefault("BULB", {})
        if (idx, bs) not in cache:
            cache[(idx, bs)] = fv.bulb_card(bs, 0, qv.ACC[idx % len(qv.ACC)])
        s = (0.5 + 0.5 * cm.back(bk)) * (1 - ease(out_k)) * (1 + 0.05 * math.sin((tt - t0) * 7))
        if s > 0.02:
            pic = rotated(cache[(idx, bs)], s, 7 * math.sin((tt - t0) * 3.1))
            composite(img, pic, int(bx - pic.width / 2), int(by - 22 * abs(math.sin((tt - t0) * 3.2)) - pic.height / 2))
    # The question card
    k = (tt - t0 - 0.2) / 0.5
    if k <= 0:
        return
    dx = side * (1 - cm.back(k)) * W - side * ease(out_k) * W
    a = min(1.0, k * 2.5) * (1 - out_k)
    x0, x1, top, ch = Q["x0"] + dx, Q["x1"] + dx, Q["top"], Q["ch"]
    d.rounded_rectangle([x0, top + 10, x1, top + ch + 10], 44, fill=(0, 0, 0, int(70 * a)))
    d.rounded_rectangle([x0, top, x1, top + ch], 44, fill=(255, 255, 255, int(255 * a)), outline=PINK + (int(255 * a),), width=6)
    lay, ld = cm.card_layer(x1 - x0, ch)
    for i, ln in enumerate(Q["lines"]):
        lk = (tt - t0 - 0.4 - i * 0.12) / 0.45
        if lk > 0:
            cm.words_line(ld, ln, Q["F"], (x1 - x0) / 2 - side * (1 - cm.back(lk)) * 260, 50 + i * Q["F"].size * 1.22,
                          INK, cm.NUM_ON_CARD, int(255 * min(1.0, lk * 2) * (1 - out_k)))
    composite(img, lay, int(x0), int(top))
    # Think bar: empties between the end of the question and the reveal
    qe, c = seg["q_end"], seg["card"]
    if qe <= tt < c:
        f = 1 - (tt - qe) / (c - qe)
        bw = (x1 - x0 - 120) * f
        cx = (x0 + x1) / 2
        d.rounded_rectangle([cx - bw / 2, top + ch + 30, cx + bw / 2, top + ch + 46], 8, fill=GOLD + (230,))


def draw_tease(img, seg, tt):
    k = (tt - seg["tease_at"]) / 0.45
    if k <= 0:
        return
    d = ImageDraw.Draw(img, "RGBA")
    W = G["W"]
    text = seg["tease"].rstrip(".…") + "  →"
    if _wide():
        pill(d, text, 1530, 1000, 38, GOLD, INK, 720, dx=(1 - cm.back(k)) * W * 0.5, alpha=int(255 * min(1.0, k * 2)))
    else:
        pill(d, text, 540, 1790, 48, GOLD, INK, 1000, dx=(1 - cm.back(k)) * W, alpha=int(255 * min(1.0, k * 2)))


_base_fact = cm.draw_fact
_base_intro, _base_outro = cm.draw_intro, cm.draw_outro


def draw_fact(img, seg, tt):
    if not seg.get("hooked"):
        return _base_fact(img, seg, tt)
    wide = _wide()
    c = seg["card"]
    if seg.get("q_end") and tt < c:
        d = ImageDraw.Draw(img, "RGBA")
        cm.header(img, d, seg["idx"], wide, tt - seg["start"])
        L = fv.layout(d, seg["idx"], wide)
        pk = (tt - seg["start"] - 0.1) / 0.5
        if pk > 0:
            px, y0, y1 = L["pill"]
            side = -1 if seg["idx"] % 2 == 0 else 1
            F = font("Bold", 36 if wide else 40)
            w = d.textlength("CAN YOU GUESS?", font=F) + 70
            cx = (px + w / 2) if wide else px
            pill(d, "CAN YOU GUESS?", cx, (y0 + y1) / 2, 36 if wide else 40, GOLD, INK, 700,
                 dx=side * (1 - cm.back(pk)) * G["W"] * 0.7, alpha=int(255 * min(1.0, pk * 2)))
        draw_question(img, d, seg, tt, wide)
    else:
        _base_fact(img, seg, tt)
        if seg.get("q_end") and tt < c + 0.4:
            draw_question(img, ImageDraw.Draw(img, "RGBA"), seg, tt, wide, out_k=(tt - c) / 0.4)
    if seg.get("tease_at"):
        draw_tease(img, seg, tt)


def draw_intro(img, seg, tt):
    return draw_hook(img, seg, tt) if seg.get("hooked") else _base_intro(img, seg, tt)


def draw_outro(img, seg, tt):
    return draw_end(img, seg, tt) if seg.get("hooked") else _base_outro(img, seg, tt)


def install():
    """Drawing (every process): the hooked screens, falling back to the usual ones for other videos."""
    cm.draw_fact = draw_fact
    for fmt in qv.LAYOUTS.values():
        fmt["intro"], fmt["outro"] = draw_intro, draw_outro


def use_timeline():
    """Main process only, for a video with "style": "hooked"."""
    fv.build_timeline = build_timeline
