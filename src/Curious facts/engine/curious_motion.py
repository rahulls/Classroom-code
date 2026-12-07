"""Motion for Curious Facts videos (Rahul, 6 Dec 2026: "give some animations to videos, move stickers,
have texts sliding and all"). Imported by curious_video.py, it replaces the Chaos facts engine's
drawing functions for Curious videos only; the Chaos engine files stay as they are.

What moves:
  - every screen's background drifts slowly (a gentle pan), and soft sparkles float up behind the facts;
  - each new screen pushes the previous one out sideways (with the whoosh);
  - "DID YOU KNOW?", the headline card and the detail box slide in, alternating sides per fact, with
    a small overshoot; the headline and detail lines then slide in one after the other;
  - numbers in a fact are coloured (pink on the white card, gold in the detail box);
  - the picture sticker swings in from the other side, then keeps floating, swaying and drifting;
  - the header: the logo bumps, "Fact 2/3" slides in, the progress bar grows;
  - intro and ending: the title lines and texts slide in from alternating sides, the hook line
    ("Bet you don't know #3!") pulses in gold.
Run on its own to check the moving parts:  python curious_motion.py
"""
import math, random

from PIL import Image, ImageDraw

import facts_video as fv
import quiz_video as qv
from quiz_video import G, FPS, INK, PAL, font, ease, pop, fit_font, paste_logo, badge_pill, composite

PINK, GOLD = fv.PINK, fv.GOLD
NUM_ON_CARD = (214, 36, 104)          # numbers in the headline (on the white card)
PAN = 1.07                            # backgrounds are drawn 7% larger and drift across that margin
PUSH = 0.4                            # seconds the push from one screen to the next takes


def back(x, s=1.4):
    """Ease-out with a small overshoot (slides past its place a little, then settles). 0 -> 0, 1 -> 1."""
    x = min(max(x, 0.0), 1.0) - 1
    return 1 + (s + 1) * x ** 3 + s * x ** 2


def is_num(word):
    return any(ch.isdigit() for ch in word)


def words_line(d, text, F, cx, y, fill, num_fill, alpha):
    """One centred line, word by word, so numbers can wear their own colour."""
    words = text.split(" ")
    space = d.textlength(" ", font=F)
    widths = [d.textlength(w, font=F) for w in words]
    x = cx - (sum(widths) + space * (len(words) - 1)) / 2
    for w, wd in zip(words, widths):
        d.text((x, y), w, font=F, fill=(num_fill if is_num(w) else fill) + (alpha,), anchor="la")
        x += wd + space


def card_layer(w, h):
    """A clear layer the size of a card: lines drawn on it are cut at the card's edges while they slide."""
    lay = Image.new("RGBA", (max(1, int(w)), max(1, int(h))), (0, 0, 0, 0))
    return lay, ImageDraw.Draw(lay, "RGBA")


# ------------------------------ background ------------------------------
def panned(base, key, tt, t0, t1):
    """base (W x H, RGB) drifting slowly along a diagonal picked per screen."""
    W, H = G["W"], G["H"]
    cache = G.setdefault("PANBG", {})
    if key not in cache:
        if len(cache) >= 3:
            cache.clear()
        cache[key] = base.resize((round(W * PAN), round(H * PAN)), Image.BILINEAR)
    big = cache[key]
    sx, sy, ex, ey = random.Random(str(key)).choice([(0, 0, 1, 1), (1, 0, 0, 1), (0, 1, 1, 0), (1, 1, 0, 0), (.5, 0, .5, 1), (0, .5, 1, .5)])
    k = min(1.0, max(0.0, (tt - t0) / max(1.0, t1 - t0)))
    mx, my = big.width - W, big.height - H
    x, y = int((sx + (ex - sx) * k) * mx), int((sy + (ey - sy) * k) * my)
    return big.crop((x, y, x + W, y + H))


