"""Whiteboard toolkit for Manim (maths videos drawn on a white board, synced to narration).

- Board: the white board itself (aluminium frame) on a dark wall.
- Math(markup): maths set like a marker would write it, drawn straight from font outlines (no LaTeX
  on this PC, and Manim's Pango text is very slow). Upright DejaVu Sans for words, numbers and
  signs; DejaVu Sans Oblique for single-letter variables (A, B, i, e, θ). Markup:
      e^{iθ}           superscript
      [red]...[/]      a coloured part;  [re:red]...[/]  also named, as line.parts["re"]
  Lines are laid out on their baseline: place(line, x, y) puts its left end at x, baseline at y.
- Text(...): headings and labels in Poppins.
- Timed(Scene): beats and word cues from timing.json, so things appear on the word that names them.
DejaVu fonts: free licence (Bitstream Vera / public domain changes); Poppins: SIL OFL.
"""
import json, os, pathlib, re
from functools import lru_cache

import numpy as np
from fontTools.pens.basePen import BasePen
from fontTools.ttLib import TTFont
from manim import (VGroup, VMobject, RoundedRectangle, Rectangle, Scene, ManimColor, config)

HERE = pathlib.Path(__file__).resolve().parent
WIN_FONTS = pathlib.Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
POPPINS = HERE.parents[1] / "Chaos creators" / "quiz-template" / "quiz-template" / "fonts"
FACES = {
    "up": WIN_FONTS / "DejaVuSans.ttf",
    "it": WIN_FONTS / "DejaVuSans-Oblique.ttf",
    "bold": WIN_FONTS / "DejaVuSans-Bold.ttf",
    "head": POPPINS / "Poppins-Bold.ttf",
    "body": POPPINS / "Poppins-Medium.ttf",
}

# whiteboard marker colours
INK = "#1f2937"
BLUE = "#1d4ed8"
ORANGE = "#ea580c"
GREEN = "#15803d"
RED = "#dc2626"
VIOLET = "#7c3aed"
GREY = "#9ca3af"
SOFT = "#6b7280"
COLORS = {"ink": INK, "blue": BLUE, "orange": ORANGE, "green": GREEN, "red": RED, "violet": VIOLET, "grey": GREY, "soft": SOFT}

EM = 0.667 / 48           # Manim units per em, per point of font size (Text: "H" at 48 = 0.468 tall)
UPRIGHT = {"cos", "sin", "tan", "Re", "Im", "and", "or"}


@lru_cache(maxsize=None)
def _font(face):
    f = TTFont(str(FACES[face]))
    return f.getGlyphSet(), f.getBestCmap(), f["hmtx"], f["head"].unitsPerEm


class _Pen(BasePen):
    def __init__(self, gs, vm, dx, k, y0):
        super().__init__(gs)
        self.vm, self.dx, self.k, self.y0 = vm, dx, k, y0

    def _p(self, p):
        return np.array([self.dx + p[0] * self.k, self.y0 + p[1] * self.k, 0.0])

    def _moveTo(self, p):
        self.vm.start_new_path(self._p(p))

    def _lineTo(self, p):
        self.vm.add_line_to(self._p(p))

    def _curveToOne(self, a, b, c):
        self.vm.add_cubic_bezier_curve_to(self._p(a), self._p(b), self._p(c))

    def _qCurveToOne(self, a, b):
        self.vm.add_quadratic_bezier_curve_to(self._p(a), self._p(b))

    def _closePath(self):
        self.vm.close_path()

    _endPath = _closePath


def _scale(size, upm):
    return size / 72000 * 1000 / upm      # same size scale as Manim's Text(font_size=size)


def _glyph(ch, face, size, x, y, color):
    """One character as a filled VMobject (None for a space); returns (mobject, advance)."""
    gs, cmap, hmtx, upm = _font(face)
    name = cmap.get(ord(ch)) or cmap.get(ord("?"))
    k = _scale(size, upm)
    adv = hmtx[name][0] * k
    if ch.isspace():
        return None, adv
    vm = VMobject(fill_color=ManimColor(color), fill_opacity=1.0, stroke_width=0.6, stroke_color=ManimColor(color))
    gs[name].draw(_Pen(gs, vm, x, k, y))
    if not len(vm.points):
        return None, adv
    return vm, adv


class Line(VGroup):
    """A laid-out line (maths or text). .parts[name] = the named coloured spans. Baseline at y=0."""

    def __init__(self):
        super().__init__()
        self.parts = {}
        self.width_units = 0.0

    def place(self, x, y):
        """Left end at x, baseline at y."""
        self.shift(np.array([x - self._x0, y - self._y0, 0]))
        self._x0, self._y0 = x, y
        return self


