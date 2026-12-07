"""The "hooked" style for Curious Facts videos (job.json settings "style": "hooked"), made to keep
viewers watching (Rahul, 6 Dec 2026: average view length 50 s, wants viewers hooked):
  - no logo intro: the very first frame is the hook, the most surprising fact as a big question with
    its picture, and a 3-4 s voice line ("Wait... your body glows in the dark? 3 body facts that sound fake!");
  - each fact is asked first (CSV column "question"), with a short "think" pause and ticks, then
    revealed with a ding: the picture swings in and the answer card slides in;
  - between facts a teaser ("But the next one is even weirder...", CSV column "tease" or a stock line);
  - after some facts a question for the comments (CSV column "comment"), big in the middle of the screen
    (the Shorts player covers the bottom with its title and buttons);
  - a 2-3 s ending ("Follow for more facts that sound fake!") instead of the long goodbye;
  - a second narrator (settings "voice2", the other gender): one asks, the other answers;
  - a fact with a second picture (CSV column "image2") shows two stickers.
Facts without a question come up straight away as before ("play": "facts" = a "Just facts" video:
no questions at all, and two narrators take turns, one fact each). With "explain" (a Short with 1 or 2
facts) each fact's detail sentences are shown one at a time, each while its part of the narration is
said. Without "style": "hooked" nothing here runs.

Settings (job.json "settings"): hook_text (big text, e.g. "Your body GLOWS?!"), hook_sub (pill under it),
hook_voice, hook_fact (1-based, default the last fact), end_text, end_voice, voice2.
"""
import copy, csv, math, pathlib, re

import numpy as np
from PIL import Image, ImageDraw

import facts_video as fv
import quiz_video as qv
import curious_motion as cm
from quiz_video import G, SR, INK, font, ease, pop, wrap, fit_font, paste_logo, composite

PINK, GOLD = fv.PINK, fv.GOLD
TEASES = ["But the next one is even weirder…", "Wait till you hear the next one.", "The next one sounds fake.", "Okay, this next one is wild."]
LAST_TEASE = "And now… the craziest one."


# ============================== voices ==============================
def voice_style(tts, spec):
    """A Kokoro voice name as it is, or a "name*weight+name*weight" blend as its style vector."""
    spec = str(spec)
    if "+" not in spec and "*" not in spec:
        return spec
    parts = []
    for x in spec.split("+"):
        name, _, w = x.strip().partition("*")
        parts.append((name.strip(), float(w) if w else 1.0))
    total = sum(w for _, w in parts)
    return sum(tts.get_voice_style(n) * (w / total) for n, w in parts).astype("float32")


def second_voice(voice, spec):
    """The same Kokoro model with another voice (no second model load), or None."""
    if not spec:
        return None
    v = copy.copy(voice)
    v.cache = {}
    v.voice = voice_style(voice.tts, spec)
    return v


# ============================== timeline ==============================
def buzzer(dur=0.42):
    """A short game-show "wrong" buzz for a FAKE stamp: two low square-ish tones, kept quiet."""
    t = np.arange(int(dur * SR)) / SR
    tone = np.sign(np.sin(2 * np.pi * 150 * t)) * 0.5 + np.sign(np.sin(2 * np.pi * 113 * t)) * 0.5
    env = np.minimum(1, t / 0.01) * np.minimum(1, (dur - t) / 0.08)
    s = (tone * env).astype(np.float32)
    return s / np.abs(s).max() * 0.28