def motes(img, tt):
    """Soft dots and little four-point sparkles floating up and twinkling."""
    W, H = G["W"], G["H"]
    ps = G.get("MOTES")
    if ps is None:
        r = random.Random(7)
        ps = G["MOTES"] = [dict(x=r.uniform(0, W), y=r.uniform(0, H), v=r.uniform(22, 60) * H / 1920, s=r.uniform(3, 8) * W / 1080,
                                ph=r.uniform(0, 6.3), a=r.randint(50, 120), star=r.random() < 0.35, c=r.choice([(255, 255, 255), GOLD, (180, 230, 255)]))
                           for _ in range(int(30 * max(W, H) / 1920))]
    d = ImageDraw.Draw(img, "RGBA")
    for p in ps:
        y = (p["y"] - p["v"] * tt) % (H + 60) - 30
        x = p["x"] + 16 * math.sin(tt * 0.7 + p["ph"])
        a = int(p["a"] * (0.5 + 0.5 * math.sin(tt * 2.2 + p["ph"] * 3)))
        if a < 8:
            continue
        s, c = p["s"], p["c"] + (a,)
        if p["star"]:
            r_ = s * 2.6
            d.polygon([(x, y - r_), (x + s * .45, y - s * .45), (x + r_, y), (x + s * .45, y + s * .45),
                       (x, y + r_), (x - s * .45, y + s * .45), (x - r_, y), (x - s * .45, y - s * .45)], fill=c)
        else:
            d.ellipse([x - s, y - s, x + s, y + s], fill=c)


# ------------------------------ fact screen ------------------------------
def header(img, d, idx, wide, dt):
    """Logo, topic badge, "Fact 2/3" and the progress bar, with a little life when a fact comes up."""
    N, W = G["N"], G["W"]
    counter = f"Fact {idx + 1}/{N}"
    Fc = font("Bold", 38)
    bump = 1 + 0.18 * math.sin(math.pi * min(1.0, max(0.0, dt / 0.5)))
    ck = back((dt - 0.1) / 0.5)
    ca = int(255 * min(1.0, max(0.0, (dt - 0.1) / 0.25)))
    grow = (idx + ease((dt - 0.25) / 0.8)) / N
    badge = G["CFG"].get("quiz_badge", "AMAZING FACTS")
    if wide:
        paste_logo(img, "mark", 110, 92, 112 * bump)
        badge_pill(d, badge, 186, 64, 120, 34, min(1100, W - 60 - d.textlength(counter, font=Fc) - 40))
        d.text((W - 60 + (1 - ck) * 320, 92), counter, font=Fc, fill=(255, 255, 255, ca), anchor="rm")
        d.rounded_rectangle([60, 162, W - 60, 174], 6, fill=(255, 255, 255, 40))
        d.rounded_rectangle([60, 162, 60 + (W - 120) * grow, 174], 6, fill=GOLD)
    else:
        paste_logo(img, "mark", 118, 130, 128 * bump)
        badge_pill(d, badge, 200, 98, 162, 38, 1020 - d.textlength(counter, font=Fc) - 30)
        d.text((1020 + (1 - ck) * 320, 130), counter, font=Fc, fill=(255, 255, 255, ca), anchor="rm")
        d.rounded_rectangle([60, 222, 1020, 236], 7, fill=(255, 255, 255, 40))
        d.rounded_rectangle([60, 222, 60 + 960 * grow, 236], 7, fill=GOLD)


def _swing(img, pic, cx, cy, side, since, t, phase):
    """One sticker: swings in from the side (since = seconds since it started), then floats, sways and drifts."""
    k = since / 0.6
    if k <= 0:
        return
    e = back(k, 1.2)
    angle = side * 28 * (1 - ease(k)) + 3.2 * math.sin(t * 1.25 + phase)
    scale = 0.6 + 0.4 * ease(k)
    if abs(scale - 1) > 1e-3:
        pic = pic.resize((max(1, int(pic.width * scale)), max(1, int(pic.height * scale))), Image.BILINEAR)
    pic = pic.rotate(angle, resample=Image.BICUBIC, expand=True)
    if k < 0.6:
        pic.putalpha(pic.getchannel("A").point(lambda v, a=k / 0.6: int(v * a)))
    x = cx + side * (1 - e) * G["W"] * 0.75 + 10 * math.sin(t * 0.8 + phase)
    y = cy + 12 * math.sin(t * 1.9 + phase)
    composite(img, pic, int(x - pic.width / 2), int(y - pic.height / 2))


