"""The board of an EXPLANATION video (Edu → Explanations, 11 Dec 2026): one generic layout for every topic.

What this file draws, the same way for every video (Rahul's whiteboard rules, sound_waves):
  intro slide          logo, channel, kicker, title
  top                  the title, then the question in green
  left column          the proof steps (where = "proof"), blue marker, numbered, one step per beat; the recap boxed at the end
  right column, below  the aside steps (where = "aside") under their heading, e.g. "Example"
  right column, above  THE DIAGRAM PANEL: drawn by the video's own diagram.py (written by Claude from the explanation)
  corner logo, outro slide
The folder (WB_FOLDER) holds explanation.json, script.json (made by explain_make.py) and diagram.py.

diagram.py's contract (also told to Claude, src/modules/edu/explain-video.ts):
  from explain_kit import *            # Manim, wb (Math, Text, colours), PANEL, arrow(), LINE_W, AXIS_W
  def setup(s): ...                    # optional: at the question (beat "problem")
  def step1(s): ... def step2(s): ...  # one per step, at that step's beat, right after its board text is written
  def recap(s): ...                    # optional
  s.at(word, n=1, offset=0)  time the n-th `word` is said in the current beat (beat start if not found)
  s.go(t, *animations, rt=1.0)  play at time t;  s.label(m) / s.stroke(m) register labels / lines for the overlap check
  s.keep: a dict to keep objects from one step to the next
Everything diagram.py adds must stay inside PANEL (checked).

A long proof (Rahul, 11 Dec 2026): the text is not squeezed below size 21. When the proof doesn't fit, the left column
SLIDES UP under the title and question (which stay fixed, like the diagram) and the writing goes on below. After the
recap, the proof slides back to its top and scrolls once from top to bottom (in a pause added after the recap's
narration: explain_make.py reads work/layout.json, written by the still pass, and gives the recap that much "hold").
"""
import importlib.util, json, math, os, pathlib, re, sys, traceback

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from manim import UP, Circle, Create, FadeIn, Indicate, Line as MLine, Rectangle, SurroundingRectangle, VGroup, VMobject, Write, config, linear
from wb import Board, Math, Text, Timed, INK, PROOF, QUESTION, SOFT, GREEN

work = pathlib.Path(os.environ["WB_WORK"])
folder = pathlib.Path(os.environ["WB_FOLDER"])
config.pixel_width, config.pixel_height, config.frame_rate = 1920, 1080, 30
config.media_dir = str(work / "media")
config.video_dir = str(work / "media" / "videos")
config.partial_movie_dir = str(work / "media" / "partial")
config.output_file = "board"
config.disable_caching = True
config.background_color = "#2d3035"

# ------------------------------------------------------------------ layout (frame: x -7.11..7.11, y -4..4)
INNER_X = config.frame_width / 2 - 0.18 - Timed.MARGIN      # 6.63: the margin rule of check()
BOTTOM = -3.45
X_NUM, X_TEXT, X_LEFT_END = -6.28, -5.9, 0.1
X_DIVIDE = 0.35
X_RIGHT, X_RIGHT_END = 0.6, 6.55
LOGO_TOP = -2.85                                           # the corner logo sits below this, at the right
ASIDE_INK = "#374151"
BOARD_FILL = "#fbfbf8"                                     # wb.Board's white: the masks of a sliding proof column
MIN_SIZE = 21                                              # the proof is never written smaller: it slides instead


def review_seconds(slide):
    """How long the final top-to-bottom scroll of a proof that slid by `slide` units takes (and the pause it needs)."""
    scroll = max(3.0, slide / 0.8)
    return scroll, 0.4 + 1.0 + 0.6 + scroll + 0.8


def fit(markup, size, color, width, face="hand", smallest=16):
    """One board line: Math at `size`, made smaller (down to `smallest`) if it is wider than `width`."""
    m = Math(markup, size, color, face=face)
    if m.width_units > width and size > smallest:
        m = Math(markup, max(smallest, size * width / m.width_units * 0.98), color, face=face)
    return m


TAG = re.compile(r"\[(/|[A-Za-z_][A-Za-z0-9_]*:[#A-Za-z0-9]+|[a-z]+|#[0-9a-fA-F]{6})\]")


