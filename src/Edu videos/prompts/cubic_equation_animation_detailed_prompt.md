# Production Prompt: Neon Cubic Equation Animation

## Objective

Create a polished, mathematically accurate educational animation for a
YouTube-style video. The animation must show the cubic function

\[ y = 2x\^3 - 5x\^2 + 2 \]

being traced progressively as the input value (x) moves from negative to
positive values. A moving point must travel along the curve, the
corresponding (x) and (y) values must update continuously, and the
camera must smoothly follow the point while dynamically zooming in and
out.

This is a mathematics teaching visualisation, not an abstract
science-fiction animation. Mathematical correctness, readable labels,
and a clear explanation of the relationship between (x) and (y) are
essential.

## Deliverable and technical format

-   Final output: MP4 video.
-   Resolution: 1920 × 1080 preferred; 1280 × 720 minimum.
-   Aspect ratio: 16:9 landscape.
-   Frame rate: 30 fps preferred; 24 fps acceptable.
-   Duration: approximately 30 seconds.
-   Dark navy / near-black background.
-   Smooth motion, clean antialiasing, crisp typography.
-   No watermarks, logos, unrelated decorations, or extra text.
-   Audio must be included and synchronised with the visual events.
-   Render all mathematical symbols and numerical values accurately.

## Visual design

Use a premium, modern educational-video style.

### Colour palette

-   Background: very dark navy, approximately `#070B16`.
-   Graph plotting area: dark blue-black, approximately `#0A1020`.
-   Main curve: bright neon cyan, approximately `#66F0FF`.
-   Curve glow: cyan, subtle and restrained.
-   Moving point: luminous yellow, approximately `#FFE66D`, with a white
    edge and soft glow.
-   Axis-intersection highlight: neon magenta, approximately `#FF70E1`.
-   Coordinate guides: yellow dashed lines.
-   Main text: cool white.
-   Secondary labels and grid: muted blue-grey.
-   Calculation values: high-contrast white/cyan/yellow.

Avoid excessive bloom. The graph and text must remain sharp and
readable.

## Screen layout

Use a two-column composition.

### Left side: graph

Allocate approximately 65--68% of the video width to the graph.

Show: - A clearly visible horizontal X-axis and vertical Y-axis. - A
subtle coordinate grid. - Positive and negative tick labels on both
axes. - The cubic curve, drawn progressively as the moving point
advances. - A glowing moving point at the current ((x,y)) coordinate. -
A thin dashed vertical guide from the point to the X-axis. - A thin
dashed horizontal guide from the point to the Y-axis. - A subtle glow or
short trail behind the moving point.

Keep the axes visible throughout the animation. The curve must be
mathematically faithful to the specified equation.

### Right side: live calculation panel

Allocate approximately 25--27% of the video width to a fixed, dark panel
with a subtle border and generous internal padding.

The panel must have four distinct, vertically separated sections:

1.  **LIVE CALCULATION** --- panel heading.
2.  **CURRENT COORDINATES** --- show the current values:
    -   `x = [current value]`
    -   `y = [current value]`
3.  **SUBSTITUTE INTO EQUATION** --- show the current substitution in
    readable, separate lines:
    -   `2 × (x value)³`
    -   `− 5 × (x value)²`
    -   `+ 2`
4.  **RESULT** --- show:
    -   `y = [calculated result]`

The coordinate values and the calculation must never overlap. Do not
place the calculation heading, coordinate labels, or result in the same
vertical region. Use consistent left alignment, adequate line spacing,
and font sizes that remain readable at 1280 × 720.

Update the values continuously as the point moves. At axis
intersections, visually highlight both coordinate values using a clear
coloured background or outline. Keep the calculation panel fixed while
the graph camera moves.

## Equation and animation behaviour

The equation is:

\[ y = 2x\^3 - 5x\^2 + 2 \]

Animate the input (x) continuously from approximately `-1.5` to `3.0`.

For each frame: 1. Calculate the current value of (y) using the
equation. 2. Place the moving point exactly at ((x,y)). 3. Extend the
curve so the viewer sees it being drawn progressively. 4. Update the
coordinate values in the right panel. 5. Update the substitution and
result in the calculation panel. 6. Move the camera smoothly to keep the
point comfortably visible.

Do not approximate the curve with an unrelated shape. Do not animate the
point independently of the equation. The point must always lie on the
actual function.

## Required axis intersections and timed holds

The animation must stop the moving point for exactly 2 seconds at each
of the following four axis intersections. During each hold, keep the
point visible and stationary, retain the curve, highlight the coordinate
values, and play a short impact/chime sound.

**Do not display the word "PAUSE" or any instruction saying that the
animation is paused.** The visual hold and highlight should communicate
the event naturally.

