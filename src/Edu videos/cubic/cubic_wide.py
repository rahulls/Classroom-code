"""Neon cubic sweep over a wide range: y = 2x^3 - 5x^2 + 2 traced from x = -1000 to x = +1000.

Same look and rules as cubic_sweep.py (see the prompt in src/Edu videos/prompts/), with three changes for large x:
- The sweep runs at a steady rate in u, where x = sinh(u). Near the origin x moves at about the same rate as u,
  so the four crossings get the same care; far out, x moves fast, which keeps the whole run near 37 seconds.
- The curve is sampled in u as well, so it is smooth both near the origin and far away.
- Tick labels, grid and numbers adapt to the zoom. Very large values are shown in scientific notation.

Run with build_wide.py (it renders, makes the sound and joins them).
"""

import numpy as np
from manim import (
    DOWN, RIGHT, Circle, DashedLine, Dot, Line, Rectangle, RoundedRectangle,
    Scene, SurroundingRectangle, Text, ValueTracker, VGroup, VMobject, always_redraw, linear,
)

# ---------------------------------------------------------------- the maths
R1, R2, R3 = -0.570668, 0.757569, 2.313099  # the three x-axis roots (precise values)
X0, X1 = -1000.0, 1000.0                     # the sweep
U_SPEED = 0.6                                # steady rate in u (u = asinh x)
HOLD = 2.0                                   # seconds at each axis crossing
END_HOLD = 3.0                               # the completed curve, held at the end
FPS_CAM = 60                                 # camera is precomputed at this rate


def f(x):
    return 2 * x**3 - 5 * x**2 + 2


def u_of(x):
    return float(np.arcsinh(x))


def x_of(u):
    return float(np.sinh(u))


# Timeline: moves and holds in order, with the holds at the crossings in increasing x.
STOPS = [X0, R1, 0.0, R2, R3, X1]
HOLD_X = [R1, 0.0, R2, R3]
SEGMENTS = []  # ("move", ua, ub, t0, t1) or ("hold", u, t0, t1, i)  -- all in u
EVENTS = []    # arrival times of the four hits
_t = 0.0
for _i in range(len(STOPS) - 1):
    _ua, _ub = u_of(STOPS[_i]), u_of(STOPS[_i + 1])
    _d = abs(_ub - _ua) / U_SPEED
    SEGMENTS.append(("move", _ua, _ub, _t, _t + _d))
    _t += _d
    if _i < len(HOLD_X):
        SEGMENTS.append(("hold", u_of(HOLD_X[_i]), _t, _t + HOLD, _i))
        EVENTS.append(_t)
        _t += HOLD
TOTAL = _t + END_HOLD


def u_at(tt):
    for seg in SEGMENTS:
        if seg[0] == "move":
            _, ua, ub, t0, t1 = seg
            if tt <= t1:
                k = min(max((tt - t0) / (t1 - t0), 0.0), 1.0)
                return ua + (ub - ua) * k
        else:
            _, u, t0, t1, _i = seg
            if tt <= t1:
                return u
    return u_of(X1)


def x_at(tt):
    """The input x at time tt (seconds)."""
    return x_of(u_at(tt))


def hold_index(tt):
    """Which crossing the point is holding on right now (or None)."""
    for seg in SEGMENTS:
        if seg[0] == "hold" and seg[2] <= tt <= seg[3]:
            return seg[4], (tt - seg[2]) / HOLD
    return None, 0.0


def curve_u_samples(uc, n=400):
    """u values for the drawn curve from the start to u = uc (dense near the origin, sparse far out)."""
    ua = u_of(X0)
    if uc <= ua + 1e-9:
        return np.array([ua, ua + 1e-6])
    return np.linspace(ua, uc, n)


def box_at(tt):
    """The region the camera must show at time tt: the origin and the whole drawn curve, as (x0, x1, y0, y1)."""
    us = curve_u_samples(u_at(tt))
    xs = np.sinh(us)
    ys = f(xs)
    return min(0.0, xs.min()), max(0.0, xs.max()), min(0.0, ys.min()), max(0.0, ys.max())


# ---------------------------------------------------------------- layout (Manim units; frame is about 14.2 x 8)
GL, GR, GB, GT = -7.0, 2.2, -3.4, 3.4       # the graph area (left 65 per cent of the width)
GC = np.array([(GL + GR) / 2, (GB + GT) / 2])
PL, PR, PB, PT = 2.6, 6.9, -3.5, 3.4         # the fixed calculation panel

BG = "#070B16"
PLOT = "#0A1020"
CYAN = "#66F0FF"
YELLOW = "#FFE66D"
MAGENTA = "#FF70E1"
WHITE = "#F4F7FB"
MUTED = "#6B7A99"
GRID = "#1B2740"
FONT = "Arial"


