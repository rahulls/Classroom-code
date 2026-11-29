"""Chaos Creators "Flag Flash" video engine (the studio's Flags tab and the 25-level series).

A round: N flags flash one by one, then a grid of flags with only some of them hidden in it; viewers
have a few seconds to spot them, then the hidden flags pop out in the grid. The look follows Rahul's
design spec (28 Nov 2026, FLAG_FLASH_DESIGN.md / the "Flag Flash Wireframes" artifact): a theme per
stage, a font per level, a level coin, a timer bar, a passport stamp on the score screen.
Shares the voice, sounds and render pipeline with quiz_video.py (imported, never changed by it).

Run:  python flags_video.py <job-dir>                    make the video
      python flags_video.py thumbnail <job-dir>          design the thumbnail again
      python flags_video.py still <job-dir> <t> [<t>..]  draw single frames (stills/<t>.jpg), for checks
The job dir holds job.json ({"kind": "flags", "format", "settings", "flags": {level, show, find, grid,
flag_seconds, search_seconds}, "series": {...} for a series video}) and rounds.json
([{"show": [codes], "find": [codes], "grid": [codes], "flagSeconds"?, "searchSeconds"?, "warmup"?}]).
A round with "warmup" (a level number) is the warm-up round: its own sizes and times.
Flag pictures: src/Chaos creators/flags/<code>.png (+ countries.json); continent silhouettes for the
stamp: flags/geo/continent_<name>.png (Natural Earth, public domain). Fonts: engine/fonts (OFL).
"""
import csv
import json, math, os, pathlib, random, subprocess, sys, time, traceback
from functools import lru_cache
from multiprocessing import get_context

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import quiz_video as qv
from quiz_video import FPS, SR, font as F

ASSETS = qv.ENGINE.parent
FLAGS_DIR = ASSETS / "flags"
GEO_DIR = FLAGS_DIR / "geo"
ICONS_DIR = ASSETS / "icons"
FONTS_DIR = qv.ENGINE / "fonts"
INK = (24, 14, 58)
WHITE = (255, 255, 255)
GOLD, GOLD2 = (255, 214, 64), (255, 140, 0)
PINK, CYAN, GREEN, RED = (255, 72, 140), (64, 220, 255), (46, 220, 120), (235, 60, 60)
OK_GREEN, DEEP_GREEN, LOW_RED = (94, 240, 138), (22, 163, 74), (225, 29, 72)
S = {}  # render state (per worker process)

# ---- the five stage themes (spec section 2): highlight colour, outline ink, background
LOOKS = {
    "sky": dict(hi=(255, 210, 63), ink=(11, 58, 102)),
    "sunset": dict(hi=(255, 240, 106), ink=(90, 16, 48)),
    "sea": dict(hi=(255, 216, 77), ink=(5, 58, 64)),
    "neon": dict(hi=(255, 225, 77), ink=(7, 4, 26)),
    "cc": dict(hi=(255, 201, 60), ink=(27, 16, 53)),
}
STAGE_LOOK = {1: "sky", 2: "sunset", 3: "sea", 4: "neon", 5: "cc"}
STAGE_NAMES = {1: "Take-off", 2: "Jet Stream", 3: "Open Seas", 4: "Turbo City", 5: "Mirror Maze"}
# ---- fonts rotate by level (spec section 3): League Spartan, Fredoka, Poppins
FONT_IDS = ["ls", "fr", "po"]

# What tells look-alike flags apart (the Mirror Maze twin explainer). One short line per flag.
TELLS = {
    "td": "darker blue", "ro": "brighter blue", "ad": "coat of arms in the middle", "md": "eagle in the middle",
    "id": "red on top, wider", "mc": "red on top, nearly square", "pl": "white on top",
    "ie": "green next to the pole", "ci": "orange next to the pole", "it": "green, white, red, no emblem", "mx": "eagle in the middle",
    "nl": "dark blue stripe", "lu": "light blue stripe", "py": "emblem in the middle", "hr": "red and white shield",
    "au": "white stars, big star under the Union Jack", "nz": "four red stars",
    "sn": "green star in the middle", "ml": "plain, no star", "gn": "red next to the pole", "cm": "yellow star in the middle",
    "no": "red with a blue cross", "is": "blue with a red cross", "dk": "red with a white cross", "fi": "white with a blue cross", "se": "blue with a yellow cross",
    "ve": "arc of white stars", "co": "yellow takes half the flag", "ec": "coat of arms in the middle",
    "sk": "shield near the pole", "si": "shield in the top corner", "ru": "plain, no shield", "rs": "red on top",
    "be": "stripes stand up", "de": "stripes lie down",
    "in": "blue wheel in the middle", "ne": "orange circle in the middle",
    "jp": "red circle on white", "bd": "red circle on green", "pw": "yellow circle on blue",
    "hn": "five blue stars", "ni": "emblem in a triangle", "sv": "coat of arms with flags", "gt": "stripes stand up", "ar": "golden sun",
    "qa": "maroon, nine points", "bh": "red, five points",
    "kw": "black shape like a cup", "ae": "red bar next to the pole", "jo": "white star in the triangle", "ps": "plain triangle", "sd": "green triangle",
    "lt": "yellow on top", "bo": "red on top", "gh": "black star in the middle",
    "at": "bright red", "lv": "dark red, thin white stripe", "lb": "green cedar tree",
    "ye": "plain, no symbol", "eg": "golden eagle", "sy": "green on top, three red stars", "iq": "green writing",
    "tr": "star and crescent on red", "tn": "crescent inside a white circle",
    "cn": "one big star and four small", "vn": "one big star",
    "us": "fifty stars, thirteen stripes", "lr": "one star, eleven stripes", "my": "crescent and sun",
}


class KidFlags(qv.KidVoice):
    """Rahul's kid recordings (sounds/kid voice sounds) for flag videos: the intro hook, a cheer
    between rounds and the ending, plus the game lines in its 7_flags/ folder. A game line's file is
    named after its key (e.g. flags_rule1_n2_.m4a for "flags_rule1_n2"); when a key has no file, the
    narrator says the line instead. The full list Rahul records from: flags/RECORDING-LIST.md."""
    INTROS = [("intro_01", "intro_02", "intro_03"), ("introalt_01", "introalt_02", "introalt_03")]  # hey everyone / welcome / ready for a challenge?
    SHORT_ENDING = ("ending_01", "mix_08", "endalt_06", "ending_07_")             # that's a wrap / how many did you get right / keep creating chaos / bye
    LONG_ENDING = ("ending_01", "mix_08", "mix_09", "endalt_06", "ending_07_")    # ... + don't forget to subscribe

    def intro(self):
        return self._join([self._file(p) for p in self.r.choice(self.INTROS)])

    def ending(self):
        return self._join([self._file(p) for p in (self.LONG_ENDING if self.fmt == "youtube" else self.SHORT_ENDING)])

    def between(self, ri, n):
        """Before round ri (from the 3rd): "almost there" before the last, "doing great" now and then."""
        if ri == n - 1 and n > 2:
            f = self._file("mix_07")
        elif n > 3 and ri in (n // 2,):
            f = self._file("mix_06")
        elif ri >= 2 and ri % 3 == 2:
            f = self._file("mix_03")
        else:
            return None
        return self._load(f) if f else None

    def clip(self, prefix):
        f = self._file(prefix)
        return self._load(f) if f else None

    def first(self, *tries):
        """The first of these recordings that exists, e.g. first(("line", "flags_score"), ("clip", "mix_08")).
        (Clips are numpy arrays, so `a or b` can't pick between them.)"""
        for how, key in tries:
            s = getattr(self, how)(key)
            if s is not None:
                return s
        return None

    def line(self, *keys):
        """The recording of the first key that has one (file stem = the key, trailing _ allowed)."""
        if not hasattr(self, "_lines"):
            self._lines = {}
            d = self.dir / "7_flags"
            if d.is_dir():
                for p in sorted(d.iterdir()):
                    if p.suffix.lower() in qv.SOUND_EXT:
                        self._lines.setdefault(p.stem.rstrip("_").lower(), p)
        for k in keys:
            if k and k.lower() in self._lines:
                return self._load(self._lines[k.lower()])
        return None


NUM = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def words(n):
    n = int(n)
    if n < 20:
        return NUM[n]
    if n < 100:
        return TENS[n // 10] + ("" if n % 10 == 0 else "-" + NUM[n % 10])
    return str(n)


def ease(x):
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


def pop(x):
    """0 → 1 with a little overshoot."""
    x = min(1.0, max(0.0, x))
    return 1 + 2.2 * (x - 1) ** 3 + 1.2 * (x - 1) ** 2


def clamp01(x):
    return min(1.0, max(0.0, x))


# ============================== drawing helpers ==============================
def glow(img, shape_fn, color, blur, alpha=255):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    shape_fn(ImageDraw.Draw(layer), color + (alpha,))
    img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(blur)))


def icon(name, size):
    """Rahul's icon (icons/<name>.png), or None when he hasn't added it yet."""
    cache = S.setdefault("ICONS", {})
    if (name, size) not in cache:
        p = ICONS_DIR / f"{name}.png"
        im = None
        if p.is_file():
            try:
                im = Image.open(p).convert("RGBA")
                bb = im.getchannel("A").getbbox()
                if bb:
                    im = im.crop(bb)
                s = size / max(im.size)
                im = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.LANCZOS)
            except Exception as e:
                print(f"[icon] {p.name}: {e}", flush=True)
                im = None
        cache[(name, size)] = im
    return cache[(name, size)]


def paste_icon(img, name, cx, cy, size, k=1.0):
    im = icon(name, size)
    if im is None or k <= 0:
        return
    if k < 1:
        s = max(0.05, pop(k))
        im = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS)
        a = im.getchannel("A").point(lambda v: int(v * min(1, k * 2)))
        im = im.copy()
        im.putalpha(a)
    img.alpha_composite(im, (int(cx - im.width / 2), int(cy - im.height / 2)))


def background(W, H, seed, spot, spot_r):
    rng = random.Random(seed)
    y = np.linspace(0, 1, H)[:, None]
    x = np.linspace(0, 1, W)[None, :]
    top, bot = np.array([10, 14, 48]), np.array([46, 12, 92])
    k = np.clip(y * 0.85 + x * 0.15, 0, 1)[..., None]
    arr = top * (1 - k) + bot * k
    d = np.sqrt(((np.arange(W)[None, :] - spot[0]) / spot_r) ** 2 + ((np.arange(H)[:, None] - spot[1]) / spot_r) ** 2)
    arr = arr + (np.clip(1 - d, 0, 1) ** 2)[..., None] * np.array([70, 60, 130])
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).convert("RGBA")
    # a big wireframe globe rising from the bottom
    g = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(g)
    R = max(W, H) * 0.51 if H > W else W * 0.62
    cx, cy = W / 2, H + R * 0.39
    tilt = math.radians(18)

    def proj(lat, lon):
        la, lo = math.radians(lat), math.radians(lon)
        x3, y3, z3 = math.cos(la) * math.sin(lo), math.sin(la), math.cos(la) * math.cos(lo)
        y3, z3 = y3 * math.cos(tilt) - z3 * math.sin(tilt), y3 * math.sin(tilt) + z3 * math.cos(tilt)
        return (cx + R * x3, cy - R * y3), z3

    for lat in range(-75, 90, 15):
        pts = [proj(lat, lo) for lo in range(-180, 181, 3)]
        for (p, z), (q, z2) in zip(pts, pts[1:]):
            if z > 0 and z2 > 0:
                gd.line([p, q], fill=CYAN + (70,), width=3)
    for lon in range(-180, 180, 15):
        pts = [proj(la, lon) for la in range(-90, 91, 3)]
        for (p, z), (q, z2) in zip(pts, pts[1:]):
            if z > 0 and z2 > 0:
                gd.line([p, q], fill=CYAN + (70,), width=3)
    gd.ellipse([cx - R, cy - R, cx + R, cy + R], outline=CYAN + (150,), width=5)
    img.alpha_composite(g.filter(ImageFilter.GaussianBlur(6)))
    img.alpha_composite(g)
    b = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bd = ImageDraw.Draw(b)
    for _ in range(int(40 * W * H / (1080 * 1920))):
        x0, y0, r = rng.uniform(0, W), rng.uniform(0, H * 0.75), rng.uniform(2, 9)
        bd.ellipse([x0 - r, y0 - r, x0 + r, y0 + r], fill=(255, 255, 255, rng.randint(40, 140)))
    img.alpha_composite(b.filter(ImageFilter.GaussianBlur(1.5)))
    return img


def pill(img, text, cx, cy, size, fill, ink, icon_name=None, k=1.0, shadow=True):
    if k <= 0:
        return
    d = ImageDraw.Draw(img)
    f = F("Bold", size)
    ic = icon(icon_name, int(size * 1.35)) if icon_name else None
    iw = size * 1.5 if ic is not None else 0
    w = d.textlength(text, font=f) + 70 + iw
    h = size * 1.75
    if k < 1:  # pop in: drawn on its own layer, scaled
        lay = Image.new("RGBA", (int(w + 40), int(h + 40)), (0, 0, 0, 0))
        pill(lay, text, lay.width / 2, lay.height / 2, size, fill, ink, icon_name, 1.0, shadow=False)
        s = max(0.05, pop(k))
        lay = lay.resize((max(1, int(lay.width * s)), max(1, int(lay.height * s))), Image.LANCZOS)
        img.alpha_composite(lay, (int(cx - lay.width / 2), int(cy - lay.height / 2)))
        return
    box = [cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2]
    if shadow:
        glow(img, lambda dd, c: dd.rounded_rectangle([box[0], box[1] + 8, box[2], box[3] + 8], int(h / 2), fill=c), (0, 0, 0), 10, 140)
    d.rounded_rectangle(box, int(h / 2), fill=fill)
    if ic is not None:
        img.alpha_composite(ic, (int(box[0] + 22), int(cy - ic.height / 2)))
    d.text((cx + iw / 2, cy), text, font=f, fill=ink, anchor="mm")


def title_layer(W, H, text, cy, size, cx=None, maxw=None, top=GOLD, bottom=GOLD2, stroke=8):
    """Bold title with a gold gradient, dark outline and drop shadow, on its own RGBA layer."""
    cx = W / 2 if cx is None else cx
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f = F("Bold", size)
    while maxw and d.textlength(text, font=f) > maxw and size > 30:
        size -= 4
        f = F("Bold", size)
    l, t, r, b = d.textbbox((cx, cy), text, font=f, anchor="mm", stroke_width=stroke)
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((cx, cy + 10), text, font=f, anchor="mm", fill=(0, 0, 0, 170), stroke_width=stroke, stroke_fill=(0, 0, 0, 170))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(8)))
    d.text((cx, cy), text, font=f, anchor="mm", fill=INK, stroke_width=stroke, stroke_fill=INK)
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).text((cx, cy), text, font=f, anchor="mm", fill=255)
    ys = np.clip((np.arange(H)[:, None] - t) / max(1, b - t), 0, 1)[..., None]
    arr = np.array(top) * (1 - ys) + np.array(bottom) * ys
    grad = Image.fromarray(np.repeat(arr, W, axis=1).astype(np.uint8)).convert("RGBA")
    img.paste(grad, (0, 0), mask)
    return img


def white_text(img, text, cx, cy, size, stroke=6, maxw=None, anchor="mm"):
    d = ImageDraw.Draw(img)
    f = F("Bold", size)
    while maxw and d.textlength(text, font=f) > maxw and size > 24:
        size -= 3
        f = F("Bold", size)
    d.text((cx, cy), text, font=f, anchor=anchor, fill=WHITE, stroke_width=stroke, stroke_fill=INK)


def glass(img, box, radius=40, alpha=34):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle(box, radius, fill=(255, 255, 255, alpha), outline=(255, 255, 255, 90), width=3)
    img.alpha_composite(layer)


def fade(im, k):
    if k >= 1:
        return im
    out = im.copy()
    out.putalpha(im.getchannel("A").point(lambda v: int(v * max(0.0, k))))
    return out


# ------------------------------ flags ------------------------------
def flag_src(code):
    cache = S.setdefault("FSRC", {})
    if code not in cache:
        cache[code] = Image.open(FLAGS_DIR / f"{code}.png").convert("RGBA")
    return cache[code]


def flag_fit(code, w, h):
    src = flag_src(code)
    s = min(w / src.width, h / src.height)
    return src.resize((max(1, round(src.width * s)), max(1, round(src.height * s))), Image.LANCZOS)


def tile(code, w, h, ring=WHITE, border=4, dim=0.0):
    """The flag in its true shape inside a w x h cell: almost square corners, a thin white edge,
    a soft shadow. Returned with a 26 px margin all round (for the shadow / glow)."""
    key = (code, int(w), int(h), ring, border, round(dim, 2))
    cache = S.setdefault("TILES", {})
    if key in cache:
        return cache[key]
    f = flag_fit(code, w - 2 * border, h - 2 * border)
    fw, fh = f.width + 2 * border, f.height + 2 * border
    pad = 26
    t = Image.new("RGBA", (fw + 2 * pad, fh + 2 * pad), (0, 0, 0, 0))
    glow(t, lambda dd, c: dd.rectangle([pad, pad + 8, pad + fw, pad + fh + 8], fill=c), (0, 0, 0), 10, 150)
    ImageDraw.Draw(t).rounded_rectangle([pad, pad, pad + fw, pad + fh], 3, fill=ring + (255,))
    t.alpha_composite(f, (pad + border, pad + border))
    if dim:
        shade = Image.new("RGBA", t.size, (10, 8, 36, 0))
        shade.putalpha(t.getchannel("A").point(lambda v: int(v * dim)))
        t.alpha_composite(shade)
    if len(cache) > 600:
        cache.clear()
    cache[key] = t
    return t


def number_badge(img, code, n, cx, cy, w, h, scale=1.0, border=4):
    """The flag's grid number in a small dark badge on its bottom-left corner (viewers remember numbers)."""
    f = flag_fit(code, w - 2 * border, h - 2 * border) if (code, w, h) not in S.setdefault("FSIZE", {}) else None
    if f is not None:
        S["FSIZE"][(code, w, h)] = (f.width + 2 * border, f.height + 2 * border)
    fw, fh = S["FSIZE"][(code, w, h)]
    fw, fh = fw * scale, fh * scale
    d = ImageDraw.Draw(img)
    fs = max(15, int(min(h, w / 1.5) * 0.2 * scale))
    font = F("Bold", fs)
    txt = str(n)
    tw = d.textlength(txt, font=font)
    pw, ph = tw + fs * 0.55, fs * 1.25
    x0, y1 = cx - fw / 2 - 3 * scale, cy + fh / 2 + 3 * scale
    d.rounded_rectangle([x0, y1 - ph, x0 + pw, y1], int(ph * 0.3), fill=(20, 12, 50, 235), outline=(255, 255, 255, 200), width=max(1, int(2 * scale)))
    d.text((x0 + pw / 2, y1 - ph / 2), txt, font=font, fill=WHITE, anchor="mm")


