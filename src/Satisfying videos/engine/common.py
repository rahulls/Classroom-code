"""Shared helpers for the Satisfying videos engine: palettes, colours, drawing, easing.

Everything is drawn in a fixed 1920x1080 design space; the renderer scales the cairo
context for other output sizes (previews are 960x540).
"""
import colorsys
import math

import cairo
import numpy as np

DW, DH = 1920, 1080
TAU = math.tau


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


# Each palette: background gradient (top, bottom), ink (text / thin lines) and the object colours
PALETTES = {
    "neon": {"bg": ("#0b0b1a", "#1d0b33"), "ink": "#ffffff", "colors": ["#ff3cac", "#00f5d4", "#fee440", "#9b5de5", "#00bbf9", "#f15bb5", "#2b86c5", "#7bff6b"]},
    "pastel": {"bg": ("#fdf6ec", "#efe6ff"), "ink": "#3a3355", "colors": ["#ff8fa3", "#ffb86b", "#f9e46b", "#8fd694", "#6cc7e0", "#8ea8ff", "#b89cff", "#ff9ce6"]},
    "sunset": {"bg": ("#1b0a24", "#40112c"), "ink": "#fff4e6", "colors": ["#f72585", "#ff477e", "#ff7b00", "#ffb700", "#ffd60a", "#ff5d8f", "#ff9e00"]},
    "ocean": {"bg": ("#03111f", "#06304a"), "ink": "#e8fbff", "colors": ["#00b4d8", "#48cae4", "#90e0ef", "#00f5d4", "#4cc9f0", "#caf0f8", "#3a86ff"]},
    "candy": {"bg": ("#140a1f", "#2b0f3d"), "ink": "#ffffff", "colors": ["#ff006e", "#fb5607", "#ffbe0b", "#8338ec", "#3a86ff", "#06d6a0"]},
    "forest": {"bg": ("#07140d", "#11301e"), "ink": "#f1fff4", "colors": ["#80ed99", "#57cc99", "#38a3a5", "#c7f9cc", "#ffd166", "#f4a261"]},
    "gold": {"bg": ("#0d0b07", "#241d0f"), "ink": "#fff6d6", "colors": ["#ffd700", "#ffcc33", "#f5b700", "#e6c35c", "#fff1a8", "#d4a017"]},
    "rainbow": {"bg": ("#0a0a10", "#161626"), "ink": "#ffffff", "colors": ["#ff595e", "#ff924c", "#ffca3a", "#8ac926", "#52a675", "#1982c4", "#4267ac", "#6a4c93"]},
}


class Palette:
    def __init__(self, name):
        p = PALETTES.get(name) or PALETTES["neon"]
        self.name = name if name in PALETTES else "neon"
        self.bg = [hex_rgb(c) for c in p["bg"]]
        self.ink = hex_rgb(p["ink"])
        self.colors = [hex_rgb(c) for c in p["colors"]]
        self.light = sum(self.bg[0]) / 3 > 0.6

    def color(self, i):
        return self.colors[i % len(self.colors)]

    def at(self, u):
        """A colour along the palette (0..1), blended between neighbours."""
        u = min(max(u, 0.0), 1.0) * (len(self.colors) - 1)
        i = int(u)
        f = u - i
        a = self.colors[i]
        b = self.colors[min(i + 1, len(self.colors) - 1)]
        return tuple(a[k] + (b[k] - a[k]) * f for k in range(3))


def hue_name(rgb):
    h, l, s = colorsys.rgb_to_hls(*rgb)
    if s < 0.18:
        return "White" if l > 0.6 else "Grey"
    d = h * 360
    for limit, name in ((12, "Red"), (40, "Orange"), (68, "Yellow"), (160, "Green"), (195, "Teal"), (250, "Blue"), (290, "Purple"), (335, "Pink"), (361, "Red")):
        if d < limit:
            return name
    return "Red"


def lighter(rgb, k=0.35):
    return tuple(c + (1 - c) * k for c in rgb)


def darker(rgb, k=0.35):
    return tuple(c * (1 - k) for c in rgb)


# ------------------------------- easing -------------------------------

def clamp01(x):
    return 0.0 if x < 0 else 1.0 if x > 1 else x


def ease_out_back(x, s=1.70158):
    x = clamp01(x) - 1
    return x * x * ((s + 1) * x + s) + 1


def ease_in_out(x):
    x = clamp01(x)
    return x * x * (3 - 2 * x)


# ------------------------------- drawing -------------------------------

def background_surface(pal, w, h):
    """The palette's gradient + a soft vignette, drawn once and reused every frame."""
    s = cairo.ImageSurface(cairo.FORMAT_RGB24, w, h)
    c = cairo.Context(s)
    g = cairo.LinearGradient(0, 0, 0, h)
    g.add_color_stop_rgb(0, *pal.bg[0])
    g.add_color_stop_rgb(1, *pal.bg[1])
    c.set_source(g)
    c.paint()
    v = cairo.RadialGradient(w / 2, h / 2, min(w, h) * 0.35, w / 2, h / 2, max(w, h) * 0.75)
    v.add_color_stop_rgba(0, 0, 0, 0, 0)
    v.add_color_stop_rgba(1, 0, 0, 0, 0.10 if pal.light else 0.45)
    c.set_source(v)
    c.paint()
    return s


