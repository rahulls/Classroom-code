// Curious Facts (route /curious): amazing facts (science by default, or another category) for The Academy of Curious Minds channel.
// The facts data of one video, its CSV form (download, edit in a spreadsheet, upload again) and the
// screen/voice texts handed to the video engine. Shared by the browser and the server: no server code here.
//
// CSV layout (settings lines first, then the header and one fact per row):
//   Video type,curious facts
//   Format,short                         (short = YouTube Short, 1-3 facts; long = 16:9 video, 4-25 facts)
//   Badge on every fact,SPACE FACTS
//   Intro title line 1,Space
//   Intro title line 2,Wonders
//   YouTube title,...
//   YouTube description,"..."            (in quotes: keeps its line breaks)
//   YouTube tags,tag one,tag two,...
//   Thumbnail picture title,...
//   Thumbnail picture prompt,...
//   Hook text,Your body GLOWS?!          (hooked style: big on the very first frame)
//   Hook line,3 body facts that sound fake
//   Hook voice,Wait... your body glows in the dark?! 3 body facts that sound fake.
//   Background picture title,...         (optional: the video's own background, behind the hook and ending)
//   Background picture prompt,...
//
//   headline,detail,narration,question,tease,comment,image_title,image_prompt,image2_title,image2_prompt,source
//     headline      the fact, shown big and read out (required)
//     detail        one or two sentences more: why or how (shown smaller, read out)
//     narration     what is read out when it should differ from headline + detail (optional)
//     question      hooked style: asked first ("Does your body glow in the dark?"), then the answer
//     tease         hooked style: said before the next fact ("But the next one is even weirder...")
//     comment       hooked style: a question for the comments after this fact (optional)
//     image_title   a short name for the fact's picture (Rahul makes the pictures outside the app)
//     image_prompt  the prompt for that picture
//     image2_title, image2_prompt   an optional second picture (two stickers on screen)
//     source        where the fact can be checked (shown only on the review page, never in the video)

import { parseCsvRows, parseTags, YT_DESCRIPTION_MAX, YT_TITLE_MAX } from "../chaos/csv";

export type Format = "short" | "long";
export const FORMATS: Record<Format, { label: string; min: number; defaultCount: number; max: number; engine: "shorts" | "youtube" }> = {
  short: { label: "Short (vertical, 1 to 3 facts)", min: 1, defaultCount: 3, max: 3, engine: "shorts" },
  long: { label: "Long video (16:9, 4 to 25 facts)", min: 4, defaultCount: 10, max: 25, engine: "youtube" },
};
export const isFormat = (v: unknown): v is Format => v === "short" || v === "long";
/** The most facts any video can have (picture slots, fact numbers in forms). */
export const MAX_FACTS = 25;

/** What the facts are about (Claude is told; the screen and voice texts use it). Science unless chosen. */
export const CATEGORIES = [
  "Science",
  "Space",
  "Human body",
  "Animals",
  "Nature & Earth",
  "Oceans",
  "Technology",
  "Inventions",
  "History",
  "Geography",
  "Countries & cultures",
  "Food",
  "Sports",
  "Maths & numbers",
  "Words & language",
  "Mind & psychology",
  "Art & music",
  "General knowledge",
] as const;
export const DEFAULT_CATEGORY = "Science";
export const isCategory = (v: unknown): v is string => typeof v === "string" && (CATEGORIES as readonly string[]).includes(v);
/** "space", "human body", "" for General knowledge: the word in "3 space facts that sound fake". */
export const categoryWord = (c: string | undefined) => (!c || c === "General knowledge" ? "" : c.toLowerCase().replace(/ & /g, " and "));

/**
 * How a video plays. hooked: the hook on the first frame, each fact asked as a question then
 * answered, teasers and comment prompts between facts, a short ending. classic: logo intro, facts, long ending.
 */
export type Style = "hooked" | "classic";

/**
 * How the facts are played (hooked style). qa: each fact asked as a question, then answered.
 * factfake: each one a claim, viewers guess FACT or FAKE, then the stamp and the truth.
 * facts: just the facts, told straight with curiosity (no question, no guessing).
 */