def paste_tile(img, t, cx, cy, scale=1.0, alpha=1.0):
    if scale != 1.0:
        t = t.resize((max(1, int(t.width * scale)), max(1, int(t.height * scale))), Image.LANCZOS)
    if alpha < 1:
        t = fade(t, alpha)
    img.alpha_composite(t, (int(cx - t.width / 2), int(cy - t.height / 2)))


def waving(code, w, h, tt, amp=1.0):
    """The flag fitted into w x h, waving like cloth (shaded folds moving along it)."""
    cache = S.setdefault("WAVE", {})
    if (code, w, h) not in cache:
        cache.clear()
        cache[(code, w, h)] = np.asarray(flag_fit(code, w, h), np.float32)
    a = cache[(code, w, h)]
    hh, ww = a.shape[:2]
    pad = int(hh * 0.07) + 2
    xs = np.arange(ww)
    ph = xs / ww * 2.2 * math.pi - tt * 5.0
    rise = np.clip(xs / (ww * 0.18), 0, 1)                     # the pole side moves less
    off = (np.sin(ph) * amp * hh * 0.05 * rise).astype(np.int32)
    shade = 1 + 0.15 * amp * np.cos(ph) * rise
    rows = np.arange(hh + 2 * pad)[:, None] - pad - off[None, :]
    ok = (rows >= 0) & (rows < hh)
    rows = np.clip(rows, 0, hh - 1)
    out = a[rows, xs[None, :]]
    out[..., :3] *= shade[None, :, None]
    out[..., 3] *= ok
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))


# ============================== layout ==============================
def grid_cells(n, box, gap=(14, 22)):
    """Centres and tile size for n flags in box (x, y, w, h): the column count that gives the biggest tiles."""
    x0, y0, w, h = box
    best = None
    for cols in range(3, 9):
        rows = math.ceil(n / cols)
        tw = min((w - (cols - 1) * gap[0]) / cols, ((h - (rows - 1) * gap[1]) / rows) * 1.5)
        if best is None or tw > best[0]:
            best = (tw, cols, rows)
    tw, cols, rows = best
    th = tw / 1.5
    gw, gh = cols * tw + (cols - 1) * gap[0], rows * th + (rows - 1) * gap[1]
    gx, gy = x0 + (w - gw) / 2, y0 + (h - gh) / 2
    cells = []
    for i in range(n):
        r, c = divmod(i, cols)
        in_row = min(cols, n - r * cols)                        # a short last row is centred
        ox = (cols - in_row) * (tw + gap[0]) / 2
        cells.append((gx + ox + c * (tw + gap[0]) + tw / 2, gy + r * (th + gap[1]) + th / 2))
    return cells, int(tw), int(th), (gx, gy, gw, gh)


def layout(W, H):
    if H > W:  # Shorts
        return dict(tall=True, header_y=104, badge_x=610, logo=(34, 44, 120),
                    title_y=260, sub_y=350, grid=(60, 520, W - 120, 940), timer=(W / 2, 1600, 110), hour=(W / 2 + 200, 1600),
                    flag_box=(820, 560), flag_c=(W / 2, 900), count_y=1450, bar_y=1340, brain=(W - 135, 1610),
                    reveal_pill_y=1580, rev_count_y=385, memo_title_y=300)
    return dict(tall=False, header_y=80, badge_x=560, logo=(30, 22, 110),
                title_y=230, sub_y=320, grid=(620, 150, W - 680, 880), timer=(330, 700, 150), hour=(520, 700),
                flag_box=(780, 470), flag_c=(W / 2, 575), count_y=965, bar_y=885, brain=(W - 140, 940),
                reveal_pill_y=900, rev_count_y=470, memo_title_y=185)



# ============================== fonts + outlined text (spec section 3) ==============================
@lru_cache(maxsize=256)
def gfont(fid, role, size):
    """role "t": titles and numbers (League Spartan 900, Fredoka 700, Poppins 800); "s": small text (600)."""
    size = max(8, int(size))
    if fid == "ls":
        f = ImageFont.truetype(str(FONTS_DIR / "LeagueSpartan.var.ttf"), size)
        f.set_variation_by_axes([900 if role == "t" else 600])
    elif fid == "fr":
        f = ImageFont.truetype(str(FONTS_DIR / "Fredoka.var.ttf"), size)
        f.set_variation_by_axes([700 if role == "t" else 600, 100])
    else:
        f = ImageFont.truetype(str(FONTS_DIR / ("Poppins-ExtraBold.ttf" if role == "t" else "Poppins-SemiBold.ttf")), size)
    return f


def gf(role, size):
    return gfont(S.get("FONT", "po"), role, size)


OUTLINE_K = 0.55   # outline width = this x what the caller asks for (29 Nov: the old one was too heavy)
SHADOW_DY = 0.6    # drop shadow, straight down, x the outline (was 1.3)
SHADOW_A = 0.55    # and only half opaque


def text_sprite(parts, size, sw=0, role="t", maxw=None, shadow=True, ink=None):
    """Outlined text on its own tight RGBA sprite: the fill, a slim outline in the stage ink and a small,
    half-opaque drop shadow straight down. parts: [(text, colour)]."""
    ink = ink or S["INK"]
    if isinstance(parts, str):
        parts = [(parts, WHITE)]
    key = ("txt", tuple(parts), int(size), round(sw, 1), role, maxw, shadow, ink, S.get("FONT"))
    c = S.setdefault("SPR", {})
    if key in c:
        return c[key]
    f = gf(role, size)
    sw = max(sw * OUTLINE_K, min(sw, 0.3 * U()))   # small text keeps a readable outline
    width = lambda ff: sum(ff.getlength(t) for t, _ in parts)
    while maxw and width(f) + 2 * sw > maxw and size > 12:
        size *= 0.94
        sw *= 0.94
        f = gf(role, size)
    asc, desc = f.getmetrics()
    sw_i = int(round(sw))
    dy = max(1, int(round(sw * SHADOW_DY))) if (shadow and sw) else 0
    w = int(width(f)) + 2 * sw_i + 8
    h = asc + desc + 2 * sw_i + dy + 8
    spr = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    base = sw_i + 4 + asc
    if dy:
        sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ds = ImageDraw.Draw(sh)
        x = sw_i + 4
        for t, col in parts:
            ds.text((x, base + dy), t, font=f, anchor="ls", fill=ink, stroke_width=sw_i, stroke_fill=ink)
            x += f.getlength(t)
        sh.putalpha(sh.getchannel("A").point(lambda v: int(v * SHADOW_A)))
        spr.alpha_composite(sh)
    d = ImageDraw.Draw(spr)
    x = sw_i + 4
    for t, col in parts:
        d.text((x, base), t, font=f, anchor="ls", fill=col, stroke_width=sw_i, stroke_fill=ink)
        x += f.getlength(t)
    if len(c) > 400:
        c.clear()
    c[key] = spr
    return spr


