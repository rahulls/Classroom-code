"""Deriving the trig sum identities with Euler's formula, on one whiteboard.

Layout (1920 x 1080, everything stays on the board):
  top     title + the problem (the two identities to prove)
  left    the derivation, steps 1-8, written one at a time
  right   the unit-circle diagram (top) and the multiplication grid (bottom), updated with each step
Run through make.py (it records the narration first): make.py euler_sum
"""
import math, os, pathlib, sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from manim import (Arc, Arrow, Circle, Create, DashedLine, Dot, FadeIn, FadeOut, Indicate, Line as MLine, Rectangle,
                   SurroundingRectangle, Transform, ValueTracker, VGroup, Write, always_redraw, config, DEGREES, LEFT, RIGHT,
                   UP, DOWN, ORIGIN)
from wb import (Board, Math, Text, Timed, BLUE, GREEN, GREY, INK, ORANGE, RED, SOFT, VIOLET)

work = pathlib.Path(os.environ["WB_WORK"])
config.pixel_width, config.pixel_height, config.frame_rate = 1920, 1080, 30
config.media_dir = str(work / "media")
config.video_dir = str(work / "media" / "videos")
config.partial_movie_dir = str(work / "media" / "partial")
config.output_file = "board"
config.disable_caching = True
config.background_color = "#2d3035"

# ------------------------------------------------------------------ layout
X_NUM, X_TEXT = -6.62, -6.25         # step number circles, then the step's maths
X_RIGHT_EDGE = 1.32                  # end of the derivation column (equation tags end here)
X_DIVIDE = 1.58                      # the line between the two halves of the board
Y_TOP = 2.0                         # first step's baseline
FS = 22                              # maths size in the derivation
LH = 0.41                            # line height
GAP = 0.05                           # extra space between steps

C = np.array([4.38, 0.62, 0])        # unit circle centre
R = 1.3                              # its radius
A_DEG, B_DEG = 15, 45                # the two angles drawn (A + B = 60°)


def pt(deg, r=R):
    a = deg * DEGREES
    return C + r * np.array([math.cos(a), math.sin(a), 0])


def arrow(deg, color, width=5):
    return Arrow(C, pt(deg), buff=0, color=color, stroke_width=width, max_tip_length_to_length_ratio=0.12, max_stroke_width_to_length_ratio=8)


def shadows(deg, cos_label, sin_label, size=16):
    """The point's horizontal shadow (red, along the real axis) and vertical shadow (violet)."""
    foot = C + np.array([R * math.cos(deg * DEGREES), 0, 0])
    tip = pt(deg)
    cos_line = MLine(C, foot, color=RED, stroke_width=7)
    sin_line = MLine(foot, tip, color=VIOLET, stroke_width=7)
    drop = DashedLine(tip, foot, color=GREY, stroke_width=2, dash_length=0.06)
    cl = Math(cos_label, size, RED)
    cl.place((C[0] + foot[0]) / 2 - cl.width_units / 2, C[1] - 0.32)
    sl = Math(sin_label, size, VIOLET)
    sl.place(foot[0] + 0.1, (C[1] + tip[1]) / 2 - 0.06)
    return VGroup(drop, cos_line, sin_line, cl, sl)


