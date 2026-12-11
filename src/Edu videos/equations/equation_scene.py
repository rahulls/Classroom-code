"""Generic equation sweep: any equation y = f(x) traced over the range the teacher gives.

The spec is read from the JSON file named by the EQ_SPEC environment variable:
    {"expr": "2x^3 - 5x^2 + 2", "x_min": -1.5, "x_max": 3.0, "title": "...", "crossings": [...], "y_min": .., "y_max": ..}
render_equation.py fills it in after eqmath.analyse() has checked the equation.

Same design as the cubic sweep (src/Edu videos/cubic): the point, the curve, the guides and the numbers all come from
x(t); each axis crossing is a 2-second hold with a ring and a highlight and one hit sound; the calculation panel is fixed.
Wide ranges use x = sinh(w) so the sweep moves at a steady rate in w (see the note in cubic_wide.py).
"""

import json
import os
import re

import numpy as np
import textwrap
from manim import (
    FadeOut,
    DOWN, RIGHT, Circle, DashedLine, Dot, Line, Rectangle, RoundedRectangle,
    Scene, SurroundingRectangle, Text, ValueTracker, VGroup, VMobject, always_redraw, linear,
)

from eqmath import compile_expr

SPEC = json.load(open(os.environ["EQ_SPEC"], encoding="utf-8"))
EXPR = SPEC["expr"]
X0, X1 = float(SPEC["x_min"]), float(SPEC["x_max"])
# crossings strictly inside the range (an endpoint crossing would give a zero-length move)
CROSSINGS = sorted({round(float(c), 12) for c in SPEC["crossings"] if X0 < float(c) < X1})
WARP = max(abs(X0), abs(X1)) > 20
HOLD = 2.0
END_HOLD = 3.0
TARGET_SWEEP = 22.0   # seconds of steady movement between the first and last stop
FPS_CAM = 60
f = compile_expr(EXPR)


def w_of(x):
    return float(np.arcsinh(x)) if WARP else float(x)


def x_of(w):
    return float(np.sinh(w)) if WARP else float(w)


W0, W1 = w_of(X0), w_of(X1)
W_SPEED = max(0.05, (W1 - W0) / TARGET_SWEEP)

INTRO = 5.0
SEGMENTS = [("move", W0, W1, 0.0, (W1 - W0) / W_SPEED)]
EVENTS = [(w_of(c) - W0) / W_SPEED for c in CROSSINGS]
TOTAL = (W1 - W0) / W_SPEED + END_HOLD


def w_at(tt):
    for seg in SEGMENTS:
        if seg[0] == "move":
            _, wa, wb, t0, t1 = seg
            if tt <= t1:
                k = min(max((tt - t0) / (t1 - t0), 0.0), 1.0)
                return wa + (wb - wa) * k
        else:
            _, w, t0, t1, _i = seg
            if tt <= t1:
                return w
    return W1


def x_at(tt):
    return x_of(w_at(tt))


def hold_index(tt):
    """The crossing just passed (within 0.9 s), and how far through that moment (0 to 1)."""
    for i, e in enumerate(EVENTS):
        if 0.0 <= tt - e <= 0.9:
            return i, (tt - e) / 0.9
    return None, 0.0


def curve_w_samples(wc, n=400):
    if wc <= W0 + 1e-9:
        return np.array([W0, W0 + 1e-6])
    return np.linspace(W0, wc, n)


def box_at(tt):
    xs = x_of_array(curve_w_samples(w_at(tt)))
    ys = np.asarray(f(xs), dtype=float) * np.ones_like(xs)
    return min(0.0, xs.min()), max(0.0, xs.max()), min(0.0, ys.min()), max(0.0, ys.max())


def x_of_array(ws):
    return np.sinh(ws) if WARP else ws


# ---------------------------------------------------------------- layout (Manim units)
from manim import config as _config

SHORT = os.environ.get("EQ_LAYOUT") == "short"  # the vertical YouTube Shorts layout: graph on top, panel at the bottom
if SHORT:
    _config.frame_width = 8.0
    _config.frame_height = 14.22
FW, FH = float(_config.frame_width), float(_config.frame_height)
if SHORT:
    GL, GR, GB, GT = -3.7, 3.7, -1.0, 6.0
    PL, PR, PB, PT = -3.7, 3.7, -7.0, -1.6
    YP = {"heading": PT - 0.4, "coords": PT - 1.05, "x": PT - 1.6, "y": PT - 2.2, "subl": PT - 2.85, "s1": PT - 3.35, "s2": PT - 3.85, "resl": PT - 4.35, "res": PT - 4.9}
    TITLE_AT = [0.0, 6.55, 0.0]