export type Play = "qa" | "factfake" | "facts";
export const PLAYS: Record<Play, string> = {
  qa: "Questions (guess, then the answer)",
  factfake: "Fact or Fake (spot the fake claim)",
  facts: "Just facts (told straight, with curiosity)",
};
export const isPlay = (v: unknown): v is Play => v === "qa" || v === "factfake" || v === "facts";
/** The play written in a CSV's "Play" line, read back */
export const playOf = (v: string): Play => (/fake/i.test(v) ? "factfake" : /just|plain|straight|^\s*facts?\s*$/i.test(v) ? "facts" : "qa");
export const PLAY_CSV: Record<Play, string> = { qa: "questions", factfake: "fact or fake", facts: "just facts" };

export type Fact = {
  headline: string;
  detail: string;
  /** Spoken text when it should differ from headline + detail ("" = read those) */
  narration: string;
  imageTitle: string;
  imagePrompt: string;
  /** Where to check it (review only) */
  source: string;
  /** Hooked style: asked before the answer comes up ("" = the fact comes up straight away). Fact or Fake: the claim. */
  question: string;
  /** Fact or Fake: whether the claim is true ("fact") or not ("fake"); "" in question videos */
  verdict: "" | "fact" | "fake";
  /** Hooked style: said before the next fact ("" = a stock line) */
  tease: string;
  /** Hooked style: a question for the comments, asked after this fact ("" = none) */
  comment: string;
  /** An optional second picture for this fact (two stickers on screen) */
  image2Title: string;
  image2Prompt: string;
};

export type Draft = {
  format: Format;
  /** How the facts are played (hooked style) */
  play: Play;
  /** Asked at the very end: a true fact of medium difficulty, "true or false? Tell me in the comments" */
  endQuestion: string;
  /** The tag on every fact, e.g. "SPACE FACTS" */
  badge: string;
  titleLine1: string;
  titleLine2: string;
  youtubeTitle: string;
  youtubeDescription: string;
  youtubeTags: string[];
  thumbTitle: string;
  thumbPrompt: string;
  /** Hooked style: the big text on the very first frame, the line under it, and what is said */
  hookText: string;
  hookSub: string;
  hookVoice: string;
  /** The video's own background picture (behind the hook and the ending): Rahul makes it from this */
  bgTitle: string;
  bgPrompt: string;
  facts: Fact[];
};

export const LIMITS = {
  headline: 90,
  detail: 360,
  narration: 900,
  imageTitle: 80,
  imagePrompt: 900,
  source: 300,
  question: 100,
  tease: 90,
  comment: 140,
  image2Title: 80,
  image2Prompt: 900,
  badge: 22,
  titleLine: 18,
  hookText: 32,
  hookSub: 48,
  hookVoice: 220,
  endQuestion: 100,
} as const;

/**
 * Shorts with only 1 or 2 facts explain each fact in detail (Rahul, 7 Dec 2026: "if I want 1 or 2
 * facts, make sure it's elaborated; the total video should be 1 min"): longer narration, and the
 * detail is 2 to 4 short sentences shown one after another (curious_hook.py "explain").
 */
export const explained = (d: Pick<Draft, "format" | "facts">) => d.format === "short" && d.facts.length > 0 && d.facts.length <= 2;

/** Words of narration per fact that bring an explained Short to about a minute. */
// Measured 7 Dec 2026: the blended narrators say about 3.1 words a second, and a one-fact Short has
// about 22 s of hook, question, pauses and ending around the narration
export const explainWords = (count: number, play: Play = "qa") =>
  count <= 1 ? (play === "facts" ? "110 to 125" : "100 to 115") : play === "facts" ? "50 to 60" : "40 to 50";

