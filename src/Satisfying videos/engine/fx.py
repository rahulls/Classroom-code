"""Shared looks for the newer scenes: shiny metal and gold, glow, sparkles, 3D projection,
trail canvases (drawings that build up or fade) and numpy-field pictures."""
import colorsys
import math

import cairo
import numpy as np

from common import DH, DW, TAU, darker, lighter

GOLD = (1.0, 0.80, 0.25)
GOLD_DEEP = (0.80, 0.55, 0.10)
CHROME = (0.82, 0.85, 0.90)
BRASS = (0.88, 0.70, 0.35)
GOLDS = [(1.0, 0.86, 0.35), (0.98, 0.74, 0.18), (1.0, 0.92, 0.55), (0.86, 0.60, 0.14), (1.0, 0.80, 0.30), (0.93, 0.68, 0.22)]


def hsv(h, s=0.85, v=1.0):
    return colorsys.hsv_to_rgb(h % 1.0, s, v)


def mix(a, b, u):
    return tuple(a[k] + (b[k] - a[k]) * u for k in range(3))


def scene_colors(pal, n, gold=False):
    """n colours: the palette's, or golds."""
    src = GOLDS if gold else pal.colors
    return [src[i % len(src)] for i in range(n)]


# ------------------------------------------------------------------ shiny things

def metal_ball(ctx, x, y, r, rgb=CHROME, a=1.0, glow=0.0):
    """A polished sphere: sky reflection on top, dark horizon band, warm bounce light below, a hot spot."""
    if r <= 0.3:
        return
    if glow > 0:
        g = cairo.RadialGradient(x, y, r * 0.6, x, y, r * 2.4)
        g.add_color_stop_rgba(0, *rgb, 0.35 * glow * a)
        g.add_color_stop_rgba(1, *rgb, 0)
        ctx.set_source(g)
        ctx.new_path()
        ctx.arc(x, y, r * 2.4, 0, TAU)
        ctx.fill()
    g = cairo.LinearGradient(x, y - r, x, y + r)
    g.add_color_stop_rgba(0.0, *lighter(rgb, 0.75), a)
    g.add_color_stop_rgba(0.42, *lighter(rgb, 0.15), a)
    g.add_color_stop_rgba(0.52, *darker(rgb, 0.62), a)
    g.add_color_stop_rgba(0.78, *darker(rgb, 0.3), a)
    g.add_color_stop_rgba(1.0, *lighter(rgb, 0.25), a)
    ctx.new_path()
    ctx.arc(x, y, r, 0, TAU)
    ctx.set_source(g)
    ctx.fill_preserve()
    rg = cairo.RadialGradient(x - r * 0.2, y - r * 0.25, r * 0.3, x, y, r)
    rg.add_color_stop_rgba(0, 0, 0, 0, 0)
    rg.add_color_stop_rgba(0.75, 0, 0, 0, 0.06 * a)
    rg.add_color_stop_rgba(1, 0, 0, 0, 0.5 * a)
    ctx.set_source(rg)
    ctx.fill()
    sg = cairo.RadialGradient(x - r * 0.38, y - r * 0.46, 0, x - r * 0.38, y - r * 0.46, r * 0.42)
    sg.add_color_stop_rgba(0, 1, 1, 1, 0.95 * a)
    sg.add_color_stop_rgba(1, 1, 1, 1, 0)
    ctx.set_source(sg)
    ctx.arc(x - r * 0.38, y - r * 0.46, r * 0.42, 0, TAU)
    ctx.fill()


def soft_glow(ctx, x, y, r, rgb, a=0.5):
    if r <= 0 or a <= 0:
        return
    g = cairo.RadialGradient(x, y, 0, x, y, r)
    g.add_color_stop_rgba(0, *rgb, a)
    g.add_color_stop_rgba(1, *rgb, 0)
    ctx.set_source(g)
    ctx.new_path()
    ctx.arc(x, y, r, 0, TAU)
    ctx.fill()


