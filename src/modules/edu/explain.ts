import "server-only";
import fs from "node:fs";
import path from "node:path";
import { z } from "zod";
import { UserError } from "@/core/action";
import { askClaude } from "@/modules/chaos/generate";
import { channelName } from "./brand";
import { csvRows } from "./csv";
import { EDU_HOME, EDU_LIBRARY, logEvent, readJson, writeJson } from "./store";

// Explanation videos (Rahul, 11 Dec 2026): whiteboard videos that explain one formula or idea of the
// syllabus (Class 11 Maths first), like the "sound waves" video in src/Edu videos/whiteboard.
//   1. topics come from a CSV (src/Edu videos/csv/explanation-topics-*.csv); Rahul approves or rejects each
//   2. Claude writes the explanation text of each approved topic: the question, then steps, each with
//      what is written on the board, what the narrator says and what the diagram shows
//   3. Rahul edits it, or asks Claude to improve it, then approves it
//   4. (next) the video is made from it on a schedule, reviewed, then uploaded
// Data: EDU_HOME\explain\topics.json and EDU_HOME\explain\<id>\explanation.json (+ .prev.json, one undo).

const DIR = () => path.join(EDU_HOME, "explain");
const TOPICS = () => path.join(DIR(), "topics.json");
export const topicDir = (id: string) => {
  if (!/^[A-Za-z0-9-]{3,40}$/.test(id)) throw new UserError("Bad topic id.");
  return path.join(DIR(), id);
};
export const INSTRUCTIONS_FILE = path.join(EDU_LIBRARY, "prompts", "explanation-instructions.md");
export const MAX_EXPLAIN_CSV = 512 * 1024;

export type ExplainStatus = "review" | "approved" | "rejected" | "writing" | "written" | "text_ok" | "failed";
export const EXPLAIN_STATUS: Record<ExplainStatus, string> = {
  review: "Waiting for your review",
  approved: "Approved: explanation not written yet",
  rejected: "Rejected",
  writing: "Claude is writing the explanation",
  written: "Explanation written: video queued (reading it is optional)",
  text_ok: "Explanation approved: video queued",
  failed: "Writing failed",
};

export type ExplainTopic = {
  id: string;
  cls: string;
  subject: string;
  chapterNo: number;
  chapter: string;
  topic: string;
  kind: string;
  formula: string;
  why: string;
  idea: string;
  priority: string;
  note: string;
  status: ExplainStatus;
  /** Place in the line-up (the order the videos are made in); CSV order unless Rahul moves it */
  order?: number;
  addedAt: string;
  decidedAt?: string;
  writingSince?: string;
  error?: string;
};

export const listTopics = (): ExplainTopic[] =>
  (readJson<{ rows: ExplainTopic[] }>(TOPICS())?.rows ?? []).map((t, i) => ({ ...t, order: t.order ?? i + 1 }));
export const getTopic = (id: string) => listTopics().find((t) => t.id === id) ?? null;
function saveTopics(rows: ExplainTopic[]) {
  fs.mkdirSync(DIR(), { recursive: true });
  writeJson(TOPICS(), { rows });
}
export function updateTopic(id: string, patch: Partial<ExplainTopic>) {
  const rows = listTopics();
  const t = rows.find((r) => r.id === id);
  if (!t) throw new UserError("That topic doesn't exist.");
  Object.assign(t, patch);
  saveTopics(rows);
  return t;
}

// ------------------------------------------------------------------ the CSV

const COLS = ["id", "approve", "class", "subject", "chapter_no", "chapter", "topic", "kind", "formula", "why_important", "video_idea", "priority", "note"] as const;
const yes = (v: string) => /^(y|yes|ok|approve|approved|✓|1|true)$/i.test(v.trim());
const no = (v: string) => /^(n|no|reject|rejected|x|✗|0|false)$/i.test(v.trim());

/**
 * Adds the CSV's topics; a topic already in the list (same id) keeps its progress, but its approve
 * column (yes / no) is applied while it is still only reviewed (not written yet).
 */
export function importTopicsCsv(text: string) {
  const rows = csvRows(text).filter((r) => r.some((c) => c.trim()));
  if (!rows.length) throw new UserError("The CSV is empty.");
  const head = rows[0]!.map((h) => h.trim().toLowerCase());
  const at = (name: (typeof COLS)[number]) => head.indexOf(name);
  if (at("topic") < 0) throw new UserError("The CSV needs a 'topic' column (see explanation-topics-class11-maths.csv).");
  const list = listTopics();
  const now = new Date().toISOString();
  let added = 0, decided = 0;
  rows.slice(1).forEach((r, i) => {
    const get = (name: (typeof COLS)[number]) => (at(name) >= 0 ? (r[at(name)] ?? "").trim() : "");
    const topic = get("topic");
    if (!topic) return;
    const id = (get("id") || `T-${Date.now().toString(36)}-${i}`).replace(/[^A-Za-z0-9-]/g, "-").slice(0, 40);
    const appr = get("approve");
    const status: ExplainStatus = yes(appr) ? "approved" : no(appr) ? "rejected" : "review";
    const old = list.find((t) => t.id === id);
    if (old) {
      if (appr && ["review", "approved", "rejected"].includes(old.status) && old.status !== status) {
        old.status = status;
        old.decidedAt = now;
        decided++;
      }
      return;
    }
    list.push({
      order: Math.max(0, ...list.map((t, k) => t.order ?? k + 1)) + 1,
      id, cls: get("class") || "11", subject: get("subject") || "Maths", chapterNo: Number(get("chapter_no")) || 0, chapter: get("chapter"),
      topic, kind: get("kind"), formula: get("formula"), why: get("why_important"), idea: get("video_idea"), priority: get("priority"), note: get("note"),
      status, addedAt: now, decidedAt: status === "review" ? undefined : now,
    });
    added++;
  });
  saveTopics(list);
  return { added, decided };
}

