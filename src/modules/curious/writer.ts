import "server-only";
import fs from "node:fs";
import path from "node:path";
import { z } from "zod";
import { UserError } from "@/core/action";
import { parseTags, YT_DESCRIPTION_MAX, YT_TITLE_MAX } from "@/modules/chaos/csv";
import { askClaude } from "@/modules/chaos/generate";
import { LIMITS, type Draft, type Fact, type Format } from "./facts-csv";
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
const FACT_SCHEMA = {
  type: "object",
  additionalProperties: false,
  required: ["headline", "detail", "narration", "image_title", "image_prompt", "source"],
  properties: { headline: str, detail: str, narration: str, image_title: str, image_prompt: str, source: str },
} as const;
const VIDEO_SCHEMA = {
  type: "object",
  additionalProperties: false,
  required: ["badge", "title_line_1", "title_line_2", "youtube_title", "youtube_description", "youtube_tags", "thumbnail_title", "thumbnail_prompt", "facts"],
  properties: {
    badge: str,
    title_line_1: str,
    title_line_2: str,
    youtube_title: str,
    youtube_description: str,
    youtube_tags: { type: "array", items: str },
    thumbnail_title: str,
    thumbnail_prompt: str,
    facts: { type: "array", items: FACT_SCHEMA },
  },
} as const;
const ONE_SCHEMA = { type: "object", additionalProperties: false, required: ["fact"], properties: { fact: FACT_SCHEMA } } as const;

const FactOut = z.object({ headline: z.string(), detail: z.string(), narration: z.string(), image_title: z.string(), image_prompt: z.string(), source: z.string() });
const VideoOut = z.object({
  badge: z.string(),
  title_line_1: z.string(),
  title_line_2: z.string(),
  youtube_title: z.string(),
  youtube_description: z.string(),
  youtube_tags: z.array(z.string()),
  thumbnail_title: z.string(),
  thumbnail_prompt: z.string(),
  facts: z.array(FactOut),
});

const cut = (s: string, n: number) => s.replace(/\s+/g, " ").trim().slice(0, n);
const toFact = (f: z.infer<typeof FactOut>): Fact => ({
  headline: cut(f.headline, LIMITS.headline),
  detail: cut(f.detail, LIMITS.detail),
  narration: cut(f.narration, LIMITS.narration),
  imageTitle: cut(f.image_title, LIMITS.imageTitle),
  imagePrompt: cut(f.image_prompt, LIMITS.imagePrompt),
  source: cut(f.source, LIMITS.source),
});

function parse<T>(text: string, schema: z.ZodType<T>): T {
  try {
    return schema.parse(JSON.parse(text));
  } catch {
    throw new UserError("Claude's answer couldn't be read. Try again.");
  }
}

function brief(id: string, format: Format, count: number, topic: string) {
  const s = getSettings();
  const used = usedHeadlines(id);
  return [
    `Format: ${format === "short" ? `YouTube Short (vertical 9:16, under a minute): exactly ${count} fact${count > 1 ? "s" : ""}` : `long YouTube video (16:9): exactly ${count} facts`}.`,
    topic ? `Topic: ${topic}` : "Topic: your choice. Pick one area of science that makes a great video, or a mix with a clear theme.",
    s.writerNotes.trim() ? `The channel owner's wishes: ${s.writerNotes.trim()}` : "",
    used.length ? `Facts already used on the channel. Never repeat these or say the same thing in other words:\n${used.map((h) => `- ${h}`).join("\n")}` : "",
  ]
    .filter(Boolean)
    .join("\n\n");
}

function toDraft(out: z.infer<typeof VideoOut>, format: Format): Draft {
  return {
    format,
    badge: cut(out.badge, LIMITS.badge).toUpperCase(),
    titleLine1: cut(out.title_line_1, LIMITS.titleLine),
    titleLine2: cut(out.title_line_2, LIMITS.titleLine),
    youtubeTitle: cut(out.youtube_title, YT_TITLE_MAX),
    youtubeDescription: out.youtube_description.replace(/\r\n?/g, "\n").trim().slice(0, YT_DESCRIPTION_MAX),
    youtubeTags: parseTags(out.youtube_tags.join(",")),
    thumbTitle: cut(out.thumbnail_title, LIMITS.imageTitle),
    thumbPrompt: cut(out.thumbnail_prompt, LIMITS.imagePrompt),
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
    let user = brief(id, item.format, item.count, item.topic);
    if (old) {
      user +=
        `\n\nThis is the current version:\n${JSON.stringify({ badge: old.badge, facts: old.facts.map((f) => ({ headline: f.headline, detail: f.detail })) }, null, 1)}` +
        `\n\nRewrite it following the reviewer's note. Keep the facts and lines the note doesn't ask to change.\nReviewer's note: ${note}`;
    }
    user += `\n\nWrite exactly ${item.count} fact${item.count > 1 ? "s" : ""}.`;
    const text = await askClaude(instructions(), user, VIDEO_SCHEMA, 16000, "Add the Claude API key first (Chaos Creators → Make facts with Claude).", { purpose: "Curious Facts" });
    const draft = toDraft(parse(text, VideoOut), item.format);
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
    brief(id, item.format, 1, item.topic || topicHint(draft)) +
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
