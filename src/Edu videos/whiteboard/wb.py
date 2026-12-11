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
from manim import (VGroup, VMobject, RoundedRectangle, Rectangle, Scene, ManimColor, config, ImageMobject, FadeIn, FadeOut, Write)

HERE = pathlib.Path(__file__).resolve().parent
WIN_FONTS = pathlib.Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
POPPINS = HERE.parents[1] / "Chaos creators" / "quiz-template" / "quiz-template" / "fonts"
HAND = HERE / "fonts"                 # Kalam (SIL OFL), a marker-style handwriting font (11 Dec 2026)
FACES = {
    "hand": HAND / "Kalam-Regular.ttf",
    "handb": HAND / "Kalam-Bold.ttf",
    "up": WIN_FONTS / "DejaVuSans.ttf",
    "it": WIN_FONTS / "DejaVuSans-Oblique.ttf",
    "bold": WIN_FONTS / "DejaVuSans-Bold.ttf",
    "head": POPPINS / "Poppins-Bold.ttf",
    "body": POPPINS / "Poppins-Medium.ttf",
}

# whiteboard marker colours
INK = "#1f2937"
QUESTION = "#15803d"      # the problem / question: green (Rahul, 11 Dec 2026)
PROOF = "#1e40af"         # the derivation / proof: blue marker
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
    """One character as a filled VMobject (None for a space); returns (mobject, advance).
    A character the face lacks (θ, ω, ⇒ in Kalam) comes from DejaVu Sans instead."""
    gs, cmap, hmtx, upm = _font(face)
    if ord(ch) not in cmap and not ch.isspace():
        face = "it" if face == "it" else "up"
        gs, cmap, hmtx, upm = _font(face)
    name = cmap.get(ord(ch)) or cmap.get(ord("?"))
    k = _scale(size, upm)
    adv = hmtx[name][0] * k
    if ch.isspace():
        return None, adv
    vm = VMobject(fill_color=ManimColor(color), fill_opacity=1.0, stroke_width=0 if face.startswith("hand") else 0.6, stroke_color=ManimColor(color))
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