def circle(ctx, x, y, r, rgb, a=1.0):
    ctx.new_path()
    ctx.arc(x, y, max(r, 0.1), 0, TAU)
    ctx.set_source_rgba(*rgb, a)
    ctx.fill()


def ring(ctx, x, y, r, rgb, width, a=1.0):
    ctx.new_path()
    ctx.arc(x, y, max(r, 0.1), 0, TAU)
    ctx.set_source_rgba(*rgb, a)
    ctx.set_line_width(width)
    ctx.stroke()


def glossy(ctx, x, y, r, rgb, glow=True, a=1.0):
    """A ball with a soft glow and a highlight."""
    if glow:
        circle(ctx, x, y, r * 1.7, rgb, 0.13 * a)
    g = cairo.RadialGradient(x - r * 0.35, y - r * 0.4, r * 0.1, x, y, r)
    g.add_color_stop_rgba(0, *lighter(rgb, 0.55), a)
    g.add_color_stop_rgba(0.55, *rgb, a)
    g.add_color_stop_rgba(1, *darker(rgb, 0.25), a)
    ctx.new_path()
    ctx.arc(x, y, max(r, 0.1), 0, TAU)
    ctx.set_source(g)
    ctx.fill()


FONT = "Segoe UI"


def text(ctx, s, x, y, size, rgb, a=1.0, align="center", bold=True, outline=None):
    """Draws text with its baseline-centre (align=center) or left / right edge at x; y is the vertical middle."""
    ctx.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(size)
    xb, yb, w, h, xa, _ = ctx.text_extents(s)
    if align == "center":
        tx = x - xa / 2
    elif align == "right":
        tx = x - xa
    else:
        tx = x
    ty = y + size * 0.35
    if outline:
        ctx.new_path()
        ctx.move_to(tx, ty)
        ctx.text_path(s)
        ctx.set_source_rgba(*outline[0], a)
        ctx.set_line_width(outline[1])
        ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        ctx.stroke()
    ctx.new_path()
    ctx.move_to(tx, ty)
    ctx.set_source_rgba(*rgb, a)
    ctx.show_text(s)
    return xa


def text_width(ctx, s, size, bold=True):
    ctx.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(size)
    return ctx.text_extents(s)[4]


def pill(ctx, x, y, w, h, rgb, a):
    r = h / 2
    ctx.new_path()
    ctx.arc(x + r, y + r, r, math.pi / 2, 3 * math.pi / 2)
    ctx.arc(x + w - r, y + r, r, -math.pi / 2, math.pi / 2)
    ctx.close_path()
    ctx.set_source_rgba(*rgb, a)
    ctx.fill()


# ------------------------------- particles -------------------------------

class Particles:
    """Short-lived dots for bursts, pops and confetti."""

    def __init__(self, gravity=900.0):
        self.p = np.zeros((0, 2))
        self.v = np.zeros((0, 2))
        self.life = np.zeros(0)
        self.age = np.zeros(0)
        self.size = np.zeros(0)
        self.col = []
        self.g = gravity

    def burst(self, x, y, rgb, n, speed, size, life, rng, spread=TAU, angle=0.0):
        a = angle + (rng.random(n) - 0.5) * spread
        sp = speed * (0.35 + 0.65 * rng.random(n))
        v = np.stack([np.cos(a) * sp, np.sin(a) * sp], 1)
        self.p = np.vstack([self.p, np.tile([x, y], (n, 1))])
        self.v = np.vstack([self.v, v])
        self.life = np.concatenate([self.life, life * (0.6 + 0.4 * rng.random(n))])
        self.age = np.concatenate([self.age, np.zeros(n)])
        self.size = np.concatenate([self.size, size * (0.5 + 0.5 * rng.random(n))])
        self.col += [rgb] * n

    def step(self, dt):
        if not len(self.age):
            return
        self.v[:, 1] += self.g * dt
        self.v *= 0.985
        self.p += self.v * dt
        self.age += dt
        keep = self.age < self.life
        if not keep.all():
            idx = np.nonzero(keep)[0]
            self.p, self.v, self.life, self.age, self.size = self.p[idx], self.v[idx], self.life[idx], self.age[idx], self.size[idx]
            self.col = [self.col[i] for i in idx]

    def draw(self, ctx):
        for i in range(len(self.age)):
            k = 1 - self.age[i] / self.life[i]
            circle(ctx, self.p[i, 0], self.p[i, 1], self.size[i] * (0.4 + 0.6 * k), self.col[i], min(1.0, k * 1.4))
