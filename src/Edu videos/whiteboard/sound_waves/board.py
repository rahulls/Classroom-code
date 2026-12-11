"""Why complex numbers make sound waves easy: one whiteboard.

  top           title + the question (green)
  left          the complex-number proof (blue marker), steps 1-6 written one at a time
  right, top    the spinning arrow (phasor) and, beside it, the sound wave its height draws
  right, below  "the trigonometry way", the long version, for contrast
Run through make.py: make.py sound_waves
"""
import math, os, pathlib, sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from manim import (Arc, Arrow, Circle, Create, DashedLine, DashedVMobject, Dot, FadeIn, FadeOut, GrowArrow, Indicate,
                   Line as MLine, ParametricFunction, RightAngle, SurroundingRectangle, ValueTracker, VGroup, Write,
                   always_redraw, config, DEGREES, TAU)
from wb import Board, Math, Text, Timed, GREEN, GREY, INK, ORANGE, PROOF, QUESTION, RED, SOFT, VIOLET

work = pathlib.Path(os.environ["WB_WORK"])
config.pixel_width, config.pixel_height, config.frame_rate = 1920, 1080, 30
config.media_dir = str(work / "media")
config.video_dir = str(work / "media" / "videos")
config.partial_movie_dir = str(work / "media" / "partial")
config.output_file = "board"
config.disable_caching = True
config.background_color = "#2d3035"

# ------------------------------------------------------------------ layout
X_NUM, X_TEXT = -6.28, -5.9          # step numbers, then the step's maths
X_LEFT_END = 0.1                     # end of the proof column
X_DIVIDE = 0.35
Y_TOP = 1.5
FS, NOTE = 23, 17                    # proof size, small grey notes
LH, GAP = 0.44, 0.06
LINE_W = 2.5                         # thinner marker lines in the diagram (Rahul, 11 Dec)
TRIG = "#4b5563"                     # the trigonometry panel's marker

PC = np.array([1.75, 0.45, 0])       # the complex plane's centre (the arrow spins here)
L = 0.6                              # arrow length for amplitude A
X0, X_END = 3.45, 6.5                # the wave plot: time axis
PERIOD = 1.45                        # one cycle on the plot
TH0 = 30                             # the arrow's angle when the board is still (degrees)


def tip(deg, length=L, start=PC):
    a = deg * DEGREES
    return start + length * np.array([math.cos(a), math.sin(a), 0])


def arrow(start, end, color, width=LINE_W + 0.5, tip=0.13):
    length = float(np.linalg.norm(np.array(end) - np.array(start)))
    return Arrow(start, end, buff=0, color=color, stroke_width=width, max_tip_length_to_length_ratio=tip / max(length, 0.01),
                 max_stroke_width_to_length_ratio=20)



def wave(amp, phase_deg, color):
    """y = amp·A·sin(phase + 2π t / PERIOD) on the plot (t = 0 at the plot's start)."""
    ph = phase_deg * DEGREES
    return ParametricFunction(lambda x: np.array([x, PC[1] + amp * L * math.sin(ph + TAU * (x - X0) / PERIOD), 0]),
                              t_range=[X0 + 0.02, X_END - 0.1, 0.01], color=color, stroke_width=LINE_W)


def projection(p, color):
    """Dashed line from the arrow's tip across to the plot: its height is the wave's value now."""
    return VGroup(DashedLine(p, np.array([X0, p[1], 0]), color=color, stroke_width=1.5, dash_length=0.06),
                  Dot(np.array([X0, p[1], 0]), radius=0.045, color=color))