else:
    GL, GR, GB, GT = -7.0, 2.2, -3.4, 3.4
    PL, PR, PB, PT = 2.6, 6.9, -3.5, 3.4
    YP = {"heading": 2.95, "coords": 2.2, "x": 1.5, "y": 0.8, "subl": -0.05, "s1": -0.6, "s2": -1.2, "resl": -2.55, "res": -3.1}
    TITLE_AT = None
GC = np.array([(GL + GR) / 2, (GB + GT) / 2])
BG = "#070B16"
PLOT = "#0A1020"
CYAN = "#66F0FF"
YELLOW = "#FFE66D"
MAGENTA = "#FF70E1"
WHITE = "#F4F7FB"
MUTED = "#6B7A99"
GRID = "#1B2740"
FONT = "Segoe UI"
TITLE = "#FFD166"


def _precompute_camera():
    n = int(np.ceil(TOTAL * FPS_CAM)) + 1
    ts = np.linspace(0, TOTAL, n)
    cx = np.zeros(n)
    cy = np.zeros(n)
    req = np.zeros(n)
    for i, t in enumerate(ts):
        x0, x1, y0, y1 = box_at(t)
        bw = (x1 - x0) * 1.22 + 0.5
        bh = (y1 - y0) * 1.22 + 0.5
        cx[i] = (x0 + x1) / 2
        cy[i] = (y0 + y1) / 2
        req[i] = min((GR - GL) / bw, (GT - GB) / bh)
    logs = np.log(req)
    k = max(2, int(0.6 * FPS_CAM))
    kern = np.exp(-0.5 * (np.arange(-2 * k, 2 * k + 1) / (k / 2)) ** 2)
    kern /= kern.sum()

    def smooth(a):
        return np.convolve(np.pad(a, 2 * k, mode="edge"), kern, mode="valid")

    return ts, smooth(cx), smooth(cy), np.minimum(np.exp(smooth(logs)), req)


CAM_T, CAM_CX, CAM_CY, CAM_S = _precompute_camera()


def cam_at(tt):
    return (float(np.interp(tt, CAM_T, CAM_CX)), float(np.interp(tt, CAM_T, CAM_CY)), float(np.interp(tt, CAM_T, CAM_S)))


def to_screen(xw, yw, cam):
    cx, cy, s = cam
    return np.array([GC[0] + s * (xw - cx), GC[1] + s * (yw - cy), 0.0])


def world_bounds(cam):
    cx, cy, s = cam
    return (cx + (GL - GC[0]) / s, cx + (GR - GC[0]) / s, cy + (GB - GC[1]) / s, cy + (GT - GC[1]) / s)


def nice_ticks(lo, hi, target=6):
    span = hi - lo
    if span <= 0 or not np.isfinite(span):
        return []
    raw = span / target
    base = 10 ** np.floor(np.log10(raw))
    step = next(m * base for m in (1, 2, 5, 10) if m * base >= raw)
    v = np.ceil(lo / step) * step
    out = []
    while v <= hi and len(out) < 14:
        if abs(v) > step * 1e-6:
            out.append(float(v))
        v += step
    return out


def fmt_tick(v):
    if abs(v) >= 1e4 or abs(v) < 1e-2:
        return f"{v:.0e}".replace("-", "−")
    return f"{v:g}".replace("-", "−")


def fmt_num(v):
    if not np.isfinite(v):
        return "undefined"
    if abs(v) < 5e-4:
        v = 0.0
    if abs(v) >= 1e5:
        return f"{v:.3e}".replace("-", "−")
    return f"{v:.3f}".replace("-", "−")


DISPLAY = re.sub(r"\*\*", "^", SPEC["expr"]).strip()
SUBST_TEMPLATE = re.sub(r"(?<![A-Za-z])x(?![A-Za-z])", "{X}", DISPLAY)


def substituted(xval):
    return "y = " + SUBST_TEMPLATE.replace("{X}", "(" + fmt_num(xval) + ")")


def cross_point(i):
    x = CROSSINGS[i]
    return x, float(f(x))


