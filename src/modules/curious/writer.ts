import "server-only";
import fs from "node:fs";
import path from "node:path";
import { z } from "zod";
import { UserError } from "@/core/action";
import { parseTags, YT_DESCRIPTION_MAX, YT_TITLE_MAX } from "@/modules/chaos/csv";
import { askClaude } from "@/modules/chaos/generate";
import { DEFAULT_CATEGORY, explainWords, LIMITS, verdictOf, type Draft, type Fact, type Format, type Play } from "./facts-csv";
import { CURIOUS_ASSETS, channelName, getDraft, getItem, getSettings, logEvent, saveDraft, updateItem, usedHeadlines } from "./store";

// Claude writes a video's facts (with picture prompts and the YouTube lines). The instructions live in
// "src/Curious facts/prompts/facts-instructions.md" so Rahul can improve them.

export const INSTRUCTIONS_FILE = path.join(CURIOUS_ASSETS, "prompts", "facts-instructions.md");

function instructions(): string {
  let text: string;
  try {
    text = fs.readFileSync(INSTRUCTIONS_FILE, "utf8").replace(/^﻿/, "");
  } catch {
    throw new UserError(`The instructions file is missing: ${INSTRUCTIONS_FILE}`);
  }
  text = text.replace(/<!--[\s\S]*?-->/g, "").replace(/\r\n?/g, "\n").trim();
  if (!text) throw new UserError(`The instructions file is empty: ${INSTRUCTIONS_FILE}`);
  return text.replaceAll("{{CHANNEL}}", channelName());
}

const str = { type: "string" } as const;
const FACT_FIELDS = ["headline", "detail", "narration", "question", "verdict", "tease", "comment", "image_title", "image_prompt", "image2_title", "image2_prompt", "source"] as const;
const FACT_SCHEMA = {
  type: "object",
  additionalProperties: false,
  required: [...FACT_FIELDS],
  properties: Object.fromEntries(FACT_FIELDS.map((k) => [k, str])),
} as const;
const VIDEO_FIELDS = [
  "badge",
  "title_line_1",
  "title_line_2",
  "hook_text",
  "hook_line",
  "hook_voice",
  "ending_question",
  "youtube_title",
  "youtube_description",
  "thumbnail_title",
  "thumbnail_prompt",
  "background_title",
  "background_prompt",
] as const;
const VIDEO_SCHEMA = {
  type: "object",
  additionalProperties: false,
  required: [...VIDEO_FIELDS, "youtube_tags", "facts"],
  properties: {
    ...Object.fromEntries(VIDEO_FIELDS.map((k) => [k, str])),
    youtube_tags: { type: "array", items: str },
    facts: { type: "array", items: FACT_SCHEMA },
  },
} as const;
const ONE_SCHEMA = { type: "object", additionalProperties: false, required: ["fact"], properties: { fact: FACT_SCHEMA } } as const;

// Fields added later default to "" so an answer without them still reads
const s0 = z.string().default("");
const FactOut = z.object({
  headline: z.string(),
  detail: s0,
  narration: s0,
  question: s0,
  verdict: s0,
  tease: s0,
  comment: s0,
  image_title: s0,
  image_prompt: s0,
  image2_title: s0,
  image2_prompt: s0,
  source: s0,
});
const VideoOut = z.object({
  badge: s0,
  title_line_1: s0,
  title_line_2: s0,
  hook_text: s0,
  hook_line: s0,
  hook_voice: s0,
  ending_question: s0,
  youtube_title: s0,
  youtube_description: s0,
  youtube_tags: z.array(z.string()).default([]),
  thumbnail_title: s0,
  thumbnail_prompt: s0,
  background_title: s0,
  background_prompt: s0,
  facts: z.array(FactOut),
});

const cut = (s: string, n: number) => s.replace(/\s+/g, " ").trim().slice(0, n);
const toFact = (f: z.infer<typeof FactOut>): Fact => ({
  headline: cut(f.headline, LIMITS.headline),
  detail: cut(f.detail, LIMITS.detail),
  narration: cut(f.narration, LIMITS.narration),
  question: cut(f.question, LIMITS.question),
  verdict: verdictOf(f.verdict),
  tease: cut(f.tease, LIMITS.tease),
  comment: cut(f.comment, LIMITS.comment),
  imageTitle: cut(f.image_title, LIMITS.imageTitle),
  imagePrompt: cut(f.image_prompt, LIMITS.imagePrompt),
  image2Title: cut(f.image2_title, LIMITS.image2Title),
  image2Prompt: cut(f.image2_prompt, LIMITS.image2Prompt),
  source: cut(f.source, LIMITS.source),
});