class Sound(Timed):
    def construct(self):
        self.add(Board())
        self.intro_slide()

        # ---------------------------------------------------------- the question
        b = "problem"
        title = Text("Why Complex Numbers Make Sound Waves Easy", 36, INK, "handb")
        title.place(-title.width_units / 2, 3.06)
        q1 = Math("Question: show that multiplying a sound wave by i shifts it by 90°,", 23, QUESTION)
        q1.place(-q1.width_units / 2, 2.56)
        q2 = Math("and multiplying it by 2 doubles its amplitude. Why is this easier than trigonometry?", 23, QUESTION)
        q2.place(-q2.width_units / 2, 2.15)
        rule = MLine([-6.6, 1.9, 0], [6.6, 1.9, 0], color="#d1d5db", stroke_width=2)
        divide = MLine([X_DIVIDE, 1.8, 0], [X_DIVIDE, -3.45, 0], color="#d1d5db", stroke_width=2)
        self.go(self.beat(b) + 0.1, Write(title), rt=1.8)
        self.go(self.cue(b, "Show"), Write(q1), rt=2.6)
        self.go(self.cue(b, "multiplying", 2), Write(q2), rt=3.0)
        self.go(self.cue(b, "easier", 1, -0.6), Create(rule), Create(divide), rt=1.0)
        self.corner_logo(self.clock)
        self.snap("0-problem")

        # ---------------------------------------------------------- the proof lines
        y = [Y_TOP]

        def step(n, markup, note=None, indent=0.0, first=True, size=FS):
            if first and n > 1:
                y[0] -= GAP
            line = Math(markup, size, PROOF)
            line.place(X_TEXT + indent, y[0])
            parts = [line]
            if note:
                nt = Math(note, NOTE, SOFT)
                nt.place(X_TEXT + indent + line.width_units + 0.22, y[0])
                parts.append(nt)
            if first:
                c = Circle(radius=0.17, color=PROOF, stroke_width=2).move_to([X_NUM, y[0] + 0.12, 0])
                d = Text(str(n), 19, PROOF, "handb")
                d.place(X_NUM - d.width_units / 2, y[0] + 0.03)
                parts.insert(0, VGroup(c, d))
            y[0] -= LH
            return VGroup(*parts), line

        # ---------------------------------------------------------- 1. a pure tone
        b = "tone"
        s1, l1 = step(1, "y = A sin ωt", note="a pure tone: A = loudness, ω = pitch")
        t_axis = self.stroke(arrow([X0, PC[1], 0], [X_END + 0.05, PC[1], 0], SOFT, 1.6))
        y_axis = self.stroke(arrow([X0, PC[1] - 1.25, 0], [X0, PC[1] + 1.3, 0], SOFT, 1.6))
        t_l = self.label(Text("t", 19, SOFT, "hand").place(X_END - 0.12, PC[1] - 0.34))
        y_l = self.label(Text("y", 19, SOFT, "hand").place(X0 - 0.3, PC[1] + 1.08))
        w_tone = self.stroke(wave(1, TH0, ORANGE))
        self.go(self.cue(b, "Step"), Write(s1[:2]), rt=1.8)
        self.go(self.cue(b, "sine"), Create(t_axis), Create(y_axis), FadeIn(t_l), FadeIn(y_l), rt=1.0)
        self.go(self.cue(b, "y"), Create(w_tone), rt=2.2)
        self.go(self.cue(b, "A", 3), FadeIn(s1[2]), rt=1.0)
        self.snap("1-tone")

        # ---------------------------------------------------------- 2. the wave as a spinning arrow
        b = "phasor"
        s2a, l2a = step(2, "[orange]A e^{iωt}[/] = A cos ωt + i A sin ωt")
        s2b, l2b = step(2, "⇒  y = Im(A e^{iωt})", note="the arrow's height", indent=0.3, first=False)
        re_axis = self.stroke(arrow(PC + np.array([-1.2, 0, 0]), PC + np.array([1.3, 0, 0]), SOFT, 1.6))
        im_axis = self.stroke(arrow(PC + np.array([0, -1.25, 0]), PC + np.array([0, 1.3, 0]), SOFT, 1.6))
        re_l = self.label(Text("Re", 18, SOFT, "hand").place(PC[0] + 1.0, PC[1] - 0.34))
        im_l = self.label(Text("Im", 18, SOFT, "hand").place(PC[0] + 0.1, PC[1] + 1.08))
        ring = self.stroke(DashedVMobject(Circle(radius=L, color=GREY, stroke_width=1.5).move_to(PC), num_dashes=40))
        self.go(self.cue(b, "Euler's"), Write(s2a), rt=2.4)
        self.go(self.cue(b, "arrow"), Create(re_axis), Create(im_axis), FadeIn(re_l), FadeIn(im_l), Create(ring), rt=1.2)
        ang = ValueTracker(TH0)
        spin = always_redraw(lambda: VGroup(arrow(PC, tip(ang.get_value()), ORANGE), projection(tip(ang.get_value()), ORANGE)))
        self.go(self.cue(b, "It"), FadeIn(spin), rt=0.8)
        self.go(self.cue(b, "spinning"), ang.animate.set_value(TH0 + 360), rt=3.2)
        spin.clear_updaters()
        self.remove(spin)
        a_tone = self.stroke(arrow(PC, tip(TH0), ORANGE))
        p_tone = projection(tip(TH0), ORANGE)
        self.add(a_tone, p_tone)
        self.go(self.cue(b, "height"), Write(s2b), Indicate(p_tone, color=ORANGE), rt=2.0)
        self.snap("2-phasor")

        # ---------------------------------------------------------- 3. × i = a quarter turn
        b = "rotate"
        s3a, l3a = step(3, "i = e^{iπ/2}", note="a 90° turn")
        s3b, l3b = step(3, "[ia:violet]i · A e^{iωt}[/] = A e^{i(ωt + π/2)}", indent=0.3, first=False)
        s3c, l3c = step(3, "⇒  y = A sin(ωt + 90°)", indent=0.3, first=False)
        self.go(self.cue(b, "Step"), Write(s3a), rt=1.8)
        self.go(self.cue(b, "multiplying"), Write(s3b), rt=2.2)
        a_i = a_tone.copy()
        self.stroke(a_i)
        corner = self.stroke(RightAngle(MLine(PC, tip(TH0)), MLine(PC, tip(TH0 + 90)), length=0.14, color=VIOLET, stroke_width=1.8))
        self.go(self.cue(b, "quarter"), a_i.animate.rotate(90 * DEGREES, about_point=PC).set_color(VIOLET), rt=1.6)
        self.add(corner)
        p_i = projection(tip(TH0 + 90), VIOLET)
        w_i = self.stroke(wave(1, TH0 + 90, VIOLET))
        self.go(self.cue(b, "wave"), FadeIn(p_i), Create(w_i), Write(s3c), rt=2.4)
        self.snap("3-rotate")

        # ---------------------------------------------------------- trig way, part 1
        b = "trig1"
        head = Text("The trigonometry way", 22, TRIG, "handb")
        head.place(0.6, -1.22)
        under = MLine([0.6, -1.32, 0], [0.6 + head.width_units, -1.32, 0], color=TRIG, stroke_width=1.5)
        t1a = Math("sin(ωt + 90°) = sin ωt cos 90° + cos ωt sin 90°", 19, TRIG)
        t1a.place(0.6, -1.68)
        t1b = Math("= cos ωt", 19, TRIG)
        t1b.place(0.95, -2.04)
        t1n = Math("(the sum formula)", 16, SOFT)
        t1n.place(0.95 + t1b.width_units + 0.25, -2.04)
        self.go(self.cue(b, "Now"), Write(head), Create(under), rt=1.4)
        self.go(self.cue(b, "Sine", 2), Write(t1a), rt=3.2)
        self.go(self.cue(b, "That"), Write(t1b), FadeIn(t1n), rt=1.4)
        self.go(self.cue(b, "one"), Indicate(l3b.parts["ia"], color=VIOLET), rt=1.2)
        self.snap("4-trig1")

        # ---------------------------------------------------------- 4. × 2 = twice as loud
        b = "double"
        s4, l4 = step(4, "[red]2 · A e^{iωt}[/] = (2A) e^{iωt}  ⇒  y = 2A sin ωt")
        self.go(self.cue(b, "Step"), Write(s4), rt=2.4)
        a_2 = self.stroke(arrow(PC, tip(TH0, 2 * L), RED))
        p_2 = projection(tip(TH0, 2 * L), RED)
        w_2 = self.stroke(wave(2, TH0, RED))
        self.go(self.cue(b, "arrow"), a_i.animate.set_opacity(0.3), w_i.animate.set_stroke(opacity=0.25), p_i.animate.set_opacity(0.25),
                corner.animate.set_stroke(opacity=0.25), GrowArrow(a_2), rt=1.4)
        self.add(a_tone)                                  # the short arrow stays on top of the long one
        self.go(self.cue(b, "tall"), FadeIn(p_2), Create(w_2), rt=2.0)
        self.snap("5-double")

        # ---------------------------------------------------------- 5. add two waves = add arrows
        b = "add"
        s5a, l5a = step(5, "A e^{iωt} + i A e^{iωt} = (1 + i) A e^{iωt}")
        s5b, l5b = step(5, "= [g:green]√2 A e^{i(ωt + π/4)}[/]", indent=0.3, first=False)
        s5c, l5c = step(5, "⇒  y = √2 A sin(ωt + 45°)", note="louder, shifted 45°", indent=0.3, first=False)
        self.go(self.cue(b, "Step"), a_2.animate.set_opacity(0.25), w_2.animate.set_stroke(opacity=0.22), p_2.animate.set_opacity(0.22), rt=1.0)
        moved = self.stroke(arrow(tip(TH0), tip(TH0) + (tip(TH0 + 90) - PC), VIOLET))
        sum_tip = tip(TH0) + (tip(TH0 + 90) - PC)
        a_sum = self.stroke(arrow(PC, sum_tip, GREEN, LINE_W + 1))
        arc45 = self.stroke(Arc(radius=0.3, start_angle=TH0 * DEGREES, angle=45 * DEGREES, arc_center=PC, color=GREEN, stroke_width=1.8))
        self.go(self.cue(b, "tip"), FadeIn(moved), rt=1.0)
        self.go(self.clock, GrowArrow(a_sum), Create(arc45), rt=1.2)
        self.go(self.cue(b, "A", 1), Write(s5a), rt=2.6)
        p_sum = projection(sum_tip, GREEN)
        w_sum = self.stroke(wave(math.sqrt(2), TH0 + 45, GREEN))
        self.go(self.cue(b, "root"), FadeIn(p_sum), Create(w_sum), Write(s5b), rt=2.0)
        self.go(self.clock, Write(s5c), rt=1.6)
        self.snap("6-add")

        # ---------------------------------------------------------- trig way, part 2
        b = "trig2"
        t2a = Math("A sin ωt + A cos ωt = R sin(ωt + α), where", 19, TRIG)
        t2a.place(0.6, -2.5)
        t2b = Math("R = √(A^{2} + A^{2}) = √2 A,   α = tan^{−1}(A/A) = 45°", 19, TRIG)
        t2b.place(0.95, -2.86)
        t2c = Math("= √2 A sin(ωt + 45°)", 19, TRIG)
        t2c.place(0.95, -3.22)
        t2n = Math("(another identity!)", 16, SOFT)
        t2n.place(0.95 + t2c.width_units + 0.25, -3.22)
        self.go(self.cue(b, "adding"), Write(t2a), rt=2.2)
        self.go(self.cue(b, "identity"), Write(t2b), rt=2.4)
        self.go(self.cue(b, "just"), Write(t2c), FadeIn(t2n), rt=1.6)
        self.snap("7-trig2")

        # ---------------------------------------------------------- 6. recap
        b = "recap"
        s6, l6 = step(6, "× i: turn 90°    × 2: twice as loud    +: add arrows", size=21)
        box = SurroundingRectangle(l6, color=GREEN, buff=0.12, stroke_width=2.5, corner_radius=0.08)
        self.go(self.cue(b, "So"), Write(s6), Create(box), rt=2.2)
        self.go(self.cue(b, "turns"), Indicate(a_i, color=VIOLET), rt=1.2)
        self.go(self.cue(b, "stretches"), a_2.animate.set_opacity(1), rt=0.6)
        self.go(self.clock, Indicate(a_2, color=RED), rt=1.0)
        self.go(self.cue(b, "Adding"), Indicate(a_sum, color=GREEN), Indicate(moved, color=VIOLET), rt=1.2)
        self.go(self.cue(b, "No"), Indicate(box, color=GREEN, scale_factor=1.03), rt=1.2)
        self.snap("8-recap")
        self.outro_slide()
        self.finish()


if __name__ == "__main__":
    Sound().render()
