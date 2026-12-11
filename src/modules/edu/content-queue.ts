import "server-only";
import path from "node:path";
import { lineup, listTopics, recoverWriting, startWriting, type ExplainTopic } from "./explain";
import { EDU_HOME, logEvent, readJson, writeJson } from "./store";

// Genre 1 of 3: AI content (explanation text). Every 15 minutes the next APPROVED topic in the line-up is written
// by Claude (the same writer as the Explanations page). One at a time: while one is being written, nothing else starts.
// Its video is then queued straight away (explain-video.ts syncExplainVideos); reading the text is optional (Rahul, 11 Dec 2026).
// Its timer is kept in explain\content-queue.json, separate from the equation render and upload queues.

export const WRITE_EVERY_MS = 15 * 60_000;
const FILE = () => path.join(EDU_HOME, "explain", "content-queue.json");

type ContentFile = { lastWriteAt?: string; lastTopic?: string };
const load = (): ContentFile => readJson<ContentFile>(FILE()) ?? {};

export type ContentSnapshot = {
  everyMinutes: number;
  lastWriteAt: string | null;
  nextWriteAt: string;
  writing: ExplainTopic[];
  approved: ExplainTopic[];
  recent: ExplainTopic[];
};

export function contentSnapshot(now = Date.now()): ContentSnapshot {
  const q = load();
  const rows = listTopics();
  const approved = lineup().filter((t) => t.status === "approved");
  const writing = rows.filter((t) => t.status === "writing");
  const recent = rows
    .filter((t) => t.status === "written" || t.status === "text_ok" || t.status === "failed")
    .sort((a, b) => (b.decidedAt ?? "").localeCompare(a.decidedAt ?? ""))
    .slice(0, 6);
  const next = q.lastWriteAt ? new Date(Date.parse(q.lastWriteAt) + WRITE_EVERY_MS).toISOString() : new Date(now).toISOString();
  return { everyMinutes: WRITE_EVERY_MS / 60_000, lastWriteAt: q.lastWriteAt ?? null, nextWriteAt: next, writing, approved, recent };
}

/** Called once a minute by the Edu scheduler. Starts at most one explanation per 15-minute slot. */
export function tickContent(now = Date.now()) {
  recoverWriting(); // a topic left "writing" by a restart goes back to approved, so the queue cannot get stuck
  const rows = listTopics();
  if (rows.some((t) => t.status === "writing")) return; // one at a time
  const q = load();
  if (q.lastWriteAt && now - Date.parse(q.lastWriteAt) < WRITE_EVERY_MS) return;
  const next = lineup().find((t) => t.status === "approved");
  if (!next) return; // nothing approved: check again next minute, the slot is not used up
  try {
    startWriting([next.id]);
    writeJson(FILE(), { lastWriteAt: new Date(now).toISOString(), lastTopic: next.topic });
    logEvent("info", `Writing the explanation for "${next.topic}" (AI content slot, every ${WRITE_EVERY_MS / 60_000} min).`, next.id);
  } catch (e) {
    logEvent("alert", `Couldn't start the explanation for "${next.topic}": ${(e as Error).message}`, next.id);
  }
}
