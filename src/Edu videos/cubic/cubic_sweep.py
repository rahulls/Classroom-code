"""Neon cubic sweep: y = 2x^3 - 5x^2 + 2, traced as x moves from -1.5 to 3.0.

Built from src/Edu videos/prompts/cubic_equation_animation_detailed_prompt.md.
Every frame is computed from the equation: the point, the curve, the guides and the numbers all come from x(t).
Timing is fixed: four 2-second holds at the axis crossings, one hit sound at each arrival (see audio.py).

Run with build.py (it renders, makes the sound and joins them).
"""

import numpy as np
from manim import (
    DOWN, RIGHT, Circle, DashedLine, Dot, Line, Rectangle, RoundedRectangle,
    Scene, SurroundingRectangle, Text, ValueTracker, VGroup, VMobject, always_redraw, linear,
)

# ---------------------------------------------------------------- the maths
R1, R2, R3 = -0.570668, 0.757569, 2.313099  # the three x-axis roots (precise values)
X0, X1 = -1.5, 3.0                          # the sweep
SPEED = 0.22                                 # units of x per second while moving
HOLD = 2.0                                   # seconds at each axis crossing
END_HOLD = 3.0                               # the completed curve, held at the end


def f(x):
    return 2 * x**3 - 5 * x**2 + 2


# Timeline: moves and holds in order. Holds are at R1, (0, 2), R2, R3 in increasing x.
STOPS = [X0, R1, 0.0, R2, R3, X1]
HOLD_X = [R1, 0.0, R2, R3]
SEGMENTS = []  # ("move", xa, xb, t0, t1) or ("hold", x, t0, t1, i)
EVENTS = []    # arrival times of the four hits
_t = 0.0
for _i in range(len(STOPS) - 1):
    _xa, _xb = STOPS[_i], STOPS[_i + 1]
    _d = abs(_xb - _xa) / SPEED
    SEGMENTS.append(("move", _xa, _xb, _t, _t + _d))
    _t += _d
    if _i < len(HOLD_X):
        SEGMENTS.append(("hold", HOLD_X[_i], _t, _t + HOLD, _i))
        EVENTS.append(_t)
        _t += HOLD
TOTAL = _t + END_HOLD


def x_at(tt):
    """The input x at time tt (seconds)."""
    for seg in SEGMENTS:
        if seg[0] == "move":
            _, xa, xb, t0, t1 = seg
            if tt <= t1:
                u = min(max((tt - t0) / (t1 - t0), 0.0), 1.0)
                return xa + (xb - xa) * u
        else:
            _, x, t0, t1, _i = seg
            if tt <= t1:
                return x
    return X1


def hold_index(tt):
    """Which crossing the point is holding on right now (or None)."""
    for seg in SEGMENTS:
        if seg[0] == "hold" and seg[2] <= tt <= seg[3]:
            return seg[4], (tt - seg[2]) / HOLD
    return None, 0.0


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


def view(tt):
    """The camera for time tt: the centre (world) and the scale (screen units per world unit).

    The view always holds the origin, the point and the whole drawn part of the curve, with a margin.
    Equal scale on both axes keeps the curve true to its shape.
    """
    xc = x_at(tt)
    xs = np.linspace(X0, xc, 240) if xc > X0 + 1e-9 else np.array([X0])
    ys = f(xs)
    bx0, bx1 = min(0.0, xs.min()), max(0.0, xs.max())
    by0, by1 = min(0.0, ys.min()), max(0.0, ys.max())
    bw = (bx1 - bx0) * 1.22 + 0.5
    bh = (by1 - by0) * 1.22 + 0.5
    s = min((GR - GL) / bw, (GT - GB) / bh)
    return (bx0 + bx1) / 2, (by0 + by1) / 2, s


def to_screen(xw, yw, cam):
    cx, cy, s = cam
    return np.array([GC[0] + s * (xw - cx), GC[1] + s * (yw - cy), 0.0])