def _precompute_camera():
    """Camera (centre x, centre y, scale) at every 1/FPS_CAM second.

    The scale is the one that fits the box with a margin, then smoothed in log space so the zoom changes
    gently. It is never allowed to zoom out faster than the curve needs (the min with the required scale).
    """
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
    k = int(0.6 * FPS_CAM)  # about 0.6 s of smoothing each way
    kern = np.exp(-0.5 * (np.arange(-2 * k, 2 * k + 1) / (k / 2)) ** 2)
    kern /= kern.sum()

    def smooth(a):
        padded = np.pad(a, 2 * k, mode="edge")
        return np.convolve(padded, kern, mode="valid")

    s_used = np.minimum(np.exp(smooth(logs)), req)
    return ts, smooth(cx), smooth(cy), s_used


CAM_T, CAM_CX, CAM_CY, CAM_S = _precompute_camera()


def cam_at(tt):
    return (
        float(np.interp(tt, CAM_T, CAM_CX)),
        float(np.interp(tt, CAM_T, CAM_CY)),
        float(np.interp(tt, CAM_T, CAM_S)),
    )


def to_screen(xw, yw, cam):
    cx, cy, s = cam
    return np.array([GC[0] + s * (xw - cx), GC[1] + s * (yw - cy), 0.0])


def world_bounds(cam):
    cx, cy, s = cam
    return (cx + (GL - GC[0]) / s, cx + (GR - GC[0]) / s, cy + (GB - GC[1]) / s, cy + (GT - GC[1]) / s)


def nice_ticks(lo, hi, target=6):
    """Round tick positions for [lo, hi]: 1, 2 or 5 times a power of ten, zero left out (the axes meet there)."""
    span = hi - lo
    if span <= 0:
        return []
    raw = span / target
    base = 10 ** np.floor(np.log10(raw))
    step = next(m * base for m in (1, 2, 5, 10) if m * base >= raw)
    first = np.ceil(lo / step) * step
    ticks = []
    v = first
    while v <= hi and len(ticks) < 14:
        if abs(v) > step * 1e-6:
            ticks.append(float(v))
        v += step
    return ticks


def fmt_tick(v):
    if abs(v) >= 1e4 or (abs(v) < 1e-2):
        return f"{v:.0e}".replace("-", "−")
    s = f"{v:g}"
    return s.replace("-", "−")


def fmt_num(v):
    """Numbers on the panel: three decimals, or scientific notation for very large values."""
    if abs(v) < 5e-4:
        v = 0.0  # no "minus zero" on screen
    if abs(v) >= 1e5:
        return f"{v:.3e}".replace("-", "−")
    return f"{v:.3f}".replace("-", "−")