The event order must follow increasing (x):

  Event                            Coordinate Display
  ------------------------ ------------------ ---------------------------
  First X-axis crossing         `(-0.571, 0)` `x = -0.571`, `y = 0.000`
  Y-axis crossing            `(0.000, 2.000)` `x = 0.000`, `y = 2.000`
  Second X-axis crossing         `(0.758, 0)` `x = 0.758`, `y = 0.000`
  Third X-axis crossing          `(2.313, 0)` `x = 2.313`, `y = 0.000`

Use the more precise root values internally: - First root: approximately
`-0.570668`. - Second root: approximately `0.757569`. - Third root:
approximately `2.313099`.

The displayed values may be rounded to three decimal places, but the
point must use the precise values so it lands exactly on the axis.

At every X-axis crossing: - The point must sit exactly on `y = 0`. -
Highlight the X-axis intersection with a subtle magenta pulse or ring. -
Emphasise the displayed `x` and `y` values. - Show `y = 0.000` clearly.

At the Y-axis crossing: - The point must sit exactly on `x = 0`. -
Highlight the Y-axis intersection with a subtle cyan/magenta pulse or
ring. - Emphasise the displayed `x` and `y` values. - Show `x = 0.000`
and `y = 2.000` clearly.

After each two-second hold, continue the trace smoothly from the same
point. Do not jump to another part of the curve.

## Camera movement and zoom

The camera must follow the moving point smoothly without jitter.

-   Begin with a useful view of the negative-(x) region.
-   Zoom in when the point is in a region where smaller changes in the
    curve are easier to inspect.
-   Zoom out gradually as the magnitude of the values grows and more of
    the curve needs to fit on screen.
-   Avoid abrupt changes in scale.
-   Avoid clipping the moving point, curve, axis labels, or coordinate
    guides.
-   Preserve a clear sense of the X- and Y-axis orientation.
-   At the end, smoothly zoom out to show the complete curve across the
    animated domain, including its negative and positive regions.

The camera should not obscure the fixed right-side calculation panel.

## Audio direction

Create an original, subtle, progressive electronic instrumental
background track. Do not use copyrighted songs or recognisable existing
music.

### Background music

-   Start gently with a soft electronic pulse or arpeggio.
-   Gradually introduce additional layers as the curve develops.
-   Build energy progressively through the animation.
-   Keep the music atmospheric, focused, and suitable for a mathematics
    explainer.
-   Avoid vocals, lyrics, heavy percussion, or distracting melodies.
-   Keep the music at a lower volume than the axis-hit effects.
-   Fade in at the beginning and fade out smoothly at the end.

### Axis-intersection sound effects

At the exact moment the moving point reaches each of the four
intersections, play a short, satisfying, clean hit sound: - A soft
low-frequency impact or thump. - A bright, short glassy chime or ping
layered over it. - A quick decay, with no long echo. - The effect should
be noticeable but not startling. - Synchronise each hit precisely with
the point reaching the axis. - Do not play repeated hits throughout the
two-second hold; one hit per intersection is sufficient.

## Ending

After the point reaches the end of the specified sweep: - Stop the
moving point. - Smoothly zoom out. - Display the completed cubic curve
across the full domain. - Keep the equation visible. - Keep the
calculation panel clean and legible. - Let the final composition hold
briefly before fading out.

## Mathematical validation checklist

Before rendering the final video, verify all of the following:

-   The plotted function is exactly `y = 2*x^3 - 5*x^2 + 2`.
-   The moving point always satisfies the equation.
-   At `x = 0`, the point is `(0, 2)`.
-   The three X-axis roots are approximately `-0.570668`, `0.757569`,
    and `2.313099`.
-   The point is exactly on the relevant axis during each hold.
-   Each of the four holds lasts exactly 2 seconds.
-   The displayed coordinate values match the moving point.
-   The calculation panel does not overlap itself at any time.
-   The graph and labels remain within the frame during zooming.
-   Each axis-hit sound is synchronised with the corresponding
    intersection.
-   Background music is original and mixed below the hit effects.
-   There is no visible text saying "PAUSE".

## Important implementation guidance for AI animation tools

If using a text-to-video model, prioritise the overall visual style and
camera movement, but be aware that generative video models may distort
equations, tick labels, and changing numerical text.

For a mathematically exact result, use a programmable animation or
motion-graphics tool (for example, Manim, Blender, After Effects with
expressions, or Python/Matplotlib animation) and use AI tools for visual
styling or production assistance.

If the tool supports keyframes, expressions, scripting, or data-driven
animation, calculate the curve and coordinate values from the equation
rather than manually keyframing an approximate curve.

**The most important requirement is mathematical accuracy.** A beautiful
animation with incorrect coordinates, incorrect roots, a point that does
not lie on the curve, or overlapping calculation text is not an
acceptable result.
