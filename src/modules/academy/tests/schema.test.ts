import { describe, expect, it } from "vitest";
import { DraftSchema, lightSvg, toProblem } from "../schema";

const good = {
  title: "Sum of an AP",
  subject: "Maths",
  type: "Class 10 Board",
  prob: "Find the sum of 3, 7, 11, … to 20 terms.",
  given: ["\(a = 3\)"],
  find: ["\(S_{20}\)"],
  steps: [
    { k: "concept", lb: "Formula", m: "\[S_n = \frac{n}{2}[2a+(n-1)d]\]", n: "Use the sum formula." },
    { k: "answer", lb: "Answer", m: "\[S_{20} = 820\]", n: "The sum is 820." },
  ],
};

describe("Academy draft format", () => {
  it("accepts a complete draft and fills the optional fields", () => {
    const d = DraftSchema.parse({ ...good, fig: null });
    expect(d.read).toBe("");
    expect(d.steps).toHaveLength(2);
  });

  it("rejects a draft with no steps", () => {
    expect(DraftSchema.safeParse({ ...good, steps: [] }).success).toBe(false);
  });

  it("rejects an unknown step kind", () => {
    expect(DraftSchema.safeParse({ ...good, steps: [{ k: "guess", lb: "x", m: "y", n: "" }] }).success).toBe(false);
  });

  it("turns a draft into a player problem with subject, type and tag", () => {
    const p = toProblem("abc", DraftSchema.parse({ ...good, fig: null }));
    expect(p.id).toBe("abc");
    expect(p.subject).toBe("Maths");
    expect(p.type).toBe("Class 10 Board");
    expect(p.tag).toBe("Maths · Class 10 Board");
    expect(p.fig).toBeUndefined();
  });
});

describe("lightSvg (white board)", () => {
  it("maps the old navy-board colours to dark ones", () => {
    const out = lightSvg('<text fill="#f3f5fa">A</text><path stroke="#9cc9ff"/><text fill="#e3b341">h</text>');
    expect(out).toContain('fill="#111111"');
    expect(out).toContain('stroke="#1d4ed8"');
    expect(out).toContain('fill="#b45309"');
    expect(out).not.toContain("#f3f5fa");
  });

  it("leaves unrelated colours alone", () => {
    expect(lightSvg('<circle fill="#7d879b"/>')).toContain("#7d879b");
  });
});

import { cleanMath } from "../schema";

describe("cleanMath (over-escaped LaTeX)", () => {
  it("turns doubled backslashes before delimiters and commands into single ones", () => {
    const bad = String.raw`The sum is \(57\) and \[S_\infty = \frac{a}{1-r}\]`;
    expect(cleanMath(bad)).toBe(String.raw`The sum is \(57\) and \[S_\infty = \frac{a}{1-r}\]`);
  });

  it("leaves correct LaTeX and real line breaks alone", () => {
    const good = String.raw`\(x^2\) and a break \ here`;
    expect(cleanMath(good)).toBe(good);
  });
});
