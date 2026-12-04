import { describe, expect, it } from "vitest";
import { sanitizeStatement } from "../sanitize";

describe("sanitizeStatement", () => {
  it("removes stray LaTeX brackets around plain numbers", () => {
    const pasted = String.raw`The sum of an infinite G.P. is \(57\) and the sum of the cubes of its terms is \(9747\). Find the G.P.`;
    expect(sanitizeStatement(pasted)).toBe("The sum of an infinite G.P. is 57 and the sum of the cubes of its terms is 9747. Find the G.P.");
  });

  it("removes doubled delimiters and display brackets", () => {
    expect(sanitizeStatement(String.raw`Solve \[x^2 = 4\]`)).toBe("Solve x^2 = 4");
  });

  it("keeps the text and line breaks, and fixes minus signs and spacing", () => {
    expect(sanitizeStatement("  Find  x.\r\n\r\n\r\nGiven −3 and 4.  ")).toBe("Find x.\n\nGiven -3 and 4.");
  });
});