def wrap_sprite(text, size, sw, color, maxw, role="t", max_lines=2):
    """A title that wraps onto up to two centred lines before it shrinks."""
    words_ = text.split()
    f = gf(role, size)
    if f.getlength(text) + 2 * sw <= maxw or len(words_) == 1 or max_lines == 1:
        return text_sprite([(text, color)], size, sw, role, maxw)
    best = None
    for i in range(1, len(words_)):
        a, b = " ".join(words_[:i]), " ".join(words_[i:])
        m = max(f.getlength(a), f.getlength(b))
        if best is None or m < best[0]:
            best = (m, a, b)
    sa = text_sprite([(best[1], color)], size, sw, role, maxw)
    sb = text_sprite([(best[2], color)], size, sw, role, maxw)
    gap = int(-size * 0.12)
    out = Image.new("RGBA", (max(sa.width, sb.width), sa.height + sb.height + gap), (0, 0, 0, 0))
    out.alpha_composite(sa, ((out.width - sa.width) // 2, 0))
    out.alpha_composite(sb, ((out.width - sb.width) // 2, sa.height + gap))
    return out


def paste_c(img, spr, cx, cy, scale=1.0, alpha=1.0, rot=0.0):
    """Paste a sprite centred on (cx, cy), scaled / faded / rotated."""
    if spr is None or alpha <= 0 or scale <= 0.01:
        return
    if rot:
        spr = spr.rotate(rot, resample=Image.BICUBIC, expand=True)
    if abs(scale - 1) > 0.004:
        spr = spr.resize((max(1, int(spr.width * scale)), max(1, int(spr.height * scale))), Image.BILINEAR)
    if alpha < 1:
        spr = fade(spr, alpha)
    img.alpha_composite(spr, (int(cx - spr.width / 2), int(cy - spr.height / 2)))


def U():
    return S["W"] / 100.0


def pill_sprite(text, size=None, fill=WHITE, ink=None, role="t"):
    """White rounded pill with a hard shadow in ink below (the "FLAG FLASH" / "NEXT: LEVEL" pills)."""
    u = U()
    tall = S["TALL"]
    size = size or (4.4 * u if tall else 2.2 * u)
    ink = ink or S["INK"]
    key = ("pill", text, int(size), fill, ink, S.get("FONT"))
    c = S.setdefault("SPR", {})
    if key in c:
        return c[key]
    tw = gf(role, size).getlength(text)
    px, py = size, size * 0.27
    w, h = tw + 2 * px, size * 1.1 + 2 * py
    sh = max(1.5, size * 0.08)

    def fn(im, d, k):
        d.rounded_rectangle([2 * k, (2 + sh) * k, (w + 2) * k, (h + 2 + sh) * k], int(h * k / 2), fill=ink + (140,))
        d.rounded_rectangle([2 * k, 2 * k, (w + 2) * k, (h + 2) * k], int(h * k / 2), fill=fill)
        d.text(((w / 2 + 2) * k, (h / 2 + 2) * k), text, font=gf(role, size * k), anchor="mm", fill=ink)
    c[key] = ss_sprite(w + 4, h + sh + 4, fn)
    return c[key]


def star_points(cx, cy, r, inner=0.45, n=5, rot=-90):
    pts = []
    for i in range(n * 2):
        rr = r if i % 2 == 0 else r * inner
        a = math.radians(rot + i * 180 / n)
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    return pts


# ============================== stage backgrounds (spec section 2) ==============================
def _grad_linear(W, H, stops):
    y = np.linspace(0, 1, H)[:, None]
    out = np.zeros((H, 1, 3), np.float32)
    for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
        k = np.clip((y - p0) / max(1e-6, p1 - p0), 0, 1)[..., None]
        m = ((y >= p0) & (y <= p1))[..., None]
        out = np.where(m, np.array(c0) * (1 - k) + np.array(c1) * k, out)
    return np.repeat(out, W, axis=1)


def _grad_radial(W, H, cx, cy, stops, reach):
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / reach
    out = np.zeros((H, W, 3), np.float32) + np.array(stops[-1][1], np.float32)
    for (p0, c0), (p1, c1) in reversed(list(zip(stops, stops[1:]))):
        k = np.clip((d - p0) / max(1e-6, p1 - p0), 0, 1)[..., None]
        seg = np.array(c0, np.float32) * (1 - k) + np.array(c1, np.float32) * k
        out = np.where((d <= p1)[..., None], seg, out)
    return out


def _hex(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def vignette(W, H, strength=0.35):
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.sqrt(((xx - W * 0.5) / (W * 0.5)) ** 2 + ((yy - H * 0.45) / (H * 0.5)) ** 2) / math.sqrt(2)
    a = (np.clip((d - 0.55) / 0.45, 0, 1) ** 1.4 * 255 * strength).astype(np.uint8)
    v = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    v.putalpha(Image.fromarray(a))
    return v


def confetti_layer(W, H, seed=3):
    """Confetti bits + faint "?" marks (Chaos Creators / sunset looks)."""
    u = W / 100
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    CONF = [(6, 12, 3, 1.2, 20, "#ffc93c"), (90, 8, 2.6, 1, -30, "#2ec4f1"), (14, 40, 2.2, 2.2, 45, "#7be04a"), (93, 34, 3, 1.1, 60, "#ff5da2"),
            (4, 62, 2.8, 1, -15, "#2ec4f1"), (95, 74, 2.4, 2.4, 30, "#ffc93c"), (20, 88, 3, 1.1, 75, "#ff5da2"), (70, 94, 2.2, 2.2, 10, "#7be04a"),
            (40, 6, 2.4, 1, -50, "#7be04a"), (62, 4, 2, 2, 20, "#ff5da2"), (82, 52, 2.6, 1, 15, "#ffc93c"), (10, 80, 2, 2, 35, "#ffc93c")]
    for x, y, w, h, r, c in CONF:
        piece = Image.new("RGBA", (int(w * u * 1.6) + 4, int(w * u * 1.6) + 4), (0, 0, 0, 0))
        pw, ph = w * u, h * u
        ImageDraw.Draw(piece).rounded_rectangle([(piece.width - pw) / 2, (piece.height - ph) / 2, (piece.width + pw) / 2, (piece.height + ph) / 2],
                                                 int(u * 0.4), fill=_hex(c) + (216,))
        piece = piece.rotate(-r, resample=Image.BICUBIC)
        lay.alpha_composite(piece, (int(x / 100 * W - piece.width / 2), int(y / 100 * H - piece.height / 2)))
    marks = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    for x, y, sz, r, ch in [(8, 24, 11, -16, "?"), (84, 16, 13, 14, "?"), (88, 60, 9, -22, "?"), (12, 70, 12, 10, "?")]:
        f = gfont("ls", "t", sz * u)
        m = Image.new("RGBA", (int(sz * u * 1.4), int(sz * u * 1.6)), (0, 0, 0, 0))
        ImageDraw.Draw(m).text((m.width / 2, m.height / 2), ch, font=f, anchor="mm", fill=(255, 255, 255, 36))
        m = m.rotate(-r, resample=Image.BICUBIC, expand=True)
        marks.alpha_composite(m, (int(x / 100 * W - m.width / 2), int(y / 100 * H - m.height / 2)))
    lay.alpha_composite(marks)
    return lay


def globe_lines(size, rot_deg, color, alpha, width):
    """A wireframe globe (outline + meridians turning with rot_deg + parallels) on a size x size sprite."""
    g = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(g)
    R = size / 2 - width
    c = size / 2
    col = color + (alpha,)
    d.ellipse([c - R, c - R, c + R, c + R], outline=col, width=width)
    for lon in range(0, 180, 30):
        a = math.radians(lon + rot_deg)
        rx = abs(math.cos(a)) * R
        if rx > 2:
            d.ellipse([c - rx, c - R, c + rx, c + R], outline=col, width=width)
    for lat in (-60, -30, 0, 30, 60):
        y = c - math.sin(math.radians(lat)) * R
        hw = math.cos(math.radians(lat)) * R
        d.line([c - hw, y, c + hw, y], fill=col, width=width)
    return g


class Backdrop:
    """The stage's background: a static base, plus the slow motion of its decoration each frame."""

    def __init__(self, look, W, H):
        self.look, self.W, self.H = look, W, H
        u = W / 100
        tall = H > W
        self.over = None          # RGBA layer drawn over the moving parts (spot, confetti, vignette)
        self.rays = None
        if look == "sky":
            arr = _grad_linear(W, H, [(0, _hex("1e8fe8")), (0.5, _hex("58bdfb")), (1, _hex("b5e9ff"))])
            base = Image.fromarray(arr.astype(np.uint8)).convert("RGBA")
            # sun top-right
            sun = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            m = 1.0 if tall else 0.56
            sr = 46 * m * u / 2
            scx, scy = W + 0.10 * W - sr, -0.07 * H + sr
            sd = ImageDraw.Draw(sun)
            sd.ellipse([scx - sr * 1.36, scy - sr * 1.36, scx + sr * 1.36, scy + sr * 1.36], fill=(255, 210, 63, 50))
            sd.ellipse([scx - sr * 0.8, scy - sr * 0.8, scx + sr * 0.8, scy + sr * 0.8], fill=(255, 210, 63, 255))
            sd.ellipse([scx - sr * 0.52, scy - sr * 0.52, scx + sr * 0.52, scy + sr * 0.52], fill=(255, 251, 208, 255))
            base.alpha_composite(sun.filter(ImageFilter.GaussianBlur(u * 0.8)))
            # hills
            hl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            hd = ImageDraw.Draw(hl)
            hd.ellipse([-0.25 * W, H - 0.15 * H, -0.25 * W + 0.95 * W, H + 0.15 * H], fill=_hex("67cf5f") + (255,))
            hd.ellipse([W + 0.30 * W - 1.05 * W, H - 0.11 * H, W + 0.30 * W, H + 0.11 * H], fill=_hex("43b04f") + (255,))
            self.hills = hl
            # clouds: (sprite, x, y, drift phase)
            self.clouds = []
            for s_, x, y in [(7, 6, 14), (5, 62, 32), (6, -6, 56), (4.5, 70, 72)]:
                cw, ch = s_ * 3 * m * u, s_ * m * u
                cl = Image.new("RGBA", (int(cw) + 8, int(ch * 1.9) + 8), (0, 0, 0, 0))
                cd = ImageDraw.Draw(cl)
                bot = cl.height - 4
                cd.rounded_rectangle([4, bot - ch, 4 + cw, bot], int(ch / 2), fill=(255, 255, 255, 235))
                r1 = cw * 0.42 / 2
                cd.ellipse([4 + cw * 0.14, bot - ch * 0.35 - 2 * r1, 4 + cw * 0.14 + 2 * r1, bot - ch * 0.35], fill=(255, 255, 255, 235))
                r2 = cw * 0.34 / 2
                cd.ellipse([4 + cw * 0.46, bot - ch * 0.25 - 2 * r2, 4 + cw * 0.46 + 2 * r2, bot - ch * 0.25], fill=(255, 255, 255, 235))
                self.clouds.append((cl, x / 100 * W, y / 100 * H, random.Random(x).random() * 6))
            # paper plane with a dashed trail (left, upper third)
            pl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            pd = ImageDraw.Draw(pl)
            px, py, ps = 0.08 * W + 4.5 * m * u, 0.30 * H, 9 * m * u
            for i in range(9):
                x0 = -0.04 * W + i * (px - ps * 0.6 + 0.04 * W) / 9
                pd.line([x0, py + 2 * u * m * (1 - i / 9) + ps * 0.1, x0 + (px - ps * 0.6 + 0.04 * W) / 22, py + 2 * u * m * (1 - i / 9) + ps * 0.1],
                        fill=(255, 255, 255, 180), width=max(2, int(u * 0.25)))
            pts = [(px - ps * 0.5, py + ps * 0.1), (px + ps * 0.5, py - ps * 0.25), (px - ps * 0.05, py + ps * 0.45)]
            pd.polygon(pts, fill=(255, 255, 255, 255))
            pd.line([pts[1], (px - ps * 0.05, py + ps * 0.2)], fill=_hex("0b3a66") + (255,), width=max(2, int(u * 0.18)))
            base.alpha_composite(pl)
            self.base = base
        elif look in ("sunset", "cc"):
            if look == "sunset":
                stops = [(0, _hex("ffb35e")), (0.56, _hex("ff5f6d")), (1.0, _hex("c2185b"))]
                ray, glow_c = (255, 255, 255, 33), (255, 255, 255, 61)
            else:
                stops = [(0, _hex("6c34d6")), (0.48, _hex("3d168a")), (1.0, _hex("1b1035"))]
                ray, glow_c = (255, 201, 60, 46), (185, 140, 255, 85)
            cy = 0.40 * H if tall else 0.40 * H
            reach = math.hypot(max(W / 2, W / 2), max(cy, H - cy))
            self.base = Image.fromarray(_grad_radial(W, H, W / 2, cy, stops, reach).astype(np.uint8)).convert("RGBA")
            # rays: computed at half size each frame (a slow turn: 50 s per turn)
            h2, w2 = H // 2, W // 2
            yy, xx = np.mgrid[0:h2, 0:w2].astype(np.float32)
            rcy = (0.40 * H if tall else 0.50 * H) / 2
            self.ang = (np.degrees(np.arctan2(yy - rcy, xx - w2 / 2)) + 360) % 360
            dist = np.sqrt((xx - w2 / 2) ** 2 + (yy - rcy) ** 2) * 2 / u
            self.rfade = np.clip(1 - (dist - 11) / (88 - 11), 0, 1) * (dist > 0)
            self.rays = ray
            sp = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            spot_r = 0.42 * reach
            ImageDraw.Draw(sp).ellipse([W / 2 - spot_r, cy - spot_r, W / 2 + spot_r, cy + spot_r], fill=glow_c)
            over = sp.filter(ImageFilter.GaussianBlur(spot_r * 0.45))
            over.alpha_composite(confetti_layer(W, H))
            over.alpha_composite(vignette(W, H))
            self.over = over
        elif look == "sea":
            cy = 0.38 * H
            reach = math.hypot(W / 2, max(cy, H - cy))
            base = Image.fromarray(_grad_radial(W, H, W / 2, cy, [(0, _hex("46dccd")), (0.56, _hex("0e9aa7")), (1, _hex("05606e"))], reach).astype(np.uint8)).convert("RGBA")
            # dot grid, faded towards the edges
            step = 3.6 * u if tall else 2.0 * u
            dots = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            dd = ImageDraw.Draw(dots)
            rr = (0.32 if tall else 0.18) * u
            for yy_ in np.arange(step / 2, H, step):
                for xx_ in np.arange(step / 2, W, step):
                    k = math.hypot((xx_ - W / 2) / (W / 2), (yy_ - 0.45 * H) / (H / 2))
                    a = int(46 * clamp01((0.75 - k) / 0.55))
                    if a > 2:
                        dd.ellipse([xx_ - rr, yy_ - rr, xx_ + rr, yy_ + rr], fill=(255, 255, 255, a))
            base.alpha_composite(dots)
            self.base = base
            self.gsize = int(0.95 * W) if tall else int(0.52 * W)
            self.gpos = (W + 0.38 * W - self.gsize, H + 0.12 * H - self.gsize) if tall else (W + 0.14 * W - self.gsize, H + 0.30 * H - self.gsize)
            # two rolling wave bands at the bottom (a strip twice as wide, slid sideways)
            wh = int(0.16 * H)
            wv = Image.new("RGBA", (W * 2, wh), (0, 0, 0, 0))
            wd = ImageDraw.Draw(wv)
            for amp, yb, alpha, per in [(0.25, 0.40, 38, W / 8), (0.2, 0.65, 28, W / 6.25)]:
                pts = [(x, wh * yb + math.sin(x / per * 2 * math.pi) * wh * amp * 0.5) for x in np.arange(0, W * 2 + 2, 4)]
                wd.polygon(pts + [(W * 2, wh), (0, wh)], fill=(255, 255, 255, alpha))
            self.waves = wv
            sp = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            spot_r = 0.42 * reach
            ImageDraw.Draw(sp).ellipse([W / 2 - spot_r, cy - spot_r, W / 2 + spot_r, cy + spot_r], fill=(255, 255, 255, 61))
            over = sp.filter(ImageFilter.GaussianBlur(spot_r * 0.45))
            over.alpha_composite(vignette(W, H))
            self.over = over
        else:  # neon
            arr = _grad_linear(W, H, [(0, _hex("07041a")), (0.55, _hex("170a3f")), (1, _hex("3b0d5e"))])
            base = Image.fromarray(arr.astype(np.uint8)).convert("RGBA")
            m = 1.0 if tall else 0.56
            st = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            sd = ImageDraw.Draw(st)
            rng = random.Random(4)
            for _ in range(int(70 * W * H / (1080 * 1920))):
                x, y, r = rng.uniform(0, W), rng.uniform(0, H * 0.6), rng.uniform(0.15, 0.3) * m * u
                sd.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, rng.randint(70, 160)))
            base.alpha_composite(st)
            # striped synthwave sun (yellow → orange → pink), half sunk behind the floor
            sr = 64 * m * u / 2
            scx, scy = W / 2, 0.66 * H - 0.12 * 64 * m * u
            sz = int(sr * 2)
            ys = np.linspace(0, 1, sz)[:, None]
            col = np.where(ys < 0.45, np.array([255, 225, 77]) * (1 - ys / 0.45) + np.array([255, 122, 61]) * (ys / 0.45),
                           np.array([255, 122, 61]) * (1 - (ys - 0.45) / 0.3).clip(0, 1) + np.array([255, 61, 203]) * ((ys - 0.45) / 0.3).clip(0, 1))
            sun = Image.fromarray(np.repeat(col[:, None, :], sz, axis=1).reshape(sz, sz, 3).astype(np.uint8)).convert("RGBA")
            mask = Image.new("L", (sz, sz), 0)
            ImageDraw.Draw(mask).ellipse([0, 0, sz - 1, sz - 1], fill=128)
            md = ImageDraw.Draw(mask)
            for a, b in [(0.52, 0.56), (0.63, 0.67), (0.73, 0.78), (0.83, 1.0)]:
                md.rectangle([0, int(a * sz), sz, int(b * sz)], fill=0)
            sun.putalpha(mask)
            gl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            gl.alpha_composite(sun, (int(scx - sr), int(scy - sr)))
            base.alpha_composite(gl.filter(ImageFilter.GaussianBlur(4 * m * u)))
            base.alpha_composite(gl)
            self.base = base
            # the floor: vertical pink lines (fixed), cyan lines running towards the viewer
            fy = int(0.66 * H)
            fh = H - fy
            floor = np.zeros((fh, W, 3), np.float32) + np.array(_hex("1a0838"), np.float32)
            yy, xx = np.mgrid[0:fh, 0:W].astype(np.float32)
            depth = (yy + fh * 0.18) / (fh * 1.18)                  # 0.15 at the horizon → 1 at the bottom
            spacing = 9 * u
            xv = (xx - W / 2) / depth
            dpx = np.abs(((xv + spacing / 2) % spacing) - spacing / 2) * depth   # distance to the nearest line, in pixels
            vline = np.clip(1.0 - (dpx - (0.18 * u * depth + 0.3)), 0, 1)          # smooth edges (no jaggies)
            floor = floor * (1 - vline[..., None] * 0.6) + np.array([255, 61, 203], np.float32) * vline[..., None] * 0.6
            self.floor = floor
            self.fdepth = depth[:, 0]
            self.fy = fy
            self.over = vignette(W, H)
        # a whisper of noise so the soft gradients don't band into steps after compression
        a = np.asarray(self.base).astype(np.float32)
        a[..., :3] += np.random.default_rng(7).uniform(-1.6, 1.6, a[..., :3].shape)
        self.base = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGBA")
        self.base_rgb = None

    def frame(self, tt):
        """The background at time tt (RGBA, a fresh image)."""
        W, H = self.W, self.H
        u = W / 100
        img = self.base.copy()
        if self.look == "sky":
            for cl, x, y, ph in self.clouds:
                dx = math.sin((tt + ph) / 14 * math.pi) * 5 * u
                img.alpha_composite(cl, (int(x + dx), int(y)))
            img.alpha_composite(self.hills)
        elif self.rays is not None:
            th = (self.ang + tt * 7.2) % 15.0
            dd = np.where(th < 6, np.minimum(th, 6 - th), -np.minimum(th - 6, 15 - th))
            a = np.clip(dd * 1.5 + 0.5, 0, 1) * self.rfade * (self.rays[3] / 255.0)
            mask = Image.fromarray((a * 255).astype(np.uint8)).resize((W, H), Image.BILINEAR)
            img.paste(Image.new("RGBA", (W, H), self.rays[:3] + (255,)), (0, 0), mask)
        elif self.look == "sea":
            g = globe_lines(self.gsize * 2, tt * 4.0, (255, 201, 60), 72, max(4, int(self.gsize * 0.014))).resize((self.gsize, self.gsize), Image.LANCZOS)
            img.alpha_composite(g, (int(self.gpos[0]), int(self.gpos[1])))
            off = int((tt / 7.0 % 1.0) * W)
            img.alpha_composite(self.waves.crop((off, 0, off + W, self.waves.height)), (0, H - self.waves.height))
        elif self.look == "neon":
            # cyan lines run towards the viewer (one spacing every 1.2 s)
            ph = (tt / 1.2) % 1.0
            z = 1.0 / self.fdepth
            k = ((z * 2.2 - ph) % 1.0)
            if not hasattr(self, "dk"):
                self.dk = np.abs(np.gradient(1.0 / self.fdepth * 2.2))  # k per pixel row
            dpx = np.minimum(k, 1 - k) / np.maximum(self.dk, 1e-6)            # rows to the nearest line
            hl = np.clip(1.0 - (dpx - np.maximum(0.6, 0.18 * u * self.fdepth)), 0, 1).astype(np.float32) * 0.55
            fl = self.floor * (1 - hl[:, None, None]) + np.array([0, 240, 255], np.float32) * hl[:, None, None]
            floor = Image.fromarray(np.clip(fl, 0, 255).astype(np.uint8)).convert("RGBA")
            img.alpha_composite(floor, (0, self.fy))
            d = ImageDraw.Draw(img)
            d.line([0, self.fy, W, self.fy], fill=(255, 61, 203, 200), width=max(2, int(0.4 * u)))
        if self.over is not None:
            img.alpha_composite(self.over)
        return img


# ============================== the level coin + route + stamp ==============================
def coin_sprites(bs):
    """The level coin (spec section 4) at size bs: (burst sprite, coin sprite). Drawn once."""
    key = ("coin", int(bs))
    c = S.setdefault("SPR", {})
    if key in c:
        return c[key]
    hi, ink = S["HI"], S["INK"]
    k = 4  # supersample
    B = int(bs * k)
    # burst behind the coin: white rays, masked towards the edge
    bsz = int(B * 1.64)
    burst = Image.new("RGBA", (bsz, bsz), (0, 0, 0, 0))
    bd = ImageDraw.Draw(burst)
    cx = bsz / 2
    for i in range(0, 360, 22):
        a0, a1 = math.radians(i), math.radians(i + 9)
        bd.polygon([(cx, cx), (cx + bsz * math.cos(a0), cx + bsz * math.sin(a0)), (cx + bsz * math.cos(a1), cx + bsz * math.sin(a1))], fill=(255, 255, 255, 168))
    yy, xx = np.mgrid[0:bsz, 0:bsz].astype(np.float32)
    r = np.sqrt((xx - cx) ** 2 + (yy - cx) ** 2) / (bsz / 2)
    m = np.clip(1 - (r - 0.38) / 0.32, 0, 1)
    a = np.asarray(burst.getchannel("A"), np.float32) * m
    burst.putalpha(Image.fromarray(a.astype(np.uint8)))
    burst = burst.resize((bsz // k, bsz // k), Image.LANCZOS)
    # the coin
    pad = int(B * 0.2)
    sz = B + 2 * pad
    coin = Image.new("RGBA", (sz, sz + int(B * 0.2)), (0, 0, 0, 0))
    cd = ImageDraw.Draw(coin)
    o = pad
    cd.ellipse([o, o + B * 0.07, o + B, o + B + B * 0.07], fill=(0, 0, 0, 80))                       # drop shadow
    cd.ellipse([o - B * 0.04, o - B * 0.04, o + B * 1.04, o + B * 1.04], fill=ink)                    # ink outline
    cd.ellipse([o, o, o + B, o + B], fill=WHITE)                                                       # white rim
    yy, xx = np.mgrid[0:B, 0:B].astype(np.float32)
    d = np.sqrt((xx - B * 0.34) ** 2 + (yy - B * 0.28) ** 2) / B
    c0, c1 = np.array([255, 247, 176], np.float32), np.array(hi, np.float32)
    c2 = c1 * 0.55 + np.array([160, 90, 0], np.float32) * 0.45
    col = np.where((d < 0.48)[..., None], c0 + (c1 - c0) * (d / 0.48)[..., None], c1 + (c2 - c1) * np.clip((d - 0.48) / 0.5, 0, 1)[..., None])
    face = Image.fromarray(col.astype(np.uint8)).convert("RGBA")
    fm = Image.new("L", (B, B), 0)
    rim = B * 0.06
    ImageDraw.Draw(fm).ellipse([rim, rim, B - rim, B - rim], fill=255)
    coin.paste(face, (o, o), fm)
    coin = coin.resize((coin.width // k, coin.height // k), Image.LANCZOS)
    c[key] = (burst, coin, pad // k)
    return c[key]


def draw_coin(img, tt):
    if not S.get("SERIES"):
        return
    u = U()
    bs = (16 if S["TALL"] else 8.6) * u
    burst, coin, pad = coin_sprites(bs)
    bob = math.sin(tt / 3 * 2 * math.pi)
    cx = bs * 0.22 + bs / 2
    cy = bs * 0.22 + bs / 2 + bob * bs * 0.04
    rot = math.sin(tt / 3 * 2 * math.pi) * 5
    b = burst.rotate(-(tt / 9 * 360) % 360, resample=Image.BILINEAR)
    img.alpha_composite(b, (int(cx - b.width / 2), int(cy - b.height / 2)))
    cc = coin.copy()
    # number (white, ink outline) + the shine sweeping across every 3.2 s
    num = text_sprite([(str(S["SERIES"]["level"]), WHITE)], bs * 0.56, bs * 0.05, "t", shadow=False)
    face_c = (pad + bs / 2, pad + bs / 2)
    cc.alpha_composite(num, (int(face_c[0] - num.width / 2), int(face_c[1] - num.height / 2 - bs * 0.05)))
    ph = (tt % 3.2) / 3.2
    if 0.55 < ph < 0.8:
        k = (ph - 0.55) / 0.25
        sh = Image.new("RGBA", cc.size, (0, 0, 0, 0))
        x = pad + (-0.3 + 1.6 * k) * bs
        ImageDraw.Draw(sh).polygon([(x, pad), (x + bs * 0.14, pad), (x - bs * 0.16, pad + bs), (x - bs * 0.3, pad + bs)], fill=(255, 255, 255, 120))
        m = Image.new("L", cc.size, 0)
        ImageDraw.Draw(m).ellipse([pad + bs * 0.06, pad + bs * 0.06, pad + bs * 0.94, pad + bs * 0.94], fill=255)
        sh.putalpha(Image.fromarray(np.minimum(np.asarray(sh.getchannel("A")), np.asarray(m))))
        cc.alpha_composite(sh)
    # "LEVEL" ribbon under it
    rib = S["SPR"].get(("ribbon", int(bs)))
    if rib is None:
        f = gf("t", bs * 0.17)
        tw = f.getlength("LEVEL")
        rw, rh = tw + bs * 0.28, bs * 0.17 + bs * 0.1
        rib = Image.new("RGBA", (int(rw + 6), int(rh + 6)), (0, 0, 0, 0))
        rd = ImageDraw.Draw(rib)
        rd.rounded_rectangle([1, 1, rw + 4, rh + 4], int(rh / 2), fill=WHITE)
        rd.rounded_rectangle([3, 3, rw + 2, rh + 2], int(rh / 2), fill=S["INK"])
        rd.text((rib.width / 2, rib.height / 2), "LEVEL", font=f, anchor="mm", fill=WHITE)
        S["SPR"][("ribbon", int(bs))] = rib
    cc.alpha_composite(rib, (int(face_c[0] - rib.width / 2), int(pad + bs * 1.16 - rib.height / 2)))
    if rot:
        cc = cc.rotate(-rot, resample=Image.BILINEAR, center=face_c)
    img.alpha_composite(cc, (int(cx - face_c[0]), int(cy - face_c[1])))


def hud_parts(seg):
    """What the top-left badge says: FLAG FLASH, plus the round while one is on."""
    r = seg.get("r")
    if r is None:
        return (("FLAG FLASH", S["HI"]),)
    rd = S["ROUNDS"][r]
    n = len(S["ROUNDS"])
    return (("FLAG FLASH", S["HI"]), (" · ", WHITE), ("WARM-UP" if rd.get("warmup") else f"ROUND {r + 1}/{n}", WHITE))


def hud_base(parts):
    """The badge body (dark glass + text), its border ring mask and each border pixel's position around it."""
    key = ("hud", parts, S.get("FONT"))
    c = S.setdefault("SPR", {})
    if key in c:
        return c[key]
    u = U()
    tall = S["TALL"]
    size = (4.0 if tall else 1.7) * u
    f = gf("t", size)
    tw = sum(f.getlength(t) for t, _ in parts)
    bw = (0.7 if tall else 0.3) * u
    px, py = size * 0.95, size * 0.5
    w, h = tw + 2 * px + 2 * bw, size * 1.05 + 2 * py + 2 * bw

    def body(im, d, k):
        d.rounded_rectangle([0, 0, w * k - 1, h * k - 1], int(h * k / 2), fill=S["INK"] + (225,))
        x = (bw + px) * k
        for t, col in parts:
            d.text((x, h / 2 * k), t, font=gf("t", size * k), anchor="lm", fill=col)
            x += gf("t", size * k).getlength(t)

    def ring(im, d, k):
        d.rounded_rectangle([0, 0, w * k - 1, h * k - 1], int(h * k / 2), fill=(255, 255, 255, 255))
        d.rounded_rectangle([bw * k, bw * k, (w - bw) * k - 1, (h - bw) * k - 1], int((h - 2 * bw) * k / 2), fill=(0, 0, 0, 0))

    b = ss_sprite(w, h, body)
    m = np.asarray(ss_sprite(w, h, ring).getchannel("A"), np.float32) / 255
    yy, xx = np.mgrid[0:b.height, 0:b.width].astype(np.float32)
    ang = (np.arctan2((yy - b.height / 2) / b.height, (xx - b.width / 2) / b.width) / (2 * np.pi)) % 1.0
    c[key] = (b, m, ang)
    return c[key]


def draw_hud(img, seg, tt):
    """Rahul, 29 Nov: no level coin; "FLAG FLASH · ROUND n" top left, its border lit by two running lights."""
    if seg["kind"] == "title":
        return
    u = U()
    b, m, ang = hud_base(hud_parts(seg))
    p = (tt / 2.6) % 1.0
    d1 = np.abs(((ang - p) + 0.5) % 1.0 - 0.5)
    d2 = np.abs(((ang - p - 0.5) + 0.5) % 1.0 - 0.5)
    glow = np.exp(-(d1 / 0.07) ** 2) + np.exp(-(d2 / 0.07) ** 2)
    hi = np.array(S["HI"], np.float32)
    col = hi[None, None, :] * (1 - glow[..., None] * 0.6) + 255 * glow[..., None] * 0.6
    a = m * (0.35 + 0.65 * np.clip(glow, 0, 1))
    lay = np.dstack([col, a[..., None] * 255]).astype(np.uint8)
    ring = Image.fromarray(lay, "RGBA")
    out = b.copy()
    out.alpha_composite(ring)
    soft = ring.filter(ImageFilter.GaussianBlur(max(1.0, 0.5 * u if S["TALL"] else 0.25 * u)))
    x0 = box()[0] if S["TALL"] else 2.2 * u
    y0 = (4.5 if S["TALL"] else 2.2) * u
    img.alpha_composite(soft, (int(x0), int(y0)))
    img.alpha_composite(out, (int(x0), int(y0)))


def route_sprite(stage, width, p=1.0, cur=1.0):
    """Five stops for the five stages. p: how far the gold line has run from stop 1 to this stage (0-1);
    cur: the current stop's pop (0-1). Room is left for the biggest stop and its glow (29 Nov: the
    highlighted 5 was cut off at the top and the right)."""
    p, cur = round(clamp01(p) * 40) / 40, round(clamp01(cur) * 20) / 20
    key = ("route", stage, int(width), p, cur)
    c = S.setdefault("SPR", {})
    if key in c:
        return c[key]
    u = U()
    tall = S["TALL"]
    r = (6 if tall else 3) * u / 2
    bw = (0.6 if tall else 0.3) * u
    g = (0.9 if tall else 0.45) * u
    rmax = r * 1.5 + g
    h = 2 * rmax + 6

    def fn(im, d, k):
        xs = [(rmax + 3 + i * (width - 2 * rmax - 6) / 4) * k for i in range(5)]
        cy = h / 2 * k
        lw = max(2, int((0.7 if tall else 0.35) * u * k))
        dash = (1.5 if tall else 0.8) * u * k
        for a, b in zip(xs, xs[1:]):
            x = a + r * 1.3 * k
            while x < b - r * 1.3 * k:
                d.rounded_rectangle([x, cy - lw / 2, min(x + dash, b - r * 1.3 * k), cy + lw / 2], int(lw / 2), fill=(255, 255, 255, 120))
                x += dash * 2
        reach = xs[0] + (xs[stage - 1] - xs[0]) * ease(p)
        if stage > 1 and p > 0:
            gl = lw * 1.7
            d.rounded_rectangle([xs[0], cy - gl / 2 - lw * 0.6, reach, cy + gl / 2 + lw * 0.6], int(gl), fill=S["HI"] + (70,))
            d.rounded_rectangle([xs[0], cy - gl / 2, reach, cy + gl / 2], int(gl / 2), fill=S["HI"])
        for i, x in enumerate(xs):
            s_ = i + 1
            reached = x <= reach + 1 or s_ == 1 and p > 0
            if s_ == stage and (p >= 1 or stage == 1):
                ck = pop(cur) if cur < 1 else 1.0
                rr = r * (1 + 0.35 * ck) * k
                gg = g * k * ck
                d.ellipse([x - rr - gg, cy - rr - gg, x + rr + gg, cy + rr + gg], fill=(255, 255, 255, 85))
                fill, tc, fs = S["HI"], S["INK"], 1 + 0.35 * ck
            elif s_ < stage and reached:
                rr, fill, tc, fs = r * k, WHITE, S["INK"], 1
            else:
                rr, fill, tc, fs = r * k, (255, 255, 255, 64), WHITE, 1
            d.ellipse([x - rr, cy - rr, x + rr, cy + rr], fill=WHITE)
            d.ellipse([x - rr + bw * k, cy - rr + bw * k, x + rr - bw * k, cy + rr - bw * k], fill=fill)
            d.text((x, cy), str(s_), font=gf("t", (3 if tall else 1.5) * u * k * fs), anchor="mm", fill=tc)
    c[key] = ss_sprite(width, h, fn)
    return c[key]


def stamp_sprite(size):
    """The passport stamp, design A gold (spec section 6), unrotated, on a size x size sprite."""
    key = ("stamp", int(size))
    c = S.setdefault("SPR", {})
    if key in c:
        return c[key]
    k = size / 200.0
    q = 3  # supersample
    Z = int(size * q)
    s = Z / 200.0
    img = Image.new("RGBA", (Z, Z), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    C = Z / 2
    circ = lambda r: [C - r * s, C - r * s, C + r * s, C + r * s]
    red, cream = (226, 58, 58), (255, 244, 216)
    d.ellipse(circ(96), fill=red)
    # gold rim (r 91, width 4)
    gold = _gold_disc(Z)
    rim = Image.new("L", (Z, Z), 0)
    rd = ImageDraw.Draw(rim)
    rd.ellipse(circ(93), fill=255)
    rd.ellipse(circ(89), fill=0)
    img.paste(gold, (0, 0), rim)
    d.ellipse(circ(88.5), fill=cream)
    # dashed red line r 84.5
    rr = 84.5 * s
    n = 90
    for i in range(n):
        a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 0.5) / n
        d.arc(circ(84.5), math.degrees(a0), math.degrees(a1), fill=red, width=max(1, int(1.6 * s)))
    # ring text around the band (r 76), stars drawn as shapes
    ser = S["SERIES"]
    text = f"FLAG FLASH * {ser.get('continent', 'WORLD')} * {STAGE_NAMES.get(ser.get('stage', 5), '').upper()} * "
    f = gfont(S.get("FONT", "po"), "t", 14 * s)
    total = sum(f.getlength(ch) if ch != "*" else 14 * s for ch in text)
    circumference = 2 * math.pi * 76 * s
    spacing = (circumference - total) / len(text)
    ang = -90.0
    for ch in text:
        w = (f.getlength(ch) if ch != "*" else 14 * s) + spacing
        da = w / circumference * 360
        mid = math.radians(ang + da / 2)
        x, y = C + 76 * s * math.cos(mid), C + 76 * s * math.sin(mid)
        if ch == "*":
            d.polygon(star_points(x, y, 6 * s, 0.45, 5, ang + da / 2), fill=red)
        elif ch != " ":
            g = Image.new("RGBA", (int(20 * s), int(20 * s)), (0, 0, 0, 0))
            ImageDraw.Draw(g).text((g.width / 2, g.height / 2), ch, font=f, anchor="mm", fill=red)
            g = g.rotate(-(ang + da / 2 + 90), resample=Image.BICUBIC)
            img.alpha_composite(g, (int(x - g.width / 2), int(y - g.height / 2)))
        ang += da
    # centre: red edge, shining gold disc, light inner line
    d.ellipse(circ(64.5), fill=red)
    disc = Image.new("L", (Z, Z), 0)
    ImageDraw.Draw(disc).ellipse(circ(62), fill=255)
    img.paste(gold, (0, 0), disc)
    d.ellipse(circ(62), outline=(154, 98, 0), width=max(1, int(2 * s)))
    d.ellipse(circ(55), outline=(255, 243, 176, 200), width=max(1, int(1.4 * s)))
    # the continent, dark gold at 28 %
    cont = ser.get("continent", "")
    p = GEO_DIR / f"continent_{cont.lower().replace(' ', '_')}.png"
    if p.is_file():
        sil = Image.open(p).convert("RGBA")
        fit = min(84 * s / sil.width, 78 * s / sil.height)
        sil = sil.resize((max(1, int(sil.width * fit)), max(1, int(sil.height * fit))), Image.LANCZOS)
        tint = Image.new("RGBA", sil.size, (138, 88, 0, 0))
        tint.putalpha(sil.getchannel("A").point(lambda v: int(v * 0.28)))
        img.alpha_composite(tint, (int(C - sil.width / 2), int(C - sil.height / 2 - 2 * s)))
    # LEVEL + number
    fl = gfont(S.get("FONT", "po"), "t", 18 * s)
    lx = C
    word = "LEVEL"
    tw = sum(fl.getlength(ch) for ch in word) + 2 * s * (len(word) - 1)
    x = lx - tw / 2
    for ch in word:
        d.text((x, 80 * s), ch, font=fl, anchor="ls", fill=(90, 58, 0))
        x += fl.getlength(ch) + 2 * s
    fn = gfont(S.get("FONT", "po"), "t", 52 * s)
    d.text((C, 128 * s), str(ser.get("level", "")), font=fn, anchor="ms", fill=WHITE, stroke_width=int(3.2 * s), stroke_fill=(122, 74, 0))
    # CLEARED ribbon, tilted -6°
    rb = Image.new("RGBA", (Z, Z), (0, 0, 0, 0))
    rbd = ImageDraw.Draw(rb)
    pts = [(38, 136), (162, 136), (154, 147), (162, 158), (38, 158), (46, 147)]
    pts = [(x_ * s, y_ * s) for x_, y_ in pts]
    rbd.polygon(pts, fill=(22, 163, 74), outline=WHITE, width=max(1, int(2.5 * s)))
    fc = gfont(S.get("FONT", "po"), "t", 15 * s)
    word = "CLEARED"
    tw = sum(fc.getlength(ch) for ch in word) + 3 * s * (len(word) - 1)
    x = C - tw / 2
    for ch in word:
        rbd.text((x, 152.5 * s), ch, font=fc, anchor="ls", fill=WHITE)
        x += fc.getlength(ch) + 3 * s
    rb = rb.rotate(6, resample=Image.BICUBIC, center=(C, 146 * s))
    img.alpha_composite(rb)
    img = img.resize((int(size), int(size)), Image.LANCZOS)
    c[key] = img
    return img


def _gold_disc(Z):
    """The metallic gold gradient (#fff7c4 → #ffd54a → #d89a00 → #ffe27a → #b37400, top-left to bottom-right)."""
    key = ("gold", Z)
    c = S.setdefault("SPR", {})
    if key not in c:
        t = np.linspace(0, 1, Z)
        k = (t[:, None] + t[None, :]) / 2
        stops = [(0, (255, 247, 196)), (0.22, (255, 213, 74)), (0.48, (216, 154, 0)), (0.7, (255, 226, 122)), (1, (179, 116, 0))]
        out = np.zeros((Z, Z, 3), np.float32)
        for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
            m = ((k >= p0) & (k <= p1))[..., None]
            kk = np.clip((k - p0) / (p1 - p0), 0, 1)[..., None]
            out = np.where(m, np.array(c0) * (1 - kk) + np.array(c1) * kk, out)
        c[key] = Image.fromarray(out.astype(np.uint8)).convert("RGBA")
    return c[key]


# ============================== layout (spec sections 1 and 5) ==============================
def ss_sprite(w, h, fn, k=3):
    """Draw a sprite at k x its size and scale it down, so every edge is smooth (Rahul: designs must look HD)."""
    w, h = max(1, int(round(w))), max(1, int(round(h)))
    big = Image.new("RGBA", (w * k, h * k), (0, 0, 0, 0))
    fn(big, ImageDraw.Draw(big), k)
    return big.resize((w, h), Image.LANCZOS)


def head_pos():
    """Where a screen's heading goes: (centre x, y, max width). On a Short it sits below the level coin."""
    W, u = S["W"], U()
    if S["TALL"]:
        return W / 2, 27 * u, 70 * u
    return W / 2, 6 * u, 72 * u


# the three how-to-play cards, each its own colour (29 Nov): teal, pink, orange (top → bottom of the gradient)
CARD_COLOURS = [((38, 214, 214), (12, 128, 196)), ((255, 104, 170), (196, 36, 118)), ((255, 182, 64), (234, 92, 24))]
HOWTO_DIR = FLAGS_DIR / "howto"       # Rahul's animated stickers (.gif .webp .png), tried in order per card
HOWTO_NAMES = [["focus on flags", "eye"], ["flag selection", "magnifier"], ["stopwatch"]]   # last name = fallback icon


def card_geom(cw, ch):
    u = U()
    tall = S["TALL"]
    ir = (5 if tall else 4.6) * u   # YouTube disc bigger for Rahul's gif stickers (29 Nov)
    # YouTube: the sticker and the text sit as one block in the middle of the card
    icx, icy = ((3.4 * u + ir), ch / 2) if tall else (cw / 2, ch / 2 - (2 * ir + 1.4 * u + 2.6 * u) / 2 + ir)
    return ir, icx, icy


def card_sprite(i, lab, cw, ch):
    """A rule card: a glossy gradient in its own colour, a white rim, a white disc for the sticker."""
    key = ("card2", i, lab, int(cw))
    c = S.setdefault("SPR", {})
    if key in c:
        return c[key]
    u = U()
    tall = S["TALL"]
    ir, icx, icy = card_geom(cw, ch)
    rad = (3 if tall else 1.6) * u
    top, bot = CARD_COLOURS[i % 3]
    k = 3
    Wk, Hk = int(cw * k), int(ch * k)
    t = np.linspace(0, 1, Hk, dtype=np.float32)[:, None, None]
    grad = (np.array(top, np.float32) * (1 - t) + np.array(bot, np.float32) * t) * np.ones((1, Wk, 1), np.float32)
    big = Image.fromarray(np.dstack([grad, np.full((Hk, Wk, 1), 255, np.float32)]).astype(np.uint8), "RGBA")
    mask = Image.new("L", (Wk, Hk), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, Wk - 1, Hk - 1], int(rad * k), fill=255)
    big.putalpha(mask)
    d = ImageDraw.Draw(big)
    gloss = Image.new("RGBA", big.size, (0, 0, 0, 0))
    ImageDraw.Draw(gloss).rounded_rectangle([int(0.5 * u * k), int(0.4 * u * k), Wk - int(0.5 * u * k), int(Hk * (0.3 if tall else 0.38))], int(rad * k * 0.8), fill=(255, 255, 255, 40))
    big.alpha_composite(gloss)
    d.rounded_rectangle([0, 0, Wk - 1, Hk - 1], int(rad * k), outline=(255, 255, 255, 210), width=max(2, int((0.35 if tall else 0.18) * u * k)))
    d.ellipse([(icx - ir) * k, (icy - ir + 0.5 * u) * k, (icx + ir) * k, (icy + ir + 0.5 * u) * k], fill=(0, 0, 0, 60))
    d.ellipse([(icx - ir) * k, (icy - ir) * k, (icx + ir) * k, (icy + ir) * k], fill=WHITE)
    spr = big.resize((int(cw), int(ch)), Image.LANCZOS)
    if tall:
        tx = text_sprite([(lab, WHITE)], 4.6 * u, 0.45 * u, "s", cw - (icx + ir + 4 * u))
        spr.alpha_composite(tx, (int(icx + ir + 3 * u), int(ch / 2 - tx.height / 2)))
    else:
        tx = text_sprite([(lab, WHITE)], 2.1 * u, 0.22 * u, "s", cw - 2 * u)
        spr.alpha_composite(tx, (int(cw / 2 - tx.width / 2), int(icy + ir + 1.4 * u)))
    c[key] = spr
    return spr


def howto_sticker(i, size, tt):
    """Rahul's animated sticker for card i (flags/howto/<name>.gif|.webp|.png, looping), else the plain icon."""
    names = HOWTO_NAMES[i % 3]
    name = names[-1]
    key = ("howto", i % 3, int(size))
    c = S.setdefault("SPR", {})
    if key not in c:
        frames = []
        files = [HOWTO_DIR / f"{n}{ext}" for n in names for ext in (".gif", ".webp", ".png", ".apng")]
        p = next((f for f in files if f.is_file()), None)
        if p:
            try:
                from PIL import ImageSequence
                im = Image.open(p)
                raw, t0 = [], 0.0
                for fr in ImageSequence.Iterator(im):
                    raw.append((t0, fr.convert("RGBA")))
                    t0 += max(0.02, (fr.info.get("duration") or 100) / 1000)
                # crop every frame to the union of their content, so the sticker fills the disc and doesn't jump
                boxes = [b for b in (f.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox() for _, f in raw) if b]
                if boxes:
                    bb = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))
                    side = max(bb[2] - bb[0], bb[3] - bb[1])
                    cx, cy = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2
                    sq = (int(cx - side / 2), int(cy - side / 2), int(cx - side / 2) + side, int(cy - side / 2) + side)
                    raw = [(a, f.crop(sq)) for a, f in raw]
                for a, f in raw:
                    frames.append((a, f.resize((int(size), int(size)), Image.LANCZOS)))
                frames.append((t0, None))
            except Exception as e:
                print(f"[howto sticker] {p.name}: {e}", flush=True)
                frames = []
        c[key] = frames
    frames = c[key]
    if len(frames) > 1:
        loop = frames[-1][0]
        t = tt % loop
        cur = frames[0][1]
        for a, f in frames[:-1]:
            if a <= t:
                cur = f
        return cur
    return icon(name, int(size))


def draw_card(img, i, lab, cw, ch, ccx, ccy, tt, k, born):
    """One rule card: slides up and pops in, then floats gently; a shine sweeps across it now and then."""
    u = U()
    spr = card_sprite(i, lab, cw, ch).copy()
    since = tt - born
    ph = ((since - 0.6 - i * 0.5) % 3.2) / 3.2 if since > 0.6 else -1
    if 0 <= ph < 0.3:
        g = ph / 0.3
        sh = Image.new("RGBA", spr.size, (0, 0, 0, 0))
        x = (-0.3 + 1.6 * g) * spr.width
        wb = 0.12 * spr.width
        ImageDraw.Draw(sh).polygon([(x, 0), (x + wb, 0), (x + wb - 0.5 * spr.height, spr.height), (x - 0.5 * spr.height, spr.height)], fill=(255, 255, 255, 90))
        sh.putalpha(Image.fromarray(np.minimum(np.asarray(sh.getchannel("A")), np.asarray(spr.getchannel("A")))))
        spr.alpha_composite(sh)
    ir, icx, icy = card_geom(cw, ch)
    st = howto_sticker(i, ir * 1.45, since)
    if st is not None:
        animated = len(S["SPR"].get(("howto", i % 3, int(ir * 1.45)), [])) > 1   # Rahul's gifs move by themselves
        wig = math.sin(since * 2 * math.pi / 1.6 + i) * 6 if k >= 1 and not animated else 0
        st = st.rotate(wig, resample=Image.BICUBIC, expand=True) if wig else st
        spr.alpha_composite(st, (int(icx - st.width / 2), int(icy - st.height / 2)))
    bob = math.sin((tt + i * 0.8) * 2 * math.pi / 2.6) * 0.45 * u if k >= 1 else 0
    paste_c(img, spr, ccx, ccy + (1 - ease(k)) * 3 * u + bob, max(0.05, pop(k)) if k < 1 else 1.0, clamp01(k * 2))


def progress_sprite(n, k, frac, width):
    """One rounded segment per flag: done ones gold, the current one filling up as its time runs, the
    rest glass (29 Nov: the dots looked naive)."""
    frac = round(clamp01(frac) * 24) / 24
    key = ("prog", n, k, frac, int(width))
    c = S.setdefault("SPR", {})
    if key in c:
        return c[key]
    u = U()
    tall = S["TALL"]
    bh = (2.1 if tall else 1.1) * u
    gap = (1.0 if tall else 0.5) * u
    pad = 0.6 * u
    sw_ = (width - (n - 1) * gap) / n
    hi = S["HI"]
    light = tuple(min(255, int(v + (255 - v) * 0.45)) for v in hi)

    def fn(im, d, kk):
        for j in range(n):
            x0 = (pad + j * (sw_ + gap)) * kk
            x1 = x0 + sw_ * kk
            y0, y1 = pad * kk, (pad + bh) * kk
            rad = int(bh * kk / 2)
            d.rounded_rectangle([x0, y0, x1, y1], rad, fill=(255, 255, 255, 60), outline=(255, 255, 255, 110), width=max(1, int(0.12 * u * kk)))
            f = 1.0 if j < k else (frac if j == k else 0.0)
            if f > 0:
                xe = x0 + max(bh * kk, (x1 - x0) * f)
                if j == k:
                    d.rounded_rectangle([x0 - 0.3 * u * kk, y0 - 0.3 * u * kk, xe + 0.3 * u * kk, y1 + 0.3 * u * kk], rad + int(0.3 * u * kk), fill=hi + (70,))
                d.rounded_rectangle([x0, y0, xe, y1], rad, fill=hi)
                d.rounded_rectangle([x0 + rad * 0.5, y0 + (y1 - y0) * 0.18, xe - rad * 0.5, y0 + (y1 - y0) * 0.42], int(rad * 0.4), fill=light + (200,))
    c[key] = ss_sprite(width + 2 * pad, bh + 2 * pad, fn)
    return c[key]


def dots_sprite(n, k_on):
    key = ("dots", n, k_on)
    c = S.setdefault("SPR", {})
    if key in c:
        return c[key]
    u = U()
    tall = S["TALL"]
    dr = (1.3 if tall else 0.65) * u
    gap = (1.6 if tall else 0.9) * u
    halo = 0.5 * u
    w = n * 2 * dr + (n - 1) * gap + 2 * halo + 4
    h = 2 * dr + 2 * halo + 4

    def fn(im, d, k):
        for j in range(n):
            x = (2 + halo + dr + j * (2 * dr + gap)) * k
            y = h / 2 * k
            if j <= k_on:
                d.ellipse([x - (dr + halo) * k, y - (dr + halo) * k, x + (dr + halo) * k, y + (dr + halo) * k], fill=(255, 255, 255, 85))
                d.ellipse([x - dr * k, y - dr * k, x + dr * k, y + dr * k], fill=S["HI"])
            else:
                d.ellipse([x - dr * k, y - dr * k, x + dr * k, y + dr * k], fill=(255, 255, 255, 85))
    c[key] = ss_sprite(w, h, fn)
    return c[key]


def framed_flag(code, w, h):
    """The flag big and still (Rahul, 28 Nov: no waving, it made it hard to focus), in a white frame."""
    key = ("ff", code, int(w), int(h))
    c = S.setdefault("SPR", {})
    if key in c:
        return c[key]
    u = U()
    fl = flag_fit(code, int(w), int(h))
    bd = int((0.7 if S["TALL"] else 0.38) * u)
    k = 3
    fr = Image.new("RGBA", ((fl.width + 2 * bd) * k, (fl.height + 2 * bd) * k), (0, 0, 0, 0))
    ImageDraw.Draw(fr).rounded_rectangle([0, 0, fr.width - 1, fr.height - 1], int(0.8 * u * k), fill=WHITE)
    fr = fr.resize((fl.width + 2 * bd, fl.height + 2 * bd), Image.LANCZOS)
    fr.alpha_composite(fl, (bd, bd))
    if len(c) > 400:
        c.clear()
    c[key] = fr
    return fr


def badge_sprite(n, d):
    """A tile's number: a round dark badge with a white ring and a soft shadow, drawn smooth."""
    key = ("nb", n, int(d), S["INK"], S.get("FONT"))
    c = S.setdefault("SPR", {})
    if key in c:
        return c[key]

    def fn(im, dr, k):
        D = d * k
        p = 0.12 * d * k
        dr.ellipse([p, p + 0.08 * D, p + D, p + D + 0.08 * D], fill=(0, 0, 0, 110))
        dr.ellipse([p, p, p + D, p + D], fill=WHITE)
        r2 = D * 0.09
        dr.ellipse([p + r2, p + r2, p + D - r2, p + D - r2], fill=S["INK"])
        dr.text((p + D / 2, p + D / 2 + D * 0.03), str(n), font=gfont(S["FONT"], "t", D * (0.52 if n < 10 else 0.44)), anchor="mm", fill=WHITE)
    c[key] = ss_sprite(d * 1.24, d * 1.32, fn)
    return c[key]


def subscribe_sprite(size):
    """A red SUBSCRIBE button with a bell (the last screen)."""
    key = ("sub", int(size))
    c = S.setdefault("SPR", {})
    if key in c:
        return c[key]
    f = gf("t", size)
    tw = f.getlength("SUBSCRIBE")
    h = size * 2.0
    bell = size * 1.4
    w = tw + bell + size * 2.6
    sh = size * 0.22

    def fn(im, d, k):
        d.rounded_rectangle([0, sh * k, w * k, (h + sh) * k], int(h * k * 0.3), fill=(120, 10, 10))
        d.rounded_rectangle([0, 0, w * k, h * k], int(h * k * 0.3), fill=(230, 33, 23))
        d.rounded_rectangle([size * 0.25 * k, size * 0.18 * k, (w - size * 0.25) * k, h * 0.45 * k], int(h * k * 0.2), fill=(255, 255, 255, 40))
        # bell
        bx, by, bs = size * 1.0 * k + bell / 2 * k, h / 2 * k, bell * k
        d.pieslice([bx - bs * 0.42, by - bs * 0.48, bx + bs * 0.42, by + bs * 0.36], 180, 360, fill=WHITE)
        d.rectangle([bx - bs * 0.42, by - bs * 0.07, bx + bs * 0.42, by + bs * 0.22], fill=WHITE)
        d.polygon([(bx - bs * 0.55, by + bs * 0.3), (bx + bs * 0.55, by + bs * 0.3), (bx + bs * 0.42, by + bs * 0.18), (bx - bs * 0.42, by + bs * 0.18)], fill=WHITE)
        d.ellipse([bx - bs * 0.12, by + bs * 0.3, bx + bs * 0.12, by + bs * 0.5], fill=WHITE)
        d.text(((size * 1.0 + bell + size * 0.6) * k, h / 2 * k), "SUBSCRIBE", font=gf("t", size * k), anchor="lm", fill=WHITE)
    c[key] = ss_sprite(w + 2, h + sh + 2, fn)
    return c[key]


def box():
    """The content area. A Short keeps everything readable inside a centred column that stays clear of
    the like/comment buttons (right 15 %) and the caption area (bottom 20 %), so the frame looks balanced
    (Rahul, 28 Nov: the first version sat towards the top left)."""
    W, H, u = S["W"], S["H"], U()
    if S["TALL"]:
        return 15 * u, 5 * u, W - 15 * u, 140 * u
    return 5 * u, 3 * u, W - 5 * u, H - 3 * u


def round_opt(r):
    """A round's own sizes and times (a warm-up round has an earlier level's)."""
    rd = S["ROUNDS"][r]
    o = S["OPT"]
    return dict(show=len(rd["show"]), find=len(rd["find"]), grid=len(rd["grid"]),
                fs=float(rd.get("flagSeconds") or o["flag_seconds"]), ss=int(rd.get("searchSeconds") or o["search_seconds"]),
                warmup=rd.get("warmup"))


def fit_cells(n, zone, gap):
    """Grid centres + tile size for n flags filling zone (x, y, w, h). Only column counts that make a
    full rectangle are used when there is one (Rahul: 6 = 2x3, 12 = 3x4, 20 = 4x5, 30 = 5x6)."""
    x0, y0, w, h = zone
    full = [c for c in range(1, n + 1) if n % c == 0 and 1 < c < n] or list(range(1, n + 1))
    best = None
    for cols in full:
        rows = math.ceil(n / cols)
        tw = min((w - (cols - 1) * gap) / cols, ((h - (rows - 1) * gap) / rows) * 1.5)
        if best is None or tw > best[0]:
            best = (tw, cols, rows)
    tw, cols, rows = best
    th = tw / 1.5
    gw, gh = cols * tw + (cols - 1) * gap, rows * th + (rows - 1) * gap
    gx, gy = x0 + (w - gw) / 2, y0 + (h - gh) / 2
    cells = []
    for i in range(n):
        r, c = divmod(i, cols)
        in_row = min(cols, n - r * cols)
        ox = (cols - in_row) * (tw + gap) / 2
        cells.append((gx + ox + c * (tw + gap) + tw / 2, gy + r * (th + gap) + th / 2))
    return cells, int(tw), int(th)


def find_layout(n):
    """Find / reveal screen: heading on top, the grid as big as fits, the timer bar at the bottom."""
    key = ("findlay", n)
    if key in S:
        return S[key]
    W, H, u = S["W"], S["H"], U()
    x0, y0, x1, y1 = box()
    hx, hy, hw = head_pos()
    if S["TALL"]:
        tbar_y = y1 - 5 * u
        top = hy + 6 * u
        zone = (x0, top, x1 - x0, tbar_y - 8 * u - top)
        gap = 2.6 * u
    else:
        tbar_y = H - 2 * u - 3 * u
        top = hy + 4 * u
        zone = (10 * u, top, 80 * u, tbar_y - 3.4 * u - top)
        gap = 1.5 * u
    cells, tw, th = fit_cells(n, zone, gap)
    S[key] = dict(head=(hx, hy, hw), tbar_y=tbar_y, cells=cells, tw=tw, th=th)
    return S[key]


# ============================== timeline + audio ==============================
def series_keys(N, K, G_, FS, SS):
    """The kid's recording keys for the how-to-play lines at these sizes (see flags/RECORDING-LIST.md)."""
    r1 = "flags_rule1" if (N == 10 and FS <= 1) else f"flags_rule1_n{N}"
    r2 = "flags_rule2" if (K, G_) == (5, 30) and K != N else (f"flags_rule2_all{K}g{G_}" if K == N else f"flags_rule2_k{K}g{G_}")
    r3 = ["flags_rule3"] if SS == 30 else [f"flags_rule3_s{SS}", f"flags_rule3s{SS}"]
    return r1, r2, r3


def rule_lines(N, K, G_, FS, SS):
    find = (f"Then find both of them" if K == N == 2 else f"Then find all {words(K)} of them" if K == N
            else "Then find one of them" if K == 1 else f"Then find {words(K)} of them")
    first = "Ten flags will flash on your screen, really fast." if (N == 10 and FS <= 1) else f"{words(N).capitalize()} flags will flash on your screen!"
    return [first,
            f"{find}, hidden in a grid of {words(G_)} flags.",
            f"You have only {words(SS)} seconds."]


def short_rule(N, K, SS):
    """A Short's one spoken how-to-play line (Rahul, 28 Nov) and its recording key."""
    find = ("find both of them" if K == N == 2 else f"find all {words(K)} of them" if K == N
            else "find one of them" if K == 1 else f"find {words(K)} of them")
    return f"Remember {words(N)} flags, then {find} in {words(SS)} seconds!", f"flags_short_n{N}k{K}s{SS}"


def build_timeline(cfg, opt, rounds, voice, job, sounds, kid=None, fmt="shorts"):
    shorts = fmt != "youtube"
    ser = S.get("SERIES") or {}
    names = S["NAMES"]
    events, audio, voices = [], [], []
    add = lambda at, s: audio.append((at, s))

    def say(at, text, *keys):
        """The kid's recording of the first key that has one, else the narrator."""
        s = kid.line(*keys) if kid and keys else None
        if s is None:
            s = voice.say(text)
        voices.append((at, s))
        return len(s) / SR

    def play(at, clip):
        voices.append((at, clip))
        return len(clip) / SR

    tick, tick_hi = qv.tick(), qv.tick(True)
    whoosh = sounds.get("whoosh", 0.2, 2.0) if sounds else None
    whoosh = whoosh if whoosh is not None else qv.whoosh()
    sting = sounds.get("intro", 0.7, 6.0) if sounds else None
    applause = sounds.get("applause", 0.5, 4.0) if sounds else None
    applause = applause if applause is not None else qv.applause(3.0)
    chime, popsnd, thud = qv.chime(), qv.popsnd(), qv.impact()
    job.progress("voice", 0, len(rounds) + 2, "Recording the narration", force=True)

    # ---- 1 title: the kid's hook, then the level's name
    if sting is not None:
        add(0.0, sting)
    else:
        add(0.1, qv.riser(0.7))
        add(0.8, qv.impact())
    t = 0.6
    hook = kid.intro() if kid else None
    if hook is not None:
        t += play(t, hook) + 0.3
    if ser:
        # the stage's intro ("Stage Two, Jet Stream! Hold on tight…"): only once the kid has recorded it
        st_clip = kid.line(f"flags_stage{ser['stage']}") if kid else None
        if st_clip is not None:
            t += play(t, st_clip) + 0.3
        t += say(t, f"This is level {words(ser['level'])}, and it's called {ser['name']}!", f"flags_level{ser['level']}") + 0.3
    else:
        t += say(t, "Flag Flash!", "flags_title") + 0.3
    t = max(t, 3.0 if shorts else 5.0)
    events.append(dict(kind="title", start=0.0, end=t))

    # ---- 2 how to play: the three steps appear one by one (as the kid says them on YouTube)
    N, K, G_, FS, SS = opt["show"], opt["find"], opt["grid"], opt["flag_seconds"], opt["search_seconds"]
    h0 = t
    cues = []
    d = say(t, "Let's play a memory game!", "flags_intro")
    t += d + 0.25
    if shorts:
        # one quick card: the steps pop in while one short line says the whole rule
        for i in range(3):
            cues.append(t + i * 0.55)
            add(t + i * 0.55, popsnd)
        line, key = short_rule(N, K, SS)
        t += max(3 * 0.55 + 0.2, say(t, line, key) + 0.3)
    else:
        r1, r2, r3 = series_keys(N, K, G_, FS, SS)
        for i, (line, keys) in enumerate(zip(rule_lines(N, K, G_, FS, SS), [[r1], [r2], r3])):
            cues.append(t)
            add(t, popsnd)
            t += say(t, line, *keys) + 0.3
    t += say(t, "Let's see how many you can find!", "flags_rule4") + 0.5
    events.append(dict(kind="howto", start=h0, end=t, cues=cues))

    total_find = 0
    nr = len(rounds)
    for ri, rd in enumerate(rounds):
        job.progress("voice", ri + 1, nr + 2, "Recording the narration")
        o = dict(show=len(rd["show"]), find=len(rd["find"]), grid=len(rd["grid"]),
                 fs=float(rd.get("flagSeconds") or FS), ss=int(rd.get("searchSeconds") or SS))
        total_find += o["find"]
        if nr > 1:
            add(t, whoosh)
            if rd.get("warmup"):
                d = say(t + 0.3, "Warm-up round!", "flags_warmup")
            else:
                d = say(t + 0.3, f"Round {words(ri + 1)}!", f"flags_round{ri + 1}")
            cheer = kid.between(ri, nr) if kid else None
            if cheer is not None:
                d += 0.3 + play(t + 0.3 + d + 0.3, cheer)
            dur = max(1.8 if shorts else 2.2, d + 0.8)
            events.append(dict(kind="round", start=t, end=t + dur, r=ri))
            t += dur
        # get ready: voice, then 3-2-1
        add(t, whoosh)
        d = say(t + 0.2, "Remember these flags!", "flags_remember")
        cd = t + 0.2 + d + 0.15
        for k in range(3):
            add(cd + k * 0.6, tick_hi if k == 2 else tick)
        events.append(dict(kind="ready", start=t, end=cd + 1.8, cd=cd, r=ri))
        t = cd + 1.8
        # memorise: one flag every fs seconds
        for k in range(o["show"]):
            add(t + k * o["fs"], tick)
        events.append(dict(kind="memo", start=t, end=t + o["show"] * o["fs"], r=ri))
        t += o["show"] * o["fs"]
        # search: the grid, the instruction, then the timer
        add(t, whoosh)
        kk = o["find"]
        line = "Now find the flag you saw! Your time starts now!" if kk == 1 else f"Now find the {words(kk)} flags you saw! Your time starts now!"
        d = say(t + 0.3, line, "flags_find" if kk == 5 else f"flags_find_k{kk}")
        t0 = t + 0.3 + d + 0.15
        for s in range(o["ss"]):
            add(t0 + s, tick_hi if o["ss"] - s <= 5 else tick)
        if o["ss"] >= 15:
            say(t0 + o["ss"] - 10 + 0.1, "Ten seconds left!", "flags_ten_left")
        end = t0 + o["ss"]
        add(end, qv.impact() * 0.7)
        d = say(end + 0.15, "Time's up!", "flags_times_up")
        events.append(dict(kind="search", start=t, end=end + max(1.3, d + 0.4), t0=t0, r=ri))
        t = end + max(1.3, d + 0.4)
        # reveal: the hidden flags pop out one by one, each named
        d = say(t + 0.2, "Let's see!", "flags_lets_see")
        p0 = t + 0.2 + d + 0.2
        pops, at = [], p0
        for code in rd["find"]:
            pops.append(at)
            add(at, chime)
            n = say(at + 0.05, f"Number {words(rd['grid'].index(code) + 1)}: {names.get(code, code.upper())}!")
            at += max(1.0, n + (0.15 if shorts else 0.3))
        events.append(dict(kind="reveal", start=t, end=at + (1.0 if shorts else 1.5), pops=pops, r=ri))
        t = at + (1.0 if shorts else 1.5)
        # Mirror Maze: the twin explainer (YouTube: every round; a Short: after the last round only)
        twin = twin_pair(rd) if ser.get("stage") == 5 and (not shorts or ri == nr - 1) else None
        if twin:
            a, b = twin
            d = say(t + 0.2, "Twin alert! These two flags look almost the same. Here's how to tell them apart!", "flags_twins")
            d2 = say(t + 0.4 + d, f"{names.get(a, a)}: {TELLS[a]}. {names.get(b, b)}: {TELLS[b]}.")
            dur = max(5.0, d + d2 + 1.4)
            events.append(dict(kind="twin", start=t, end=t + dur, r=ri, pair=twin))
            t += dur

    # ---- score: the stamp slams down, the score cards slide in, the next level is teased
    job.progress("voice", nr + 1, nr + 2, "Recording the narration")
    add(t, whoosh)
    add(t + 0.55, thud)
    add(t + 0.7, applause)
    # Level complete (Rahul, 28 Nov: more text, a bit informal): a cheer, "how many did you spot", the next level
    a0 = t + 0.9
    d0 = say(a0, "Woohoo! Level complete!", "flags_cleared") if ser else 0.0
    a1 = a0 + d0 + 0.25
    sc_clip = kid.first(("line", "flags_score"), ("clip", "mix_08")) if kid else None    # mix_08: "how many did you get right? comment below"
    d1 = play(a1, sc_clip) if sc_clip is not None else say(a1, "How many did you spot? Tell me in the comments, and be honest!")
    a2 = a1 + d1 + 0.25
    d2 = say(a2, "Ready for the next level? It's even trickier!", "flags_next") if ser.get("next_name") else 0.0
    score_end = max(t + 4.2, a2 + d2 + 0.8)
    ask = [c for c in (ser.get("ask") or []) if (FLAGS_DIR / f"{c}.png").is_file()][:2]
    if len(ask) == 2:
        # the closing question: "Which two flags are these? Comment below!", then SUBSCRIBE and bye
        events.append(dict(kind="score", start=t, end=score_end, total=total_find))
        t1 = score_end
        add(t1, whoosh)
        dq = say(t1 + 0.5, "Which two flags are these? Comment below!", "flags_ask")
        sub_at = t1 + 0.5 + dq + 0.4
        sub = kid.first(("line", "flags_subscribe"), ("clip", "mix_09")) if kid else None  # mix_09: "and don't forget to subscribe"
        add(sub_at, popsnd)
        ds = play(sub_at, sub) if sub is not None else say(sub_at, "Hit subscribe so you never miss a level!")
        bye_at = sub_at + ds + 0.3
        bye = kid._join([kid._file("endalt_06"), kid._file("ending_07_")]) if kid else None   # keep creating chaos / bye
        db = play(bye_at, bye) if bye is not None else say(bye_at, "See you in the next level. Bye!")
        events.append(dict(kind="ask", start=t1, end=bye_at + db + 1.4, pair=ask, sub=sub_at))
    else:
        ending = kid.ending() if kid else None
        d = play(score_end, ending) if ending is not None else say(score_end, f"Subscribe to {cfg.get('channel_name') or 'Chaos Creators'} for more fun challenges!")
        events.append(dict(kind="score", start=t, end=score_end + d + 1.4, total=total_find))
    total = events[-1]["end"]

    def track(items):
        out = np.zeros(int((total + 2) * SR), np.float32)
        for at, s in items:
            i = int(at * SR)
            out[i:i + len(s)] += s[:len(out) - i]
        return out[:int(total * SR)]
    speech, rest = track(voices), track(audio) * 0.8
    # Ducking (Rahul, 26 Nov 2026: the intro jingle drowned the kid's first words): while anyone
    # speaks, the jingles, ticks and chimes stay at no more than DUCK x the voice's level, with short fades.
    DUCK, fade_n = 0.35, int(0.15 * SR)
    gain = np.ones(len(rest), np.float32)
    for at, s in voices:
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
    mix = speech + rest * gain
    mix /= max(1.0, np.abs(mix).max() / 0.95)
    return events, mix, total


def approved_twins():
    """Pairs Rahul approved as real twins (flags/twin-pairs.csv, Twin = yes; 29 Nov: Syria/Iraq came up
    as "twins" from the loose look-alike groups). No file = no twin alerts."""
    if "TWINS" not in S:
        ok = {}
        p = FLAGS_DIR / "twin-pairs.csv"
        try:
            with p.open(encoding="utf-8-sig", newline="") as f:
                for r in csv.DictReader(f):
                    if (r.get("Twin") or "").strip().lower() in ("yes", "y"):
                        a, b = r["Code 1"].strip().lower(), r["Code 2"].strip().lower()
                        ok.setdefault(a, []).append(b)
                        ok.setdefault(b, []).append(a)
        except OSError:
            pass
        S["TWINS"] = ok
    return S["TWINS"]


def twin_pair(rd):
    """A hidden flag whose approved twin is in the grid (or was shown): (hidden, twin), both with tells."""
    twins = approved_twins()
    for code in rd["find"]:
        for other in twins.get(code, []):
            if other in TELLS and code in TELLS and (other in rd["grid"] or other in rd["show"]):
                return (code, other)
    return None


# ============================== screens ==============================
def init_render(state):
    S.clear()
    S.update(state)
    W, H = S["W"], S["H"]
    S["TALL"] = H > W
    S["NAMES"] = json.loads((FLAGS_DIR / "countries.json").read_text(encoding="utf-8"))
    ser = S.get("SERIES") or {}
    look = STAGE_LOOK.get(int(ser.get("stage") or 0), "cc")
    S["LOOK"] = look
    S["HI"], S["INK"] = LOOKS[look]["hi"], LOOKS[look]["ink"]
    S["FONT"] = FONT_IDS[(int(ser.get("level") or 3) - 1) % 3]
    S["BACK"] = Backdrop(look, W, H)


def heading(img, parts, cx, cy, maxw, size=None, k=1.0):
    u = U()
    tall = S["TALL"]
    size = size or (6.6 * u if tall else 3.6 * u)
    sw = (1.3 if tall else 0.65) * u
    spr = text_sprite(parts, size, sw, "t", maxw)
    paste_c(img, spr, cx, cy, max(0.05, pop(k)) if k < 1 else 1.0, clamp01(k * 2))


def draw_title(img, seg, tt):
    W, H, u = S["W"], S["H"], U()
    tall = S["TALL"]
    ser = S.get("SERIES") or {}
    s = tt - seg["start"]
    x0, y0, x1, y1 = box()
    cx = W / 2
    ys = [50, 59, 75, 98, 109] if tall else [12, 17.5, 26.5, 37, 44]
    ys = [y * u for y in ys]
    paste_c(img, pill_sprite("FLAG FLASH"), cx, ys[0], max(0.05, pop(s / 0.4)), clamp01(s * 4))
    if ser:
        sm = text_sprite([(f"STAGE {ser['stage']} · {STAGE_NAMES[ser['stage']].upper()}", WHITE)], (3.8 if tall else 1.9) * u, 0.25 * u, "s", x1 - x0)
        paste_c(img, sm, cx, ys[1], 1.0, clamp01((s - 0.3) * 4))
        big = wrap_sprite(ser["name"].upper(), (11 if tall else 6.4) * u, (1.5 if tall else 0.8) * u, S["HI"], x1 - x0)
        k = clamp01((s - 0.5) / 0.45)
        if k > 0:
            paste_c(img, big, cx, ys[2], max(0.05, pop(k)), clamp01(k * 3))
        # the route: fades in, a gold line runs from stage 1 to this stage, then this stage's stop pops
        st = ser["stage"]
        run = 0.35 * (st - 1)
        k = clamp01((s - 0.9) / 0.3)
        if k > 0:
            p = clamp01((s - 1.1) / run) if run else 1.0
            cur = clamp01((s - 1.1 - run) / 0.4)
            paste_c(img, route_sprite(st, (x1 - x0) if tall else 0.6 * W, p, cur), cx, ys[3], 1.0, k)
        # the level's theme ("Striped twins"): pops in after the route, then breathes a little
        tk = clamp01((s - 1.3 - run) / 0.4)
        if tk > 0 and ser.get("theme"):
            th = pill_sprite(ser["theme"].upper(), (3.6 if tall else 1.8) * u)
            breathe = 1 + 0.025 * math.sin((s - 1.7 - run) * 2 * math.pi / 1.8) if tk >= 1 else 1.0
            paste_c(img, th, cx, ys[4], max(0.05, pop(tk)) * breathe, clamp01(tk * 3))
    else:
        big = wrap_sprite("FLAG MEMORY CHALLENGE", (10.5 if tall else 6.4) * u, (1.5 if tall else 0.8) * u, S["HI"], x1 - x0)
        paste_c(img, big, cx, ys[2], max(0.05, pop(clamp01((s - 0.4) / 0.45))))


def draw_howto(img, seg, tt):
    W, H, u = S["W"], S["H"], U()
    tall = S["TALL"]
    opt = S["OPT"]
    x0, y0, x1, y1 = box()
    s = tt - seg["start"]
    cx = W / 2
    heading(img, [("HOW TO PLAY", WHITE)], cx, (48 if tall else 12) * u, x1 - x0, (7 if tall else 3.6) * u, clamp01(s / 0.4))
    N, K, G_, SS = opt["show"], opt["find"], opt["grid"], opt["search_seconds"]
    labels = [f"Watch {N} flags", f"Find {K} in a grid of {G_}", f"{SS} seconds to search"]
    for i, lab in enumerate(labels):
        c = seg["cues"][i] if i < len(seg["cues"]) else seg["end"]
        k = clamp01((tt - c) / 0.35)
        if tall:
            cw, ch = x1 - x0, 15 * u
            ccx, ccy = cx, (61 + i * 20) * u + ch / 2
        else:
            cw, ch = (88 * u - 2 * 1.6 * u) / 3, 22 * u
            ccx, ccy = W / 2 + (i - 1) * (cw + 1.6 * u), 32 * u
        if k > 0:
            draw_card(img, i, lab, cw, ch, ccx, ccy, tt, k, c)


def draw_round(img, seg, tt):
    W, H, u = S["W"], S["H"], U()
    tall = S["TALL"]
    x0, y0, x1, y1 = box()
    cx, cy = (W / 2, 72 * u) if tall else (W / 2, H / 2)
    s = tt - seg["start"]
    rd = S["ROUNDS"][seg["r"]]
    k = clamp01(s / 0.45)
    big = "WARM-UP" if rd.get("warmup") else f"ROUND {seg['r'] + 1}"
    spr = text_sprite([(big, S["HI"])], (14 if tall else 8) * u, (1.8 if tall else 0.9) * u, "t", x1 - x0)
    paste_c(img, spr, cx, cy - 4 * u, max(0.05, pop(k)), clamp01(k * 3))
    sub = "ROUND 1 · AN EASY ONE FIRST" if rd.get("warmup") else f"OF {len(S['ROUNDS'])}"
    paste_c(img, pill_sprite(sub), cx, cy + (11 if tall else 6) * u, max(0.05, pop(clamp01((s - 0.3) / 0.35))), clamp01((s - 0.3) * 4))


def draw_ready(img, seg, tt):
    W, H, u = S["W"], S["H"], U()
    tall = S["TALL"]
    hx, hy, hw = head_pos()
    heading(img, [("REMEMBER THESE FLAGS!", WHITE)], hx, hy, hw, (7 if tall else 3.6) * u)
    s = tt - seg["cd"]
    cx, cy = (W / 2, 75 * u) if tall else (W / 2, H / 2 + 2 * u)
    if s >= 0:
        n = 3 - int(s / 0.6)
        txt = str(n) if n >= 1 else "GO!"
        k = (s % 0.6) / 0.6 if n >= 1 else clamp01((s - 1.8) / 0.3)
        spr = text_sprite([(txt, S["HI"])], (34 if tall else 18) * u, (2.6 if tall else 1.4) * u, "t")
        paste_c(img, spr, cx, cy, 1.4 - 0.4 * ease(k / 0.4), 1.0)


def draw_memo(img, seg, tt):
    W, H, u = S["W"], S["H"], U()
    tall = S["TALL"]
    r = seg["r"]
    o = round_opt(r)
    rd = S["ROUNDS"][r]
    x0, y0, x1, y1 = box()
    k = min(o["show"] - 1, int((tt - seg["start"]) / o["fs"]))
    s = tt - seg["start"] - k * o["fs"]
    hx, hy, hw = head_pos()
    heading(img, [("REMEMBER THIS FLAG!", WHITE)], hx, hy, hw, (7 if tall else 3.6) * u)
    bw = (x1 - x0) if tall else 0.50 * W
    bh = bw / 1.5
    cx, cy = (W / 2, 74 * u) if tall else (W / 2, 27.5 * u)
    fr = framed_flag(rd["show"][k], bw, bh)
    e = ease(min(1, s / 0.18))
    sc = 0.9 + 0.1 * e
    sh = S["SPR"].get(("ffsh", rd["show"][k], int(bw)))
    if sh is None:
        sh = Image.new("RGBA", (fr.width + int(8 * u), fr.height + int(8 * u)), (0, 0, 0, 0))
        sh.paste((0, 0, 0, 120), (int(4 * u), int(4 * u)), fr.getchannel("A"))
        sh = sh.filter(ImageFilter.GaussianBlur(1.6 * u))
        S["SPR"][("ffsh", rd["show"][k], int(bw))] = sh
    paste_c(img, sh, cx + 0.6 * u, cy + 1.4 * u, sc, min(1, e * 1.4))
    paste_c(img, fr, cx, cy, sc, min(1, e * 1.4))
    dy = cy + bh / 2 + (6 if tall else 3.2) * u
    pw = min(bw, (9 if tall else 4.2) * u * o["show"])
    paste_c(img, progress_sprite(o["show"], k, s / o["fs"], pw), cx, dy)
    lab = text_sprite([("FLAG ", WHITE), (f"{k + 1}", S["HI"]), (f" OF {o['show']}", WHITE)], (4.4 if tall else 2.0) * u, (0.6 if tall else 0.3) * u, "t")
    paste_c(img, lab, cx, dy + (5.4 if tall else 2.7) * u)


def grid_base(r, dim=0.0, keep=()):
    """Round r's grid (flags + their numbers), cached. `keep` flags are left out (drawn on top)."""
    key = ("grid", r, dim, tuple(keep))
    c = S.setdefault("GRIDS", {})
    if key not in c:
        if len(c) > 4:
            c.clear()
        img = Image.new("RGBA", (S["W"], S["H"]), (0, 0, 0, 0))
        rd = S["ROUNDS"][r]
        lay = find_layout(len(rd["grid"]))
        bd = max(3, int((0.5 if S["TALL"] else 0.28) * U()))
        for i, (code, (cx, cy)) in enumerate(zip(rd["grid"], lay["cells"])):
            if code in keep:
                continue
            paste_tile(img, tile(code, lay["tw"], lay["th"], border=bd, dim=dim), cx, cy)
            num_badge(img, i + 1, cx, cy, lay["tw"], lay["th"], code)
        c[key] = img
    return c[key]


def num_badge(img, n, cx, cy, w, h, code, scale=1.0):
    """The tile's number on its bottom-left corner (viewers comment "I found 4, 11 and 17")."""
    fz = S.setdefault("FSIZE", {})
    if (code, w, h) not in fz:
        bd = max(3, int((0.5 if S["TALL"] else 0.28) * U()))
        f = flag_fit(code, w - 2 * bd, h - 2 * bd)
        fz[(code, w, h)] = (f.width + 2 * bd, f.height + 2 * bd)
    fw, fh = fz[(code, w, h)]
    d = max(24, min(h * 0.38, w * 0.24))
    spr = badge_sprite(n, d)
    bx, by = cx - fw * scale / 2 + d * 0.42 * scale, cy + fh * scale / 2 - d * 0.36 * scale
    paste_c(img, spr, bx, by, scale)


def timer_bar(img, left, ss, y, tt=0.0):
    """The search timer: a glossy capsule that empties, green → orange → red, with moving candy
    stripes, and the seconds in a ring at its left end (Rahul, 28 Nov: make it attractive, not yellow)."""
    W, u = S["W"], U()
    tall = S["TALL"]
    x0, _, x1, _ = box()
    if not tall:
        x0, x1 = W * 0.11, W * 0.89
    frac = clamp01(left / ss)
    secs = max(0, math.ceil(left))
    if frac > 0.5:
        c0, c1 = (110, 231, 183), (16, 185, 129)
    elif secs > 5:
        c0, c1 = (253, 214, 99), (249, 115, 22)
    else:
        c0, c1 = (252, 165, 165), (225, 29, 72)
    r = (6.6 if tall else 3.1) * u
    th = (5.4 if tall else 2.5) * u
    pad = 1.5 * u
    w, h = x1 - x0 + 2 * pad, 2 * r + 2 * pad
    k = 2
    big = Image.new("RGBA", (int(w * k), int(h * k)), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    cy = h / 2 * k
    tx0, tx1 = (pad + r * 1.4) * k, (w - pad) * k
    rad = th / 2 * k
    # track
    d.rounded_rectangle([tx0, cy - rad + 0.5 * u * k, tx1, cy + rad + 0.5 * u * k], int(rad), fill=(0, 0, 0, 70))
    d.rounded_rectangle([tx0, cy - rad, tx1, cy + rad], int(rad), fill=(10, 8, 30, 150), outline=(255, 255, 255, 230), width=max(2, int(0.45 * u * k)))
    inset = 0.55 * u * k
    fx1 = tx0 + inset + (tx1 - tx0 - 2 * inset) * frac
    if frac > 0 and fx1 - (tx0 + inset) > 2 * (rad - inset):
        fill = Image.new("RGBA", big.size, (0, 0, 0, 0))
        fd = ImageDraw.Draw(fill)
        fr_ = [tx0 + inset, cy - rad + inset, fx1, cy + rad - inset]
        fd.rounded_rectangle(fr_, int(rad - inset), fill=c1 + (255,))
        # gloss: lighter top half
        fd.rounded_rectangle([fr_[0], fr_[1], fr_[2], cy], int(rad - inset), fill=c0 + (255,))
        if fr_[2] - (rad - inset) > fr_[0] + (rad - inset):
            fd.rectangle([fr_[0] + (rad - inset), cy - (rad - inset) * 0.35, fr_[2] - (rad - inset), cy], fill=tuple((a + b) // 2 for a, b in zip(c0, c1)) + (255,))
        # candy stripes sliding along
        st = Image.new("RGBA", big.size, (0, 0, 0, 0))
        sd = ImageDraw.Draw(st)
        sp = 2.6 * u * k
        off = (tt * 1.2 * u * k * 4) % sp
        x = fr_[0] - 2 * rad - sp + off
        while x < fr_[2] + sp:
            sd.polygon([(x, fr_[3]), (x + sp * 0.45, fr_[3]), (x + sp * 0.45 + (fr_[3] - fr_[1]) * 0.6, fr_[1]), (x + (fr_[3] - fr_[1]) * 0.6, fr_[1])], fill=(255, 255, 255, 46))
            x += sp
        m = Image.new("L", big.size, 0)
        ImageDraw.Draw(m).rounded_rectangle(fr_, int(rad - inset), fill=255)
        st.putalpha(Image.fromarray(np.minimum(np.asarray(st.getchannel("A")), np.asarray(m))))
        fill.alpha_composite(st)
        # a shine line along the top
        ImageDraw.Draw(fill).rounded_rectangle([fr_[0] + rad * 0.5, fr_[1] + (rad - inset) * 0.25, max(fr_[0] + rad * 0.5 + 1, fr_[2] - rad * 0.5), fr_[1] + (rad - inset) * 0.45], int(rad * 0.1), fill=(255, 255, 255, 120))
        big.alpha_composite(fill)
    # the seconds ring
    rx = (pad + r) * k
    pulse = 1 + (0.07 * abs(math.sin(tt * math.pi * 2)) if secs <= 5 and left > 0 else 0)
    rr = r * k * pulse
    d.ellipse([rx - rr, cy - rr + 0.6 * u * k, rx + rr, cy + rr + 0.6 * u * k], fill=(0, 0, 0, 80))
    d.ellipse([rx - rr, cy - rr, rx + rr, cy + rr], fill=WHITE)
    ring = 0.9 * u * k
    d.ellipse([rx - rr + ring * 0.4, cy - rr + ring * 0.4, rx + rr - ring * 0.4, cy + rr - ring * 0.4], outline=c1, width=int(ring))
    d.text((rx, cy + rr * 0.04), str(secs), font=gf("t", rr * 0.95), anchor="mm", fill=S["INK"] if secs > 5 else (225, 29, 72))
    spr = big.resize((int(w), int(h)), Image.LANCZOS)
    img.alpha_composite(spr, (int(x0 - pad), int(y - h / 2)))


def draw_search(img, seg, tt):
    W, H, u = S["W"], S["H"], U()
    r = seg["r"]
    o = round_opt(r)
    rd = S["ROUNDS"][r]
    lay = find_layout(o["grid"])
    s = tt - seg["start"]
    hx, hy, hw = lay["head"]
    word = "FLAG" if o["find"] == 1 else "FLAGS"
    heading(img, [("FIND THE ", WHITE), (str(o["find"]), S["HI"]), (f" {word}!", WHITE)], hx, hy, hw)
    if s < 0.9:
        bd = max(3, int((0.5 if S["TALL"] else 0.28) * u))
        for i, (code, (cx, cy)) in enumerate(zip(rd["grid"], lay["cells"])):
            si = s - i * min(0.02, 0.6 / len(rd["grid"]))
            if si > 0:
                sc = max(0.05, pop(min(1, si / 0.3)))
                paste_tile(img, tile(code, lay["tw"], lay["th"], border=bd), cx, cy, sc)
                num_badge(img, i + 1, cx, cy, lay["tw"], lay["th"], code, sc)
    else:
        img.alpha_composite(grid_base(r))
    left = o["ss"] - max(0.0, tt - seg["t0"])
    timer_bar(img, max(0.0, left) if tt >= seg["t0"] else o["ss"], o["ss"], lay["tbar_y"], tt)
    if left <= 0:
        k = min(1, (-left) / 0.3)
        x0, y0, x1, y1 = box()
        spr = text_sprite([("TIME'S UP!", S["HI"])], (13 if S["TALL"] else 7) * u, (1.6 if S["TALL"] else 0.8) * u, "t", x1 - x0)
        cy = (lay["cells"][0][1] + lay["cells"][-1][1]) / 2
        paste_c(img, spr, W / 2, cy, max(0.05, pop(k)), clamp01(k * 3))


def draw_reveal(img, seg, tt):
    W, H, u = S["W"], S["H"], U()
    r = seg["r"]
    o = round_opt(r)
    rd = S["ROUNDS"][r]
    lay = find_layout(o["grid"])
    s = tt - seg["start"]
    hx, hy, hw = lay["head"]
    heading(img, [("LET'S SEE!", WHITE)], hx, hy, hw)
    if s < 0.4:
        img.alpha_composite(grid_base(r))
        img.alpha_composite(fade(grid_base(r, 0.62), s / 0.4))
    else:
        img.alpha_composite(grid_base(r, 0.62))
    bd = max(3, int((0.5 if S["TALL"] else 0.28) * u))
    for code, at in zip(rd["find"], seg["pops"]):
        if tt < at:
            continue
        i = rd["grid"].index(code)
        cx, cy = lay["cells"][i]
        k = min(1, (tt - at) / 0.35)
        pulse = 1 + 0.06 * math.sin(max(0, tt - at - 0.35) / 1.4 * 2 * math.pi) * 0.5
        sc = 1 + 0.12 * pop(k) * pulse
        bw, bh = lay["tw"] * sc, lay["th"] * sc
        glow(img, lambda d, c: d.rectangle([cx - bw / 2 - 0.6 * u, cy - bh / 2 - 0.6 * u, cx + bw / 2 + 0.6 * u, cy + bh / 2 + 0.6 * u], fill=c), OK_GREEN, 1.6 * u, int(240 * min(1, k * 2)))
        paste_tile(img, tile(code, int(lay["tw"] * 1.12), int(lay["th"] * 1.12), ring=OK_GREEN, border=bd + 2), cx, cy, sc / 1.12)
        if k > 0.5:
            name = f"{i + 1} · {S['NAMES'].get(code, code.upper()).upper()}"
            f = gfont(S["FONT"], "t", max(12, lay["tw"] * 0.1))
            while f.getlength(name) > bw * 1.25 and f.size > 12:
                f = gfont(S["FONT"], "t", f.size - 1)
            d = ImageDraw.Draw(img)
            nw, nh = f.getlength(name) + f.size, f.size * 1.35
            ny1 = cy + bh / 2
            d.rounded_rectangle([cx - nw / 2, ny1 - nh, cx + nw / 2, ny1], int(nh * 0.3), fill=DEEP_GREEN)
            d.text((cx, ny1 - nh / 2), name, font=f, anchor="mm", fill=WHITE)
    hint = f"{o['find']} hidden flag" + ("" if o["find"] == 1 else "s")
    paste_c(img, pill_sprite(hint), (box()[0] + box()[2]) / 2 if S["TALL"] else W / 2, lay["tbar_y"], 1.0, clamp01(s * 3))


def draw_twin(img, seg, tt):
    """Mirror Maze: two look-alike flags side by side, and how to tell them apart."""
    W, H, u = S["W"], S["H"], U()
    tall = S["TALL"]
    a, b = seg["pair"]
    s = tt - seg["start"]
    x0, y0, x1, y1 = box()
    cx = W / 2
    k0 = clamp01(s / 0.4)
    heading(img, [("TWIN ", WHITE), ("FLAGS!", S["HI"])], cx, (22 if tall else 7) * u, x1 - x0, (8 if tall else 4) * u, k0)
    sub = text_sprite([("They look the same, but they're NOT!", WHITE)], (3.8 if tall else 2) * u, 0.3 * u, "s", x1 - x0)
    paste_c(img, sub, cx, (31 if tall else 12) * u, 1.0, clamp01((s - 0.3) * 3))
    tw = ((x1 - x0) - 4 * u) / 2 if tall else 0.6 * W / 2 - 2 * u
    th = tw / 1.5
    cy = (52 if tall else 27) * u
    bd = max(3, int((0.5 if tall else 0.28) * u))
    for j, code in enumerate((a, b)):
        k = clamp01((s - 0.5 - j * 0.3) / 0.35)
        if k <= 0:
            continue
        fx = cx + (j - 0.5) * (tw + 4 * u)
        paste_tile(img, tile(code, int(tw), int(th), border=bd), fx, cy, max(0.05, pop(k)))
        nm = text_sprite([(S["NAMES"].get(code, code).upper(), WHITE)], (4.2 if tall else 2.1) * u, (0.8 if tall else 0.4) * u, "t", tw)
        paste_c(img, nm, fx, cy + th / 2 + (5 if tall else 2.6) * u, 1.0, k)
        kk = clamp01((s - 1.2 - j * 0.8) * 3)
        if kk > 0:
            lab = text_sprite([("HOW TO SPOT IT", S["HI"])], (2.8 if tall else 1.4) * u, 0.2 * u, "t", tw)
            paste_c(img, lab, fx, cy + th / 2 + (10 if tall else 5.2) * u, 1.0, kk)
            tl = wrap_sprite(TELLS.get(code, ""), (3.6 if tall else 1.8) * u, 0.3 * u, WHITE, tw, role="s")
            paste_c(img, tl, fx, cy + th / 2 + (16 if tall else 8.4) * u, 1.0, kk)


SCORE_LINES = [("3", "FLAG LEGEND!", True), ("2", "So close! Great memory", False), ("1", "Nice try! Next one's yours", False)]


def score_bands(total):
    if total <= 1:
        return [("3", "FLAG LEGEND!", f"{total}/{total}", True), ("1", "Nice try! Next one's yours", "0", False)]
    lo = math.ceil(total * 0.6)
    mid = f"{lo}–{total - 1}" if lo < total - 1 else f"{total - 1}"
    return [("3", "FLAG LEGEND!", f"{total}/{total}", True), ("2", "So close! Great memory", mid, False), ("1", "Nice try! Next one's yours", "1+", False)]


def band_sprite(i, stars, name, sc, top, width):
    key = ("band", i, name, sc, int(width))
    c = S.setdefault("SPR", {})
    if key in c:
        return c[key]
    u = U()
    tall = S["TALL"]
    h = (8.5 if tall else 4.2) * u
    sh = (0.8 if tall else 0.4) * u if top else 0

    def fn(im, d, k):
        rad = int((2.4 if tall else 1.2) * u * k)
        lw = max(2, int((0.4 if tall else 0.2) * u * k))
        if top:
            d.rounded_rectangle([0, sh * k, width * k, (h + sh) * k], rad, fill=S["INK"])
            d.rounded_rectangle([0, 0, width * k, h * k], rad, fill=S["HI"], outline=WHITE, width=lw)
            tc, scc = S["INK"], S["INK"]
        else:
            d.rounded_rectangle([0, 0, width * k, h * k], rad, fill=(255, 255, 255, 38), outline=(255, 255, 255, 95), width=lw)
            tc, scc = WHITE, S["HI"]
        pad = (3.2 if tall else 1.6) * u * k
        sr = (1.6 if tall else 0.8) * u * k
        for j in range(int(stars)):
            d.polygon(star_points(pad + sr + j * sr * 2.3, h * k / 2, sr), fill=scc)
        f = gfont(S["FONT"], "t" if top else "s", ((4.4 if top else 3.7) if tall else (2.1 if top else 1.8)) * u * k)
        d.text((pad + 3 * sr * 2.3 + 0.6 * u * k, h * k / 2), name, font=f, anchor="lm", fill=tc)
        d.text((width * k - pad, h * k / 2), sc, font=gfont(S["FONT"], "t", (4.6 if tall else 2.2) * u * k), anchor="rm", fill=tc)
    c[key] = ss_sprite(width + 2, h + sh + 2, fn)
    return c[key]


def draw_score(img, seg, tt):
    """Level complete: the passport stamp slams down, a cheerful headline, the score cards, the next level."""
    W, H, u = S["W"], S["H"], U()
    tall = S["TALL"]
    ser = S.get("SERIES") or {}
    s = tt - seg["start"]
    x0, y0, x1, y1 = box()
    if tall:
        scx, scy, ssz = W / 2, 36 * u, 40 * u
    else:
        scx, scy, ssz = 27 * u, 25 * u, 22 * u
    if ser:
        k = s / 0.8
        if k > 0:
            if k < 0.55:
                e = k / 0.55
                scale, rot, alpha = 2.6 + (0.88 - 2.6) * ease(e), -40 + 28 * ease(e), clamp01(e * 2)
            elif k < 0.78:
                e = (k - 0.55) / 0.23
                scale, rot, alpha = 0.88 + 0.18 * e, -12 - 3 * e, 1
            elif k < 1:
                e = (k - 0.78) / 0.22
                scale, rot, alpha = 1.06 - 0.06 * e, -15 + 1 * e, 1
            else:
                scale, rot, alpha = 1, -14, 1
            ring_k = (s - 0.5) / 0.9
            if 0 < ring_k < 1:
                rr = ssz * 0.42 * (1 + 0.5 * ring_k)
                lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
                ImageDraw.Draw(lay).ellipse([scx - rr, scy - rr, scx + rr, scy + rr], outline=(255, 213, 74, int(230 * (1 - ring_k))), width=int(u * (1 if tall else 0.5)))
                img.alpha_composite(lay.filter(ImageFilter.GaussianBlur(u * 0.6)))
                img.alpha_composite(lay)
            st = stamp_sprite(int(ssz)).copy()
            ph = (s % 4.5) / 4.5
            if 0.22 < ph < 0.42:
                g = (ph - 0.22) / 0.2
                gl = Image.new("RGBA", st.size, (0, 0, 0, 0))
                Z = st.width
                x = (-0.35 + 1.6 * g) * Z
                ImageDraw.Draw(gl).polygon([(x, Z * 0.1), (x + Z * 0.08, Z * 0.1), (x - Z * 0.2, Z * 0.9), (x - Z * 0.28, Z * 0.9)], fill=(255, 255, 255, 150))
                m = Image.new("L", st.size, 0)
                ImageDraw.Draw(m).ellipse([Z * 0.19, Z * 0.19, Z * 0.81, Z * 0.81], fill=255)
                gl.putalpha(Image.fromarray(np.minimum(np.asarray(gl.getchannel("A")), np.asarray(m))))
                st.alpha_composite(gl)
            sd = ImageDraw.Draw(st)
            Z = st.width
            for i, (px, py, kk) in enumerate([(30, 40, 1), (170, 52, 0.8), (164, 164, 1.1), (36, 160, 0.7)]):
                tw_ = ((s + i * 0.45) % 2.2) / 2.2
                a = clamp01(tw_ / 0.4) if tw_ < 0.4 else clamp01(1 - (tw_ - 0.6) / 0.4) if tw_ > 0.6 else 1.0
                if a > 0.05:
                    r_ = 11 * kk * Z / 200 * (0.3 + 0.7 * a)
                    sd.polygon(star_points(px * Z / 200, py * Z / 200, r_, 0.25, 4, -90), fill=(255, 248, 208, int(255 * a)))
            shadow = Image.new("RGBA", st.size, (0, 0, 0, 0))
            shadow.putalpha(st.getchannel("A").point(lambda v: int(v * 0.27)))
            paste_c(img, shadow, scx, scy + 0.8 * u, scale, alpha, rot=-rot)
            paste_c(img, st, scx, scy, scale, alpha, rot=-rot)
    # the headline: informal, a bit of fun (Rahul, 28 Nov)
    hk = clamp01((s - 0.7) / 0.35)
    tcx = W / 2 if tall else 66 * u
    tmax = (x1 - x0) if tall else 56 * u
    if hk > 0:
        title = f"LEVEL {ser['level']} COMPLETE!" if ser else "GAME COMPLETE!"
        paste_c(img, text_sprite([(title, S["HI"])], (7.4 if tall else 3.8) * u, (1.3 if tall else 0.65) * u, "t", tmax), tcx, (65 if tall else 9) * u, max(0.05, pop(hk)), clamp01(hk * 3))
        sub = text_sprite([("Phew! How many did you spot? Be honest!", WHITE)], (3.6 if tall else 1.9) * u, 0.3 * u, "s", tmax)
        sk_ = clamp01((s - 1.0) / 0.35)
        if sk_ > 0:
            paste_c(img, sub, tcx, (73 if tall else 14) * u, max(0.05, pop(sk_)), clamp01(sk_ * 3))
    bands = score_bands(seg["total"])
    bw = (x1 - x0) if tall else 50 * u
    by0, bstep = ((84 if tall else 21) * u, (10.5 if tall else 5.6) * u)
    for i, (stars, name, sc, top) in enumerate(bands):
        sk = s - 1.2 - i * 0.2
        if sk <= 0:
            continue
        e = clamp01(sk / 0.35)
        paste_c(img, band_sprite(i, stars, name, sc, top, bw), tcx, by0 + i * bstep, max(0.05, pop(e)), clamp01(e * 3))
    nk = clamp01((s - 2.0) / 0.35)
    if nk > 0:
        ny = (119 if tall else 40) * u
        txt = f"NEXT: LEVEL {ser['level'] + 1} · {ser['next_name'].upper()}" if ser and ser.get("next_name") else ("YOU FINISHED ALL 25 LEVELS!" if ser else "COMMENT YOUR SCORE BELOW!")
        # wobbles like a jelly once it's in (29 Nov)
        w_ = s - 2.35
        rot = 4.5 * math.sin(w_ * 2 * math.pi / 1.1) * (0.6 + 0.4 * math.cos(w_ * 2 * math.pi / 3.3)) if w_ > 0 else 0.0
        sq = 1 + 0.035 * math.sin(w_ * 2 * math.pi / 0.55) if w_ > 0 else 1.0
        paste_c(img, pill_sprite(txt), tcx, ny, max(0.05, pop(nk)) * sq, clamp01(nk * 3), rot=rot)


def draw_ask(img, seg, tt):
    """The closing question (two flags the video didn't use, names hidden), then SUBSCRIBE."""
    W, H, u = S["W"], S["H"], U()
    tall = S["TALL"]
    s = tt - seg["start"]
    x0, y0, x1, y1 = box()
    cx = W / 2
    head = wrap_sprite("WHICH TWO FLAGS ARE THESE?", (7.6 if tall else 4.2) * u, (1.3 if tall else 0.65) * u, WHITE, (x1 - x0) if tall else 80 * u)
    k = clamp01(s / 0.4)
    paste_c(img, head, cx, (24 if tall else 8) * u, max(0.05, pop(k)), clamp01(k * 3))
    tw = 48 * u if tall else 28 * u
    th = tw / 1.5
    bd = max(3, int((0.5 if tall else 0.28) * u))
    for j, code in enumerate(seg["pair"]):
        kj = clamp01((s - 0.4 - j * 0.25) / 0.35)
        if kj <= 0:
            continue
        fx, cy = (cx, (55 + j * 38) * u) if tall else (cx + (j - 0.5) * (tw + 4 * u), 25 * u)
        paste_tile(img, tile(code, int(tw), int(th), border=bd), fx, cy, max(0.05, pop(kj)) * (1 + 0.03 * math.sin((s + j) * 3)))
        paste_c(img, pill_sprite(f"FLAG {'A' if j == 0 else 'B'}"), fx, cy + th / 2 + (0.5 if tall else 2.6) * u, 1.0, kj)
        q = text_sprite([("?", S["HI"])], (13 if tall else 6.5) * u, (1.5 if tall else 0.75) * u, "t")
        kq = clamp01((s - 0.9 - j * 0.25) / 0.35)
        if kq > 0:
            paste_c(img, q, fx + tw / 2 - 3 * u, cy - th / 2 + (3 if tall else 0) * u, max(0.05, pop(kq)), clamp01(kq * 3))
    kc = clamp01((s - 1.4) / 0.35)
    if kc > 0:
        paste_c(img, text_sprite([("COMMENT YOUR ANSWER BELOW!", S["HI"])], (5.2 if tall else 2.8) * u, (0.9 if tall else 0.45) * u, "t", (x1 - x0) if tall else 80 * u),
                cx, (119 if tall else 41) * u, max(0.05, pop(kc)), clamp01(kc * 3))
    # SUBSCRIBE: pops in when the kid asks, then "pressed" every 2.5 s
    ks = (tt - seg.get("sub", seg["start"] + 2.5)) / 0.35
    if ks > 0:
        press = (tt - seg.get("sub", 0)) % 2.5
        sc = max(0.05, pop(clamp01(ks))) * (0.93 if 1.2 < press < 1.4 else 1.0)
        paste_c(img, subscribe_sprite((4.6 if tall else 2.3) * u), cx, (131 if tall else 50) * u, sc, clamp01(ks * 3))


DRAW = {"ask": draw_ask, "title": draw_title, "howto": draw_howto, "round": draw_round, "ready": draw_ready, "memo": draw_memo,
        "search": draw_search, "reveal": draw_reveal, "twin": draw_twin, "score": draw_score}


STICKERS_DIR = FLAGS_DIR / "stickers"
# (left %, top %, width cqw) per format, from the design spec; Shorts' bottom ones sit on the caption line
STICKER_SPOTS = {
    True: {"earth": (71, 79, 20), "globe": (85, 41, 13), "map": (3, 80, 24), "plane": (86, 62, 11), "compass": (44, 81, 12)},
    False: {"earth": (90.6, 62, 8.5), "globe": (1.2, 44, 7.6), "map": (0.8, 77, 9), "plane": (1.6, 27, 6.5), "compass": (92, 20, 6)},
}


def draw_stickers(img, tt, kind):
    """Rahul's five stickers (earth, desk globe, world map, plane, compass), bobbing gently. Only the ones
    he has added are drawn; none on the busy find / reveal screens' grid area."""
    W, H, u = S["W"], S["H"], U()
    cache = S.setdefault("STK", {})
    for i, (name, (lx, ty, wc)) in enumerate(STICKER_SPOTS[S["TALL"]].items()):
        if name not in cache:
            p = STICKERS_DIR / f"{name}.png"
            im = None
            if p.is_file():
                try:
                    im = Image.open(p).convert("RGBA")
                    bb = im.getchannel("A").getbbox()
                    im = im.crop(bb) if bb else im
                    w = int(wc * u)
                    im = im.resize((w, max(1, int(im.height * w / im.width))), Image.LANCZOS)
                except Exception as e:
                    print(f"[sticker] {p.name}: {e}", flush=True)
                    im = None
            cache[name] = im
        im = cache[name]
        if im is None:
            continue
        if kind in ("search", "reveal") and not S["TALL"]:
            continue
        bob = math.sin((tt + i * 1.1) / 4.5 * 2 * math.pi) * 0.6 * u
        img.alpha_composite(im, (int(lx / 100 * W), int(ty / 100 * H + bob)))


def _segment(tt):
    for seg in S["events"]:
        if seg["start"] <= tt < seg["end"]:
            return seg
    return S["events"][-1]


def frame(tt):
    seg = _segment(tt)
    img = S["BACK"].frame(tt)
    draw_stickers(img, tt, seg["kind"])
    DRAW[seg["kind"]](img, seg, tt)
    if S.get("SERIES"):
        draw_hud(img, seg, tt)
    if tt < 0.25:
        img = Image.blend(Image.new("RGBA", img.size, (0, 0, 0, 255)), img, tt / 0.25)
    return img.convert("RGB")


def render_part(args):
    idx, f0, f1, out, counter = args
    W, H = S["W"], S["H"]
    ff = subprocess.Popen([S["FFMPEG"], "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "16", "-tune", "animation", "-x264-params", "aq-mode=3",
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
    with counter.get_lock():
        counter.value += (f1 - f0) % 15
    return str(out)


_COUNTER = None


def _pool_init(state, counter):
    global _COUNTER
    _COUNTER = counter
    init_render(state)


def _render_part_pooled(args):
    return render_part((*args, _COUNTER))


# ============================== thumbnail ==============================
def design_thumbnail(job_dir, seed=None):
    """The engine's thumbnail (a Short's cover; YouTube videos get Canva's). Real flags + the level's title."""
    job_dir = pathlib.Path(job_dir)
    spec = json.loads((job_dir / "job.json").read_text(encoding="utf-8"))
    rounds = json.loads((job_dir / "rounds.json").read_text(encoding="utf-8"))
    opt = flag_options(spec)
    wide = spec.get("format") == "youtube"
    W, H = (1280, 720) if wide else (1080, 1920)
    ser = spec.get("series") or {}
    S.clear()
    S.update(W=W, H=H, TALL=not wide, SERIES=ser)
    look = STAGE_LOOK.get(int(ser.get("stage") or 0), "cc")
    S["HI"], S["INK"], S["FONT"], S["LOOK"] = LOOKS[look]["hi"], LOOKS[look]["ink"], FONT_IDS[(int(ser.get("level") or 3) - 1) % 3], look
    # Rahul's stage background from Canva (flags/thumbs/stage<n>.png), else the stage's own look
    bgp = FLAGS_DIR / "thumbs" / f"stage{int(ser.get('stage') or 0)}.png"
    if bgp.is_file():
        bg = Image.open(bgp).convert("RGBA")
        sc_ = max(W / bg.width, H / bg.height)
        bg = bg.resize((int(bg.width * sc_ + 1), int(bg.height * sc_ + 1)), Image.LANCZOS)
        img = bg.crop(((bg.width - W) // 2, (bg.height - H) // 2, (bg.width - W) // 2 + W, (bg.height - H) // 2 + H))
    else:
        img = Backdrop(look, W, H).frame(0.0)
    u = W / 100
    rng = random.Random(seed if seed is not None else 1)
    last = rounds[-1]
    codes = list(dict.fromkeys(last["show"] + last["grid"]))
    if seed is not None:
        rng.shuffle(codes)
    codes = codes[:9]
    title = f"LEVEL {ser['level']}" if ser else "FLAG FLASH"
    if wide:
        paste_c(img, pill_sprite("FLAG FLASH", 2.4 * u), 26 * u, 12 * u)
        paste_c(img, text_sprite([(title, S["HI"])], 9 * u, 1.0 * u, "t", 46 * u), 26 * u, 26 * u)
        paste_c(img, wrap_sprite(f"CAN YOU FIND {opt['find']}?", 6 * u, 0.8 * u, WHITE, 46 * u), 26 * u, 41 * u)
        cells, tw, th = fit_cells(9, (52 * u, 6 * u, 44 * u, 44 * u), 1.4 * u)
    else:
        paste_c(img, pill_sprite("FLAG FLASH", 5 * u), 50 * u, 12 * u)
        paste_c(img, text_sprite([(title, S["HI"])], 17 * u, 2 * u, "t", 90 * u), 50 * u, 30 * u)
        paste_c(img, wrap_sprite(f"CAN YOU FIND {opt['find']}?", 10 * u, 1.4 * u, WHITE, 90 * u), 50 * u, 52 * u)
        cells, tw, th = fit_cells(9, (8 * u, 70 * u, 84 * u, 80 * u), 3 * u)
    for i, (cx, cy) in enumerate(cells):
        t_ = tile(codes[i % len(codes)], tw, th, border=5)
        if i == 4:
            glow(img, lambda dd, c: dd.rectangle([cx - tw * 0.62, cy - th * 0.62, cx + tw * 0.62, cy + th * 0.62], fill=c), OK_GREEN, 26, 255)
            t_ = tile(codes[i % len(codes)], int(tw * 1.15), int(th * 1.15), ring=OK_GREEN, border=7)
        paste_tile(img, t_.rotate(rng.uniform(-5, 5), resample=Image.BICUBIC, expand=True), cx, cy)
    out = img.convert("RGB")
    tmp = job_dir / "thumbnail.tmp.jpg"
    for q in (92, 86, 78, 70):
        out.save(tmp, "JPEG", quality=q, optimize=True, progressive=True)
        if tmp.stat().st_size < 2 * 1024 * 1024 - 50_000:
            break
    tmp.replace(job_dir / "thumbnail.jpg")
    (job_dir / "thumbnail.json").write_text(json.dumps(dict(width=W, height=H, flags=True)), encoding="utf-8")
    return job_dir / "thumbnail.jpg"


# ============================== main ==============================
def flag_options(spec):
    o = spec.get("flags") or {}
    return dict(level=str(o.get("level") or "easy"), show=int(o.get("show") or 10), find=int(o.get("find") or 5),
                grid=int(o.get("grid") or 30), flag_seconds=float(o.get("flag_seconds") or 1),
                search_seconds=int(o.get("search_seconds") or 30))


def setup(job_dir):
    job = qv.Job(job_dir)
    spec = job.spec
    fmt_name = spec.get("format", "shorts")
    if fmt_name not in qv.LAYOUTS:
        raise ValueError(f"Unknown format {fmt_name}")
    cfg = qv.load_cfg(spec)
    rounds = json.loads((job.dir / "rounds.json").read_text(encoding="utf-8"))
    opt = flag_options(spec)
    for i, rd in enumerate(rounds):
        missing = [c for c in rd["show"] + rd["grid"] if not (FLAGS_DIR / f"{c}.png").is_file()]
        if missing:
            raise ValueError(f"Missing flag pictures: {', '.join(missing)}")
        # The game must be fair (Rahul: "people will make fun of a failed game"): every hidden flag was
        # shown AND is in the grid, and no other shown flag is in the grid. Never make a broken video.
        show, find, grid = rd["show"], rd["find"], rd["grid"]
        want = (len(show), len(find), len(grid)) if rd.get("warmup") else (opt["show"], opt["find"], opt["grid"])
        if ((len(show), len(find), len(grid)) != want or not find or len(grid) <= len(find)
                or len(set(grid)) != len(grid) or len(set(show)) != len(show)
                or any(c not in show or c not in grid for c in find)
                or sum(1 for c in grid if c in show) != len(find)):
            raise ValueError(f"Round {i + 1}'s flags don't add up (a hidden flag not shown or not in the grid). "
                             "Press Shuffle in the Flags tab and make the video again.")
    lay = qv.LAYOUTS[fmt_name]
    state = dict(W=lay["W"], H=lay["H"], CFG=cfg, OPT=opt, ROUNDS=rounds, SERIES=spec.get("series") or {},
                 GROUPS=spec.get("lookalikes") or [], LEVEL=opt["level"])
    return job, spec, fmt_name, cfg, rounds, opt, state


def main(job_dir):
    job, spec, fmt_name, cfg, rounds, opt, state = setup(job_dir)
    home = pathlib.Path(os.environ.get("CHAOS_HOME") or pathlib.Path(os.environ.get("LOCALAPPDATA", pathlib.Path.home())) / "RSC Classroom" / "chaos")
    models = pathlib.Path(spec.get("models_dir") or (home / "models"))
    job.progress("voice", 0, len(rounds) + 2, "Loading the narrator voice", force=True)
    t0 = time.time()
    voice = qv.Voice(cfg, models)
    seed = str(cfg.get("seed") or job.dir.name)
    sounds = qv.Sounds(cfg, seed)
    pack = str(cfg.get("voice_pack") or "").strip()
    kid = KidFlags(pack, seed, fmt_name) if pack and pack.lower() != "off" else None
    S.clear()
    S.update(state)
    S["NAMES"] = json.loads((FLAGS_DIR / "countries.json").read_text(encoding="utf-8"))
    events, mix, total = build_timeline(cfg, opt, rounds, voice, job, sounds, kid, fmt_name)
    if kid:
        sounds.used["voice_pack"] = kid.used
    print(f"[time] narration + sound in {time.time() - t0:.1f}s, video {total:.1f}s", flush=True)
    if fmt_name == "shorts" and total > 180:
        print(f"[warning] this Short is {total:.0f} s, over YouTube's 3-minute Shorts limit", flush=True)
    import soundfile as sf
    wav = job.dir / "audio.wav"
    sf.write(str(wav), mix, SR)
    del mix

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
    print(f"[time] frames drawn + encoded in {time.time() - t0:.1f}s total", flush=True)

    job.progress("finish", nf, nf, "Joining video and sound", force=True)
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
    chapters = []
    for e in events:
        if e["kind"] in ("title", "score"):
            chapters.append(dict(t=round(e["start"], 1), kind="intro" if e["kind"] == "title" else "outro", q=None))
        elif e["kind"] in ("round", "ready") and not any(c.get("q") == e["r"] for c in chapters):
            chapters.append(dict(t=round(e["start"], 1), kind="round", q=e["r"]))
    job.progress("finish", nf, nf, "Designing the thumbnail", force=True)
    try:
        design_thumbnail(job.dir)
    except Exception:
        print("[thumbnail] " + traceback.format_exc(), flush=True)
    lay = qv.LAYOUTS[fmt_name]
    meta = dict(duration=round(total, 1), questions=len(rounds), rounds=len(rounds), width=lay["W"], height=lay["H"], format=fmt_name,
                render_seconds=round(time.time() - job.started, 1), chapters=chapters, sounds=sounds.used,
                credits=qv.sound_credits(sounds.used))
    (job.dir / "result.json").write_text(json.dumps(meta), encoding="utf-8")
    if spec.get("export_dir") and spec.get("export_name"):
        try:
            import shutil
            out = pathlib.Path(spec["export_dir"])
            out.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(job.dir / "video.mp4", out / f"{spec['export_name']}.mp4")
            if (job.dir / "thumbnail.jpg").exists():
                shutil.copyfile(job.dir / "thumbnail.jpg", out / f"{spec['export_name']}.jpg")
            print(f"[export] copied to {out}", flush=True)
        except Exception:
            print("[export] " + traceback.format_exc(), flush=True)
    job.progress("done", nf, nf, "Video ready", force=True)


def stills(job_dir, times):
    """Single frames for checking a design without making the whole video (no voice: fixed timings)."""
    job, spec, fmt_name, cfg, rounds, opt, state = setup(job_dir)

    class Quiet:
        def say(self, text):
            return np.zeros(int(SR * (0.5 + 0.065 * len(text))), np.float32)

    class NoJob:
        def progress(self, *a, **k):
            pass
    S.clear()
    S.update(state)
    S["NAMES"] = json.loads((FLAGS_DIR / "countries.json").read_text(encoding="utf-8"))
    events, _, total = build_timeline(cfg, opt, rounds, Quiet(), NoJob(), None, None, fmt_name)
    state.update(events=events)
    init_render(state)
    out = job.dir / "stills"
    out.mkdir(exist_ok=True)
    for t in times:
        tt = float(t) if not str(t).startswith("@") else _at(events, str(t)[1:])
        frame(tt).save(out / f"{str(t).replace('@', 'at-').replace(':', '-')}.jpg", quality=90)
    print(json.dumps(dict(total=round(total, 1), events=[dict(kind=e["kind"], start=round(e["start"], 2), end=round(e["end"], 2)) for e in events])))


def _at(events, spec):
    """"memo:0.4" = 0.4 of the way through the first memo segment; "reveal#2:end-0.1" = the 3rd reveal."""
    kind, _, frac = spec.partition(":")
    kind, _, nth = kind.partition("#")
    e = [e for e in events if e["kind"] == kind][int(nth or 0)]
    if frac.startswith("end-"):
        return e["end"] - float(frac[4:])
    return e["start"] + (e["end"] - e["start"]) * float(frac or 0.5)


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "thumbnail":
        print(design_thumbnail(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else None))
        sys.exit(0)
    if len(sys.argv) >= 4 and sys.argv[1] == "still":
        stills(pathlib.Path(sys.argv[2]), sys.argv[3:])
        sys.exit(0)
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
        sys.exit(1)