class Euler(Timed):
    def construct(self):
        self.add(Board())

        # ---------------------------------------------------------- 0. the problem
        title = Text("Deriving the Trig Sum Identities with Euler's Formula", 30, INK, "head")
        title.place(-title.width_units / 2, 3.38)
        prove = Text("Prove:", 19, SOFT)
        id1 = Math("cos(A + B) = cos A cos B − sin A sin B", 19)
        amp = Text("and", 19, SOFT)
        id2 = Math("sin(A + B) = sin A cos B + cos A sin B", 19)
        gap, tickw = 0.22, 0.32                     # room for the ✓ after each identity
        total = prove.width_units + gap + id1.width_units + tickw + gap + amp.width_units + gap + id2.width_units + tickw
        x = -total / 2
        for m, extra in ((prove, gap), (id1, tickw + gap), (amp, gap), (id2, tickw)):
            m.place(x, 2.74)
            x += m.width_units + extra
        rule = MLine(np.array([-6.75, 2.42, 0]), np.array([6.75, 2.42, 0]), color="#d1d5db", stroke_width=2)
        divide = MLine(np.array([X_DIVIDE, 2.3, 0]), np.array([X_DIVIDE, -3.75, 0]), color="#d1d5db", stroke_width=2)

        t = self.beat("problem")
        self.go(t + 0.1, Write(title), rt=1.6)
        self.go(self.cue("problem", "Prove"), FadeIn(prove), Write(id1), rt=2.2)
        self.go(self.cue("problem", "And"), FadeIn(amp), Write(id2), rt=2.2)
        self.go(self.cue("problem", "We"), Create(rule), Create(divide), rt=1.0)
        self.snap("0-problem")

        # the diagram's axes and circle (empty until step 1)
        x_axis = Arrow(C + LEFT * 1.75, C + RIGHT * 1.85, buff=0, color=SOFT, stroke_width=2.5, max_tip_length_to_length_ratio=0.04)
        y_axis = Arrow(C + DOWN * 1.55, C + UP * 1.62, buff=0, color=SOFT, stroke_width=2.5, max_tip_length_to_length_ratio=0.04)
        re_l = Text("Re", 16, SOFT)
        re_l.place(C[0] + 1.55, C[1] - 0.3)
        im_l = Text("Im", 16, SOFT)
        im_l.place(C[0] + 0.1, C[1] + 1.48)
        circle = Circle(radius=R, color=INK, stroke_width=3).move_to(C)
        one = Math("1", 15, SOFT)
        one.place(C[0] + R - 0.16, C[1] - 0.27)
        self.go(self.cue("problem", "Euler's"), Create(x_axis), Create(y_axis), FadeIn(re_l), FadeIn(im_l), rt=1.2)

        # ---------------------------------------------------------- the derivation lines
        y = [Y_TOP]

        def step(n, markup, tag=None, indent=0.0, first=True):
            """One line of the derivation, under the previous one (with the step's number on its first line)."""
            if first and n > 1:
                y[0] -= GAP
            line = Math(markup, FS)
            line.place(X_TEXT + indent, y[0])
            parts = [line]
            if first:
                num = VGroup(Circle(radius=0.16, color=INK, stroke_width=2).move_to([X_NUM, y[0] + 0.1, 0]))
                d = Text(str(n), 15, INK, "head")
                d.place(X_NUM - d.width_units / 2, y[0] + 0.03)
                num.add(d)
                parts.insert(0, num)
            if tag:
                tg = Math(tag, FS - 2, SOFT)
                tg.place(X_RIGHT_EDGE - tg.width_units, y[0])
                parts.append(tg)
            y[0] -= LH
            return VGroup(*parts), line

        # ---------------------------------------------------------- 1. Euler's formula
        b = "euler"
        s1, l1 = step(1, "e^{iθ} = [c:red]cos θ[/] + i [s:violet]sin θ[/]")
        self.go(self.beat(b) + 0.2, Write(s1), rt=2.0)
        theta = ValueTracker(0.01)
        live = always_redraw(lambda: VGroup(
            shadows(theta.get_value(), "cos θ", "sin θ"),
            arrow(theta.get_value(), INK),
            Dot(pt(theta.get_value()), radius=0.06, color=INK),
            Math("e^{iθ}", 18, INK).place(*(pt(theta.get_value(), R + 0.18)[:2] + np.array([0.0, 0.02]))),
        ))
        self.go(self.cue(b, "On"), Create(circle), FadeIn(one), rt=1.2)
        self.add(live)
        self.go(self.cue(b, "point"), theta.animate.set_value(120), rt=2.2)
        self.go(self.clock, theta.animate.set_value(50), rt=1.6)
        self.go(self.cue(b, "horizontal"), Indicate(l1.parts["c"], color=RED), rt=1.2)
        self.go(self.cue(b, "vertical"), Indicate(l1.parts["s"], color=VIOLET), rt=1.2)
        self.snap("1-euler")

        # ---------------------------------------------------------- 2. two angles
        b = "two"
        s2a, l2a = step(2, "[eA:blue]e^{iA}[/] = cos A + i sin A")
        s2b, l2b = step(2, "[eB:orange]e^{iB}[/] = cos B + i sin B", indent=0.0, first=False)
        live.clear_updaters()
        self.go(self.beat(b) + 0.1, FadeOut(live), rt=0.8)
        blue = arrow(A_DEG, BLUE)
        arc_a = Arc(radius=0.3, start_angle=0, angle=A_DEG * DEGREES, arc_center=C, color=BLUE, stroke_width=3)
        lab_a = Math("A", 15, BLUE).place(*(pt(A_DEG / 2, 0.36)[:2] + np.array([0.02, 0.04])))
        tip_a = Math("e^{iA}", 18, BLUE).place(*(pt(A_DEG, R + 0.12)[:2] + np.array([0.0, 0.06])))
        orange = arrow(B_DEG, ORANGE)
        arc_b0 = Arc(radius=0.78, start_angle=0, angle=B_DEG * DEGREES, arc_center=C, color=ORANGE, stroke_width=3)
        lab_b0 = Math("B", 16, ORANGE).place(*(pt(B_DEG / 2, 0.86)[:2] + np.array([0.02, 0.0])))
        tip_b = Math("e^{iB}", 18, ORANGE).place(*(pt(B_DEG, R + 0.12)[:2] + np.array([0.0, 0.04])))
        self.go(self.cue(b, "e", 1), Write(s2a), rt=1.6)
        self.go(self.cue(b, "blue"), Create(blue), Create(arc_a), FadeIn(lab_a), FadeIn(tip_a), rt=1.2)
        self.go(self.cue(b, "And"), Write(s2b), rt=1.6)
        self.go(self.cue(b, "orange"), Create(orange), Create(arc_b0), FadeIn(lab_b0), FadeIn(tip_b), rt=1.2)
        self.snap("2-two")

        # ---------------------------------------------------------- 3. multiply = rotate
        b = "multiply"
        s3, l3 = step(3, "[blue]e^{iA}[/] · [orange]e^{iB}[/] = [ab:green]e^{i(A + B)}[/]")
        self.go(self.cue(b, "Multiply"), Write(s3), rt=2.2)
        green = blue.copy()
        arc_b = Arc(radius=0.46, start_angle=A_DEG * DEGREES, angle=B_DEG * DEGREES, arc_center=C, color=ORANGE, stroke_width=4)
        lab_b = Math("B", 15, ORANGE).place(*(pt(A_DEG + B_DEG / 2, 0.58)[:2] + np.array([-0.06, -0.04])))
        ab = A_DEG + B_DEG
        tip_ab = Math("e^{i(A + B)}", 18, GREEN).place(*(pt(ab, R + 0.14)[:2] + np.array([-0.2, 0.06])))
        self.go(self.cue(b, "turns"),
                FadeOut(orange), FadeOut(arc_b0), FadeOut(lab_b0), FadeOut(tip_b),
                Create(arc_b), FadeIn(lab_b),
                green.animate.set_color(GREEN).rotate(B_DEG * DEGREES, about_point=C), rt=2.4)
        self.go(self.cue(b, "green"), FadeIn(tip_ab), Indicate(l3.parts["ab"], color=GREEN), rt=1.2)
        self.snap("3-multiply")

        # ---------------------------------------------------------- 4. what we want: equation (1)
        b = "target"
        s4, l4 = step(4, "[green]e^{i(A + B)}[/] = [c:red]cos(A + B)[/] + i [s:violet]sin(A + B)[/]", tag="(1)")
        self.go(self.cue(b, "Euler's"), Write(s4), rt=2.4)
        sh = shadows(ab, "", "")
        lx, ly = X_DIVIDE + 0.22, C[1] + 1.42
        key_c = MLine([lx, ly + 0.08, 0], [lx + 0.26, ly + 0.08, 0], color=RED, stroke_width=7)
        key_s = MLine([lx + 0.13, ly - 0.52, 0], [lx + 0.13, ly - 0.24, 0], color=VIOLET, stroke_width=7)
        sh.submobjects[3] = Math("cos(A + B) = ?", 15, RED).place(lx + 0.36, ly)
        sh.submobjects[4] = Math("sin(A + B) = ?", 15, VIOLET).place(lx + 0.36, ly - 0.44)
        self.go(self.cue(b, "shadows"), Create(sh[0]), Create(sh[1]), Create(sh[2]), Create(key_c), Create(key_s), FadeIn(sh[3]), FadeIn(sh[4]), rt=1.6)
        self.go(self.cue(b, "equation"), Indicate(s4[-1], color=INK), rt=1.0)
        self.snap("4-target")

        # ---------------------------------------------------------- 5. the long way: the grid
        b = "expand"
        s5a, l5a = step(5, "[blue]e^{iA}[/] · [orange]e^{iB}[/] = (cos A + i sin A)(cos B + i sin B)")
        s5b, l5b = step(5, "= cos A cos B + i cos A sin B", first=False, indent=0.35)
        s5c, l5c = step(5, "+ i sin A cos B + [i2:]i^{2} sin A sin B[/]", first=False, indent=0.35)
        self.go(self.cue(b, "Now"), Write(s5a), rt=2.4)

        gx0, gy0 = 1.82, -1.18                    # the grid's top-left corner
        cw0, cw, rh = 0.95, 1.92, 0.62            # label column width, term column width, row height
        cols = [gx0, gx0 + cw0, gx0 + cw0 + cw, gx0 + cw0 + 2 * cw]
        rows = [gy0, gy0 - rh, gy0 - 2 * rh, gy0 - 3 * rh]
        grid = VGroup(*[MLine([x, rows[0], 0], [x, rows[-1], 0], color="#d1d5db", stroke_width=2) for x in cols],
                      *[MLine([cols[0], yy, 0], [cols[-1], yy, 0], color="#d1d5db", stroke_width=2) for yy in rows])

        def cell(markup, r, c, size=16, color=INK):
            m = Math(markup, size, color)
            x0 = cols[c] + ((cols[c + 1] - cols[c]) - m.width_units) / 2
            return m.place(x0, rows[r] - rh / 2 - 0.07)

        heads = VGroup(cell("×", 0, 0, 18, SOFT), cell("cos B", 0, 1, 17, ORANGE), cell("i sin B", 0, 2, 17, ORANGE),
                       cell("cos A", 1, 0, 17, BLUE), cell("i sin A", 2, 0, 17, BLUE))
        terms = [cell("cos A cos B", 1, 1), cell("i cos A sin B", 1, 2), cell("i sin A cos B", 2, 1), cell("i^{2} sin A sin B", 2, 2)]
        self.go(self.cue(b, "long"), Create(grid), FadeIn(heads), rt=1.4)
        self.go(self.cue(b, "times", 1, -0.5), FadeIn(terms[0], shift=0.1 * UP), rt=0.8)
        self.go(self.cue(b, "times", 2, -0.5), FadeIn(terms[1], shift=0.1 * UP), Write(s5b), rt=1.6)
        self.go(self.cue(b, "times", 3, -0.5), FadeIn(terms[2], shift=0.1 * UP), rt=0.8)
        self.go(self.cue(b, "times", 4, -0.5), FadeIn(terms[3], shift=0.1 * UP), Write(s5c), rt=1.6)
        self.snap("5-expand")

        # ---------------------------------------------------------- 6. i² = −1
        b = "isquared"
        s6, l6 = step(6, "i^{2} = −1   ⇒   i^{2} sin A sin B = [red]− sin A sin B[/]")
        self.go(self.cue(b, "Remember"), Write(s6), rt=2.4)
        new_t = cell("− sin A sin B", 2, 2)
        self.go(self.cue(b, "becomes"), Indicate(l5c.parts["i2"], color=RED), Transform(terms[3], new_t), rt=1.4)
        self.snap("6-isquared")

        # ---------------------------------------------------------- 7. group real / imaginary: equation (2)
        b = "group"
        s7a, l7a = step(7, "= [re:red](cos A cos B − sin A sin B)[/]")
        s7b, l7b = step(7, "  + i [im:violet](sin A cos B + cos A sin B)[/]", tag="(2)", first=False)

        def tint(r, c, color):
            return Rectangle(width=cols[c + 1] - cols[c] - 0.06, height=rh - 0.06, fill_color=color, fill_opacity=0.13, stroke_width=0).move_to(
                [(cols[c] + cols[c + 1]) / 2, rows[r] - rh / 2, 0])

        reals = VGroup(tint(1, 1, RED), tint(2, 2, RED))
        imags = VGroup(tint(1, 2, VIOLET), tint(2, 1, VIOLET))
        self.add_foreground_mobjects(*terms)
        self.go(self.cue(b, "without"), FadeIn(reals), terms[0].animate.set_color(RED), terms[3].animate.set_color(RED), Write(s7a), rt=2.0)
        self.go(self.cue(b, "with", 2), FadeIn(imags), terms[1].animate.set_color(VIOLET), terms[2].animate.set_color(VIOLET), Write(s7b[:-1]), rt=2.0)
        self.go(self.cue(b, "equation"), FadeIn(s7b[-1]), Indicate(s7b[-1], color=INK), rt=1.0)
        self.snap("7-group")

        # ---------------------------------------------------------- 8. compare (1) and (2)
        b = "compare"
        s8a, l8a = step(8, "[red]cos(A + B)[/] = cos A cos B − sin A sin B")
        s8b, l8b = step(8, "[violet]sin(A + B)[/] = sin A cos B + cos A sin B", first=False)
        box = SurroundingRectangle(VGroup(l8a, l8b), color=GREEN, buff=0.1, stroke_width=3, corner_radius=0.06)
        self.go(self.cue(b, "real"), Indicate(l4.parts["c"], color=RED), Indicate(l7a.parts["re"], color=RED), Indicate(sh[1], color=RED), rt=1.4)
        self.go(self.cue(b, "imaginary"), Indicate(l4.parts["s"], color=VIOLET), Indicate(l7b.parts["im"], color=VIOLET), Indicate(sh[2], color=VIOLET), rt=1.4)
        cos_done = Math("cos(A + B) = ✓", 15, RED).place(sh[3]._x0, sh[3]._y0)
        sin_done = Math("sin(A + B) = ✓", 15, VIOLET).place(sh[4]._x0, sh[4]._y0)
        self.go(self.cue(b, "real", 2), Write(s8a), rt=2.4)
        self.go(self.clock, Transform(sh[3], cos_done), rt=1.0)
        self.go(self.cue(b, "imaginary", 2), Write(s8b), rt=2.4)
        self.go(self.clock, Create(box), Transform(sh[4], sin_done), rt=1.0)
        self.snap("8-compare")

        # ---------------------------------------------------------- 9. recap
        b = "recap"
        tick1 = Math("✓", 22, GREEN).place(id1.get_right()[0] + 0.08, 2.74)
        tick2 = Math("✓", 22, GREEN).place(id2.get_right()[0] + 0.08, 2.74)
        self.go(self.cue(b, "proves"), FadeIn(tick1, scale=1.6), FadeIn(tick2, scale=1.6), rt=1.0)
        self.go(self.cue(b, "point"), Indicate(circle, color=INK, scale_factor=1.05), rt=1.2)
        self.go(self.cue(b, "rotating"), Indicate(arc_b, color=ORANGE), Indicate(green, color=GREEN), rt=1.2)
        self.go(self.cue(b, "match"), Indicate(box, color=GREEN, scale_factor=1.03), rt=1.4)
        self.snap("9-recap")
        self.finish()


if __name__ == "__main__":
    Euler().render()