function parse<T>(text: string, schema: z.ZodType<T>): T {
  try {
    return schema.parse(JSON.parse(text));
  } catch {
    throw new UserError("Claude's answer couldn't be read. Try again.");
  }
}

function brief(id: string, format: Format, count: number, topic: string, category: string, play: Play = "qa", videoFacts = count) {
  const s = getSettings();
  const explain = format === "short" && videoFacts <= 2;
  const used = usedHeadlines(id);
  const area = category === DEFAULT_CATEGORY ? "science" : category.toLowerCase();
  return [
    `Format: ${format === "short" ? `YouTube Short (vertical 9:16, under a minute): exactly ${count} fact${count > 1 ? "s" : ""}` : `long YouTube video (16:9): exactly ${count} facts`}.`,
    category === DEFAULT_CATEGORY
      ? "Category: Science (any area of science)."
      : `Category: ${category}. Every fact must be about ${area}: amazing, little-known and true, not textbook or exam facts.`,
    topic ? `Topic: ${topic}` : `Topic: your choice. Pick one area of ${area} that makes a great video, or a mix with a clear theme.`,
    s.style === "hooked" && play === "facts"
      ? "Style: hooked, played as just facts. Leave question and verdict empty; write the hook lines, the teases, the ending question and a comment prompt where the rules ask for one."
      : s.style === "hooked"
      ? "Style: hooked. Every fact needs its question; write the hook lines, the ending question and a comment prompt where the rules ask for one."
      : "Style: classic (the question, tease, comment and hook fields are optional, but fill them in anyway).",
    play === "factfake"
      ? "Play: FACT OR FAKE. Follow the Fact or Fake rules: every item is a claim with a verdict, and about one in three claims is fake (at least one fake and one fact when there are 2 or more)."
      : play === "facts"
        ? "Play: JUST FACTS. Follow the Just facts rules: no questions and no verdicts; each fact is told straight, with curiosity."
        : "Play: questions. Leave verdict empty on every fact.",
    explain
      ? `Explain in detail: this Short has only ${videoFacts === 1 ? "one fact" : "two facts"} and should last about a minute, so follow the rules for Shorts with 1 or 2 facts: narration of ${explainWords(videoFacts, play)} words per fact, the detail as 2 to 4 short sentences in the same order as the narration, and no comment prompt on the facts.`
      : "",
    s.writerNotes.trim() ? `The channel owner's wishes: ${s.writerNotes.trim()}` : "",
    used.length ? `Facts already used on the channel. Never repeat these or say the same thing in other words:\n${used.map((h) => `- ${h}`).join("\n")}` : "",
  ]
    .filter(Boolean)
    .join("\n\n");
}

function toDraft(out: z.infer<typeof VideoOut>, format: Format, play: Play): Draft {
  return {
    format,
    play,
    endQuestion: cut(out.ending_question, LIMITS.endQuestion),
    badge: cut(out.badge, LIMITS.badge).toUpperCase(),
    titleLine1: cut(out.title_line_1, LIMITS.titleLine),
    titleLine2: cut(out.title_line_2, LIMITS.titleLine),
    youtubeTitle: cut(out.youtube_title, YT_TITLE_MAX),
    youtubeDescription: out.youtube_description.replace(/\r\n?/g, "\n").trim().slice(0, YT_DESCRIPTION_MAX),
    youtubeTags: parseTags(out.youtube_tags.join(",")),
    thumbTitle: cut(out.thumbnail_title, LIMITS.imageTitle),
    thumbPrompt: cut(out.thumbnail_prompt, LIMITS.imagePrompt),
    hookText: cut(out.hook_text, LIMITS.hookText),
    hookSub: cut(out.hook_line, LIMITS.hookSub),
    hookVoice: cut(out.hook_voice, LIMITS.hookVoice),
    bgTitle: cut(out.background_title, LIMITS.imageTitle),
    bgPrompt: cut(out.background_prompt, LIMITS.imagePrompt),
    facts: out.facts.map(toFact).filter((f) => f.headline),
  };
}