def sparkle(ctx, x, y, size, a=1.0, rgb=(1, 1, 1), angle=0.0):
    """A four-pointed glint: the 'shining' touch."""
    if a <= 0 or size <= 0:
        return
    soft_glow(ctx, x, y, size * 0.9, rgb, 0.45 * a)
    ctx.save()
    ctx.translate(x, y)
    ctx.rotate(angle)
    ctx.set_source_rgba(*rgb, a)
    for k in range(2):
        L, w = (size, size * 0.12) if k == 0 else (size * 0.7, size * 0.1)
        ctx.new_path()
        ctx.move_to(-L, 0)
        ctx.line_to(0, -w)
        ctx.line_to(L, 0)
        ctx.line_to(0, w)
        ctx.close_path()
        ctx.fill()
        ctx.new_path()
        ctx.move_to(0, -L)
        ctx.line_to(w, 0)
        ctx.line_to(0, L)
        ctx.line_to(-w, 0)
        ctx.close_path()
        ctx.fill()
        ctx.rotate(math.pi / 4)
    ctx.restore()


def glow_stroke(ctx, rgb, width, a=1.0, core=True, layers=2):
    """Strokes the current path as a neon line (wide faint halo + bright core). Clears the path."""
    path = ctx.copy_path()
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND if layers >= 2 else cairo.LINE_JOIN_BEVEL)
    halos = ((width * 4.5, 0.07), (width * 2.2, 0.16)) if layers >= 2 else ((width * 3.0, 0.16),) if layers == 1 else ()
    for w, al in halos:
        ctx.new_path()
        ctx.append_path(path)
        ctx.set_source_rgba(*rgb, al * a)
        ctx.set_line_width(w)
        ctx.stroke()
    ctx.new_path()
    ctx.append_path(path)
    ctx.set_source_rgba(*rgb, a)
    ctx.set_line_width(width)
    ctx.stroke()
    if core:
        ctx.new_path()
        ctx.append_path(path)
        ctx.set_source_rgba(*lighter(rgb, 0.7), 0.8 * a)
        ctx.set_line_width(max(0.6, width * 0.35))
        ctx.stroke()


def polyline(ctx, xs, ys, close=False):
    ctx.new_path()
    if len(xs) == 0:
        return
    ctx.move_to(float(xs[0]), float(ys[0]))
    for x, y in zip(xs[1:], ys[1:]):
        ctx.line_to(float(x), float(y))
    if close:
        ctx.close_path()


def metal_fill(ctx, x0, y0, x1, y1, rgb, a=1.0):
    """A brushed-metal gradient source along (x0,y0)->(x1,y1) (for gears, frames, coins)."""
    g = cairo.LinearGradient(x0, y0, x1, y1)
    for u, k in ((0, 0.45), (0.25, -0.25), (0.45, 0.55), (0.6, -0.1), (0.8, 0.35), (1, -0.35)):
        g.add_color_stop_rgba(u, *(lighter(rgb, k) if k > 0 else darker(rgb, -k)), a)
    return g


