"""Channel logo + banner for the Satisfying videos channel.

    python make_logo.py ["Channel Name"] ["Tagline"]

Writes logo.png (800x800 profile picture, YouTube shows it as a circle), logo-small.png (150x150
watermark) and banner.png (2560x1440, everything important inside YouTube's 1546x423 safe area).
The art is the channel's signature scene: a ball escaping through the gap of a glowing ring, with
the marks of its last bounces (each bounce = a note in the videos).
"""
import math
import os
import sys

import cairo

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = sys.argv[1] if len(sys.argv) > 1 else "Bounce Theory"
TAGLINE = sys.argv[2] if len(sys.argv) > 2 else "A satisfying physics animation every day"

BG_IN, BG_MID, BG_OUT = (0.20, 0.07, 0.36), (0.09, 0.04, 0.20), (0.03, 0.03, 0.08)
CYAN, PINK, YELLOW, PURPLE = (0.0, 0.96, 0.83), (1.0, 0.24, 0.67), (1.0, 0.89, 0.25), (0.61, 0.36, 0.90)


def background(ctx, w, h, cx, cy, r):
    g = cairo.RadialGradient(cx, cy, 0, cx, cy, r)
    g.add_color_stop_rgb(0, *BG_IN)
    g.add_color_stop_rgb(0.55, *BG_MID)
    g.add_color_stop_rgb(1, *BG_OUT)
    ctx.set_source(g)
    ctx.paint()


def glow_dot(ctx, x, y, r, rgb, a=1.0, glow=2.6):
    g = cairo.RadialGradient(x, y, r * 0.3, x, y, r * glow)
    g.add_color_stop_rgba(0, *rgb, 0.55 * a)
    g.add_color_stop_rgba(1, *rgb, 0)
    ctx.set_source(g)
    ctx.arc(x, y, r * glow, 0, math.tau)
    ctx.fill()
    ctx.set_source_rgba(*rgb, a)
    ctx.arc(x, y, r, 0, math.tau)
    ctx.fill()


def glossy_ball(ctx, x, y, r, rgb):
    # outer glow
    g = cairo.RadialGradient(x, y, r * 0.8, x, y, r * 2.4)
    g.add_color_stop_rgba(0, *rgb, 0.6)
    g.add_color_stop_rgba(1, *rgb, 0)
    ctx.set_source(g)
    ctx.arc(x, y, r * 2.4, 0, math.tau)
    ctx.fill()
    # body: lighter top-left, deeper bottom-right
    hi = tuple(min(1, c + 0.35) for c in rgb)
    lo = tuple(c * 0.62 for c in rgb)
    g = cairo.RadialGradient(x - r * 0.35, y - r * 0.4, r * 0.1, x, y, r * 1.05)
    g.add_color_stop_rgb(0, *hi)
    g.add_color_stop_rgb(0.55, *rgb)
    g.add_color_stop_rgb(1, *lo)
    ctx.set_source(g)
    ctx.arc(x, y, r, 0, math.tau)
    ctx.fill()
    # shine
    ctx.save()
    ctx.translate(x - r * 0.38, y - r * 0.45)
    ctx.rotate(-0.6)
    ctx.scale(r * 0.34, r * 0.2)
    ctx.arc(0, 0, 1, 0, math.tau)
    ctx.restore()
    ctx.set_source_rgba(1, 1, 1, 0.75)
    ctx.fill()


