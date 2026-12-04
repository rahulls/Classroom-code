// Solution Player data format (see SOLUTION_PLAYER.md, section 4).
// Text fields may contain LaTeX: \( … \) inline, \[ … \] display. Keep the backslashes intact.

export type StepKind = "concept" | "step" | "answer" | "check" | "mistake" | "practice";

export type Step = {
  /** Kind of step; decides how it looks on the board. Default: "step". */
  k?: StepKind;
  /** Label shown above the step. */
  lb: string;
  /** Step content (LaTeX or simple HTML). */
  m: string;
  /** Narration: what to say for this step. Shown outside the board. */
  n: string;
};

export type Problem = {
  /** Used in the URL hash: /academy/solution-player#<id>. */
  id: string;
  title: string;
  /** Shown top right of the board, e.g. "Physics". */
  subject?: string;
  /** Shown top right of the board, e.g. "JEE Main". */
  type?: string;
  /** e.g. "Physics · Class 11 · JEE Main" */
  tag?: string;
  /** Problem statement (LaTeX allowed). */
  prob: string;
  /** Narration while reading the question. */
  read: string;
  /** Shown joined by commas in the Given box. */
  given?: string[];
  /** Shown joined by commas in the To find box. */
  find?: string[];
  /** Narration for the given data. */
  gnote: string;
  /** Optional diagram: an SVG string, or a function returning one. */
  fig?: string | (() => string);
  steps: Step[];
};
