import { describe, expect, it } from "vitest";
import { IT402_BLOCKS, it402Body, it402Problems, isIt402, type It402Item } from "../domain/it402-layout";

// A paper that fits the IT 402 layout: 30 objective items (6 per block), then 16 written questions.
function fitting(): It402Item[] {
  const out: It402Item[] = [];
  for (const b of IT402_BLOCKS) {
    for (let k = 0; k < b.count; k++) {
      const n = b.first + k;
      out.push(
        b.section === "A"
          ? { number: n, marks: 1, type: "mcq", text: `Objective ${n}`, options: ["a", "b", "c", "d"] }
          : { number: n, marks: b.perItem, type: "short", text: `Written ${n}`, options: [] },
      );
    }
  }
  return out;
}

describe("IT 402 layout", () => {
  it("is used for the IT subject only", () => {
    expect(isIt402("IT")).toBe(true);
    expect(isIt402("Maths")).toBe(false);
  });

  it("accepts a paper that matches the 50-mark format", () => {
    const items = fitting();
    expect(items).toHaveLength(46);
    expect(it402Problems(items)).toEqual([]);
    const marksA = items.filter((i) => i.type === "mcq").reduce((a, i) => a + i.marks, 0);
    expect(marksA).toBe(30); // 30 objective items; students answer 24 (4 + 5 + 5 + 5 + 5)
  });

  it("reports wrong counts, marks and types", () => {
    const items = fitting();
    items.pop();
    expect(it402Problems(items).join(" ")).toMatch(/needs 46 questions/);

    const bad = fitting();
    bad.find((i) => i.number === 42)!.marks = 2; // Q.17 items are worth 4
    expect(it402Problems(bad).join(" ")).toMatch(/Question 42 should be worth 4/);

    const wrongType = fitting();
    wrongType.find((i) => i.number === 3)!.type = "short";
    expect(it402Problems(wrongType).join(" ")).toMatch(/Question 3 must be an objective/);
  });

  it("prints the sample's section headings, mark lines and numbering", () => {
    const html = it402Body({ title: "Information Technology (402) – Practice Paper 1", code: "C10-IT-P1-CBSE", klass: 10, board: "CBSE", items: fitting(), tuition: "Rahul Shah Classes" });
    expect(html).toContain("SECTION A: OBJECTIVE TYPE QUESTIONS");
    expect(html).toContain("SECTION B: SUBJECTIVE TYPE QUESTIONS");
    expect(html).toContain("Answer any 4 out of the given 6 questions on Employability Skills:");
    expect(html).toContain("(4 × 1 = 4 marks)");
    expect(html).toContain("(3 × 4 = 12 marks)");
    expect(html).toContain("Maximum Marks: 50");
    expect(html).toContain("PRACTICE PAPER 1"); // the subject prefix is not repeated
    expect(html).toContain(">Q.21<"); // Section B numbering runs Q.6 to Q.21
    expect(html).toContain(">vi.<"); // Section A parts use roman numerals
  });
});