def make_intro():
    bg = Rectangle(width=FW, height=FH, stroke_width=0, fill_color=BG, fill_opacity=1)
    head = Text("Welcome", font=FONT, font_size=56, color=TITLE)
    name = Text(SPEC.get("title", "")[:90], font=FONT, font_size=34, color=WHITE)
    lines = [head]
    channel = (SPEC.get("channel") or "").strip()
    if channel:
        lines.append(Text("to " + channel, font=FONT, font_size=36, color=WHITE))
    lines.append(name)
    used = (SPEC.get("used_in") or "").strip()
    if used:
        for ln in textwrap.wrap("Where it is used: " + used, 70)[:3]:
            lines.append(Text(ln, font=FONT, font_size=26, color=MUTED))
    g = VGroup(*lines).arrange(DOWN, buff=0.35)
    if g.width > FW - 1.5:
        g.scale((FW - 1.5) / g.width)
    return VGroup(bg, g)


class EquationSweep(Scene):
    def construct(self):
        self.camera.background_color = BG
        tt = ValueTracker(0.0)

        # glyphs are made once per character (creating text is slow), numbers and expressions are built from copies
        glyphs = {}

        def glyph(ch):
            if ch not in glyphs:
                if ch == " ":
                    glyphs[ch] = Rectangle(width=0.2, height=0.01, stroke_width=0, fill_opacity=0)
                else:
                    glyphs[ch] = Text(ch, font=FONT, font_size=24, color=WHITE)
            return glyphs[ch]

        def make_text(s, colour, scale=1.0):
            parts = []
            for ch in s:
                g = glyph(ch).copy()
                g.set_color(colour)
                parts.append(g)
            if not parts:
                parts = [glyph(" ").copy()]
            return VGroup(*parts).arrange(RIGHT, buff=0.01).scale(scale)

        plot = Rectangle(width=GR - GL, height=GT - GB, stroke_width=0, fill_color=PLOT, fill_opacity=1)
        plot.move_to([GC[0], GC[1], 0])
        self.add(plot)

        grid_lines = [Line(np.zeros(3), np.zeros(3), stroke_color=GRID, stroke_width=1) for _ in range(30)]
        for g in grid_lines:
            g.set_opacity(0)
            self.add(g)

        def place_grid(_m=None):
            cam = cam_at(tt.get_value())
            x0, x1, y0, y1 = world_bounds(cam)
            lines = [(v, "v") for v in nice_ticks(x0, x1)] + [(v, "h") for v in nice_ticks(y0, y1)]
            for i, g in enumerate(grid_lines):
                if i < len(lines):
                    v, kind = lines[i]
                    if kind == "v":
                        g.put_start_and_end_on(to_screen(v, y0, cam), to_screen(v, y1, cam))
                    else:
                        g.put_start_and_end_on(to_screen(x0, v, cam), to_screen(x1, v, cam))
                    g.set_opacity(1)
                else:
                    g.set_opacity(0)

        grid_holder = VGroup(*grid_lines)
        grid_holder.add_updater(place_grid)
        self.add(grid_holder)

        def axes():
            cam = cam_at(tt.get_value())
            x0, x1, y0, y1 = world_bounds(cam)
            return VGroup(
                Line(to_screen(x0, 0, cam), to_screen(x1, 0, cam), stroke_color=WHITE, stroke_width=1.6),
                Line(to_screen(0, y0, cam), to_screen(0, y1, cam), stroke_color=WHITE, stroke_width=1.6),
            )

        self.add(always_redraw(axes))

        def break_group():
            # The axis stays as it is. At each crossing a burst of sparks scatters out and fades (the hit sound is separate).
            tv = tt.get_value()
            cam = cam_at(tv)
            out = VGroup()
            for i, e in enumerate(EVENTS):
                if e > tv:
                    break
                px, py = cross_point(i)
                p = to_screen(px, py, cam)
                ph = (tv - e) / 1.0
                if ph > 1:
                    continue
                rng = np.random.default_rng(i + 7)
                palette = [WHITE, YELLOW, CYAN, MAGENTA, "#7CFF9B", "#FFB347", "#8AB4FF"]
                ease = 1 - (1 - ph) ** 2
                for k in range(70):
                    a = rng.uniform(0, 2 * np.pi)
                    dirv = np.array([np.cos(a), np.sin(a), 0])
                    reach = rng.uniform(0.25, 1.1)
                    out.add(Dot(p + reach * ease * dirv, radius=rng.uniform(0.025, 0.055), color=palette[k % len(palette)]).set_opacity(1 - ph))
                out.add(Circle(radius=0.05 + 0.25 * ph, stroke_color=YELLOW, stroke_width=2, stroke_opacity=(1 - ph) * 0.9).move_to(p))
            return out

        self.add(always_redraw(break_group))

        pool_x = [make_text("0", MUTED, 20 / 24) for _ in range(14)]
        pool_y = [make_text("0", MUTED, 20 / 24) for _ in range(14)]
        for lab in pool_x + pool_y:
            lab.set_opacity(0)
            lab.text_value = None
            self.add(lab)

        def set_label(lab, text, pos):
            if lab.text_value != text:
                centre = lab.get_center()
                lab.set_submobjects(make_text(text, MUTED, 20 / 24).submobjects)
                lab.text_value = text
                lab.move_to(centre)
            lab.move_to(pos)
            lab.set_opacity(0.9)

        def place_ticks(_m=None):
            cam = cam_at(tt.get_value())
            x0, x1, y0, y1 = world_bounds(cam)
            xt = [v for v in nice_ticks(x0, x1) if x0 < v < x1]
            yt = [v for v in nice_ticks(y0, y1) if y0 < v < y1]
            for i, lab in enumerate(pool_x):
                if i < len(xt) and y0 < 0 < y1:
                    set_label(lab, fmt_tick(xt[i]), to_screen(xt[i], 0, cam) + np.array([0, -0.28, 0]))
                else:
                    lab.set_opacity(0)
            for i, lab in enumerate(pool_y):
                if i < len(yt) and x0 < 0 < x1:
                    set_label(lab, fmt_tick(yt[i]), to_screen(0, yt[i], cam) + np.array([-0.3, 0, 0]))
                else:
                    lab.set_opacity(0)

        tick_holder = VGroup(*(pool_x + pool_y))
        tick_holder.add_updater(place_ticks)
        self.add(tick_holder)

        def curve_points(tv, cam, n=400):
            ws = curve_w_samples(w_at(tv), n)
            xs = x_of_array(ws)
            ys = np.asarray(f(xs), dtype=float) * np.ones_like(xs)
            return [to_screen(x, y, cam) for x, y in zip(xs, ys)]

        def curve_glow():
            tv = tt.get_value()
            m = VMobject(stroke_color=CYAN, stroke_width=10, stroke_opacity=0.16)
            m.set_points_as_corners(curve_points(tv, cam_at(tv)))
            return m

        def curve():
            tv = tt.get_value()
            m = VMobject(stroke_color=CYAN, stroke_width=3.4)
            m.set_points_as_corners(curve_points(tv, cam_at(tv)))
            return m

        def trail():
            tv = tt.get_value()
            cam = cam_at(tv)
            wc = w_at(tv)
            ws = np.linspace(max(W0, wc - 0.25), wc, 30)
            xs = x_of_array(ws)
            pts = [to_screen(x, float(f(x)) * 1.0, cam) for x in xs]
            m = VMobject(stroke_color=WHITE, stroke_width=5, stroke_opacity=0.9)
            m.set_points_as_corners(pts if len(pts) > 1 else [pts[0], pts[0] + np.array([1e-4, 0, 0])])
            return m

        self.add(always_redraw(curve_glow), always_redraw(curve), always_redraw(trail))

        def point_pos():
            tv = tt.get_value()
            x = x_at(tv)
            return to_screen(x, float(f(x)), cam_at(tv))

        def point_glow():
            return Circle(radius=0.26, stroke_width=0, fill_color=YELLOW, fill_opacity=0.22).move_to(point_pos())

        def point():
            return Dot(point_pos(), radius=0.095, color=YELLOW).set_stroke(WHITE, width=1.6)

        def guides():
            tv = tt.get_value()
            cam = cam_at(tv)
            x = x_at(tv)
            y = float(f(x))
            p = to_screen(x, y, cam)
            return VGroup(
                DashedLine(p, to_screen(x, 0, cam), dash_length=0.09, stroke_color=YELLOW, stroke_width=1.2, stroke_opacity=0.75),
                DashedLine(p, to_screen(0, y, cam), dash_length=0.09, stroke_color=YELLOW, stroke_width=1.2, stroke_opacity=0.75),
            )

        def ring():
            tv = tt.get_value()
            i, ph = hold_index(tv)
            if i is None:
                return Circle(radius=0.01, stroke_opacity=0).move_to(point_pos())
            colour = MAGENTA if i % 2 == 0 else CYAN
            return Circle(radius=0.14 + 0.55 * ph, stroke_color=colour, stroke_width=2.4, stroke_opacity=1 - ph).move_to(point_pos())

        self.add(always_redraw(point_glow), always_redraw(guides), always_redraw(point), always_redraw(ring))

        title = Text(SPEC.get("title", "")[:70], font=FONT, font_size=22, color=TITLE)
        title.move_to(TITLE_AT if TITLE_AT else [GL + 0.2 + title.width / 2, GT - 0.3, 0])
        self.add(title)

        # ------------------------------------------------ fixed calculation panel
        panel = RoundedRectangle(width=PR - PL, height=PT - PB, corner_radius=0.18, stroke_color="#2A3A5C", stroke_width=1.4, fill_color="#0C1426", fill_opacity=1)
        panel.move_to([(PL + PR) / 2, (PB + PT) / 2, 0])
        self.add(panel)
        left = PL + 0.3

        def label(text, y, colour=WHITE, size=20):
            t = Text(text, font=FONT, font_size=size, color=colour)
            t.move_to([left + t.width / 2, y, 0])
            return t

        self.add(label("LIVE CALCULATION", YP["heading"], CYAN, 26))
        self.add(label("CURRENT COORDINATES", YP["coords"], MUTED, 18))
        self.add(label("SUBSTITUTE INTO EQUATION", YP["subl"], MUTED, 18))
        self.add(label("RESULT", YP["resl"], MUTED, 18))

        def dn(value_fn, colour):
            state = {"s": None}
            d = make_text(fmt_num(value_fn()), colour)
            state["s"] = fmt_num(value_fn())

            def upd(m):
                s = fmt_num(value_fn())
                if s != state["s"]:
                    state["s"] = s
                    centre = m.get_center()
                    m.set_submobjects(make_text(s, colour).submobjects)
                    m.move_to(centre)

            d.add_updater(upd)
            return d

        def dyn_text(text_fn, colour, scale, left_x, y):
            """Text that follows text_fn(); it is rebuilt only when it changes and stays left-aligned at (left_x, y)."""
            state = {"s": None}
            d = make_text(text_fn(), colour, scale)
            d.move_to([left_x + d.width / 2, y, 0])
            state["s"] = text_fn()

            def upd(m):
                s = text_fn()
                if s != state["s"]:
                    state["s"] = s
                    m.set_submobjects(make_text(s, colour, scale).submobjects)
                    m.move_to([left_x + m.width / 2, y, 0])

            d.add_updater(upd)
            return d

        def row(parts, y):
            g = VGroup(*parts).arrange(RIGHT, buff=0.05, aligned_edge=DOWN)
            g.shift([left, y, 0] - g.get_left())
            return g

        def tx(s, colour=WHITE, size=24):
            return Text(s, font=FONT, font_size=size, color=colour)

        # Live rows are rebuilt whole every frame (always_redraw): changing text inside an existing object left
        # the old digits behind in the video.
        def coord_row(name, colour, value_fn, y):
            return always_redraw(lambda: row([tx(name, WHITE), make_text(fmt_num(value_fn()), colour)], y))

        coord_x = coord_row("x = ", CYAN, lambda: x_at(tt.get_value()), YP["x"])
        coord_y = coord_row("y = ", YELLOW, lambda: float(f(x_at(tt.get_value()))), YP["y"])
        self.add(coord_x, coord_y)

        self.add(always_redraw(lambda: row([make_text(substituted(x_at(tt.get_value())), WHITE, 0.95 if SHORT else 0.6)], YP["s1"])))

        self.add(always_redraw(lambda: row([tx("y = ", WHITE), make_text(fmt_num(float(f(x_at(tt.get_value())))), YELLOW)], YP["res"])))

        def highlight():
            i, _ph = hold_index(tt.get_value())
            if i is None:
                return Rectangle(width=0.01, height=0.01, stroke_opacity=0).move_to([left + 1.5, (YP["x"] + YP["y"]) / 2, 0])
            colour = YELLOW if i % 2 == 0 else MAGENTA
            return SurroundingRectangle(VGroup(coord_x, coord_y), color=colour, buff=0.12, corner_radius=0.08, stroke_width=2.2)

        self.add(always_redraw(highlight))

        intro = make_intro()
        self.add(intro)
        self.wait(INTRO - 1.0)
        self.play(FadeOut(intro), run_time=1.0)
        self.play(tt.animate.set_value(TOTAL), run_time=TOTAL, rate_func=linear)


if __name__ == "__main__":
    print(json.dumps({"total": INTRO + TOTAL, "events": [INTRO + e for e in EVENTS], "crossings": CROSSINGS, "warp": WARP}))