class CubicWide(Scene):
    def construct(self):
        self.camera.background_color = BG
        tt = ValueTracker(0.0)

        # Each character is made once; numbers are built from copies. (Making a new Text for every changed
        # value cost seconds per frame in Pango, so the frames were far too slow.)
        glyphs = {ch: Text(ch, font=FONT, font_size=24, color=WHITE) for ch in "0123456789.-+e\u2212"}

        def make_num(s, colour, scale=1.0):
            parts = []
            for ch in s:
                g = glyphs.get(ch, glyphs["0"]).copy()
                g.set_color(colour)
                parts.append(g)
            grp = VGroup(*parts).arrange(RIGHT, buff=0.01)
            return grp.scale(scale)

        plot = Rectangle(width=GR - GL, height=GT - GB, stroke_width=0, fill_color=PLOT, fill_opacity=1)
        plot.move_to([GC[0], GC[1], 0])
        self.add(plot)

        # grid: a pool of lines, placed at the current tick positions
        grid_lines = [Line(ORIGIN_PT, ORIGIN_PT, stroke_color=GRID, stroke_width=1) for _ in range(30)]
        for g in grid_lines:
            g.set_opacity(0)
            self.add(g)

        def place_grid(_m=None):
            cam = cam_at(tt.get_value())
            x0, x1, y0, y1 = world_bounds(cam)
            lines = [(x, "v") for x in nice_ticks(x0, x1)] + [(y, "h") for y in nice_ticks(y0, y1)]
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

        # axes, always through the origin
        def axes():
            cam = cam_at(tt.get_value())
            x0, x1, y0, y1 = world_bounds(cam)
            return VGroup(
                Line(to_screen(x0, 0, cam), to_screen(x1, 0, cam), stroke_color=WHITE, stroke_width=1.6),
                Line(to_screen(0, y0, cam), to_screen(0, y1, cam), stroke_color=WHITE, stroke_width=1.6),
            )

        self.add(always_redraw(axes))

        # tick labels: a pool of Text objects, re-used and re-written only when their text changes
        pool_x = [make_num("0", MUTED, 20 / 24) for _ in range(14)]
        pool_y = [make_num("0", MUTED, 20 / 24) for _ in range(14)]
        for lab in pool_x + pool_y:
            lab.set_opacity(0)
            self.add(lab)

        def set_label(lab, text, pos):
            if lab.text_value != text:
                centre = lab.get_center()
                lab.set_submobjects(make_num(text, MUTED, 20 / 24).submobjects)
                lab.text_value = text
                lab.move_to(centre)
            lab.move_to(pos)
            lab.set_opacity(0.9)

        for lab in pool_x + pool_y:
            lab.text_value = None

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

        # the curve, sampled in u so it is smooth near the origin and far out
        def curve_points(tv, cam, n=400):
            us = curve_u_samples(u_at(tv), n)
            xs = np.sinh(us)
            return [to_screen(x, f(x), cam) for x in xs]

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
            uc = u_at(tv)
            m = VMobject(stroke_color=WHITE, stroke_width=5, stroke_opacity=0.9)
            us = np.linspace(max(u_of(X0), uc - 0.25), uc, 30)
            pts = [to_screen(x, f(x), cam) for x in np.sinh(us)]
            m.set_points_as_corners(pts if len(pts) > 1 else [pts[0], pts[0] + np.array([1e-4, 0, 0])])
            return m

        self.add(always_redraw(curve_glow), always_redraw(curve), always_redraw(trail))

        def point_pos():
            tv = tt.get_value()
            x = x_at(tv)
            return to_screen(x, f(x), cam_at(tv))

        def point_glow():
            return Circle(radius=0.26, stroke_width=0, fill_color=YELLOW, fill_opacity=0.22).move_to(point_pos())

        def point():
            return Dot(point_pos(), radius=0.095, color=YELLOW).set_stroke(WHITE, width=1.6)

        def guides():
            tv = tt.get_value()
            cam = cam_at(tv)
            x = x_at(tv)
            y = f(x)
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
            colour = MAGENTA if i != 1 else CYAN
            return Circle(radius=0.14 + 0.55 * ph, stroke_color=colour, stroke_width=2.4, stroke_opacity=1 - ph).move_to(point_pos())

        self.add(always_redraw(point_glow), always_redraw(guides), always_redraw(point), always_redraw(ring))

        # ------------------------------------------------ fixed calculation panel
        panel = RoundedRectangle(width=PR - PL, height=PT - PB, corner_radius=0.18, stroke_color="#2A3A5C", stroke_width=1.4, fill_color="#0C1426", fill_opacity=1)
        panel.move_to([(PL + PR) / 2, (PB + PT) / 2, 0])
        self.add(panel)
        left = PL + 0.3

        def label(text, y, colour=WHITE, size=20):
            t = Text(text, font=FONT, font_size=size, color=colour)
            t.move_to([left + t.width / 2, y, 0])
            return t

        self.add(label("LIVE CALCULATION", 2.95, CYAN, 26))
        self.add(label("CURRENT COORDINATES", 2.2, MUTED, 18))
        self.add(label("SUBSTITUTE INTO EQUATION", -0.05, MUTED, 18))
        self.add(label("RESULT", -2.55, MUTED, 18))

        def dn(value_fn, colour):
            """A number that follows value_fn(); the Text is rebuilt only when its digits change."""
            state = {"s": None}
            d = make_num(fmt_num(value_fn()), colour)
            state["s"] = fmt_num(value_fn())

            def upd(m):
                s = fmt_num(value_fn())
                if s != state["s"]:
                    state["s"] = s
                    centre = m.get_center()
                    m.set_submobjects(make_num(s, colour).submobjects)
                    m.move_to(centre)

            d.add_updater(upd)
            return d

        def row(parts, y):
            g = VGroup(*parts)

            def place(m):
                m.arrange(RIGHT, buff=0.05, aligned_edge=DOWN)
                m.shift([left, y, 0] - m.get_left())

            g.add_updater(place)
            g.update()
            return g

        def tx(s, colour=WHITE, size=24):
            return Text(s, font=FONT, font_size=size, color=colour)

        x_val = dn(lambda: x_at(tt.get_value()), CYAN)
        y_val = dn(lambda: f(x_at(tt.get_value())), YELLOW)
        coord_x = row([tx("x = ", WHITE), x_val], 1.5)
        coord_y = row([tx("y = ", WHITE), y_val], 0.8)
        self.add(coord_x, coord_y)

        s1 = row([tx("2 × (", WHITE), dn(lambda: x_at(tt.get_value()), CYAN), tx(")³", WHITE)], -0.6)
        s2 = row([tx("− 5 × (", WHITE), dn(lambda: x_at(tt.get_value()), CYAN), tx(")²", WHITE)], -1.2)
        s3 = row([tx("+ 2", WHITE)], -1.8)
        self.add(s1, s2, s3)

        r = row([tx("y = ", WHITE), dn(lambda: f(x_at(tt.get_value())), YELLOW)], -3.1)
        self.add(r)

        def highlight():
            i, _ph = hold_index(tt.get_value())
            if i is None:
                return Rectangle(width=0.01, height=0.01, stroke_opacity=0).move_to([left + 1.5, 1.15, 0])
            colour = YELLOW if i != 1 else MAGENTA
            return SurroundingRectangle(VGroup(coord_x, coord_y), color=colour, buff=0.12, corner_radius=0.08, stroke_width=2.2)

        self.add(always_redraw(highlight))

        # ------------------------------------------------ run the sweep, holds and final view
        self.play(tt.animate.set_value(TOTAL), run_time=TOTAL, rate_func=linear)


ORIGIN_PT = np.array([0.0, 0.0, 0.0])


if __name__ == "__main__":
    print("total seconds", round(TOTAL, 3), "events", [round(e, 3) for e in EVENTS])