const busy = new Set<string>();
export const isWriting = (id: string) => busy.has(id);

/**
 * Writes (or, with a note, rewrites) a video's facts in the background. The item shows "writing"
 * until it is done, then "facts" (to approve); on failure it shows the error with a Try again button.
 */
export async function writeFacts(id: string, note?: string) {
  if (busy.has(id)) return;
  const item = getItem(id);
  if (!item) return;
  busy.add(id);
  const before = item.status;
  updateItem(id, (r) => ({ ...r, status: "writing", error: undefined, failedAt: undefined }));
  try {
    const old = note ? getDraft(id) : null;
    const play: Play = old?.play ?? item.play ?? "qa";
    let user = brief(id, item.format, item.count, item.topic, item.category || DEFAULT_CATEGORY, play);
    if (old) {
      const current = {
        badge: old.badge,
        hook_text: old.hookText,
        hook_line: old.hookSub,
        hook_voice: old.hookVoice,
        ending_question: old.endQuestion,
        facts: old.facts.map((f) => ({ headline: f.headline, detail: f.detail, narration: f.narration, question: f.question, verdict: f.verdict, tease: f.tease, comment: f.comment })),
      };
      user +=
        `\n\nThis is the current version:\n${JSON.stringify(current, null, 1)}` +
        `\n\nRewrite it following the reviewer's note. Keep the facts and lines the note doesn't ask to change.\nReviewer's note: ${note}`;
    }
    user += `\n\nWrite exactly ${item.count} fact${item.count > 1 ? "s" : ""}.`;
    // About 450 output tokens per fact with all its fields: long videos (up to 25 facts) need more room
    const maxTokens = Math.min(32000, 6000 + item.count * 900);
    const text = await askClaude(instructions(), user, VIDEO_SCHEMA, maxTokens, "Add the Claude API key first (Chaos Creators → Make facts with Claude).", { purpose: "Curious Facts" });
    const draft = toDraft(parse(text, VideoOut), item.format, play);
    if (!draft.facts.length) throw new UserError("Claude's answer had no facts. Try again.");
    saveDraft(id, draft);
    updateItem(id, (r) => ({ ...r, status: "facts", factsApprovedAt: undefined }));
    logEvent("info", note ? `Facts rewritten: #${item.number} (${note})` : `Facts written: #${item.number}`, id);
  } catch (e) {
    const msg = e instanceof UserError ? e.message : `Couldn't write the facts: ${(e as Error).message}`;
    // A rewrite that fails leaves the old facts in place
    const back = before === "facts" && getDraft(id) ? "facts" : "failed";
    updateItem(id, (r) => ({ ...r, status: back, failedAt: "writing", error: msg }));
    logEvent("error", `#${item.number}: ${msg}`, id);
  } finally {
    busy.delete(id);
  }
}

/** A new fact in place of fact n (1-based), different from all the others. Waits for Claude. */
export async function replaceFact(id: string, n: number, note?: string) {
  const item = getItem(id);
  const draft = getDraft(id);
  if (!item || !draft || !draft.facts[n - 1]) throw new UserError("That fact doesn't exist.");
  const others = draft.facts.filter((_, i) => i !== n - 1).map((f) => f.headline);
  const user =
    brief(id, item.format, 1, item.topic || topicHint(draft), item.category || DEFAULT_CATEGORY, draft.play, draft.facts.length) +
    `\n\nThe video's other facts (don't repeat them):\n${others.map((h) => `- ${h}`).join("\n") || "- none"}` +
    `\n\nReplace this fact: "${draft.facts[n - 1]!.headline}"` +
    (note ? `\nWhy, or what to write instead: ${note}` : "") +
    "\n\nWrite exactly one new fact that fits the video.";
  const text = await askClaude(instructions(), user, ONE_SCHEMA, 4000, "Add the Claude API key first (Chaos Creators → Make facts with Claude).", { purpose: "Curious Facts" });
  const fact = toFact(parse(text, z.object({ fact: FactOut })).fact);
  if (!fact.headline) throw new UserError("Claude's answer had no fact. Try again.");
  draft.facts[n - 1] = fact;
  saveDraft(id, draft);
  return fact;
}

const topicHint = (d: Draft) => (d.badge ? `same as the video: ${d.badge.toLowerCase()}` : "");
