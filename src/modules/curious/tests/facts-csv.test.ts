import { describe, expect, it } from "vitest";
import { checkDraft, draftToCsv, engineTexts, estimateSeconds, parseCuriousCsv, SAMPLE_CSV, spoken, topicOf, type Draft } from "../facts-csv";

const draft = (n: number, format: Draft["format"] = "short"): Draft => ({
  format,
  badge: "SPACE FACTS",
  titleLine1: "Space",
  titleLine2: "Wonders",
  youtubeTitle: "Space facts",
  youtubeDescription: "Line one, with a comma.\n\nLine \"two\".\n#science #space",
  youtubeTags: ["space facts", "science"],
  thumbTitle: "Thumb",
  thumbPrompt: "A planet, square 1:1",
  facts: Array.from({ length: n }, (_, i) => ({
    headline: `Fact number ${i + 1}, with a comma`,
    detail: `Because "quotes" and\nlines.`.replace("\n", " "),
    narration: i === 0 ? "Ten to the power nine" : "",
    imageTitle: `Picture ${i + 1}`,
    imagePrompt: `Prompt ${i + 1}, photorealistic`,
    source: "NASA",
  })),
});

describe("Curious Facts CSV", () => {
  it("reads the sample", () => {
    const { draft: d, issues } = parseCuriousCsv(SAMPLE_CSV, "long");
    expect(issues.filter((i) => i.level === "error")).toEqual([]);
    expect(d.format).toBe("short");
    expect(d.badge).toBe("SPACE FACTS");
    expect(d.facts).toHaveLength(1);
    expect(d.facts[0]!.headline).toBe("It may rain diamonds on Neptune");
    expect(d.facts[0]!.source).toMatch(/Nature Astronomy/);
    expect(d.youtubeDescription.split("\n").length).toBeGreaterThan(2);
    expect(d.youtubeTags).toContain("diamond rain");
    expect(d.thumbPrompt).toMatch(/Neptune/);
  });

  it("writes a CSV that reads back the same", () => {
    const d = draft(3);
    const back = parseCuriousCsv(draftToCsv(d)).draft;
    expect(back).toEqual(d);
    const long = draft(10, "long");
    expect(parseCuriousCsv(draftToCsv(long), "short").draft).toEqual(long);
  });

  it("refuses too many facts for a Short and files without a header", () => {
    expect(checkDraft(draft(4)).some((i) => i.level === "error")).toBe(true);
    expect(checkDraft(draft(10, "long")).some((i) => i.level === "error")).toBe(false);
    expect(parseCuriousCsv("just,some\ntext,here").issues[0]!.level).toBe("error");
  });

  it("accepts a plain header-only CSV with the format given", () => {
    const { draft: d, issues } = parseCuriousCsv("fact,explanation,prompt\nBananas are berries,Botanically speaking.,A banana\n", "long");
    expect(issues.filter((i) => i.level === "error")).toEqual([]);
    expect(d.format).toBe("long");
    expect(d.facts[0]).toMatchObject({ headline: "Bananas are berries", detail: "Botanically speaking.", imagePrompt: "A banana" });
  });

  it("words the intro and ending for 1, 3 and 10 facts", () => {
    expect(engineTexts(draft(1), 1).intro_voice).toMatch(/Here is one amazing space fact/);
    expect(engineTexts(draft(3), 3).intro_voice).toMatch(/Here are 3 amazing space facts/);
    expect(engineTexts({ ...draft(3), badge: "SCIENCE FACTS" }, 3).intro_voice).toMatch(/3 amazing science facts/);
    expect(engineTexts(draft(3), 3).intro_voice).toMatch(/fact number 3\? I bet you didn.t know/);
    expect(engineTexts(draft(3), 3).intro_lines[1]).toBe("Bet you don't know #3!");
    expect(engineTexts(draft(10, "long"), 10).outro_voice).toMatch(/Thank you for watching/);
    expect(engineTexts(draft(1), 1).outro_voice).toContain("{channel}");
  });

  it("topic words and spoken text", () => {
    expect(topicOf("SPACE FACTS")).toBe("space");
    expect(topicOf("SCIENCE FACTS")).toBe("");
    expect(topicOf("HUMAN BODY FACTS")).toBe("human body");
    expect(spoken({ headline: "A", detail: "B", narration: "" })).toBe("A. B.");
    expect(spoken({ headline: "A", detail: "B", narration: "Said" })).toBe("Said");
    expect(estimateSeconds(draft(3))).toBeGreaterThan(30);
    expect(estimateSeconds(draft(3))).toBeLessThan(60);
  });
});