def emblem(ctx, cx, cy, R):
    """The ring with a gap, the bounce path inside it, the escaping ball. R = ring radius."""
    lw = R * 0.105
    gap_mid = -math.pi / 4  # top-right
    gap = math.radians(44)
    a0, a1 = gap_mid + gap / 2, gap_mid - gap / 2 + math.tau

    # ring glow + ring with a cyan→pink sweep
    for width, alpha in ((lw * 3.2, 0.10), (lw * 2.0, 0.18)):
        ctx.set_line_width(width)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.set_source_rgba(*CYAN, alpha)
        ctx.arc(cx, cy, R, a0, a1)
        ctx.stroke()
    lin = cairo.LinearGradient(cx - R, cy + R, cx + R, cy - R)
    lin.add_color_stop_rgb(0, *PINK)
    lin.add_color_stop_rgb(0.5, *PURPLE)
    lin.add_color_stop_rgb(1, *CYAN)
    ctx.set_source(lin)
    ctx.set_line_width(lw)
    ctx.arc(cx, cy, R, a0, a1)
    ctx.stroke()

    # bounce path: points on the inner wall, then out through the gap
    inner = R - lw / 2 - R * 0.04
    hits = [math.radians(d) for d in (115, 15, 185)]  # bottom → right → left, then up and out
    pts = [(cx + inner * math.cos(a), cy + inner * math.sin(a)) for a in hits]
    out = R * 1.30
    ball = (cx + out * math.cos(gap_mid), cy + out * math.sin(gap_mid))
    path = pts + [ball]
    n = len(path) - 1
    for i in range(n):
        (x0, y0), (x1, y1) = path[i], path[i + 1]
        steps = 9
        for k in range(steps):
            t = k / steps
            f = (i + t) / n  # older = fainter, smaller
            glow_dot(ctx, x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, R * (0.012 + 0.020 * f), (1, 1, 1), 0.15 + 0.55 * f, glow=1.8)

    # a "note" ripple at each bounce
    cols = [PINK, YELLOW, CYAN, PURPLE]
    for i, ((x, y), a) in enumerate(zip(pts, hits)):
        f = (i + 1) / len(pts)
        c = cols[i % len(cols)]
        for j, rr in enumerate((0.07, 0.12)):
            ctx.set_source_rgba(*c, (0.85 - 0.35 * j) * (0.45 + 0.55 * f))
            ctx.set_line_width(R * 0.018)
            ctx.arc(x, y, R * rr, a + math.pi - 0.95, a + math.pi + 0.95)
            ctx.stroke()
        glow_dot(ctx, x, y, R * 0.035, c, 0.6 + 0.4 * f)

    glossy_ball(ctx, *ball, R * 0.19, YELLOW)


def font(ctx, size, weight="Black"):
    for fam in (f"Segoe UI {weight}", "Segoe UI"):
        ctx.select_font_face(fam, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(size)
        return


def logo(size, path):
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    ctx = cairo.Context(s)
    ctx.set_antialias(cairo.ANTIALIAS_BEST)
    c = size / 2
    background(ctx, size, size, c, c, size * 0.72)
    # emblem a little down-left so the ball (top-right) stays inside YouTube's circle crop
    emblem(ctx, c - size * 0.045, c + size * 0.045, size * 0.30)
    s.write_to_png(path)


def banner(path):
    W, H = 2560, 1440
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(s)
    ctx.set_antialias(cairo.ANTIALIAS_BEST)
    background(ctx, W, H, W / 2, H / 2, W * 0.62)
    # faint ambient dots outside the safe area (seen on TV / desktop)
    import random
    rnd = random.Random(7)
    for _ in range(140):
        x, y = rnd.uniform(0, W), rnd.uniform(0, H)
        if abs(x - W / 2) < 820 and abs(y - H / 2) < 240:
            continue
        glow_dot(ctx, x, y, rnd.uniform(2, 7), rnd.choice([CYAN, PINK, YELLOW, PURPLE]), rnd.uniform(0.15, 0.5))

    # safe area 1546x423, centred: emblem left, words right
    sx = (W - 1546) / 2
    cy = H / 2
    emblem(ctx, sx + 190, cy + 18, 150)

    font(ctx, 150)
    words = NAME.upper()
    ext = ctx.text_extents(words)
    size = 150 * min(1, 1060 / ext.x_advance)
    font(ctx, size)
    ext = ctx.text_extents(words)
    tx, ty = sx + 430, cy + 10
    lin = cairo.LinearGradient(tx, 0, tx + ext.x_advance, 0)
    lin.add_color_stop_rgb(0, 1, 1, 1)
    lin.add_color_stop_rgb(1, 0.82, 0.96, 1)
    ctx.move_to(tx, ty)
    ctx.set_source(lin)
    ctx.show_text(words)

    font(ctx, 50, "Semibold")
    ctx.set_source_rgba(1, 1, 1, 0.78)
    ctx.move_to(tx + 6, ty + 84)
    ctx.show_text(TAGLINE)
    s.write_to_png(path)


if __name__ == "__main__":
    logo(800, os.path.join(HERE, "logo.png"))
    logo(150, os.path.join(HERE, "logo-small.png"))
    banner(os.path.join(HERE, "banner.png"))
    print("done:", NAME)
