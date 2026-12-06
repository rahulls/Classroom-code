// Curious Facts (route /curious): amazing science facts for The Academy of Curious Minds channel.
// The facts data of one video, its CSV form (download, edit in a spreadsheet, upload again) and the
// screen/voice texts handed to the video engine. Shared by the browser and the server: no server code here.
//
// CSV layout (settings lines first, then the header and one fact per row):
//   Video type,curious facts
//   Format,short                         (short = YouTube Short, 1-3 facts; long = 16:9 video, about 10 facts)
//   Badge on every fact,SPACE FACTS
//   Intro title line 1,Space
//   Intro title line 2,Wonders
//   YouTube title,...
//   YouTube description,"..."            (in quotes: keeps its line breaks)
//   YouTube tags,tag one,tag two,...
//   Thumbnail picture title,...
//   Thumbnail picture prompt,...
//
//   headline,detail,narration,image_title,image_prompt,source
//     headline      the fact, shown big and read out (required)
//     detail        one or two sentences more: why or how (shown smaller, read out)
//     narration     what is read out when it should differ from headline + detail (optional)
//     image_title   a short name for the fact's picture (Rahul makes the pictures outside the app)
//     image_prompt  the prompt for that picture
//     source        where the fact can be checked (shown only on the review page, never in the video)

import { parseCsvRows, parseTags, YT_DESCRIPTION_MAX, YT_TITLE_MAX } from "../chaos/csv";

export type Format = "short" | "long";
export const FORMATS: Record<Format, { label: string; counts: number[]; defaultCount: number; max: number; engine: "shorts" | "youtube" }> = {
  short: { label: "Short (vertical, up to 3 facts)", counts: [1, 2, 3], defaultCount: 3, max: 3, engine: "shorts" },
  long: { label: "Long video (16:9, 10 facts)", counts: [10], defaultCount: 10, max: 15, engine: "youtube" },
};
export const isFormat = (v: unknown): v is Format => v === "short" || v === "long";

export type Fact = {
  headline: string;
  detail: string;
  /** Spoken text when it should differ from headline + detail ("" = read those) */
  narration: string;
  imageTitle: string;
  imagePrompt: string;
  /** Where to check it (review only) */
  source: string;
};

export type Draft = {
  format: Format;
  /** The tag on every fact, e.g. "SPACE FACTS" */
  badge: string;
  titleLine1: string;
  titleLine2: string;
  youtubeTitle: string;
  youtubeDescription: string;
  youtubeTags: string[];
  thumbTitle: string;
  thumbPrompt: string;
  facts: Fact[];
};

export const LIMITS = { headline: 90, detail: 220, narration: 400, imageTitle: 80, imagePrompt: 900, source: 300, badge: 22, titleLine: 18 } as const;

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
};
const HEADER_ORDER: (keyof Fact)[] = ["headline", "detail", "narration", "imageTitle", "imagePrompt", "source"];
const HEADER_NAMES: Record<keyof Fact, string> = { headline: "headline", detail: "detail", narration: "narration", imageTitle: "image_title", imagePrompt: "image_prompt", source: "source" };

type SettingKey = "videoType" | "format" | "badge" | "titleLine1" | "titleLine2" | "youtubeTitle" | "youtubeDescription" | "youtubeTags" | "thumbTitle" | "thumbPrompt";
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
};

export const emptyFact = (): Fact => ({ headline: "", detail: "", narration: "", imageTitle: "", imagePrompt: "", source: "" });

/** Reads a facts CSV. `format` is used when the file doesn't say. Errors mean the file can't be used. */
export function parseCuriousCsv(text: string, format: Format = "short"): { draft: Draft; issues: Issue[] } {
  const rows = parseCsvRows(text);
  const issues: Issue[] = [];
  const draft: Draft = { format, badge: "", titleLine1: "", titleLine2: "", youtubeTitle: "", youtubeDescription: "", youtubeTags: [], thumbTitle: "", thumbPrompt: "", facts: [] };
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
    else draft[key] = value.slice(0, LIMITS.imagePrompt);
  }
  const cols = rows[h0]!.map((h) => COLUMNS[norm(h)] ?? null);
  for (let r = h0 + 1; r < rows.length; r++) {
    const cells = rows[r]!;
    const f = emptyFact();
    cols.forEach((k, i) => {
      if (k && !f[k]) f[k] = clean(cells[i]).slice(0, LIMITS[k]);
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
    ["Badge on every fact", d.badge],
    ["Intro title line 1", d.titleLine1],
    ["Intro title line 2", d.titleLine2],
    ["YouTube title", d.youtubeTitle],
    ["YouTube description", d.youtubeDescription],
    ["YouTube tags", d.youtubeTags.join(", ")],
    ["Thumbnail picture title", d.thumbTitle],
    ["Thumbnail picture prompt", d.thumbPrompt],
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
export function engineTexts(d: Pick<Draft, "badge" | "titleLine1" | "titleLine2" | "format">, n: number) {
  const topic = topicOf(d.badge);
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
    quiz_badge: d.badge || "SCIENCE FACTS",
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

/** Rough length of the finished video in seconds (facts_video.py's timeline: intro, facts, ending). */
export function estimateSeconds(d: Pick<Draft, "facts" | "format">) {
  const talk = (t: string) => Math.max(1.2, t.split(/\s+/).filter(Boolean).length / 2.6);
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

headline,detail,narration,image_title,image_prompt,source
It may rain diamonds on Neptune,"Huge pressure deep inside squeezes carbon from methane into diamonds, which sink like hailstones.",,Diamond rain on Neptune,"Photorealistic close-up of sparkling diamonds falling through a deep blue, stormy Neptune atmosphere, cinematic light, square 1:1, no text, no logos","Kraus et al., Nature Astronomy 2017 (SLAC laser experiment)"
`;