def wrap(markup, size, color, width, smallest=17):
    """A board line wrapped to `width`: lines of Math. Colour tags open at a break are closed and opened again."""
    one = Math(markup, size, color)
    if one.width_units <= width:
        return [one]
    if size * width / one.width_units >= smallest and one.width_units < width * 1.18:   # a little too wide: smaller
        return [fit(markup, size, color, width, smallest=smallest)]
    words, out, cur, open_tags = markup.split(" "), [], "", []
    def tags_after(text, tags):
        tags = list(tags)
        for m in TAG.finditer(text):
            if m.group(1) == "/":
                tags = tags[:-1]
            elif m.group(1).rpartition(":")[2] in ("ink", "blue", "orange", "green", "red", "violet", "grey", "soft") or m.group(1).startswith("#") or ":" in m.group(1):
                tags.append(m.group(0))
        return tags
    start_tags = []
    for w in words:
        trial = (cur + " " + w) if cur else w
        line = "".join(start_tags) + trial + "[/]" * len(tags_after(trial, start_tags))
        if cur and Math(line, size, color).width_units > width:
            close = tags_after(cur, start_tags)
            out.append("".join(start_tags) + cur + "[/]" * len(close))
            start_tags, cur = close, w
        else:
            cur = trial
    if cur:
        out.append("".join(start_tags) + cur + "[/]" * len(tags_after(cur, start_tags)))
    return [fit(x, size, color, width, smallest=smallest) for x in out]