def sticker(img, idx, L, side, tt, c, image2=None):
    """The fact's picture; with a second picture (image2) two smaller stickers, tilted apart, the
    second swinging in a moment after the first."""
    st = L["st"]
    t = tt - c
    if not G["FACTS"][idx].get("image"):
        return              # no picture of Rahul's: no sticker (never the drawn "?" badge)
    if not image2:
        _swing(img, fv.fact_sticker(idx, st["size"]), st["cx"], st["cy"], side, t - 0.15, t, idx)
        return
    wide = G["FORMAT"] == "youtube"
    size = int(st["size"] * (0.7 if wide else 0.74))
    if wide:
        spots = [(st["cx"] - 170, st["cy"] - 140), (st["cx"] + 70, st["cy"] + 145)]
    else:
        spots = [(st["cx"] - 225, st["cy"] - 20), (st["cx"] + 225, st["cy"] + 30)]
    cache = G.setdefault("ST2", {})
    if (idx, size) not in cache:
        cache[(idx, size)] = fv.sticker_card(image2, size, 6 if idx % 2 == 0 else -6, whole=True)
    if cache[(idx, size)] is None:       # the second picture can't be read: just the first, full size
        _swing(img, fv.fact_sticker(idx, st["size"]), st["cx"], st["cy"], side, t - 0.15, t, idx)
        return
    _swing(img, fv.fact_sticker(idx, size), *spots[0], side, t - 0.15, t, idx)
    _swing(img, cache[(idx, size)], *spots[1], side, t - 0.6, t, idx + 1.7)


def step_lines(ld, seg, L, bw, tt, c):
    """An explained fact's detail box: one step (sentence) at a time, each while it is said. The old
    step slides out to the left, the new one slides in from the right, line by line; dots show which
    step it is."""
    steps = seg["steps"]
    cache = seg.setdefault("_wrapped", {})
    FD, dh = L["FD"], L["dh"]
    step = 1.38 * FD.size
    j = max([0] + [k for k, (at, _) in enumerate(steps) if k and at <= tt])

    def lines(k):
        if k not in cache:
            room = max(1, round((dh - 64) / step))   # the box is sized for the longest step
            cache[k] = fv.clip_lines(fv.wrap(ld, steps[k][1], FD, L["x1"] - L["x0"] - 80), min(5, room))
        return cache[k]

    def put(k, shift, alpha, t0):
        ls = lines(k)
        y0 = 32 + (dh - 64 - len(ls) * step) / 2
        for i, ln in enumerate(ls):
            lk = 1.0 if t0 is None else (tt - t0 - i * 0.12) / 0.4
            if lk <= 0:
                continue
            dx = shift + (0 if t0 is None else (1 - back(min(1.0, lk))) * 240)
            words_line(ld, ln, FD, bw / 2 + dx, y0 + i * step, (255, 255, 255), GOLD, int(alpha * min(1.0, lk * 2)))

    since = tt - steps[j][0]
    if j and since < 0.3:                      # the previous step leaves
        k = since / 0.3
        put(j - 1, -ease(k) * 300, 245 * (1 - k), None)
    put(j, 0, 245, (c + 0.95) if j == 0 else steps[j][0] + 0.12)
    # Step dots, top right inside the box
    n = len(steps)
    for k in range(n):
        x = bw - 34 - (n - 1 - k) * 22
        r = 6 if k == j else 4
        ld.ellipse([x - r, 16 - r, x + r, 16 + r], fill=GOLD + (230,) if k <= j else (255, 255, 255, 90))