/** The line-up: approved topics on their way to a video, in the order they will be made. */
export const LINEUP: ExplainStatus[] = ["approved", "failed", "writing", "written", "text_ok"];
export const lineup = () => listTopics().filter((t) => LINEUP.includes(t.status)).sort((a, b) => a.order! - b.order!);

/** Moves a topic one place up (-1) or down (1) in the line-up (it swaps places with its neighbour). */
export function moveInLineup(id: string, dir: -1 | 1) {
  const line = lineup();
  const i = line.findIndex((t) => t.id === id);
  const j = i + dir;
  if (i < 0 || j < 0 || j >= line.length) return false;
  const rows = listTopics();
  const a = rows.find((t) => t.id === line[i]!.id)!;
  const b = rows.find((t) => t.id === line[j]!.id)!;
  [a.order, b.order] = [b.order, a.order];
  saveTopics(rows);
  return true;
}

export function decide(ids: string[], ok: boolean) {
  const rows = listTopics();
  const now = new Date().toISOString();
  let n = 0;
  for (const t of rows) {
    if (!ids.includes(t.id) || !["review", "approved", "rejected"].includes(t.status)) continue;
    t.status = ok ? "approved" : "rejected";
    t.decidedAt = now;
    n++;
  }
  saveTopics(rows);
  return n;
}

// ------------------------------------------------------------------ the explanation text

const Step = z.object({
  where: z.enum(["proof", "aside"]).default("proof"),
  board: z.string().max(400),
  say: z.string().max(1500),
  diagram: z.string().max(800).default(""),
});
export const ExplanationSchema = z.object({
  title: z.string().min(3).max(90),
  kicker: z.string().max(90).default(""),
  question: z.string().min(5).max(300),
  intro_say: z.string().max(600),
  question_say: z.string().max(800),
  aside_heading: z.string().max(60).default(""),
  steps: z.array(Step).min(2).max(12),
  recap_board: z.string().max(200),
  recap_say: z.string().max(800),
  outro_say: z.string().max(600),
  youtube_title: z.string().max(100),
  youtube_description: z.string().max(4500),
  tags: z.array(z.string().max(60)).max(20),
  check: z.array(z.string().max(300)).max(10).default([]),
});
export type Explanation = z.infer<typeof ExplanationSchema> & { writtenAt?: string; editedAt?: string; improvedWith?: string };
export type ExplainStep = z.infer<typeof Step>;

const file = (id: string) => path.join(topicDir(id), "explanation.json");
export const getExplanation = (id: string) => readJson<Explanation>(file(id));
export const hasUndo = (id: string) => fs.existsSync(path.join(topicDir(id), "explanation.prev.json"));

export function saveExplanation(id: string, e: Explanation, keepPrevious = true) {
  fs.mkdirSync(topicDir(id), { recursive: true });
  if (keepPrevious && fs.existsSync(file(id))) fs.copyFileSync(file(id), path.join(topicDir(id), "explanation.prev.json"));
  writeJson(file(id), e);
}

export function undoExplanation(id: string) {
  const prev = path.join(topicDir(id), "explanation.prev.json");
  if (!fs.existsSync(prev)) throw new UserError("There is no earlier version.");
  const cur = file(id);
  const tmp = cur + ".swap";
  fs.renameSync(cur, tmp);
  fs.renameSync(prev, cur);
  fs.renameSync(tmp, prev);
}

const JSON_SCHEMA = {
  type: "object",
  additionalProperties: false,
  required: ["title", "kicker", "question", "intro_say", "question_say", "aside_heading", "steps", "recap_board", "recap_say", "outro_say", "youtube_title", "youtube_description", "tags", "check"],
  properties: {
    title: { type: "string" },
    kicker: { type: "string" },
    question: { type: "string" },
    intro_say: { type: "string" },
    question_say: { type: "string" },
    aside_heading: { type: "string" },
    steps: {
      type: "array",
      items: {
        type: "object",
        additionalProperties: false,
        required: ["where", "board", "say", "diagram"],
        properties: { where: { type: "string", enum: ["proof", "aside"] }, board: { type: "string" }, say: { type: "string" }, diagram: { type: "string" } },
      },
    },
    recap_board: { type: "string" },
    recap_say: { type: "string" },
    outro_say: { type: "string" },
    youtube_title: { type: "string" },
    youtube_description: { type: "string" },
    tags: { type: "array", items: { type: "string" } },
    check: { type: "array", items: { type: "string" } },
  },
};

