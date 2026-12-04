// Pure step model for the Solution Player (SOLUTION_PLAYER.md, section 2). No DOM here, so it can be tested directly.
import type { Problem } from "./types";

/**
 * Reveal index: -1 = question only, 0 = + Given/To find, k >= 1 = + solution step k.
 * Items are the Given box followed by each step, so there are 1 + steps.length of them.
 */
export function itemCount(p: Problem): number {
  return 1 + p.steps.length;
}

/** Keeps the reveal index inside -1 … itemCount-1. */
export function clampIdx(idx: number, p: Problem): number {
  return Math.max(-1, Math.min(itemCount(p) - 1, idx));
}

/** Narration for the current reveal index. */
export function notesFor(p: Problem, idx: number): string {
  if (idx < 0) return p.read;
  if (idx === 0) return p.gnote;
  return p.steps[idx - 1]?.n ?? "";
}

/** Counter text under the board. */
export function counterText(p: Problem, idx: number): string {
  const n = itemCount(p);
  return idx < 0 ? `Question · 0 of ${n}` : `Step ${idx + 1} of ${n}`;
}

/** A revealed item shows in full; a diagram group with data-at = at shows once at >= at. */
export function isRevealed(itemIndex: number, idx: number): boolean {
  return itemIndex <= idx;
}

export function isCurrent(itemIndex: number, idx: number): boolean {
  return itemIndex === idx;
}
