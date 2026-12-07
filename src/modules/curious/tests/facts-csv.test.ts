import { describe, expect, it } from "vitest";
import { categoryWord, checkDraft, detailSteps, draftToCsv, engineTexts, estimateSeconds, explained, explainWords, hookTexts, normalizeDraft, parseCuriousCsv, SAMPLE_CSV, spoken, teaseOf, topicOf, verdictOf, type Draft } from "../facts-csv";

const draft = (n: number, format: Draft["format"] = "short"): Draft => ({
  format,
  play: "qa",
  endQuestion: "The Sun is a star",
  badge: "SPACE FACTS",
  titleLine1: "Space",
  titleLine2: "Wonders",
  youtubeTitle: "Space facts",
  youtubeDescription: "Line one, with a comma.\n\nLine \"two\".\n#science #space",
  youtubeTags: ["space facts", "science"],
  thumbTitle: "Thumb",
  thumbPrompt: "A planet, square 1:1",
  hookText: "It RAINS diamonds?!",
  hookSub: "3 space facts that sound fake",
  hookVoice: "Wait, it rains diamonds?",
  bgTitle: "Blue clouds",
  bgPrompt: "Deep blue clouds, 9:16",
  facts: Array.from({ length: n }, (_, i) => ({
    headline: `Fact number ${i + 1}, with a comma`,
    detail: `Because "quotes" and\nlines.`.replace("\n", " "),
    narration: i === 0 ? "Ten to the power nine" : "",
    imageTitle: `Picture ${i + 1}`,
    imagePrompt: `Prompt ${i + 1}, photorealistic`,
    source: "NASA",
    question: `Question ${i + 1}?`,
    verdict: "",
    tease: i === 0 ? "Next one, with a comma, is wild" : "",
    comment: i === 1 ? "Comment YES or NO!" : "",
    image2Title: i === 0 ? "Second picture" : "",
    image2Prompt: i === 0 ? "Another prompt, square" : "",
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

  it("reads the hooked columns of the sample and keeps old drafts working", () => {
    const { draft: d } = parseCuriousCsv(SAMPLE_CSV);
    expect(d.hookText).toBe("It RAINS diamonds?!");
    expect(d.bgPrompt).toMatch(/Neptune/);
    expect(d.facts[0]!.question).toBe("Can it rain diamonds on a planet?");
    expect(d.facts[0]!.comment).toMatch(/YES or NO/);
    const old = normalizeDraft({ format: "short", badge: "X", facts: [{ headline: "H" }] } as unknown as Draft);
    expect(old.hookText).toBe("");
    expect(old.facts[0]).toMatchObject({ headline: "H", question: "", image2Prompt: "" });
  });

  it("hooked texts, teasers and categories", () => {
    const d = draft(3);
    expect(hookTexts(d).hook_text).toBe("It RAINS diamonds?!");
    expect(hookTexts(d).hook_fact).toBe(3);
    const bare = { ...d, hookText: "", hookSub: "", hookVoice: "" };
    expect(hookTexts(bare, "History").hook_sub).toBe("3 history facts that sound fake");
    expect(hookTexts(bare, "History").hook_text).toBe("Question 3?");
    expect(hookTexts({ ...bare, facts: bare.facts.slice(0, 1) }, "General knowledge").hook_sub).toBe("A fact that sounds fake");
    expect(hookTexts({ ...d, format: "long", endQuestion: "" }).end_voice).toMatch(/^Subscribe/);
    expect(teaseOf({ tease: "" }, 1, 3)).toBe("And now… the craziest one.");
    expect(teaseOf({ tease: "" }, 0, 3)).toMatch(/next/i);
    expect(teaseOf({ tease: "Own" }, 1, 3)).toBe("Own");
    expect(categoryWord("Nature & Earth")).toBe("nature and earth");
    expect(engineTexts({ ...d, badge: "" }, 3, "Food").quiz_badge).toBe("FOOD FACTS");
    expect(checkDraft(draft(25, "long")).some((i) => i.level === "error")).toBe(false);
    expect(checkDraft(draft(26, "long")).some((i) => i.level === "error")).toBe(true);
  });

  it("fact or fake and the ending question", () => {
    expect(verdictOf("FAKE")).toBe("fake");
    expect(verdictOf("Myth")).toBe("fake");
    expect(verdictOf("true")).toBe("fact");
    expect(verdictOf("maybe")).toBe("");
    const ff: Draft = { ...draft(3), play: "factfake", hookText: "", hookSub: "", hookVoice: "", facts: draft(3).facts.map((f, i) => ({ ...f, verdict: i === 1 ? "fake" : "fact" })) };
    const back = parseCuriousCsv(draftToCsv(ff)).draft;
    expect(back.play).toBe("factfake");
    expect(back.facts.map((f) => f.verdict)).toEqual(["fact", "fake", "fact"]);
    expect(hookTexts(ff).hook_text).toBe("Fact or FAKE?");
    expect(hookTexts(ff).hook_sub).toBe("3 claims. Can you spot the fake?");
    expect(hookTexts(ff).play).toBe("factfake");
    expect(checkDraft({ ...ff, facts: ff.facts.map((f) => ({ ...f, verdict: "" })) }).some((x) => /fact or a fake/.test(x.message))).toBe(true);
    const t = hookTexts(draft(3));
    expect(t.end_question).toBe("The Sun is a star");
    expect(t.end_voice).toBe("Before you go… true or false? The Sun is a star. Tell me in the comments, and follow for more!");
    expect(hookTexts({ ...draft(3), endQuestion: "" }).end_voice).toMatch(/^Follow for more/);
    expect(hookTexts({ ...draft(10, "long"), endQuestion: "Spiders have eight legs." }).end_voice).toMatch(/Spiders have eight legs\. Tell me in the comments, and subscribe/);
  });

  it("just facts: no questions, straight hook, round trip", () => {
    const jf: Draft = { ...draft(3), play: "facts", hookText: "", hookSub: "", hookVoice: "", facts: draft(3).facts.map((f) => ({ ...f, question: "" })) };
    expect(parseCuriousCsv(draftToCsv(jf)).draft.play).toBe("facts");
    const playIn = (v: string) => parseCuriousCsv(`Play,${v}\nheadline,detail\nA,B\n`).draft.play;
    expect(playIn("just facts")).toBe("facts");
    expect(playIn("facts")).toBe("facts");
    expect(playIn("fact or fake")).toBe("factfake");
    expect(playIn("questions")).toBe("qa");
    // No "no question" warnings: a Just facts video has none on purpose
    expect(checkDraft(jf).some((x) => /no question/.test(x.message))).toBe(false);
    const t = hookTexts(jf);
    expect(t.play).toBe("facts");
    expect(t.hook_text).toBe("Did you know?");
    expect(t.hook_voice).toMatch(/^Did you know\? /);
    // Questions left in the facts are not asked, so it is shorter than the same facts as questions
    expect(estimateSeconds({ ...draft(3), play: "facts" }, "hooked")).toBeLessThan(estimateSeconds(draft(3), "hooked"));
  });

  it("Shorts with 1 or 2 facts are explained step by step", () => {
    expect(explained(draft(1))).toBe(true);
    expect(explained(draft(2))).toBe(true);
    expect(explained(draft(3))).toBe(false);
    expect(explained(draft(2, "long"))).toBe(false);
    expect(hookTexts(draft(1)).explain).toBe(true);
    expect(hookTexts(draft(3)).explain).toBe(false);
    expect(detailSteps("Neptune's air has methane. Deep down, pressure makes diamonds! They sink like hail.")).toEqual([
      "Neptune's air has methane.",
      "Deep down, pressure makes diamonds!",
      "They sink like hail.",
    ]);
    expect(detailSteps("It is about 3.5 km deep. Really.")).toHaveLength(2);
    expect(detailSteps("A. B. C. D. E.")).toEqual(["A.", "B.", "C.", "D. E."]);
    // A one-fact Short with a one-line answer is too thin for a minute: warned
    const thin = checkDraft(draft(1));
    expect(thin.some((x) => /words are spoken/.test(x.message))).toBe(true);
    expect(thin.some((x) => /2 to 4 short sentences/.test(x.message))).toBe(true);
    const long = "word ".repeat(105).trim() + ".";
    const full: Draft = { ...draft(1), hookVoice: "Wait, it rains diamonds on a planet? Here is one space fact that sounds totally fake but is real.", facts: [{ ...draft(1).facts[0]!, narration: long, detail: "One step here. Two steps here. Three steps here." }] };
    expect(checkDraft(full).some((x) => /words are spoken|short sentences/.test(x.message))).toBe(false);
    expect(checkDraft(draft(3)).some((x) => /words are spoken/.test(x.message))).toBe(false);
    // About a minute with 105 spoken words
    expect(estimateSeconds({ ...full, endQuestion: "Venus is hotter than Mercury" }, "hooked")).toBeGreaterThan(50);
    expect(estimateSeconds({ ...full, endQuestion: "Venus is hotter than Mercury" }, "hooked")).toBeLessThan(70);
    expect(explainWords(1)).toBe("100 to 115");
  });

  it("topic words and spoken text", () => {
    expect(topicOf("SPACE FACTS")).toBe("space");
    expect(topicOf("SCIENCE FACTS")).toBe("");
    expect(topicOf("HUMAN BODY FACTS")).toBe("human body");
    expect(spoken({ headline: "A", detail: "B", narration: "" })).toBe("A. B.");
    expect(spoken({ headline: "A", detail: "B", narration: "Said" })).toBe("Said");
    expect(estimateSeconds(draft(3))).toBeGreaterThan(30);
    expect(estimateSeconds(draft(3))).toBeLessThan(60);
    // The hooked Short is shorter: no 7.5 s intro or long ending
    expect(estimateSeconds(draft(3), "hooked")).toBeLessThan(estimateSeconds(draft(3)) + 15);
    expect(estimateSeconds(draft(3), "hooked")).toBeGreaterThan(20);
  });
});