function instructions() {
  const text = fs.readFileSync(INSTRUCTIONS_FILE, "utf8").replace(/<!--[\s\S]*?-->/g, "");
  return text.replaceAll("{{CHANNEL}}", channelName() || "this channel");
}

function brief(t: ExplainTopic) {
  return [
    `Class ${t.cls} ${t.subject}, chapter ${t.chapterNo}: ${t.chapter}`,
    `Topic: ${t.topic}`,
    t.kind && `Kind: ${t.kind}`,
    t.formula && `Formula(s): ${t.formula}`,
    t.why && `Why it matters: ${t.why}`,
    t.idea && `Rahul's idea for the board and the diagram: ${t.idea}`,
    t.note && `Note: ${t.note}`,
  ].filter(Boolean).join("\n");
}

function parse(text: string): Explanation {
  const got = ExplanationSchema.safeParse(JSON.parse(text));
  if (!got.success) throw new UserError(`Claude's explanation didn't have the right shape (${got.error.issues[0]?.message ?? "unknown"}). Try again.`);
  return got.data;
}

async function write(t: ExplainTopic, improve?: { current: Explanation; request: string }) {
  const user = improve
    ? `${brief(t)}\n\nThe current explanation (JSON):\n${JSON.stringify({ ...improve.current, writtenAt: undefined, editedAt: undefined, improvedWith: undefined })}\n\n` +
      `Rahul's request: ${improve.request}\n\nRewrite the whole explanation with his request applied. Keep everything he didn't ask to change (including his own edits).`
    : `${brief(t)}\n\nWrite the explanation.`;
  const out = await askClaude(instructions(), user, JSON_SCHEMA, 16000, "Add the Claude API key first (Chaos Creators → Make facts with Claude).", {
    purpose: improve ? "Edu explanation (improve)" : "Edu explanation",
  });
  return parse(out);
}

// One topic at a time, in the background (the page refreshes itself while one is being written)
const g = globalThis as unknown as { __eduExplainQueue?: string[]; __eduExplainBusy?: boolean };
const queue = (g.__eduExplainQueue ??= []);

export function startWriting(ids: string[]) {
  const rows = listTopics();
  const ok = ids.filter((id) => rows.some((t) => t.id === id && ["approved", "failed"].includes(t.status)));
  if (!ok.length) throw new UserError("Only approved topics without an explanation can be written.");
  const now = new Date().toISOString();
  for (const t of rows) if (ok.includes(t.id)) Object.assign(t, { status: "writing", writingSince: now, error: undefined });
  saveTopics(rows);
  queue.push(...ok.filter((id) => !queue.includes(id)));
  void drain();
  return ok.length;
}

async function drain() {
  if (g.__eduExplainBusy) return;
  g.__eduExplainBusy = true;
  try {
    while (queue.length) {
      const id = queue.shift()!;
      const t = getTopic(id);
      if (!t) continue;
      try {
        const e = await write(t);
        saveExplanation(id, { ...e, writtenAt: new Date().toISOString() }, false);
        updateTopic(id, { status: "written", writingSince: undefined, error: undefined });
        logEvent("info", `Explanation written: ${t.topic}`);
      } catch (err) {
        const msg = err instanceof UserError ? err.message : `Writing failed: ${err instanceof Error ? err.message : String(err)}`;
        updateTopic(id, { status: "failed", writingSince: undefined, error: msg.slice(0, 400) });
        logEvent("alert", `Explanation for "${t.topic}" failed: ${msg}`);
        if (/API key|credit|Couldn't reach Claude/i.test(msg)) {
          // nothing else will work either: put the rest back to approved
          for (const rest of queue.splice(0)) updateTopic(rest, { status: "approved", writingSince: undefined });
        }
      }
    }
  } finally {
    g.__eduExplainBusy = false;
  }
}

/** A "writing" topic whose job was lost (the app restarted) goes back to approved. */
export function recoverWriting() {
  const rows = listTopics();
  let changed = false;
  for (const t of rows)
    if (t.status === "writing" && !queue.includes(t.id) && !g.__eduExplainBusy && Date.now() - Date.parse(t.writingSince ?? "0") > 60_000) {
      Object.assign(t, { status: "approved", writingSince: undefined, error: "The app restarted while this was being written: write it again." });
      changed = true;
    }
  if (changed) saveTopics(rows);
}

export async function improveExplanation(id: string, request: string) {
  const t = getTopic(id);
  const cur = getExplanation(id);
  if (!t || !cur) throw new UserError("Write the explanation first.");
  const e = await write(t, { current: cur, request });
  saveExplanation(id, { ...e, writtenAt: cur.writtenAt, editedAt: new Date().toISOString(), improvedWith: request.slice(0, 500) });
  if (t.status === "text_ok") updateTopic(id, { status: "written" });
}
