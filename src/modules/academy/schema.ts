// Shared, pure definitions for Academy problems: the draft format the AI fills in and the teacher reviews.
import { z } from "zod";
import type { Problem, StepKind } from "./solution-player/types";

export const STEP_KINDS = ["concept", "step", "answer", "check", "mistake", "practice"] as const satisfies readonly StepKind[];

export const StepSchema = z.object({
  k: z.enum(STEP_KINDS).default("step"),
  lb: z.string().trim().min(1).max(120),
  m: z.string().trim().min(1).max(4000),
  n: z.string().trim().max(1500).default(""),
});

/** One problem as it is reviewed and played. Text may contain LaTeX: inline and display maths in \( … \) and \[ … \]. */
export const DraftSchema = z.object({
  title: z.string().trim().min(3).max(160),
  subject: z.string().trim().min(1).max(40),
  type: z.string().trim().max(60).default(""),
  tag: z.string().trim().max(160).default(""),
  prob: z.string().trim().min(3).max(4000),
  read: z.string().trim().max(1000).default(""),
  given: z.array(z.string().trim().min(1).max(300)).max(12).default([]),
  find: z.array(z.string().trim().min(1).max(300)).max(8).default([]),
  gnote: z.string().trim().max(1000).default(""),
  fig: z.string().trim().max(60000).nullable().default(null),
  steps: z.array(StepSchema).min(1).max(30),
});
export type Draft = z.infer<typeof DraftSchema>;

/** confirm: the statement is read and waiting for the teacher to check it. processing: the AI is working. */
export type ProblemStatus = "confirm" | "processing" | "review" | "approved" | "failed";

/** What is stored for each submitted problem (JSON file in the Academy storage folder). */
export type StoredProblem = {
  id: string;
  status: ProblemStatus;
  createdAt: string;
  updatedAt: string;
  subject: string;
  type: string;
  sourceText: string;
  /** Uploaded screenshot: its file name and extension (the bytes are kept beside the record). */
  source: { name: string; ext: "png" | "jpg" | "webp" } | null;
  draft: Draft | null;
  error: string | null;
};

/**
 * Colours for a white page. The sample diagrams were drawn for the old navy board, so their light colours
 * are mapped to dark ones. Anything not listed stays as it is.
 */
const LIGHT: Record<string, string> = {
  "#f3f5fa": "#111111",
  "#ffffff55": "#00000066",
  "#c9d3e6": "#444444",
  "#9cc9ff": "#1d4ed8",
  "#e3b341": "#b45309",
  "#5fd38d": "#15803d",
  "#8fe0b0": "#15803d",
  "#ff9b9b": "#b42318",
  "#0f2142": "#111111",
};

export function lightSvg(svg: string): string {
  return svg.replace(/#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?\b/g, (c) => LIGHT[c.toLowerCase()] ?? c);
}

/**
 * Repairs over-escaped LaTeX: a doubled backslash before a delimiter or command (for example two backslashes
 * before "(" or before "frac") becomes one. Real line breaks (a double backslash followed by a space) are left alone.
 */
export function cleanMath(s: string): string {
  let out = s;
  for (let i = 0; i < 3; i++) out = out.replace(/\\\\(?=[A-Za-z\[\]()\\,;:!{}|])/g, "\\");
  return out;
}

/** Applies cleanMath to every text field of a draft. */
export function cleanDraft(d: Draft): Draft {
  return {
    ...d,
    prob: cleanMath(d.prob),
    read: cleanMath(d.read),
    given: d.given.map(cleanMath),
    find: d.find.map(cleanMath),
    gnote: cleanMath(d.gnote),
    fig: d.fig,
    steps: d.steps.map((s) => ({ ...s, m: cleanMath(s.m), n: cleanMath(s.n) })),
  };
}

/** A stored draft as the player's Problem (plain data, no functions, so it can cross to the browser). */
export function toProblem(id: string, draft: Draft): Problem {
  const d = cleanDraft(draft);
  return {
    id,
    title: d.title,
    subject: d.subject,
    type: d.type,
    tag: d.tag || [d.subject, d.type].filter(Boolean).join(" · "),
    prob: d.prob,
    read: d.read,
    given: d.given,
    find: d.find,
    gnote: d.gnote,
    fig: d.fig ?? undefined,
    steps: d.steps.map((s) => ({ k: s.k, lb: s.lb, m: s.m, n: s.n })),
  };
}