/** The detail's sentences: the steps an explained fact shows one after another (at most 4). */
export function detailSteps(detail: string): string[] {
  const parts = detail.replace(/\s+/g, " ").trim().split(/(?<=[.!?…])\s+(?=["'“(]?[A-Z0-9])/).map((x) => x.trim()).filter(Boolean);
  if (parts.length <= 4) return parts;
  return [...parts.slice(0, 3), parts.slice(3).join(" ")];
}

export type Issue = { row: number; message: string; level: "error" | "warning" };

const clean = (v: string | undefined) => (v ?? "").replace(/\s+/g, " ").trim();
const norm = (h: string | undefined) => clean(h).toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "");

const COLUMNS: Record<string, keyof Fact> = {
  headline: "headline",
  fact: "headline",
  detail: "detail",
  details: "detail",
  explanation: "detail",
  narration: "narration",
  spoken: "narration",
  image_title: "imageTitle",
  picture_title: "imageTitle",
  image: "imageTitle",
  image_prompt: "imagePrompt",
  picture_prompt: "imagePrompt",
  prompt: "imagePrompt",
  source: "source",
  sources: "source",
  reference: "source",
  question: "question",
  claim: "question",
  verdict: "verdict",
  fact_or_fake: "verdict",
  tease: "tease",
  teaser: "tease",
  comment: "comment",
  comment_question: "comment",
  image2_title: "image2Title",
  picture2_title: "image2Title",
  image2_prompt: "image2Prompt",
  picture2_prompt: "image2Prompt",
};
const HEADER_ORDER: (keyof Fact)[] = ["headline", "detail", "narration", "question", "verdict", "tease", "comment", "imageTitle", "imagePrompt", "image2Title", "image2Prompt", "source"];
const HEADER_NAMES: Record<keyof Fact, string> = {
  headline: "headline",
  detail: "detail",
  narration: "narration",
  question: "question",
  verdict: "verdict",
  tease: "tease",
  comment: "comment",
  imageTitle: "image_title",
  imagePrompt: "image_prompt",
  image2Title: "image2_title",
  image2Prompt: "image2_prompt",
  source: "source",
};

type SettingKey =
  | "videoType"
  | "format"
  | "badge"
  | "titleLine1"
  | "titleLine2"
  | "youtubeTitle"
  | "youtubeDescription"
  | "youtubeTags"
  | "thumbTitle"
  | "thumbPrompt"
  | "hookText"
  | "hookSub"
  | "hookVoice"
  | "bgTitle"
  | "bgPrompt"
  | "play"
  | "endQuestion";
const SETTINGS: Record<string, SettingKey> = {
  videotype: "videoType",
  type: "videoType",
  format: "format",
  badgeoneveryfact: "badge",
  badge: "badge",
  introtitleline1: "titleLine1",
  titleline1: "titleLine1",
  introtitleline2: "titleLine2",
  titleline2: "titleLine2",
  youtubetitle: "youtubeTitle",
  youtubedescription: "youtubeDescription",
  youtubetags: "youtubeTags",
  thumbnailpicturetitle: "thumbTitle",
  thumbnailtitle: "thumbTitle",
  thumbnailpictureprompt: "thumbPrompt",
  thumbnailprompt: "thumbPrompt",
  hooktext: "hookText",
  hook: "hookText",
  hookline: "hookSub",
  hookvoice: "hookVoice",
  backgroundpicturetitle: "bgTitle",
  backgroundtitle: "bgTitle",
  backgroundpictureprompt: "bgPrompt",
  backgroundprompt: "bgPrompt",
  play: "play",
  endingquestion: "endQuestion",
  endquestion: "endQuestion",
};

/** "fact" / "fake" from a cell ("FAKE", "false", "myth", "true", "real"…); "" when it says neither. */
export function verdictOf(v: string | undefined): Fact["verdict"] {
  const s = (v ?? "").trim().toLowerCase();
  if (/^(fake|false|myth|no)\b/.test(s)) return "fake";
  if (/^(fact|true|real|yes)\b/.test(s)) return "fact";
  return "";
}

export const emptyFact = (): Fact => ({
  headline: "",
  detail: "",
  narration: "",
  imageTitle: "",
  imagePrompt: "",
  source: "",
  question: "",
  verdict: "",
  tease: "",
  comment: "",
  image2Title: "",
  image2Prompt: "",
});

export const emptyDraft = (format: Format): Draft => ({
  format,
  play: "qa",
  endQuestion: "",
  badge: "",
  titleLine1: "",
  titleLine2: "",
  youtubeTitle: "",
  youtubeDescription: "",
  youtubeTags: [],
  thumbTitle: "",
  thumbPrompt: "",
  hookText: "",
  hookSub: "",
  hookVoice: "",
  bgTitle: "",
  bgPrompt: "",
  facts: [],
});

/** A draft saved before a field existed gets it empty. */
export function normalizeDraft(d: Draft): Draft {
  return { ...emptyDraft(d.format ?? "short"), ...d, facts: (d.facts ?? []).map((f) => ({ ...emptyFact(), ...f })) };
}

/** Reads a facts CSV. `format` is used when the file doesn't say. Errors mean the file can't be used. */
export function parseCuriousCsv(text: string, format: Format = "short"): { draft: Draft; issues: Issue[] } {
  const rows = parseCsvRows(text);
  const issues: Issue[] = [];
  const draft = emptyDraft(format);
  const h0 = rows.findIndex((r) => COLUMNS[norm(r[0])] === "headline" || (r.map(norm).some((c) => COLUMNS[c] === "headline") && !!COLUMNS[norm(r[0])]));
  if (h0 < 0) {
    issues.push({ row: 0, message: "No header row: the facts need a row starting with headline,detail,narration,image_title,image_prompt,source.", level: "error" });
    return { draft, issues };
  }
  for (let r = 0; r < h0; r++) {
    const [rawKey, ...rest] = rows[r]!;
    const key = SETTINGS[clean(rawKey).toLowerCase().replace(/[^a-z0-9]/g, "")];
    const value = clean(rest.filter((v) => clean(v)).join(", "));
    if (!clean(rawKey) && !value) continue;
    if (!key) {
      issues.push({ row: r + 1, message: `Unknown setting "${clean(rawKey)}": ignored.`, level: "warning" });
      continue;
    }
    if (key === "videoType") continue;
    if (key === "format") {
      const v = value.toLowerCase();
      if (/^short/.test(v)) draft.format = "short";
      else if (/^(long|youtube|video|wide)/.test(v)) draft.format = "long";
      else issues.push({ row: r + 1, message: `Format must be short or long (got "${value}").`, level: "warning" });
    } else if (key === "youtubeDescription") {
      draft.youtubeDescription = rest.join(",").replace(/\r\n?/g, "\n").replace(/[ \t]+$/gm, "").replace(/\n{3,}/g, "\n\n").trim().slice(0, YT_DESCRIPTION_MAX);
    } else if (key === "youtubeTags") {
      draft.youtubeTags = parseTags(rest.join(","));
    } else if (key === "youtubeTitle") {
      if (value.length > YT_TITLE_MAX) issues.push({ row: r + 1, message: `The YouTube title is cut to ${YT_TITLE_MAX} characters.`, level: "warning" });
      draft.youtubeTitle = value.slice(0, YT_TITLE_MAX);
    } else if (key === "badge") draft.badge = value.toUpperCase().slice(0, LIMITS.badge);
    else if (key === "titleLine1" || key === "titleLine2") draft[key] = value.slice(0, LIMITS.titleLine);
    else if (key === "hookText" || key === "hookSub" || key === "hookVoice" || key === "endQuestion") draft[key] = value.slice(0, LIMITS[key]);
    else if (key === "play") draft.play = playOf(value);
    else draft[key] = value.slice(0, LIMITS.imagePrompt);
  }
  const cols = rows[h0]!.map((h) => COLUMNS[norm(h)] ?? null);
  for (let r = h0 + 1; r < rows.length; r++) {
    const cells = rows[r]!;
    const f = emptyFact();
    cols.forEach((k, i) => {
      if (k === "verdict") f.verdict ||= verdictOf(cells[i]);
      else if (k && !f[k]) f[k] = clean(cells[i]).slice(0, LIMITS[k]);
    });
    if (!f.headline) {
      if (cells.some((c) => clean(c))) issues.push({ row: r + 1, message: "No headline: row skipped.", level: "warning" });
      continue;
    }
    draft.facts.push(f);
  }
  issues.push(...checkDraft(draft));
  return { draft, issues };
}

/** Problems with a draft (both the CSV upload and the edit form use this). */
export function checkDraft(d: Draft): Issue[] {
  const out: Issue[] = [];
  const max = FORMATS[d.format].max;
  if (!d.facts.length) out.push({ row: 0, message: "No facts.", level: "error" });
  if (d.facts.length > max) out.push({ row: 0, message: `A ${d.format === "short" ? "Short" : "long video"} takes at most ${max} facts (this has ${d.facts.length}).`, level: "error" });
  const seen = new Set<string>();
  d.facts.forEach((f, i) => {
    const n = i + 1;
    if (f.headline.length > 80) out.push({ row: n, message: `Fact ${n}: long headline, the text is drawn smaller.`, level: "warning" });
    if (!f.imagePrompt) out.push({ row: n, message: `Fact ${n}: no picture prompt.`, level: "warning" });
    if (!f.question && d.play !== "facts") out.push({ row: n, message: `Fact ${n}: no ${d.play === "factfake" ? "claim" : "question"} (in the hooked style it comes up without one).`, level: "warning" });
    if (d.play === "factfake" && !f.verdict) out.push({ row: n, message: `Fact ${n}: say whether the claim is a fact or a fake.`, level: "warning" });
    if (explained(d)) {
      const words = spoken(f).split(/\s+/).filter(Boolean).length;
      const min = d.facts.length === 1 ? 85 : 35;
      if (words < min) out.push({ row: n, message: `Fact ${n}: only ${words} words are spoken. A Short with ${d.facts.length === 1 ? "one fact" : "two facts"} explains each in detail (about ${explainWords(d.facts.length, d.play)} words) to last about a minute.`, level: "warning" });
      if (detailSteps(f.detail).length < 2) out.push({ row: n, message: `Fact ${n}: write the detail as 2 to 4 short sentences; they are shown one after another while it is explained.`, level: "warning" });
    }
    const k = f.headline.toLowerCase().replace(/[^a-z0-9]/g, "");
    if (seen.has(k)) out.push({ row: n, message: `Fact ${n}: same headline as an earlier fact.`, level: "warning" });
    seen.add(k);
  });
  if (!d.youtubeTitle) out.push({ row: 0, message: "No YouTube title yet.", level: "warning" });
  return out;
}

const cell = (v: string) => (/[",\n\r]/.test(v) || /^\s|\s$/.test(v) ? `"${v.replace(/"/g, '""')}"` : v);

/** The draft as a CSV file (what "Download CSV" gives; parseCuriousCsv reads it back unchanged). */
export function draftToCsv(d: Draft): string {
  const lines = [
    ["Video type", "curious facts"],
    ["Format", d.format],
    ["Play", PLAY_CSV[d.play] ?? "questions"],
    ["Ending question", d.endQuestion],
    ["Badge on every fact", d.badge],
    ["Intro title line 1", d.titleLine1],
    ["Intro title line 2", d.titleLine2],
    ["YouTube title", d.youtubeTitle],
    ["YouTube description", d.youtubeDescription],
    ["YouTube tags", d.youtubeTags.join(", ")],
    ["Thumbnail picture title", d.thumbTitle],
    ["Thumbnail picture prompt", d.thumbPrompt],
    ["Hook text", d.hookText],
    ["Hook line", d.hookSub],
    ["Hook voice", d.hookVoice],
    ["Background picture title", d.bgTitle],
    ["Background picture prompt", d.bgPrompt],
  ].map(([k, v]) => (k === "YouTube tags" ? [k, ...d.youtubeTags].map(cell).join(",") : [k!, v!].map(cell).join(",")));
  lines.push("", HEADER_ORDER.map((k) => HEADER_NAMES[k]).join(","));
  for (const f of d.facts) lines.push(HEADER_ORDER.map((k) => cell(f[k])).join(","));
  return lines.join("\n") + "\n";
}

// ------------------------------ texts for the video engine ------------------------------

const FACT_WORDS = new Set(["fact", "facts", "did", "you", "know", "amazing", "fun", "crazy", "science", "curious", "weird", "wild", "mind-blowing"]);

/** "space" from "SPACE FACTS"; "" for "SCIENCE FACTS" (no topic word beyond science). */
export function topicOf(badge: string) {
  return badge
    .split(/\s+/)
    .filter((w) => w && !FACT_WORDS.has(w.toLowerCase().replace(/[?!.,]/g, "")))
    .map((w) => (w.length <= 4 && /^[A-Z0-9]+$/.test(w) && ["DNA", "NASA", "ISRO", "AI"].includes(w) ? w : w.toLowerCase()))
    .join(" ");
}

/**
 * What the engine (facts_video.py, the Chaos studio's facts look) says and shows around the facts:
 * the intro and ending lines, worded for 1, 2-3 or 10 facts and for this channel.
 */
export function engineTexts(d: Pick<Draft, "badge" | "titleLine1" | "titleLine2" | "format">, n: number, category = DEFAULT_CATEGORY) {
  const cat = categoryWord(category);
  const topic = topicOf(d.badge) || (cat === "science" ? "" : cat);
  const what = n === 1 ? `one amazing ${topic ? `${topic} ` : "science "}fact` : `${n} amazing ${topic ? `${topic} ` : "science "}facts`;
  // The hook: the last fact is the most surprising one (facts-instructions.md asks Claude for that
  // order), and the intro promises the viewer won't know it, so they stay till the end.
  const intro_voice =
    n === 1
      ? `Did you know? Here is ${what} that sounds made up, but it's true. And I bet you didn't know this one!`
      : `Did you know? Here are ${what} that sound made up, but they're all true. And fact number ${n}? I bet you didn't know that one! Let's go!`;
  const outro_voice =
    d.format === "long"
      ? "Thank you for watching! Which fact surprised you the most? Tell us in the comments, and subscribe to {channel} for more amazing science!"
      : n === 1
        ? "Did you know that one? Tell us in the comments, and subscribe to {channel} for more amazing science!"
        : "Which fact surprised you the most? Tell us in the comments, and subscribe to {channel} for more amazing science!";
  return {
    quiz_badge: d.badge || `${(cat || "amazing").toUpperCase()} FACTS`,
    intro_badge: "DID YOU KNOW?",
    title_lines: [d.titleLine1 || "Science", d.titleLine2 || "Facts"],
    intro_lines: [n === 1 ? "A fact that sounds unreal" : `${n} facts that sound unreal`, n === 1 ? "Bet you didn't know this!" : `Bet you don't know #${n}!`],
    intro_voice,
    outro_lines:
      d.format === "long"
        ? ["Which fact surprised you most?", "Comment below, like and subscribe", "for more amazing science"]
        : [n === 1 ? "Did you know this one?" : "Which fact surprised you most?", "Tell us in the comments!", "Subscribe for more science"],
    outro_voice,
  };
}

/** What is read out for a fact. */
export function spoken(f: Pick<Fact, "headline" | "detail" | "narration">) {
  if (f.narration.trim()) return f.narration.trim();
  const end = (s: string) => (/[.!?…]$/.test(s) ? s : `${s}.`);
  return [f.headline, f.detail].map((s) => s.trim()).filter(Boolean).map(end).join(" ");
}

/**
 * The hooked style's texts for the engine (curious_hook.py): the hook on the first frame, which fact
 * it teases (the last, the most surprising one) and the short ending.
 */
export function hookTexts(d: Pick<Draft, "hookText" | "hookSub" | "hookVoice" | "format" | "facts"> & Partial<Pick<Draft, "play" | "endQuestion">>, category = DEFAULT_CATEGORY) {
  const n = d.facts.length;
  const cat = categoryWord(category);
  const kind = cat ? `${cat} ` : "";
  const factfake = d.play === "factfake";
  const straight = d.play === "facts";
  const sub =
    d.hookSub ||
    (factfake ? (n === 1 ? "Fact or fake? Decide fast!" : `${n} claims. Can you spot the fake?`) : n === 1 ? `A ${kind}fact that sounds fake` : `${n} ${kind}facts that sound fake`);
  const last = d.facts[n - 1];
  const follow = d.format === "long" ? "subscribe" : "follow";
  const more = d.format === "long" ? `amazing ${kind}facts like these` : `${kind}facts that sound fake`;
  const end = (d.endQuestion ?? "").trim().replace(/[.?!]+$/, "");
  return {
    style: "hooked",
    play: factfake ? "factfake" : straight ? "facts" : "qa",
    hook_text: d.hookText || (factfake ? "Fact or FAKE?" : straight ? "" : last?.question) || "Did you know?",
    hook_sub: sub,
    hook_voice: d.hookVoice || `${factfake ? "Fact or fake?" : (!straight && last?.question) || "Did you know?"} ${sub}`,
    hook_fact: n,
    // 1 or 2 facts in a Short: each is explained in detail, its detail shown step by step
    explain: explained(d),
    end_text: `${follow === "follow" ? "Follow" : "Subscribe"} for more!`,
    // The ending asks a true fact of medium difficulty: "true or false? Tell me in the comments" (more comments)
    end_question: end,
    end_voice: end ? `Before you go… true or false? ${end}. Tell me in the comments, and ${follow} for more!` : `${follow === "follow" ? "Follow" : "Subscribe"} for more ${more}!`,
  };
}

const STOCK_TEASES = ["But the next one is even weirder…", "Wait till you hear the next one.", "The next one sounds fake.", "Okay, this next one is wild."];
/** What is said before the fact after fact i (hooked style): its own tease or a stock line (as curious_hook.py). */
export const teaseOf = (f: Pick<Fact, "tease">, i: number, n: number) => f.tease || (i === n - 2 ? "And now… the craziest one." : STOCK_TEASES[i % STOCK_TEASES.length]!);

/** Rough length of the finished video in seconds (the engine's timeline for the style). */
export function estimateSeconds(d: Pick<Draft, "facts" | "format"> & Partial<Pick<Draft, "hookVoice" | "endQuestion" | "play">>, style: Style = "classic") {
  const talk = (t: string) => Math.max(1.2, t.split(/\s+/).filter(Boolean).length / 3.1);
  if (style === "hooked") {
    const n = d.facts.length;
    // "Just facts" videos skip the question and the guessing pause
    const asked = d.play !== "facts";
    const body = d.facts.reduce((s, f, i) => {
      let t = 0.45 + (asked && f.question ? talk(f.question) + 1.0 + (f.verdict ? 1.2 : 0) : 0) + 0.35 + talk(spoken(f));
      // An explained fact is said in parts, one per step of its detail, with a short breath between
      if (explained(d)) t += 0.2 * Math.max(0, detailSteps(f.detail).length - 1);
      if (f.comment) t += 0.4 + talk(f.comment) + 1.3;
      t += i < n - 1 ? 0.35 + talk(teaseOf(f, i, n)) + 0.25 : 1.0;
      return s + t;
    }, 0);
    const ending = d.endQuestion ? talk(`Before you go, true or false? ${d.endQuestion}. Tell me in the comments, and follow for more!`) + 1.5 : 3;
    return 0.5 + talk(d.hookVoice || "Did you know? Three facts that sound fake.") + body + ending;
  }
  const facts = d.facts.reduce((s, f) => {
    const t = talk(spoken(f));
    return s + 0.3 + Math.max(Math.min(10, Math.max(5, t + 1)), t + 1.15);
  }, 0);
  return 7.5 + facts + (d.format === "long" ? 11 : 7.5);
}

export const SAMPLE_CSV = `Video type,curious facts
Format,short
Badge on every fact,SPACE FACTS
Intro title line 1,Space
Intro title line 2,Wonders
YouTube title,This Planet Rains Diamonds 💎 #shorts
YouTube description,"Deep inside Neptune and Uranus, it may rain diamonds. Here is why.

Subscribe to The Academy of Curious Minds for more amazing science!

#science #space #didyouknow #shorts"
YouTube tags,science facts,space facts,diamond rain,neptune,uranus,did you know
Thumbnail picture title,Diamond rain inside Neptune
Thumbnail picture prompt,"Photorealistic cut-away view of the planet Neptune with glowing diamonds falling like rain through its deep blue atmosphere, dramatic lighting, square 1:1, no text, no logos"
Play,questions
Ending question,The Sun is a star
Hook text,It RAINS diamonds?!
Hook line,A space fact that sounds fake
Hook voice,"Wait… it rains diamonds in space?! A space fact that sounds fake."
Background picture title,Deep blue Neptune clouds
Background picture prompt,"Swirling deep blue storm clouds of Neptune seen from inside its atmosphere, calm and dark, vertical 9:16, no text, no logos"

headline,detail,narration,question,verdict,tease,comment,image_title,image_prompt,image2_title,image2_prompt,source
It may rain diamonds on Neptune,"Huge pressure deep inside squeezes carbon from methane into diamonds, which sink like hailstones.","Yes! Deep inside Neptune, huge pressure squeezes carbon into diamonds, and they sink like hailstones.",Can it rain diamonds on a planet?,,,Would you fly to Neptune to collect them? Comment YES or NO!,Diamond rain on Neptune,"Photorealistic close-up of sparkling diamonds falling through a deep blue, stormy Neptune atmosphere, cinematic light, square 1:1, no text, no logos",,,"Kraus et al., Nature Astronomy 2017 (SLAC laser experiment)"
`;
