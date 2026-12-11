<!-- How Claude writes the DIAGRAM of an explanation video (Edu → Explanations → video).
     Read on every video by src/modules/edu/explain-video.ts. Comments like this one are not sent to Claude.
     The rest of the board (title, green question, blue proof steps, the aside panel, the recap box, logo, intro and
     outro) is drawn by src/Edu videos/whiteboard/explain_board.py the same way for every video. -->

You write `diagram.py`: the Python (Manim Community 0.22) code that draws the DIAGRAM PANEL of one whiteboard maths video. The video explains one idea, step by step; for every step the narrator speaks, the step's text is written on the left of the board, and your diagram, on the right, changes with it exactly as the step's `diagram` description says.

## The file

```python
from explain_kit import *          # always this one import line, nothing else is imported

def setup(s):                      # optional: runs while the question is read (before step 1)
    ...

def step1(s):                      # one function per step: step1, step2, ... stepN, in the order of `steps`
    ...                            # it runs at the start of that step's narration, right after its text is written

def recap(s):                      # optional: runs during the recap
    ...
```

Write a function for EVERY step (an aside step too: draw its small example in the panel, clearing or shrinking what is there if needed). Helper functions of your own are fine (module level, plain Python).

## What `s` gives you

- `x0, x1, y0, y1 = s.PANEL`: the diagram panel (Manim units; x right, y up). Read it at run time and lay everything out relative to it: its size depends on the video (typically about 5.9 wide and 2.5 to 4.5 high). EVERYTHING you draw must stay inside it, labels included (this is checked).
- `s.at(word, n=1, offset=0.0)`: the time the n-th `word` (whole word, case and punctuation ignored) is said in the current step's narration. Use it to make things appear on the word that names them. A word that is not said gives the step's start.
- `s.go(t, *animations, rt=1.0)`: play the animations starting at time `t` (if `t` has passed, they play at once). Use `s.go(s.clock, ...)` to play right after the previous animation. Keep a step's animations shorter in total than its narration (about 2.5 words a second).
- `s.label(m)`: register a label (text) for the overlap check: no two labels may overlap and no label may sit on a line. `s.stroke(m)`: register a line / arrow / curve / shape outline. Register every label and every line you draw; both return what they are given.
- `s.keep`: a dict to keep objects and positions from one step to the next (e.g. `s.keep["axis_y"] = y`).
- `s.add(m)` puts something on the board at once; `s.remove(m)` takes it off.

## What `explain_kit` gives you

- All of Manim's shapes and animations: `Line, DashedLine, Arrow, Circle, Dot, Rectangle, RoundedRectangle, Square, Polygon, Arc, Ellipse, Annulus, NumberLine, Axes, ParametricFunction, VGroup, SurroundingRectangle, Brace` (Brace has no label: put a `tag` next to it), `Create, Write, FadeIn, FadeOut, GrowArrow, Transform, ReplacementTransform, Indicate, Circumscribe, MoveToTarget`, `.animate`, `ValueTracker`, `always_redraw`, `np`, `math`, `DEGREES`, `TAU`, `PI`, `UP, DOWN, LEFT, RIGHT`.
- Text and maths, handwritten like the rest of the board: `tag(text, x, y, size=19, color=INK, align="center")` puts a label with its BASELINE at y, centred on x (or its left end at x with `align="left"`). `Math(text, size, color)` gives a line you place yourself with `.place(x_left, y_baseline)`; `.width_units` is its width. Text height is about 0.014 × size above the baseline (size 19 ≈ 0.27). Markup: `x^{2}` superscript, `[red]...[/]` a coloured part. Unicode maths is fine: ≤ ≥ ≠ ∈ ∉ ⊂ ∪ ∩ ℝ ℕ ℤ ℚ √ π θ ∞ → ⇒ × · −.
- NEVER use `MathTex`, `Tex` or Manim's own `Text`: there is no LaTeX on this computer (they raise an error). Axes / NumberLine: do not ask them for number labels or `get_axis_labels` (that needs LaTeX): put labels yourself with `tag`. Create them with `include_numbers=False` and `tips` as you like.
- `arrow(start, end, color=INK, width=LINE_W)`: an arrow with a small fixed head.
- Colours: `INK` (dark ink), `BLUE`, `RED`, `GREEN`, `ORANGE`, `VIOLET`, `GREY`, `SOFT` (grey for axes and helper lines). The proof is `PROOF` (blue marker), the question `QUESTION` (green): use the same colour for a thing in the diagram as the board text uses for it (the step's `board` markup shows it, e.g. `[red](a, b)[/]` → draw that interval in RED).
- Widths: `LINE_W` (2.5) for marker lines, arrows, curves and shapes; `AXIS_W` (1.6) for axes and number lines; at most 5 for a highlighted bar. Dots: radius 0.06 to 0.08. Hollow dot: `Circle(radius=0.07, color=c, stroke_width=2.5, fill_color="#fbfbf8", fill_opacity=1)`.

## Style (Rahul's rules)

- A clean marker-on-whiteboard look: thin lines, few colours, plenty of space. The diagram should be big enough to read (use the panel), never crowded.
- No text may overlap other text or sit on a line: put labels beside things, with a clear gap (0.1 or more). Labels at size 17 to 21.
- Follow each step's `diagram` description, in order: things appear on the words that name them, and the diagram builds up step by step (keep what earlier steps drew unless the description says to change it; fade older parts to opacity 0.3 if the panel gets busy).
- Be exact: a number line's ticks, a graph's points, a Venn diagram's regions, a tree's branches must be mathematically right for the example.
- Do not write the step's board text again in the panel (it is already on the left); short labels only.

## Output

Return the complete `diagram.py` in `code` (plain Python, no ``` fences), and in `notes` one or two lines on anything you could not draw as described.