class Explain(Timed):
    def construct(self):
        e = json.loads((folder / "explanation.json").read_text(encoding="utf-8"))
        self.keep = {}
        self.base = set()
        self.bid = "intro"
        steps = e["steps"]
        proof = [k for k, st in enumerate(steps) if st.get("where", "proof") != "aside"]
        aside = [k for k, st in enumerate(steps) if st.get("where") == "aside"]
        diagram = self.load_diagram()

        board = Board()
        self.add(board)
        self.base.add(board)
        self.intro_slide()

        # ---------------------------------------------------------- the question
        b = self.bid = "problem"
        title = fit(e["title"], 34, INK, 13.0, face="handb")
        title.place(-title.width_units / 2, 3.06)
        qs = wrap(e["question"], 22, QUESTION, 13.0, smallest=18)
        if len(qs) > 3:
            qs = wrap(e["question"], 18, QUESTION, 13.2, smallest=15)
        y = 2.58
        for q in qs:
            q.place(-q.width_units / 2, y)
            y -= 0.4
        rule_y = y + 0.08
        rule = MLine([-6.6, rule_y, 0], [6.6, rule_y, 0], color="#d1d5db", stroke_width=2)
        divide = MLine([X_DIVIDE, rule_y - 0.1, 0], [X_DIVIDE, BOTTOM, 0], color="#d1d5db", stroke_width=2)
        self.base.update([title, *qs, rule, divide])
        self.header = [title, *qs, rule, divide]
        t0 = self.beat(b)
        self.go(t0 + 0.1, Write(title), rt=1.6)
        for q in qs:
            self.go(self.clock + 0.1, Write(q), rt=min(3.0, max(1.2, 0.03 * len(q.text))))
        self.go(self.clock, Create(rule), Create(divide), rt=0.8)
        logo = self.corner_logo(self.clock)
        if logo is not None:
            self.base.add(logo)

        # ---------------------------------------------------------- layout of the two columns
        y_top = rule_y - 0.45
        aside_head = e.get("aside_heading") or "Example"
        aside_lines = {k: [ln for raw in steps[k]["board"].split("\n") if raw.strip() for ln in wrap(raw.strip(), 19, ASIDE_INK, X_RIGHT_END - X_RIGHT - 0.1)] for k in aside}
        n_aside = sum(len(v) for v in aside_lines.values())
        ALH = 0.36
        aside_top = LOGO_TOP + 0.45 + n_aside * ALH + 0.1 if aside else None
        self.PANEL = (X_RIGHT, X_RIGHT_END, (aside_top + 0.25) if aside else LOGO_TOP + 0.05, y_top + 0.3)

        pw = X_LEFT_END - X_TEXT
        proof_raw = {k: [ln.strip() for ln in steps[k]["board"].split("\n") if ln.strip()] for k in proof}
        recap_raw = e.get("recap_board", "").strip()
        size, lh = 23, 0.44
        for _ in range(8):                                  # make the proof column fit: a little smaller, then it slides
            lines = {k: [m for raw in proof_raw[k] for m in wrap(raw, size, PROOF, pw, smallest=MIN_SIZE - 2)] for k in proof}
            rec = wrap(recap_raw, size - 2, GREEN, pw - 0.3, smallest=MIN_SIZE - 2) if recap_raw else []
            need = sum(len(v) for v in lines.values()) * lh + 0.06 * len(proof) + len(rec) * lh + 0.3
            if need <= y_top - BOTTOM or size <= MIN_SIZE:
                break
            size -= 1
            lh = 0.44 * size / 23
        # the sliding column: everything written in it, its masks, and how far it has slid
        self.col, self.slid = [], 0.0
        self.y_top, self.y_min = y_top, BOTTOM + 0.12
        self.view = (rule_y - 0.05, BOTTOM - 0.04)
        slides = need > y_top - BOTTOM
        if slides:
            x0, x1 = -6.9, X_DIVIDE - 0.015
            top_mask = Rectangle(width=x1 - x0, height=3.8 - self.view[0], fill_color=BOARD_FILL, fill_opacity=1, stroke_width=0)
            top_mask.move_to([(x0 + x1) / 2, (3.8 + self.view[0]) / 2, 0])
            bottom_mask = Rectangle(width=x1 - x0, height=self.view[1] + 3.8, fill_color=BOARD_FILL, fill_opacity=1, stroke_width=0)
            bottom_mask.move_to([(x0 + x1) / 2, (self.view[1] - 3.8) / 2, 0])
            for m in (top_mask, bottom_mask):
                m.set_z_index(4)
            for m in self.header:
                m.set_z_index(6)
            self.add(top_mask, bottom_mask)
            self.base.update([top_mask, bottom_mask])
            print(f"[layout] the proof is {need:.2f} units for {y_top - BOTTOM:.2f}: the column slides", flush=True)

        # ---------------------------------------------------------- the steps, one beat each
        y = y_top
        if aside:
            head = Text(aside_head, 21, ASIDE_INK, "handb")
            head.place(X_RIGHT, aside_top - 0.05)
            under = MLine([X_RIGHT, aside_top - 0.15, 0], [X_RIGHT + head.width_units, aside_top - 0.15, 0], color=ASIDE_INK, stroke_width=1.5)
            self.base.update([head, under])
            ay = aside_top - 0.5
            shown_head = False
        if diagram and hasattr(diagram, "setup"):
            self.run_diagram(diagram.setup, "setup")
        self.snap("0-problem")
        n = 0
        for k, st in enumerate(steps):
            b = self.bid = f"s{k + 1}"
            t = self.beat(b) + 0.15
            if k in proof:
                n += 1
                if n > 1:
                    y -= 0.06
                y = self.slide_for(y, y - (len(lines[k]) - 1) * lh, t - 0.1)
                c = Circle(radius=0.17 * size / 23, color=PROOF, stroke_width=2).move_to([X_NUM, y + 0.12 * size / 23, 0])
                d = Text(str(n), 19 * size / 23, PROOF, "handb")
                d.place(X_NUM - d.width_units / 2, y + 0.03)
                num = VGroup(c, d)
                self.base.add(num)
                self.col.append(num)
                self.go(max(t, self.clock), FadeIn(num), rt=0.4)
                for m in lines[k]:
                    y = self.slide_for(y, y, self.clock)          # a step taller than the board: line by line
                    self.col.append(m)
                    m.place(X_TEXT, y)
                    y -= lh
                    self.base.add(m)
                    self.go(self.clock, Write(m), rt=min(2.2, max(0.8, 0.032 * len(m.text))))
            else:
                if not shown_head:
                    self.go(t, Write(head), Create(under), rt=0.9)
                    shown_head = True
                for m in aside_lines[k]:
                    m.place(X_RIGHT, ay)
                    ay -= ALH
                    self.base.add(m)
                    self.go(self.clock, Write(m), rt=min(2.2, max(0.8, 0.032 * len(m.text))))
            fn = getattr(diagram, f"step{k + 1}", None) if diagram else None
            if fn:
                self.run_diagram(fn, f"step{k + 1}")
            self.snap(f"{k + 1}-step")

        # ---------------------------------------------------------- recap
        b = self.bid = "recap"
        if rec:
            y -= 0.12
            y = self.slide_for(y, y - (len(rec) - 1) * lh - 0.14, self.beat(b))
            for m in rec:
                m.place(X_TEXT + 0.15, y)
                y -= lh
            box = SurroundingRectangle(VGroup(*rec), color=GREEN, buff=0.12, stroke_width=2.5, corner_radius=0.08)
            self.base.update([*rec, box])
            self.col.extend([*rec, box])
            self.go(max(self.beat(b) + 0.2, self.clock), *[Write(m) for m in rec], rt=1.8)
            self.go(self.clock, Create(box), rt=0.8)
        (work / "layout.json").write_text(json.dumps({"slide": round(self.slid, 3), "review": round(review_seconds(self.slid)[1], 2) if self.slid else 0}), encoding="utf-8")
        if diagram and hasattr(diagram, "recap"):
            self.run_diagram(diagram.recap, "recap")
        self.snap("recap")
        if self.slid > 0:
            self.review()
        self.bid = "outro"
        self.outro_slide()
        self.finish()

    # ---------------------------------------------------------- the sliding proof column
    def slide_for(self, y, lowest, t):
        """Before writing down to baseline `lowest` (the current baseline is y): if that is below the board, slide the
        column up so it fits, but never so far that baseline y goes above the column's top. Returns the new y."""
        if lowest >= self.y_min or not self.col:
            return y
        d = min(self.y_min - lowest, max(0.0, self.y_top - y))
        if d <= 0.01:
            return y
        self.go(max(t, self.clock), *[m.animate.shift(UP * d) for m in self.col], rt=0.7)
        self.slid += d
        return y + d

    def review(self):
        """After the recap: the proof slides back to its top, then scrolls once from top to bottom."""
        talk_end = self.beats["recap"]["talk"][1]
        room = self.end("recap") - max(talk_end, self.clock) - 0.2
        scroll, _ = review_seconds(self.slid)
        scroll = max(1.5, min(scroll, room - 2.6))                # the pause made for it (shorter if it is missing)
        d = self.slid
        self.go(max(talk_end + 0.4, self.clock), *[m.animate.shift(-UP * d) for m in self.col], rt=1.0)
        self.snap("review-top")
        self.go(self.clock + 0.6, *[m.animate.shift(UP * d) for m in self.col], rt=scroll, rate_func=linear)

    # ---------------------------------------------------------- the diagram
    def load_diagram(self):
        f = folder / "diagram.py"
        if not f.exists():
            return None
        spec = importlib.util.spec_from_file_location("diagram", f)
        mod = importlib.util.module_from_spec(spec)
        sys.modules["diagram"] = mod
        spec.loader.exec_module(mod)
        return mod

    def run_diagram(self, fn, name):
        try:
            fn(self)
        except Exception:
            print(f"[error] diagram.py {name}() failed:\n{traceback.format_exc(limit=6)}", flush=True)
            raise

    def at(self, word, n=1, offset=0.0):
        """When the n-th `word` is said in the current beat; the beat's start (+ offset) if it isn't said."""
        try:
            return self.cue(self.bid, word, n, offset)
        except KeyError:
            return self.beat(self.bid) + max(0.0, offset)

    def check(self, name):
        hidden = [m for m in getattr(self, "col", []) if not (self.view[1] - 0.05 <= m.get_center()[1] <= self.view[0] + 0.05)]
        if hidden:                                          # slid under a mask on purpose: not a layout problem
            keep = list(self.mobjects)
            self.mobjects = [m for m in self.mobjects if m not in hidden]
            try:
                problems = super().check(name)
            finally:
                self.mobjects = keep
        else:
            problems = super().check(name)
        if name in ("intro", "outro") or not hasattr(self, "PANEL"):     # the slides fill the board on purpose
            return problems
        x0, x1, y0, y1 = self.PANEL
        tol = 0.05
        for m in self.mobjects[1:]:
            if m in self.base or getattr(m, "is_logo", False):
                continue
            if isinstance(m, VMobject) and not m.has_points() and not m.submobjects:
                continue
            lo, hi = m.get_corner([-1, -1, 0]), m.get_corner([1, 1, 0])
            if hi[0] - lo[0] < 1e-3 and hi[1] - lo[1] < 1e-3:          # an empty group (nothing drawn)
                continue
            if lo[0] < x0 - tol or hi[0] > x1 + tol or lo[1] < y0 - tol or hi[1] > y1 + tol:
                p = (f"{type(m).__name__} {getattr(m, 'text', '')!r} is outside the diagram panel: it spans "
                     f"x {lo[0]:.2f}..{hi[0]:.2f}, y {lo[1]:.2f}..{hi[1]:.2f}; the panel is x {x0:.2f}..{x1:.2f}, y {y0:.2f}..{y1:.2f}")
                print(f"[check] {name}: {p}", flush=True)
                problems.append(p)
        return problems


if __name__ == "__main__":
    Explain().render()