def draw_fact(img, seg, tt):
    wide = G["FORMAT"] == "youtube"
    d = ImageDraw.Draw(img, "RGBA")
    idx, t0, c = seg["idx"], seg["start"], seg["card"]
    side = -1 if idx % 2 == 0 else 1          # the card comes from this side (-1 left), the picture from the other
    W = G["W"]
    header(img, d, idx, wide, tt - t0)
    L = fv.layout(d, idx, wide)
    # "DID YOU KNOW?" slides in, then hops now and then
    pk = (tt - t0 - 0.1) / 0.5
    if pk > 0:
        text = "DID YOU KNOW?"
        F = font("Bold", 36 if wide else 40)
        w = d.textlength(text, font=F) + 70
        px, y0, y1 = L["pill"]
        x = (px if wide else px - w / 2) + side * (1 - back(pk)) * (W * 0.7)
        a = int(255 * min(1.0, pk * 2))
        ph = (tt - t0 - 1.2) % 3.0
        hop = -14 * math.sin(math.pi * ph / 0.4) if tt - t0 > 1.2 and ph < 0.4 else 0
        d.rounded_rectangle([x, y0 + hop, x + w, y1 + hop], (y1 - y0) // 2, fill=PINK + (a,))
        d.text((x + w / 2, (y0 + y1) / 2 + hop), text, font=F, fill=(255, 255, 255, a), anchor="mm")
    # Headline card: slides in, then its lines slide in from the other side, one by one
    k = (tt - c - 0.05) / 0.55
    if k > 0:
        dx = side * (1 - back(k)) * W
        a = min(1.0, k * 2.5)
        x0, x1, top, ch = L["x0"] + dx, L["x1"] + dx, L["top"], L["ch"]
        d.rounded_rectangle([x0, top + 10, x1, top + ch + 10], 44, fill=(0, 0, 0, int(70 * a)))
        d.rounded_rectangle([x0, top, x1, top + ch], 44, fill=(255, 255, 255, int(255 * a)))
        F = L["F"]
        lay, ld = card_layer(x1 - x0, ch)
        for i, ln in enumerate(L["lines"]):
            lk = (tt - c - 0.3 - i * 0.12) / 0.45
            if lk <= 0:
                continue
            lx = -side * (1 - back(lk)) * 260
            words_line(ld, ln, F, (x1 - x0) / 2 + lx, 48 + i * F.size * 1.22, INK, NUM_ON_CARD, int(255 * min(1.0, lk * 2)))
        composite(img, lay, int(x0), int(top))
        # Detail box rises in, its lines slide in from alternating sides
        dk = (tt - c - 0.75) / 0.5
        if L["dlines"] and dk > 0:
            y = top + ch + 28 + (1 - back(dk)) * 90
            da = min(1.0, dk * 2)
            d.rounded_rectangle([L["x0"], y, L["x1"], y + L["dh"]], 36, fill=(20, 12, 50, int(215 * da)),
                                outline=(255, 255, 255, int(60 * da)), width=3)
            bw = L["x1"] - L["x0"]
            lay, ld = card_layer(bw, L["dh"])
            if seg.get("steps"):
                step_lines(ld, seg, L, bw, tt, c)
            else:
                yy = 32
                for i, ln in enumerate(L["dlines"]):
                    lk = (tt - c - 0.95 - i * 0.18) / 0.45
                    if lk > 0:
                        lx = (1 if i % 2 else -1) * (1 - back(lk)) * 220
                        words_line(ld, ln, L["FD"], bw / 2 + lx, yy, (255, 255, 255), GOLD, int(245 * min(1.0, lk * 2)))
                    yy += L["FD"].size * 1.38
            composite(img, lay, int(L["x0"]), int(y))
    sticker(img, idx, L, -side, tt, c, seg.get("image2"))


# ------------------------------ intro and ending ------------------------------
INTRO = {  # where things sit (the same places as the Chaos intro)
    False: dict(frm=(.5, .42), to=(540, 450), size=760, shrink=0.3, tx=540, badge=(250, 880, 830, 960, 38),
                ty=1060, tstep=150, tsize=130, tmax=980, tmin=60, gap=50, lsize=46, lstep=72),
    True: dict(frm=(.5, .5), to=(540, 540), size=640, shrink=0.15, tx=1360, badge=(1080, 250, 1640, 326, 36),
               ty=430, tstep=136, tsize=120, tmax=900, tmin=56, gap=40, lsize=42, lstep=64),
}


def draw_intro(img, seg, tt):
    """The Chaos intro (rays, logo slam, flying shapes), with the texts sliding in from alternating sides."""
    W, H, CFG = G["W"], G["H"], G["CFG"]
    P = INTRO[G["FORMAT"] == "youtube"]
    d = qv.dark_and_stripes(img, tt)
    SLAM = seg["slam"]
    dt = tt - SLAM
    fx, fy = W * P["frm"][0], H * P["frm"][1]
    if dt < 0:
        k = tt / SLAM
        for i in range(14):
            a, r0 = i / 14 * 2 * math.pi, 1100 * (1 - k)
            d.line([(fx + math.cos(a) * r0, fy + math.sin(a) * r0), (fx + math.cos(a) * (r0 + 160), fy + math.sin(a) * (r0 + 160))],
                   fill=PAL[i % 6] + (200,), width=8)
        return
    qv.chaos_field(d, dt, fx, fy)
    p2 = seg["phase2"]
    m = ease((tt - p2) / 0.7)
    size = P["size"] * (1 + 1.4 * (1 - ease(dt / 0.18))) * (1 - P["shrink"] * m)
    shake = 22 * max(0, 1 - dt / 0.5)
    sr = random.Random(int(tt * 60))
    cx, cy = fx + (P["to"][0] - fx) * m, fy + (P["to"][1] - fy) * m
    if m >= 1:
        cy += 8 * math.sin((tt - p2) * 1.8)                    # the logo floats once it has settled
    paste_logo(img, "logo", cx + sr.uniform(-shake, shake), cy + sr.uniform(-shake, shake), size,
               glitch=max(0, 1 - dt / 0.9) + (0.25 if sr.random() < 0.06 else 0), t_=tt)
    if dt < 0.12:
        qv.overlay(img, (255, 255, 255, int(255 * (1 - dt / 0.12))))
    if m <= 0:
        return
    d = ImageDraw.Draw(img, "RGBA")
    bx0, by0, bx1, by1, bf = P["badge"]
    yo = -(1 - back((tt - p2) / 0.6)) * 160
    d.rounded_rectangle([bx0, by0 + yo, bx1, by1 + yo], 40, fill=PINK + (int(255 * m),))
    d.text(((bx0 + bx1) / 2, (by0 + by1) / 2 + yo), CFG.get("intro_badge", "DID YOU KNOW?"), font=font("Bold", bf),
           fill=(255, 255, 255, int(255 * m)), anchor="mm")
    tx, y = P["tx"], P["ty"]
    for i, ln in enumerate(CFG["title_lines"]):
        x_ = (tt - p2 - 0.2 - i * 0.15) / 0.55
        if x_ > 0:
            f = fit_font(d, ln, "Bold", P["tsize"], P["tmax"], P["tmin"])
            dx = (-1 if i % 2 == 0 else 1) * (1 - back(x_)) * W
            d.text((tx + dx, y), ln, font=f, fill=(255, 255, 255, int(255 * min(1.0, x_ * 2))), anchor="mm")
        y += P["tstep"]
    y += P["gap"]
    lines = CFG["intro_lines"]
    for i, ln in enumerate(lines):
        kk = (tt - p2 - 0.8 - i * 0.3) / 0.5
        if kk > 0:
            dx = (1 if i % 2 == 0 else -1) * (1 - back(kk)) * W
            a = int(235 * min(1.0, kk * 2))
            if i == len(lines) - 1 and len(lines) > 1:          # the hook: gold, and it pulses
                s = 1 + 0.07 * max(0.0, math.sin((tt - p2 - 1.6) * 4.0)) if kk >= 1 else 1
                f = fit_font(d, G["fmt"](ln), "Bold", P["lsize"] + 6, P["tmax"], 28)
                d.text((tx + dx, y), G["fmt"](ln), font=font("Bold", f.size * s), fill=GOLD + (a,), anchor="mm")
            else:
                f = fit_font(d, G["fmt"](ln), "Medium", P["lsize"], P["tmax"], 28)
                d.text((tx + dx, y), G["fmt"](ln), font=f, fill=(255, 255, 255, a), anchor="mm")
        y += P["lstep"]


OUTRO = {
    False: dict(field=(.5, .5), tx=540, t1=(330, 120), t2=(480, 170), tmax=1000, ly=650, lstep=76, lsize=48, lmax=1000,
                logo=(540, 1150, 560), sub=(540, 1580, 1.0)),
    True: dict(field=(.5, .5), tx=620, t1=(300, 110), t2=(450, 160), tmax=1060, ly=620, lstep=72, lsize=46, lmax=1060,
               logo=(1380, 440, 500), sub=(1380, 860, 0.85)),
}


def draw_outro(img, seg, tt):
    """The Chaos ending, with the title and lines sliding in from alternating sides and the logo floating."""
    W, H, CFG = G["W"], G["H"], G["CFG"]
    P = OUTRO[G["FORMAT"] == "youtube"]
    d = qv.dark_and_stripes(img, tt)
    dt = tt - seg["start"]
    qv.chaos_field(d, dt + 0.6, W * P["field"][0], H * P["field"][1])
    tx = P["tx"]
    for j, (txt, (y, size), col, delay) in enumerate(((CFG["outro_title"][0], P["t1"], (255, 255, 255), 0.0),
                                                      (CFG["outro_title"][1], P["t2"], GOLD, 0.15))):
        k = (dt - delay) / 0.55
        if k > 0:
            f = fit_font(d, txt, "Bold", size, P["tmax"], 60)
            dx = (-1 if j == 0 else 1) * (1 - back(k)) * W
            d.text((tx + dx, y), txt, font=f, fill=col + (int(255 * min(1.0, k * 2)),), anchor="mm")
    y = P["ly"]
    for i, ln in enumerate(CFG["outro_lines"]):
        k = (dt - 0.5 - i * 0.22) / 0.5
        if k > 0:
            f = fit_font(d, G["fmt"](ln), "Medium", P["lsize"], P["lmax"], 30)
            dx = (-1 if i % 2 == 0 else 1) * (1 - back(k)) * W
            d.text((tx + dx, y), G["fmt"](ln), font=f, fill=(255, 255, 255, int(235 * min(1.0, k * 2))), anchor="mm")
        y += P["lstep"]
    lk = (dt - 1.0) / 0.6
    if lk > 0:
        lx, ly, ls = P["logo"]
        float_y = 10 * math.sin((dt - 1.6) * 1.7) if lk >= 1 else 0
        paste_logo(img, "logo", lx, ly + float_y, ls * min(1, pop(lk)), alpha=ease(lk))
        sx, sy, sc = P["sub"]
        qv.subscribe(ImageDraw.Draw(img, "RGBA"), dt, sx, sy, sc)


# ------------------------------ frames ------------------------------
def scene(seg, tt):
    """One screen at time tt, without the push between screens."""
    if seg is None:
        seg = G["events"][-1]
        tt = min(tt, seg["end"] - 1e-3)
    kind = seg["kind"]
    if kind == "fact":
        img = panned(qv.q_background(seg["idx"]), ("fact", seg["idx"]), tt, seg["start"], seg["end"])
        motes(img, tt)
        draw_fact(img, seg, tt)
        return img
    base = G.get("BG_" + kind, G["BG"])
    if kind == "intro" and seg.get("hooked") and not G["CFG"].get("video_background"):
        base = qv.q_background(seg["idx"])                  # the hook opens on its fact's own picture
    img = panned(base, (kind,), tt, seg["start"], seg["end"])
    G["DIM"] = G.get("DIM_" + kind, 130)
    G["PARTS"] = "all"
    G["draw"][kind](img, seg, tt)
    return img


def frame(tt):
    seg = fv._segment(tt)
    img = scene(seg, tt)
    if seg is None:
        return img
    i = G["events"].index(seg)
    k = (tt - seg["start"]) / PUSH
    if i == 0 or k >= 1:
        return img
    # The previous screen's last picture is pushed out as this one comes in
    cache = G.setdefault("LAST", {})
    if i not in cache:
        prev = G["events"][i - 1]
        cache.clear()
        cache[i] = scene(prev, prev["end"] - 1.0 / FPS)
    old, W = cache[i], G["W"]
    e = ease(k) if k < 1 else 1.0
    sgn = 1 if i % 2 else -1                    # alternate the direction
    out = Image.new("RGB", img.size)
    out.paste(old, (int(-sgn * W * e), 0))
    out.paste(img, (int(sgn * W * (1 - e)), 0))
    return out


def frame_bytes(tt):
    return frame(tt).tobytes()


def install():
    # Curious never shows the engine's drawn "?" badge (Rahul, 7 Dec 2026: "looks complete AI"):
    # wherever the engine would fall back to it (a fact or thumbnail without a picture), nothing is drawn
    fv.bulb_card = lambda size, tilt, color: Image.new("RGBA", (max(1, int(size)), max(1, int(size))), (0, 0, 0, 0))
    fv.draw_fact = draw_fact
    fv.frame = frame
    fv.frame_bytes = frame_bytes
    for fmt in qv.LAYOUTS.values():
        fmt["intro"], fmt["outro"] = draw_intro, draw_outro


if __name__ == "__main__":
    for x in (0, 0.3, 0.6, 1.0):
        print(f"back({x}) = {back(x):.3f}")