def Math(markup, size=24, color=INK, space=0.62):
    """Maths from the little markup above (see the module notes)."""
    line = Line()
    stack = [(color, None)]
    x = 0.0

    def emit(text, face, sz, y):
        nonlocal x
        for ch in text:
            col, name = stack[-1]
            g, adv = _glyph(ch, face, sz, x, y, col)
            if ch == " ":
                adv *= space
            if g is not None:
                line.add(g)
                for _, nm in stack[1:]:
                    if nm:
                        line.parts.setdefault(nm, VGroup()).add(g)
            x += adv

    def run(s, sz, y):
        i = 0
        while i < len(s):
            c = s[i]
            if c == "[":
                j = s.index("]", i)
                tag = s[i + 1:j]
                if tag == "/":
                    stack.pop()
                else:
                    name, _, col = tag.rpartition(":") if ":" in tag else ("", "", tag)
                    stack.append((COLORS.get(col, col) if col else stack[-1][0], name or None))
                i = j + 1
            elif c == "^" and i + 1 < len(s) and s[i + 1] == "{":
                depth, j = 0, i + 1
                while True:
                    depth += {"{": 1, "}": -1}.get(s[j], 0)
                    if depth == 0:
                        break
                    j += 1
                run(s[i + 2:j], sz * 0.64, y + sz * EM * 0.42)   # raised 0.42 em
                i = j + 1
            elif c.isalpha() or c == "θ":
                j = i
                while j < len(s) and (s[j].isalpha() or s[j] == "θ"):
                    j += 1
                word = s[i:j]
                face = "up" if (word in UPRIGHT or len(word) > 1) and word != "θ" else "it"
                if len(word) > 1 and word not in UPRIGHT:   # several variables written together (e.g. iθ): each italic
                    face = "it"
                emit(word, face, sz, y)
                i = j
            else:
                emit(c, "up", sz, y)
                i += 1

    run(markup, size, 0.0)
    line.width_units = x
    line._x0, line._y0 = 0.0, 0.0
    return line


def Text(text, size=24, color=INK, face="body"):
    """Plain text (headings, labels) in Poppins, laid out like Math (baseline at y=0, left at x=0)."""
    line = Line()
    x = 0.0
    for ch in text:
        g, adv = _glyph(ch, face, size, x, 0.0, color)
        if g is not None:
            line.add(g)
        x += adv
    line.width_units = x
    line._x0, line._y0 = 0.0, 0.0
    return line


def Board():
    """The white board filling the frame, with an aluminium frame."""
    w, h = config.frame_width, config.frame_height
    wall = Rectangle(width=w + 0.2, height=h + 0.2, fill_color="#2d3035", fill_opacity=1, stroke_width=0)
    frame = RoundedRectangle(corner_radius=0.12, width=w - 0.14, height=h - 0.14, fill_color="#c9ced4", fill_opacity=1, stroke_width=0)
    board = RoundedRectangle(corner_radius=0.07, width=w - 0.36, height=h - 0.36, fill_color="#fbfbf8", fill_opacity=1, stroke_color="#e5e7eb", stroke_width=1.5)
    return VGroup(wall, frame, board)


class Timed(Scene):
    """A scene that follows timing.json: self.beat(id) is a beat's start, self.cue(id, word) the
    moment a word is said, and go(t, ...) plays animations starting at time t."""

    def setup(self):
        work = pathlib.Path(os.environ["WB_WORK"])
        self.timing = json.loads((work / "timing.json").read_text(encoding="utf-8"))
        self.beats = {b["id"]: b for b in self.timing["beats"]}
        self.clock = 0.0
        self.still = bool(os.environ.get("WB_STILL"))
        self.stills_dir = work / "stills"
        if self.still:                      # layout check: no frames rendered, snap() saves stills
            self.renderer.skip_animations = True

    def beat(self, bid):
        return self.beats[bid]["start"]

    def end(self, bid):
        b = self.beats[bid]
        return b["start"] + b["dur"]

    def cue(self, bid, word, n=1, offset=0.0):
        """When the n-th word starting with `word` (case and punctuation ignored) is said in a beat."""
        want = re.sub(r"[^a-z0-9]", "", word.lower())
        seen = 0
        for w in self.beats[bid]["words"]:
            if re.sub(r"[^a-z0-9]", "", w["w"].lower()).startswith(want):
                seen += 1
                if seen == n:
                    return w["start"] + offset
        raise KeyError(f"cue {word!r} #{n} not in beat {bid}")

    def until(self, t):
        if t - self.clock > 1 / 60:
            self.wait(t - self.clock)
            self.clock = t

    def go(self, t, *anims, rt=1.0, **kw):
        self.until(t)
        self.play(*anims, run_time=rt, **kw)
        self.clock = max(self.clock, t) + rt

    def snap(self, name):
        """In still mode: save the board as it looks now (to check the layout without a full render)."""
        if not self.still:
            return
        from PIL import Image
        self.stills_dir.mkdir(parents=True, exist_ok=True)
        self.renderer.update_frame(self)
        Image.fromarray(self.renderer.get_frame()).save(self.stills_dir / f"{name}.png")

    def finish(self):
        self.until(self.timing["total"])
