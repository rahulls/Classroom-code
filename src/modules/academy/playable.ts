import "server-only";
import { PROBLEMS } from "./solution-player/problems";
import type { Problem } from "./solution-player/types";
import { toProblem } from "./schema";
import { listStored, readStored, validId } from "./store";

// Everything the Solution Player can show: the sample problems and the problems the teacher has approved.
// Passed to the browser as plain data (diagram functions are run here first).

function plain(p: Problem): Problem {
  return { ...p, fig: typeof p.fig === "function" ? p.fig() : p.fig, steps: p.steps.map((s) => ({ ...s })) };
}

export function playableProblems(): Problem[] {
  const approved = listStored()
    .filter((r) => r.status === "approved" && r.draft)
    .map((r) => toProblem(r.id, r.draft!));
  return [...PROBLEMS.map(plain), ...approved];
}

/** One playable problem by id (sample or approved), or null. */
export function playableProblem(id: string): Problem | null {
  if (PROBLEMS.some((p) => p.id === id)) return playableProblems().find((p) => p.id === id) ?? null;
  if (!validId(id)) return null;
  const rec = readStored(id);
  return rec?.status === "approved" && rec.draft ? toProblem(id, rec.draft) : null;
}