def Math(markup, size=24, color=INK, space=0.62, face="hand"):
    """Maths from the little markup above (see the module notes). face="hand": all in the handwriting
    font (handwritten maths isn't slanted); face="dejavu": upright words, slanted variables."""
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
            # a tag is only [/], [colour] or [name:colour]: interval brackets such as [a, b] are written as they are
            j = s.find("]", i) if c == "[" else -1
            tag = s[i + 1:j] if j > 0 else ""
            col_ = tag.rpartition(":")[2] if ":" in tag else tag
            if c == "[" and (tag == "/" or (col_ in COLORS or re.fullmatch(r"#[0-9a-fA-F]{6}", col_)) and (":" not in tag or tag.rpartition(":")[0].isidentifier())):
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
                if face == "hand":
                    f = "hand"
                else:
                    f = "up" if (word in UPRIGHT or len(word) > 1) and word != "θ" else "it"
                    if len(word) > 1 and word not in UPRIGHT:   # several variables written together (e.g. iθ): each italic
                        f = "it"
                emit(word, f, sz, y)
                i = j
            else:
                emit(c, "hand" if face == "hand" else "up", sz, y)
                i += 1

    run(markup, size, 0.0)
    line.text = markup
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
    line.text = text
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
        self.work = work
        self.script = json.loads((pathlib.Path(os.environ["WB_FOLDER"]) / "script.json").read_text(encoding="utf-8"))
        self.channel = os.environ.get("WB_CHANNEL", "")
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
        """When the n-th `word` (whole word; case and punctuation ignored) is said in a beat."""
        want = re.sub(r"[^a-z0-9]", "", word.lower())
        seen = 0
        for w in self.beats[bid]["words"]:
            if re.sub(r"[^a-z0-9]", "", w["w"].lower()) == want:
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

    # ---- layout checks (Rahul, 11 Dec 2026: no text may overlap in the diagram; keep the margin)
    MARGIN = 0.3

    def label(self, *ms):
        """Register diagram labels: none may overlap another label or a line of the diagram."""
        self.__dict__.setdefault("_labels", []).extend(ms)
        return ms[0] if len(ms) == 1 else ms

    def stroke(self, *ms):
        """Register diagram lines (axes, arrows, curves): no label may sit on them."""
        self.__dict__.setdefault("_strokes", []).extend(ms)
        return ms[0] if len(ms) == 1 else ms

    def check(self, name):
        """Print every overlap and margin problem of the board as it is now."""
        on = set(self.get_mobject_family_members()) | set(self.mobjects)
        op = lambda m: m.get_fill_opacity() if hasattr(m, "get_fill_opacity") else 1.0
        labels = [m for m in self.__dict__.get("_labels", []) if m in on and op(m) > 0.05]
        strokes = [m for m in self.__dict__.get("_strokes", []) if m in on and m.get_stroke_opacity() > 0.05]
        pad = 0.025

        def box(m):
            lo, hi = m.get_corner([-1, -1, 0]), m.get_corner([1, 1, 0])
            return lo[0] - pad, lo[1] - pad, hi[0] + pad, hi[1] + pad

        problems = []
        for i, a in enumerate(labels):
            ax0, ay0, ax1, ay1 = box(a)
            for b in labels[i + 1:]:
                bx0, by0, bx1, by1 = box(b)
                if ax0 < bx1 and bx0 < ax1 and ay0 < by1 and by0 < ay1:
                    problems.append(f"label {getattr(a, 'text', '?')!r} overlaps label {getattr(b, 'text', '?')!r}")
            for s in strokes:
                pts = [s.point_from_proportion(k / 120) for k in range(121)] if s.has_points() else []
                for sub in s.submobjects:            # an arrow's tip
                    if sub.has_points():
                        pts += [sub.point_from_proportion(k / 20) for k in range(21)]
                if any(ax0 < p[0] < ax1 and ay0 < p[1] < ay1 for p in pts):
                    problems.append(f"label {getattr(a, 'text', '?')!r} sits on a line ({type(s).__name__})")
        w, h = config.frame_width / 2 - 0.18 - self.MARGIN, config.frame_height / 2 - 0.18 - self.MARGIN
        for m in self.mobjects[1:]:                  # [0] is the board
            if not isinstance(m, VMobject) or (not m.has_points() and not m.submobjects):
                continue
            lo, hi = m.get_corner([-1, -1, 0]), m.get_corner([1, 1, 0])
            if lo[0] < -w or hi[0] > w or lo[1] < -h or hi[1] > h:
                problems.append(f"{type(m).__name__} {getattr(m, 'text', '')!r} is inside the margin ({lo[0]:.2f},{lo[1]:.2f})-({hi[0]:.2f},{hi[1]:.2f})")
        for p in problems:
            print(f"[check] {name}: {p}", flush=True)
        return problems

    def snap(self, name):
        """Save the board as it looks now (stills/<name>.png), to check the layout."""
        from PIL import Image
        self.stills_dir.mkdir(parents=True, exist_ok=True)
        self.renderer.update_frame(self)
        Image.fromarray(self.renderer.get_frame()).save(self.stills_dir / f"{name}.png")
        self.check(name)

    # ---- intro slide, corner logo, exit slide (Rahul, 11 Dec 2026)
    def logo(self, size):
        f = self.work / "logo_round.png"
        return ImageMobject(str(f)).set_height(size) if f.exists() else None

    def intro_slide(self, bid="intro"):
        """Logo, channel name, the kicker (class / subject / chapter) and the title, then clear the board."""
        t0, end = self.beat(bid), self.end(bid)
        items, anims = [], []
        lg = self.logo(2.5)
        if lg:
            lg.move_to([0, 1.25, 0])
            items.append(lg)
        ch = Text(self.channel or "", 30, INK, "handb")
        ch.place(-ch.width_units / 2, -0.4)
        kick = Text(self.script.get("kicker", ""), 22, SOFT, "hand")
        kick.place(-kick.width_units / 2, -1.0)
        title = Text(self.script["title"], 40 if len(self.script["title"]) < 48 else 32, PROOF, "handb")
        title.place(-title.width_units / 2, -2.05)
        if lg:
            self.go(t0 + 0.1, FadeIn(lg, scale=0.85), rt=1.0)
        self.go(self.clock + 0.1, Write(ch), FadeIn(kick), rt=1.4)
        self.go(self.clock + 0.3, Write(title), rt=1.8)
        self.snap("intro")
        self.go(end - 0.8, *[FadeOut(m) for m in (*items, ch, kick, title)], rt=0.7)

    def corner_logo(self, t):
        """The channel's logo, small, at the bottom right inside the margin, for the whole lesson."""
        lg = self.logo(0.62)
        if not lg:
            return None
        w, h = config.frame_width / 2 - 0.18 - self.MARGIN, config.frame_height / 2 - 0.18 - self.MARGIN
        lg.move_to([w - 0.31, -h + 0.31, 0])
        self.label(lg)
        self.go(t, FadeIn(lg), rt=0.6)
        self.corner = lg
        return lg

    def outro_slide(self, bid="outro"):
        """Clear the board, then: logo, thanks, and a subscribe line."""
        t0 = self.beat(bid)
        keep = self.mobjects[0]
        self.go(t0, *[FadeOut(m) for m in self.mobjects[1:]], rt=0.8)
        lg = self.logo(2.3)
        thanks = Text("Thanks for watching!", 44, PROOF, "handb")
        thanks.place(-thanks.width_units / 2, -0.55)
        sub = Text(f"Like and subscribe to {self.channel} for more explanations" if self.channel else "Like and subscribe for more explanations", 24, QUESTION, "hand")
        sub.place(-sub.width_units / 2, -1.35)
        if lg:
            lg.move_to([0, 1.45, 0])
            self.go(self.clock + 0.1, FadeIn(lg, scale=0.85), rt=0.9)
        self.go(self.clock + 0.1, Write(thanks), rt=1.4)
        self.go(self.cue(bid, "like"), FadeIn(sub, shift=0.15 * __import__("numpy").array([0, 1, 0])), rt=1.0)
        self.snap("outro")
        _ = keep

    def finish(self):
        self.until(self.timing["total"])
