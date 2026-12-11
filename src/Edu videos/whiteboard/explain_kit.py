"""What an explanation video's diagram.py may use: `from explain_kit import *` (see explain_board.py).

Manim's shapes and animations, plus the whiteboard text (wb.Math / wb.Text: there is no LaTeX on this PC, and
Manim's own Text is slow, so MathTex, Tex and manim.Text are replaced here by the whiteboard ones).
"""
import math  # noqa: F401

import numpy as np  # noqa: F401
from manim import *  # noqa: F401,F403
from manim import Arrow, Dot, VGroup  # noqa: F401
from wb import COLORS, BLUE, GREEN, GREY, INK, ORANGE, PROOF, QUESTION, RED, SOFT, VIOLET, Math, Text  # noqa: F401  (after manim: wb's Text wins)

LINE_W = 2.5        # marker lines in the diagram: arrows, curves, shapes (Rahul: thin lines)
AXIS_W = 1.6        # axes and number lines
LABEL = 19          # label size


def arrow(start, end, color=INK, width=LINE_W, tip=0.13):
    """An arrow with a small fixed head (not one that grows with the arrow's length)."""
    start, end = np.array(start, dtype=float), np.array(end, dtype=float)
    if len(start) == 2:
        start = np.append(start, 0.0)
    if len(end) == 2:
        end = np.append(end, 0.0)
    length = float(np.linalg.norm(end - start))
    return Arrow(start, end, buff=0, color=color, stroke_width=width, max_tip_length_to_length_ratio=tip / max(length, 0.01),
                 max_stroke_width_to_length_ratio=20)


def tag(text, x, y, size=LABEL, color=INK, face="hand", align="center"):
    """A label at (x, y): text centred on x (or its left end at x with align="left"), baseline at y.
    Uses the board's markup (^{..} superscripts, [red]..[/] colours)."""
    m = Math(text, size, color, face=face)
    m.place(x - (m.width_units / 2 if align == "center" else 0), y)
    return m


def Tex(*_a, **_k):           # noqa: N802
    raise RuntimeError("No LaTeX on this PC: use Math(...) or tag(...) for maths.")


MathTex = Tex
