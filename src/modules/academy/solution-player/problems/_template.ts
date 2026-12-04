// TEMPLATE: copy this file, rename it (e.g. physics-newtons-laws-01.ts), fill it in, then add it to problems/index.ts.
// Nothing else needs changing: the player reads the list from problems/index.ts.
//
// Maths and units: write them inside \( … \) for inline, \[ … \] for display (LaTeX).
// Keep String.raw`…` around anything with a backslash.
//
// Step kinds (k): "concept" (gold), "step" (white), "answer" (green box),
//                 "check" (light green), "mistake" (red), "practice" (dashed gold).
//
// Diagram (fig, optional): an SVG with viewBox="0 0 440 205" and class="fg".
// Wrap parts in <g class="f" data-at="N"> to make them appear at step N:
//   -1 = with the question, 0 = with Given/To find, 1 = first solution step, 2 = second…
// Add class="draw" pathLength="1" to a path inside a group to make it trace itself.
// Marker ids (e.g. id="tW") must be unique across problems.

import type { Problem } from "../types";

export const problem: Problem = {
  id: "subject-topic-01", // used in the link: /academy/solution-player#subject-topic-01
  title: "Short title of the problem",
  tag: "Physics · Class 11 · Chapter name",
  prob: String.raw`Full problem statement. Use \(g = 10\ \text{m/s}^2\) for maths.`,
  read: "What to say while reading the question.",
  given: [String.raw`\(u = 0\)`, String.raw`\(t = 5\ \text{s}\)`],
  find: [String.raw`\(v\)`],
  gnote: "What to say about the given data.",

  fig: `<svg class="fg" viewBox="0 0 440 205" role="img" aria-label="Diagram">
    <g class="f" data-at="-1">
      <line x1="20" y1="160" x2="420" y2="160" stroke="#ffffff55" stroke-width="1.5"/>
    </g>
    <g class="f" data-at="1">
      <text x="220" y="100" text-anchor="middle" font-size="14" fill="#e3b341">Appears at step 1</text>
    </g>
  </svg>`,

  steps: [
    { k: "concept", lb: "Key idea", m: String.raw`\(v = u + at\)`, n: "What to say for this step." },
    { k: "step", lb: "Substitute", m: String.raw`\[v = 0 + 2 \times 5\]`, n: "…" },
    { k: "answer", lb: "Answer", m: String.raw`\[v = 10\ \text{m/s}\]`, n: "…" },
    { k: "check", lb: "Quick check", m: String.raw`Units: \(\text{m/s}^2 \times \text{s} = \text{m/s}\ \checkmark\)`, n: "…" },
    { k: "mistake", lb: "Common mistake", m: "What students usually get wrong.", n: "…" },
    { k: "practice", lb: "Try this yourself", m: "A similar question for the viewer.", n: "Pause the video and try this." },
  ],
};