def rounded_rect(ctx, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    ctx.new_path()
    ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    ctx.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    ctx.close_path()


# ------------------------------------------------------------------ 3D

def rot3(p, ax=0.0, ay=0.0, az=0.0):
    """Rotates points (N,3) about x, then y, then z."""
    x, y, z = p[:, 0], p[:, 1], p[:, 2]
    if ax:
        c, s = math.cos(ax), math.sin(ax)
        y, z = y * c - z * s, y * s + z * c
    if ay:
        c, s = math.cos(ay), math.sin(ay)
        x, z = x * c + z * s, -x * s + z * c
    if az:
        c, s = math.cos(az), math.sin(az)
        x, y = x * c - y * s, x * s + y * c
    return np.stack([x, y, z], 1)


def project(p, cx=DW / 2, cy=DH / 2, dist=1400.0, f=1400.0):
    """Perspective: returns screen x, y and the scale (bigger = nearer); z grows away from the viewer."""
    s = f / np.maximum(dist + p[:, 2], 1.0)
    return cx + p[:, 0] * s, cy + p[:, 1] * s, s


# ------------------------------------------------------------------ canvases

class Trail:
    """An offscreen layer for drawings that build up (or slowly fade), at the output resolution."""

    def __init__(self):
        self.s = None

    def ctx(self, ctx):
        if self.s is None:
            m = ctx.get_matrix()
            self.k = max(0.25, min(2.0, math.hypot(m.xx, m.yx)))
            self.s = cairo.ImageSurface(cairo.FORMAT_ARGB32, int(DW * self.k) + 1, int(DH * self.k) + 1)
            self.c = cairo.Context(self.s)
            self.c.scale(self.k, self.k)
        return self.c

    def fade(self, amount):
        if self.s is None or amount <= 0:
            return
        c = self.c
        c.save()
        c.set_operator(cairo.OPERATOR_DEST_OUT)
        c.set_source_rgba(0, 0, 0, min(1.0, amount))
        c.paint()
        c.restore()

    def clear(self):
        self.fade(1.0)

    def paint(self, ctx, a=1.0):
        if self.s is None:
            return
        self.s.flush()
        ctx.save()
        ctx.scale(1 / self.k, 1 / self.k)
        ctx.set_source_surface(self.s, 0, 0)
        ctx.paint_with_alpha(a)
        ctx.restore()


def array_surface(rgb, alpha=None):
    """An (H, W, 3) float array in 0..1 -> a cairo surface (keep the returned tuple alive while drawing)."""
    h, w, _ = rgb.shape
    stride = cairo.ImageSurface.format_stride_for_width(cairo.FORMAT_ARGB32, w)
    buf = np.zeros((h, stride // 4, 4), np.uint8)
    c = np.clip(rgb * 255, 0, 255).astype(np.uint8)
    if alpha is None:
        buf[:, :w, 0] = c[..., 2]
        buf[:, :w, 1] = c[..., 1]
        buf[:, :w, 2] = c[..., 0]
        buf[:, :w, 3] = 255
        fmt = cairo.FORMAT_RGB24
    else:
        al = np.clip(alpha, 0, 1)
        buf[:, :w, 0] = (c[..., 2] * al).astype(np.uint8)  # premultiplied
        buf[:, :w, 1] = (c[..., 1] * al).astype(np.uint8)
        buf[:, :w, 2] = (c[..., 0] * al).astype(np.uint8)
        buf[:, :w, 3] = (al * 255).astype(np.uint8)
        fmt = cairo.FORMAT_ARGB32
    s = cairo.ImageSurface.create_for_data(memoryview(buf), fmt, w, h, stride)
    return s, buf


def paint_array(ctx, rgb, x=0.0, y=0.0, w=DW, h=DH, alpha=None, smooth=True, a=1.0):
    s, _buf = array_surface(rgb, alpha)
    ah, aw = rgb.shape[:2]
    ctx.save()
    ctx.translate(x, y)
    ctx.scale(w / aw, h / ah)
    ctx.set_source_surface(s, 0, 0)
    ctx.get_source().set_filter(cairo.FILTER_BILINEAR if smooth else cairo.FILTER_NEAREST)
    ctx.get_source().set_extend(cairo.EXTEND_PAD)
    ctx.rectangle(0, 0, aw, ah)
    ctx.clip()
    ctx.paint_with_alpha(a)
    ctx.restore()
    del _buf


def colormap(v, cols):
    """v (any shape, 0..1) -> RGB through a list of colours."""
    cols = np.asarray(cols, float)
    n = len(cols) - 1
    u = np.clip(v, 0, 1) * n
    i = np.minimum(u.astype(int), n - 1)
    f = (u - i)[..., None]
    return cols[i] * (1 - f) + cols[i + 1] * f