def world_bounds(cam):
    cx, cy, s = cam
    return (cx + (GL - GC[0]) / s, cx + (GR - GC[0]) / s, cy + (GB - GC[1]) / s, cy + (GT - GC[1]) / s)


class CubicSweep(Scene):
    def construct(self):
        self.camera.background_color = BG
        tt = ValueTracker(0.0)

        # plot area
        plot = Rectangle(width=GR - GL, height=GT - GB, stroke_width=0, fill_color=PLOT, fill_opacity=1)
        plot.move_to([GC[0], GC[1], 0])
        self.add(plot)

        # grid lines at whole numbers, redrawn with the camera
        def grid():
            cam = view(tt.get_value())
            x0, x1, y0, y1 = world_bounds(cam)
            g = VGroup()
            for k in range(int(np.ceil(x0)), int(np.floor(x1)) + 1):
                a, b = to_screen(k, y0, cam), to_screen(k, y1, cam)
                g.add(Line(a, b, stroke_color=GRID, stroke_width=1))
            for k in range(int(np.ceil(y0)), int(np.floor(y1)) + 1):
                a, b = to_screen(x0, k, cam), to_screen(x1, k, cam)
                g.add(Line(a, b, stroke_color=GRID, stroke_width=1))
            return g

        self.add(always_redraw(grid))

        # axes
        def axes():
            cam = view(tt.get_value())
            x0, x1, y0, y1 = world_bounds(cam)
            return VGroup(
                Line(to_screen(x0, 0, cam), to_screen(x1, 0, cam), stroke_color=WHITE, stroke_width=1.6),
                Line(to_screen(0, y0, cam), to_screen(0, y1, cam), stroke_color=WHITE, stroke_width=1.6),
            )

        self.add(always_redraw(axes))

        # tick labels: created once, moved by an updater, hidden when outside the plot area
        tick_specs = [("x", k) for k in (-1, 1, 2, 3)] + [("y", k) for k in (-15, -10, -5, 5, 10)]
        ticks = []
        for axis, k in tick_specs:
            lab = Text(str(k), font=FONT, font_size=20, color=MUTED)
            ticks.append((axis, k, lab))

        def place_ticks(_m):
            cam = view(tt.get_value())
            x0, x1, y0, y1 = world_bounds(cam)
            for axis, k, lab in ticks:
                if axis == "x":
                    p = to_screen(k, 0, cam) + np.array([0, -0.28, 0])
                    vis = x0 < k < x1 and y0 < 0 < y1
                else:
                    p = to_screen(0, k, cam) + np.array([-0.3, 0, 0])
                    vis = y0 < k < y1 and x0 < 0 < x1
                lab.move_to(p)
                lab.set_opacity(0.9 if vis else 0.0)

        tick_group = VGroup(*[lab for _a, _k, lab in ticks])
        tick_group.add_updater(place_ticks)
        self.add(tick_group)

        # the curve: a soft glow under a crisp line, and a brighter short trail behind the point
        def curve_points(xc, cam, n=220):
            xs = np.linspace(X0, xc, n) if xc > X0 + 1e-9 else np.array([X0, X0 + 1e-6])
            return [to_screen(x, f(x), cam) for x in xs]

        def curve_glow():
            tv = tt.get_value()
            cam = view(tv)
            m = VMobject(stroke_color=CYAN, stroke_width=10, stroke_opacity=0.16)
            m.set_points_as_corners(curve_points(x_at(tv), cam))
            return m

        def curve():
            tv = tt.get_value()
            cam = view(tv)
            m = VMobject(stroke_color=CYAN, stroke_width=3.4)
            m.set_points_as_corners(curve_points(x_at(tv), cam))
            return m

        def trail():
            tv = tt.get_value()
            cam = view(tv)
            xc = x_at(tv)
            m = VMobject(stroke_color=WHITE, stroke_width=5, stroke_opacity=0.9)
            xs = np.linspace(max(X0, xc - 0.35), xc, 40)
            m.set_points_as_corners([to_screen(x, f(x), cam) for x in xs] if xc - X0 > 1e-6 else [to_screen(X0, f(X0), cam)] * 2)
            return m

        self.add(always_redraw(curve_glow), always_redraw(curve), always_redraw(trail))

        # the moving point, its glow, the dashed guides to each axis, and the crossing rings
        def point_glow():
            tv = tt.get_value()
            cam = view(tv)
            x = x_at(tv)
            return Circle(radius=0.26, stroke_width=0, fill_color=YELLOW, fill_opacity=0.22).move_to(to_screen(x, f(x), cam))

        def point():
            tv = tt.get_value()
            cam = view(tv)
            x = x_at(tv)
            return Dot(to_screen(x, f(x), cam), radius=0.095, color=YELLOW).set_stroke(WHITE, width=1.6)

        def guides():
            tv = tt.get_value()
            cam = view(tv)
            x = x_at(tv)
            y = f(x)
            p = to_screen(x, y, cam)
            on_x_axis = to_screen(x, 0, cam)
            on_y_axis = to_screen(0, y, cam)
            return VGroup(
                DashedLine(p, on_x_axis, dash_length=0.09, stroke_color=YELLOW, stroke_width=1.2, stroke_opacity=0.75),
                DashedLine(p, on_y_axis, dash_length=0.09, stroke_color=YELLOW, stroke_width=1.2, stroke_opacity=0.75),
            )

        def ring():
            tv = tt.get_value()
            cam = view(tv)
            i, ph = hold_index(tv)
            x = x_at(tv)
            if i is None:
                return Circle(radius=0.01, stroke_opacity=0).move_to(to_screen(x, f(x), cam))
            colour = MAGENTA if i != 1 else CYAN
            return Circle(radius=0.14 + 0.55 * ph, stroke_color=colour, stroke_width=2.4, stroke_opacity=1 - ph).move_to(to_screen(x, f(x), cam))

        self.add(always_redraw(point_glow), always_redraw(guides), always_redraw(point), always_redraw(ring))

        # ------------------------------------------------ fixed calculation panel (never moves with the camera)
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

        def fmt(v):
            if abs(v) < 0.0005:
                v = 0.0  # no "minus zero" on screen
            return f"{v:.3f}".replace("-", "\u2212")

        def dn(value_fn, colour):
            # plain Text, rebuilt only when the shown digits change (DecimalNumber needs LaTeX, which is not installed)
            state = {"s": None}
            d = Text(fmt(value_fn()), font=FONT, font_size=24, color=colour)
            state["s"] = fmt(value_fn())

            def upd(m):
                s = fmt(value_fn())
                if s != state["s"]:
                    state["s"] = s
                    centre = m.get_center()
                    m.become(Text(s, font=FONT, font_size=24, color=colour))
                    m.move_to(centre)

            d.add_updater(upd)
            return d

        def row(parts, y):
            g = VGroup(*parts)

            def place(m):
                m.arrange(RIGHT, buff=0.05, aligned_edge=DOWN)
                m.move_to([0, 0, 0])
                m.shift([left, y, 0] - m.get_left() + np.array([0, 0, 0]))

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

        # highlight the coordinate values while the point sits on an axis
        def highlight():
            i, _ph = hold_index(tt.get_value())
            if i is None:
                return Rectangle(width=0.01, height=0.01, stroke_opacity=0).move_to([left + 1.5, 1.15, 0])
            colour = YELLOW if i != 1 else MAGENTA
            return SurroundingRectangle(VGroup(coord_x, coord_y), color=colour, buff=0.12, corner_radius=0.08, stroke_width=2.2)

        self.add(always_redraw(highlight))

        # ------------------------------------------------ run the sweep, holds and final zoom-out
        # no lead-in or tail, so the picture and the sound share one clock (see audio.py)
        self.play(tt.animate.set_value(TOTAL), run_time=TOTAL, rate_func=linear)


if __name__ == "__main__":
    print("total seconds", TOTAL, "events", EVENTS)