def csv_extras(job_dir, n):
    """The CSV rows (question, tease columns) in the same order as facts_video.load_facts."""
    rows = []
    with open(job_dir / "facts.csv", newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            row = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
            if row.get("headline"):
                rows.append(row)
    return rows[:n] + [{}] * (n - len(rows))


SENTENCE_END = re.compile(r"(?<=[.!?…])\s+(?=[\"'“(]?[A-Z0-9])")


def sentences(text):
    return [s.strip() for s in SENTENCE_END.split(" ".join(str(text or "").split())) if s.strip()]


def detail_steps(detail):
    """The detail's sentences, at most 4 (as detailSteps in modules/curious/facts-csv.ts)."""
    parts = sentences(detail)
    return parts if len(parts) <= 4 else parts[:3] + [" ".join(parts[3:])]


def narration_parts(text, k):
    """The narration cut at sentence ends into k parts of about equal length, or None when it has
    fewer than k sentences."""
    ss = sentences(text)
    if len(ss) < k:
        return None
    words = [len(s.split()) for s in ss]
    total, out, cur, said = sum(words), [], [], 0
    for i, s in enumerate(ss):
        cur.append(s)
        said += words[i]
        left_parts = k - len(out) - 1
        if left_parts and (said >= total * (len(out) + 1) / k or len(ss) - i - 1 == left_parts):
            out.append(" ".join(cur))
            cur = []
    out.append(" ".join(cur))
    return out


def build_timeline(cfg, facts, voice, job, sounds, *_unused, **_unused_kw):
    N = len(facts)
    rows = csv_extras(job.dir, N)
    events, audio, voices, spans = [], [], [], []
    add = lambda at, s: audio.append((at, s))
    # Two narrators: the first asks (hook, questions, comment prompts, ending), the second answers and teases
    other = second_voice(voice, cfg.get("voice2"))
    answer_voice = other or voice
    # "Just facts" (no questions): with two narrators they take turns, one fact each
    straight = cfg.get("play") == "facts"
    teller = lambda i: (voice if i % 2 == 0 else other) if (straight and other) else answer_voice
    explain = bool(cfg.get("explain"))
    print(f"[hook] narrators: {cfg.get('voice')}" + (f" asks, {cfg.get('voice2')} answers" if other else " (one)"), flush=True)

    def say(at, text, v=None):
        s = (v or voice).say(text)
        voices.append((at, s))
        spans.append((at, at + len(s) / SR))
        return len(s) / SR

    def picture(name):
        p = fv.IMAGES_DIR / name if name and "/" not in name and "\\" not in name else None
        return str(p) if p and p.is_file() else None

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
        verdict = rows[i].get("verdict", "").strip().lower()
        verdict = verdict if verdict in ("fact", "fake") else ""
        ev = dict(kind="fact", idx=i, f=f, start=t, question=q, verdict=verdict, hooked=True, image2=picture(rows[i].get("image2", "")))
        if q:
            qa = t + 0.45
            qe = qa + say(qa, f"Fact or fake? {q}" if verdict else q)
            ev["q_end"] = qe
            for k, at in enumerate((0.15, 0.45, 0.75)):           # think... tick, tick, tock
                add(qe + at, qv.tick(k == 2) * 0.7)
            reveal = qe + 1.0
        else:
            reveal = t + 0.3
        if verdict and q:
            # Fact or Fake: the stamp (ding for FACT, buzzer for FAKE) and the verdict said first, then the card
            ev["stamp"] = reveal
            add(reveal, DING * 0.8 if verdict == "fact" else buzzer())
            talk_at = reveal + 0.3
            reveal = reveal + 1.3
            add(reveal, POP)
        else:
            add(reveal, POP)
            add(reveal + 0.02, DING * 0.7)
            talk_at = reveal + 0.35
        ev["card"] = reveal
        steps = detail_steps(f.get("detail", "")) if explain else []
        if len(steps) >= 2:
            # Explained in detail (a Short with 1 or 2 facts): the detail box shows one step at a time,
            # each while its part of the narration is said
            f["detail"] = max(steps, key=len)        # the box is sized for the longest step
            parts = narration_parts(f["spoken"], len(steps))
            marks, at = [], talk_at
            if parts:
                for j, part in enumerate(parts):
                    marks.append(at)
                    if j:
                        add(at - 0.05, POP * 0.35)
                    at += say(at, part, teller(i)) + (0.2 if j < len(parts) - 1 else 0)
                end = at
            else:                                   # fewer sentences than steps: by the words said so far
                dur = say(talk_at, f["spoken"], teller(i))
                words = [len(s.split()) for s in steps]
                marks = [talk_at + dur * sum(words[:j]) / sum(words) for j in range(len(steps))]
                end = talk_at + dur
            ev["steps"] = list(zip(marks, steps))
        else:
            end = talk_at + say(talk_at, f["spoken"], teller(i))
        end = max(end, reveal + 1.5)
        comment = rows[i].get("comment", "")
        if comment:                                             # "Did you know this? Comment YES or NO!"
            ca = end + 0.45
            add(ca, POP * 0.8)
            ev["comment"], ev["comment_at"] = comment, ca
            end = ca + say(ca + 0.15, comment) + 0.15 + 1.3      # a moment to read it
        if i < N - 1:
            tease = rows[i].get("tease") or (LAST_TEASE if i == N - 2 else TEASES[i % len(TEASES)])
            ta = end + 0.35
            ev["tease"], ev["tease_at"] = tease, ta
            end = ta + say(ta, tease, teller(i + 1)) + 0.25      # the next fact's narrator leads in
        else:
            end += 1.0
        ev["end"] = max(end, reveal + 3.0)
        events.append(ev)
        t = ev["end"]

    job.progress("voice", N + 1, N + 2, "Recording the narration")
    add(t + 0.05, whooshes[0])
    # "Before you go... true or false? The Sun is a star. Tell me in the comments, and follow for more!"
    eq = str(cfg.get("end_question") or "").strip()
    end = t + 0.3 + say(t + 0.3, cfg.get("end_voice") or "Follow for more facts that sound fake!") + (1.4 if eq else 0.9)
    events.append(dict(kind="outro", hooked=True, start=t, end=end, end_question=eq))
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


def pill(d, text, cx, cy, size, fill, ink, maxw, dx=0.0, alpha=255, arrow=False):
    """A rounded label; arrow: a drawn "▶" after the text (Poppins has no arrow characters)."""
    F = fit_font(d, text, "Bold", size, maxw - 60 - (F_ARROW * size if arrow else 0), 22)
    aw = F.size * F_ARROW if arrow else 0
    tw = d.textlength(text, font=F)
    w, h = tw + aw + 64, F.size * 1.7
    d.rounded_rectangle([cx - w / 2 + dx, cy - h / 2, cx + w / 2 + dx, cy + h / 2], int(h / 2), fill=fill[:3] + (alpha,))
    tx = cx + dx - aw / 2
    d.text((tx, cy), text, font=F, fill=ink[:3] + (alpha,), anchor="mm")
    if arrow:
        ax, s = tx + tw / 2 + F.size * 0.45, F.size * 0.32
        d.polygon([(ax, cy - s), (ax + s * 1.4, cy), (ax, cy + s)], fill=ink[:3] + (alpha,))


F_ARROW = 0.9


def has_picture(idx):
    """The fact has Rahul's own picture (no picture = no sticker at all, never a drawn stand-in)."""
    facts = G.get("FACTS") or []
    return 0 <= idx < len(facts) and bool(facts[idx].get("image"))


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
    if has_picture(seg["idx"]):
        pic = rotated(fv.fact_sticker(seg["idx"], size), punch, 5 * math.sin(dt * 6.5))
        composite(img, pic, int(sx - pic.width / 2), int(sy + 10 * math.sin(dt * 2.4) - pic.height / 2))
    text = CFG.get("hook_text") or (seg.get("question") or "Did you know?")
    if wide:
        y = big_text(d, text, 640, 430, 120, 1050, GOLD + (255,), punch)
        pill(d, CFG.get("hook_sub") or f"{G['N']} facts that sound fake", 640, max(y + 70, 760), 44, (255, 255, 255), INK, 1100,
             dx=-(1 - cm.back((dt - 0.35) / 0.5)) * W, alpha=int(255 * min(1.0, max(0.0, (dt - 0.35) * 3))))
        paste_logo(img, "mark", 110, 92, 112)
    else:
        # Kept above y 1500: the Shorts player covers the bottom with the title and buttons
        y = big_text(d, text, 540, 1130, 140, 980, GOLD + (255,), punch)
        pill(d, CFG.get("hook_sub") or f"{G['N']} facts that sound fake", 540, min(max(y + 80, 1400), 1460), 60, (255, 255, 255), INK, 1000,
             dx=-(1 - cm.back((dt - 0.35) / 0.5)) * W, alpha=int(255 * min(1.0, max(0.0, (dt - 0.35) * 3))))
        paste_logo(img, "mark", 118, 130, 128)


GREEN, RED = (46, 204, 113), (235, 64, 52)


def bubble(img, d, key, text, cx, cy, cw, size, label, a, label_fill=PINK):
    """A white speech bubble with a coloured label on its top edge; returns its bottom y."""
    cache = G.setdefault("BUBBLE", {})
    if key not in cache:
        F = font("Bold", size)
        lines = wrap(d, text, F, cw - 110)
        while len(lines) > 4 and F.size > 40:
            F = font("Bold", F.size - 4)
            lines = wrap(d, text, F, cw - 110)
        cache[key] = (F, lines)
    F, lines = cache[key]
    lh = F.size * 1.22
    ch = int(len(lines) * lh + 140)
    top = cy - ch / 2
    x0, x1 = cx - cw / 2, cx + cw / 2
    white = (255, 255, 255, int(255 * a))
    d.rounded_rectangle([x0, top + 14, x1, top + ch + 14], 50, fill=(0, 0, 0, int(90 * a)))
    d.polygon([(x0 + 110, top + ch - 4), (x0 + 210, top + ch - 4), (x0 + 80, top + ch + 70)], fill=white)   # the tail
    d.rounded_rectangle([x0, top, x1, top + ch], 50, fill=white)
    pill(d, label, cx, top, 36 if _wide() else 40, label_fill, (255, 255, 255) if label_fill != GOLD else INK, 700, alpha=int(255 * a))
    y = top + 78
    for ln in lines:
        cm.words_line(d, ln, F, cx, y, INK, cm.NUM_ON_CARD, int(255 * a))
        y += lh
    return top + ch


def answer_buttons(d, cx, cy, gap, w, h, size, a, chosen="", k=0.0, tt=0.0):
    """FACT / FAKE (or TRUE / FALSE) buttons; after the verdict (chosen, k 0..1) the right one pulses, the other fades."""
    labels = (("FACT", GREEN, "fact"), ("FAKE", RED, "fake")) if size > 0 else (("TRUE", GREEN, "fact"), ("FALSE", RED, "fake"))
    size = abs(size)
    for j, (text, col, v) in enumerate(labels):
        bx = cx + (j - 0.5) * (w + gap)
        s, alpha = 1.0, a
        if chosen:
            if v == chosen:
                s = 1 + 0.12 * ease(k) + 0.04 * math.sin(tt * 9) * ease(k)
            else:
                alpha = a * (1 - 0.7 * ease(k))
        ww, hh = w * s, h * s
        d.rounded_rectangle([bx - ww / 2, cy - hh / 2 + 8, bx + ww / 2, cy + hh / 2 + 8], int(hh / 2), fill=(0, 0, 0, int(80 * alpha)))
        d.rounded_rectangle([bx - ww / 2, cy - hh / 2, bx + ww / 2, cy + hh / 2], int(hh / 2), fill=col + (int(255 * alpha),),
                            outline=(255, 255, 255, int(255 * alpha)), width=5)
        d.text((bx, cy), text, font=font("Bold", size * s), fill=(255, 255, 255, int(255 * alpha)), anchor="mm")


def stamp_layer(verdict, wide):
    """The big rotated "FACT!" / "FAKE!" stamp (RGBA, cached)."""
    cache = G.setdefault("STAMP", {})
    if verdict not in cache:
        text, col = ("FACT!", GREEN) if verdict == "fact" else ("FAKE!", RED)
        F = font("Bold", 150 if wide else 170)
        tmp = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
        tw = int(tmp.textlength(text, font=F))
        w, h = tw + 120, int(F.size * 1.45)
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([6, 6, w - 7, h - 7], 36, fill=(255, 255, 255, 240), outline=col + (255,), width=16)
        d.text((w / 2, h / 2), text, font=F, fill=col + (255,), anchor="mm")
        cache[verdict] = im.rotate(-11 if verdict == "fact" else 9, resample=Image.BICUBIC, expand=True)
    return cache[verdict]


def draw_end(img, seg, tt):
    """The ending: a medium-difficulty true-or-false question for the comments (when there is one), the logo,
    "Follow for more!" and the subscribe button."""
    W, H, CFG = G["W"], G["H"], G["CFG"]
    d = qv.dark_and_stripes(img, tt)
    dt = tt - seg["start"]
    qv.chaos_field(d, dt + 0.6, W / 2, H / 2)
    text = CFG.get("end_text") or "Follow for more!"
    eq = seg.get("end_question")
    if eq:
        wide = _wide()
        d = ImageDraw.Draw(img, "RGBA")
        k = (dt - 0.1) / 0.5
        if k > 0:
            a = min(1.0, k * 2)
            qx = 640 if wide else W / 2
            dx = -(1 - cm.back(k)) * W
            pill(d, "TRUE OR FALSE?", qx + dx, 170 if wide else 330, 50 if wide else 58, GOLD, INK, 900, alpha=int(255 * a))
            bottom = bubble(img, d, "end", eq, qx + dx, 400 if wide else 590, 1050 if wide else 960, 60 if wide else 66, "COMMENT BELOW", a)
            bk = (dt - 0.6) / 0.45
            if bk > 0:
                answer_buttons(d, qx, bottom + (120 if wide else 140), 50, 300 if wide else 330, 100 if wide else 110, -(52 if wide else 56),
                               min(1.0, bk * 2) * (1 if bk >= 1 else cm.back(bk)))
        lk = (dt - 1.0) / 0.5
        lx, ly, ls = (1450, 360, 400) if wide else (540, 1150, 320)
        if lk > 0:
            paste_logo(img, "logo", lx, ly + 8 * math.sin(dt * 2), ls * min(1, pop(lk)), alpha=ease(lk))
            d = ImageDraw.Draw(img, "RGBA")
            tx, ty = (1450, 680) if wide else (540, 1380)
            big_text(d, text, tx, ty, 80 if wide else 84, 700 if wide else 900, (255, 255, 255, int(255 * min(1.0, lk * 2))))
            sx, sy, sc = (1450, 850, 0.8) if wide else (540, 1500, 0.9)
            qv.subscribe(d, dt - 1.0 + 1.2, sx, sy, sc)
        return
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
        if seg.get("verdict"):                              # room for the FACT / FAKE buttons under it
            cy -= 90 if wide else 160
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
    # The fact's own picture floats above the question and shrinks away at the reveal. No picture,
    # nothing here: Rahul (7 Dec 2026) doesn't want drawn placeholders such as a "?" badge ("looks AI").
    bx, by, bs = Q["bulb"]
    bk = (tt - t0 - 0.1) / 0.45
    if bk > 0 and has_picture(idx):
        s = (0.5 + 0.5 * cm.back(bk)) * (1 - ease(out_k))
        if s > 0.02:
            pic = rotated(fv.fact_sticker(idx, bs), s, 3 * math.sin((tt - t0) * 1.3))
            composite(img, pic, int(bx - pic.width / 2), int(by + 10 * math.sin((tt - t0) * 1.9) - pic.height / 2))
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
    qe, c = seg["q_end"], seg["card"]
    cx = (x0 + x1) / 2
    bar_y = top + ch + 30
    stamp = seg.get("stamp")
    if seg.get("verdict"):
        # Fact or Fake: the two buttons under the claim; after the stamp the right one pulses
        by = top + ch + (90 if wide else 100)
        sk = (tt - stamp) / 0.4 if stamp and tt >= stamp else 0.0
        answer_buttons(d, cx, by, 60, 260 if wide else 300, 96 if wide else 110, 50 if wide else 56, a,
                       seg["verdict"] if sk > 0 else "", min(1.0, sk), tt)
        bar_y = by + (80 if wide else 90)
    # Think bar: empties between the end of the question and the reveal (or the stamp)
    until = stamp or c
    if qe <= tt < until:
        f = 1 - (tt - qe) / (until - qe)
        bw = (x1 - x0 - 120) * f
        d.rounded_rectangle([cx - bw / 2, bar_y, cx + bw / 2, bar_y + 16], 8, fill=GOLD + (230,))
    # The stamp slams onto the claim
    if stamp and tt >= stamp:
        k2 = (tt - stamp) / 0.25
        st = stamp_layer(seg["verdict"], wide)
        s = 1 + 1.2 * (1 - ease(k2))
        if abs(s - 1) > 1e-3:
            st = st.resize((int(st.width * s), int(st.height * s)), Image.BILINEAR)
        fade = min(1.0, k2 * 2) * (1 - ease(out_k))
        if fade < 1:
            st = st.copy()
            st.putalpha(st.getchannel("A").point(lambda v, f=fade: int(v * f)))
        if fade > 0.02:
            composite(img, st, int(cx - st.width / 2), int(top + ch / 2 - st.height / 2))


def draw_tease(img, seg, tt):
    """ "But the next one is even weirder ▶": the fact dims and a big gold label slides in, in the middle."""
    k = (tt - seg["tease_at"]) / 0.45
    if k <= 0:
        return
    a = min(1.0, k * 2)
    qv.overlay(img, (8, 6, 20, int(110 * a)))
    d = ImageDraw.Draw(img, "RGBA")
    W, H = G["W"], G["H"]
    text = seg["tease"].rstrip(".…")
    bob = 6 * math.sin((tt - seg["tease_at"]) * 5) if k >= 1 else 0
    if _wide():
        pill(d, text, W / 2, H * 0.5 + bob, 56, GOLD, INK, 1400, dx=(1 - cm.back(k)) * W, alpha=int(255 * a), arrow=True)
    else:
        pill(d, text, W / 2, H * 0.47 + bob, 58, GOLD, INK, 1010, dx=(1 - cm.back(k)) * W, alpha=int(255 * a), arrow=True)


def draw_comment(img, seg, tt):
    """A question for the comments: a white speech bubble in the middle of the dimmed fact, with a
    pink "COMMENT BELOW" label. It goes when the teaser (or the next fact) comes."""
    stop = seg.get("tease_at") or seg["end"]
    k = (tt - seg["comment_at"]) / 0.45
    if k <= 0 or tt >= stop:
        return
    a = min(1.0, k * 2) * min(1.0, (stop - tt) / 0.25)
    W, H = G["W"], G["H"]
    wide = _wide()
    qv.overlay(img, (8, 6, 20, int(150 * a)))
    d = ImageDraw.Draw(img, "RGBA")
    cy = H * (0.5 if wide else 0.46) + (1 - cm.back(k)) * 320 + (6 * math.sin((tt - seg["comment_at"]) * 4) if k >= 1 else 0)
    bubble(img, d, ("comment", seg["idx"]), seg["comment"], W / 2, cy, 1150 if wide else 960, 58 if wide else 64, "COMMENT BELOW", a)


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
            label = "FACT OR FAKE?" if seg.get("verdict") else "CAN YOU GUESS?"
            F = font("Bold", 36 if wide else 40)
            w = d.textlength(label, font=F) + 70
            cx = (px + w / 2) if wide else px
            pill(d, label, cx, (y0 + y1) / 2, 36 if wide else 40, GOLD, INK, 700,
                 dx=side * (1 - cm.back(pk)) * G["W"] * 0.7, alpha=int(255 * min(1.0, pk * 2)))
        draw_question(img, d, seg, tt, wide)
    else:
        _base_fact(img, seg, tt)
        if seg.get("q_end") and tt < c + 0.4:
            draw_question(img, ImageDraw.Draw(img, "RGBA"), seg, tt, wide, out_k=(tt - c) / 0.4)
    if seg.get("comment_at"):
        draw_comment(img, seg, tt)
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
