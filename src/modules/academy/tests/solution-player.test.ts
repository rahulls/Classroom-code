import { describe, expect, it } from "vitest";
import { PROBLEMS } from "../solution-player/problems";
import { clampIdx, counterText, isCurrent, isRevealed, itemCount, notesFor } from "../solution-player/steps";
import type { Problem } from "../solution-player/types";

const sample: Problem = {
  id: "t",
  title: "t",
  prob: "p",
  read: "READ",
  gnote: "GIVEN",
  steps: [
    { lb: "one", m: "m1", n: "N1" },
    { lb: "two", m: "m2", n: "N2" },
  ],
};

describe("Solution Player step model (SOLUTION_PLAYER.md section 2)", () => {
  it("has the given box plus one item per step", () => {
    expect(itemCount(sample)).toBe(3);
  });

  it("clamps the reveal index between -1 and the last item", () => {
    expect(clampIdx(-5, sample)).toBe(-1);
    expect(clampIdx(0, sample)).toBe(0);
    expect(clampIdx(99, sample)).toBe(2);
  });

  it("shows the notes for the question, the given box, then each step", () => {
    expect(notesFor(sample, -1)).toBe("READ");
    expect(notesFor(sample, 0)).toBe("GIVEN");
    expect(notesFor(sample, 1)).toBe("N1");
    expect(notesFor(sample, 2)).toBe("N2");
  });

  it("counts from the question, then steps", () => {
    expect(counterText(sample, -1)).toBe("Question · 0 of 3");
    expect(counterText(sample, 0)).toBe("Step 1 of 3");
    expect(counterText(sample, 2)).toBe("Step 3 of 3");
  });

  it("reveals earlier items and marks only the current one", () => {
    expect(isRevealed(0, 1)).toBe(true);
    expect(isRevealed(2, 1)).toBe(false);
    expect(isCurrent(1, 1)).toBe(true);
    expect(isCurrent(0, 1)).toBe(false);
  });

  it("uses the same notes and counts for every sample problem", () => {
    for (const p of PROBLEMS) {
      expect(p.steps.length).toBeGreaterThan(0);
      const last = itemCount(p) - 1;
      expect(notesFor(p, last)).toBe(p.steps.at(-1)?.n);
      expect(p.id).toMatch(/^[a-z0-9-]+$/); // safe in the URL hash
    }
  });

  it("has unique problem ids", () => {
    const ids = PROBLEMS.map((p) => p.id);
    expect(new Set(ids).size).toBe(ids.length);
  });
});
