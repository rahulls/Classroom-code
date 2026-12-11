import "server-only";
import { contentSnapshot, WRITE_EVERY_MS } from "./content-queue";
import { queueSnapshot, RENDER_EVERY_MS, UPLOAD_EVERY_MS } from "./equation-queue";
import { lineup } from "./explain";
import { readVideoState } from "./explain-video";
import { planVideos, planWrites, type VideoItem } from "./plan-core";
import { estimates, nextSlot } from "./scheduler";
import { getSettings, listRows } from "./store";

// Everything coming up under /edu in one list, with a time on every step (Rahul, 11 Dec 2026: "combine all
// activities ... show date time in front of each line up task (include explanation and equation also)").
// Three separate machines feed it, each with its own timer:
//  - topic videos (scheduler.ts): script → your review → video → your review → upload slot every intervalHours;
//  - explanation texts (content-queue.ts): one written every 15 min; its video is then queued (reading the text is optional);
//  - the video queue (equation-queue.ts): equation and explanation videos, one made every 6 h, one uploaded every 18 h.
// Times are estimates: Rahul's reviews are assumed to be prompt (those steps say "waits for you").

const MIN = 60_000;
const HOUR = 60 * MIN;
const WRITE_MS = 3 * MIN; // an explanation text takes Claude a few minutes
const MAKE_MS = 15 * MIN; // an explanation video took 13 min; equation videos are quicker

export type PlanKind = "topic" | "explanation" | "equation";
export type PlanTask = {
  at: number;
  kind: PlanKind;
  /** what happens then: "Write the script", "Make the video", "Upload (private)", "Your review: video" ... */
  step: string;
  title: string;
  href: string;
  /** a review of Rahul's: the time assumes he does it straight away */
  waitsForYou: boolean;
  /** true when the topic-video schedule is paused (nothing of it happens until Start) */
  paused?: boolean;
};

export type EduSchedules = {
  topic: { everyHours: number; firstSlot: string; nextUpload: number; paused: boolean };
  text: { everyMinutes: number; next: number; waiting: number };
  video: { makeEveryHours: number; nextMake: number; uploadEveryHours: number; nextUpload: number; connected: boolean };
};

export function eduPlan(now = Date.now()): { tasks: PlanTask[]; schedules: EduSchedules } {
  const tasks: PlanTask[] = [];
  const push = (t: PlanTask) => tasks.push(t);

  // 1. topic videos
  const s = getSettings();
  const est = estimates(now);
  for (const r of listRows()) {
    const e = est.get(r.id);
    if (!e || ["published", "rejected", "failed"].includes(r.status)) continue;
    const base = { kind: "topic" as const, title: r.title || r.topic, href: `/edu/item/${r.id}`, paused: s.paused };
    if (r.status === "queued" && e.script) push({ ...base, at: e.script - WRITE_MS, step: "Write the script", waitsForYou: false });
    if (r.status === "writing") push({ ...base, at: now + WRITE_MS, step: "Script written", waitsForYou: false });
    if (r.status === "script_review") push({ ...base, at: now, step: "Your review: script", waitsForYou: true });
    if (["queued", "writing", "script_review", "approved", "making"].includes(r.status) && e.made)
      push({ ...base, at: e.made, step: r.status === "making" ? "Video finished" : "Video made", waitsForYou: r.status !== "approved" && r.status !== "making" });
    if (r.status === "video_review") push({ ...base, at: now, step: "Your review: video", waitsForYou: true });
    if (e.upload) push({ ...base, at: e.upload, step: r.status === "uploading" ? "Uploading now" : "Upload (private)", waitsForYou: !["ready", "uploading"].includes(r.status) });
  }

  // 2. explanation texts
  const c = contentSnapshot(now);
  const line = lineup();
  const toWrite = line.filter((t) => t.status === "approved");
  const writes = planWrites({ now, writeNext: Date.parse(c.nextWriteAt), writeEveryMs: WRITE_EVERY_MS, writingNow: c.writing.length > 0, writeMs: WRITE_MS, count: toWrite.length });
  const writeAt = new Map(toWrite.map((t, k) => [t.id, writes[k]!]));
  const future: VideoItem[] = [];
  const futureTitle = new Map<string, string>();
  for (const t of line) {
    const base = { kind: "explanation" as const, title: t.topic, href: `/edu/explain/${t.id}` };
    let available: number | null = null;
    if (t.status === "approved") {
      const at = writeAt.get(t.id)!;
      push({ ...base, at, step: "Claude writes the explanation", waitsForYou: false });
      available = at + WRITE_MS; // its video joins the queue once written (reading the text is optional, 11 Dec 2026)
    } else if (t.status === "writing" && !readVideoState(t.id)) {
      push({ ...base, at: now + WRITE_MS, step: "Explanation written", waitsForYou: false });
      available = now + WRITE_MS;
    } else if ((t.status === "written" || t.status === "text_ok") && !readVideoState(t.id)) {
      available = now; // joins the video queue within a minute
    }
    if (available != null) {
      future.push({ id: t.id, state: "future", availableAt: available });
      futureTitle.set(t.id, t.topic);
    }
  }

  // 3. the video queue: equations and explanations
  const v = queueSnapshot(now);
  const lastRender = v.lastRenderAt ? Date.parse(v.lastRenderAt) : now;
  const items: VideoItem[] = [
    ...v.approved.map((x) => ({ id: x.id, state: "approved" as const })),
    ...v.ready.map((x) => ({ id: x.id, state: "ready" as const })),
    ...(v.rendering ? [{ id: v.rendering.id, state: "rendering" as const, startedAt: v.rendering.kind === "explanation" ? Date.parse(readVideoState(v.rendering.id)?.startedAt ?? v.lastRenderAt ?? new Date(now).toISOString()) : lastRender }] : []),
    ...v.queued.map((x) => ({ id: x.id, state: "queued" as const })),
    ...future,
  ];
  const times = planVideos({
    now,
    renderNext: Date.parse(v.nextRenderAt!),
    uploadNext: Date.parse(v.nextUploadAt!),
    renderEveryMs: RENDER_EVERY_MS,
    uploadEveryMs: UPLOAD_EVERY_MS,
    makeMs: MAKE_MS,
    items,
  });
  const known = new Map([...v.approved, ...v.ready, ...(v.rendering ? [v.rendering] : []), ...v.queued].map((x) => [x.id, x]));
  for (const it of items) {
    const tm = times.get(it.id)!;
    const x = known.get(it.id);
    const kind: PlanKind = x ? (x.kind === "equation" ? "equation" : "explanation") : "explanation";
    const base = { kind, title: x?.title ?? futureTitle.get(it.id) ?? it.id, href: x?.href ?? `/edu/explain/${it.id}` };
    if (it.state === "ready") push({ ...base, at: now, step: "Your review: video", waitsForYou: true });
    if (it.state === "rendering") push({ ...base, at: tm.make!, step: "Video finished", waitsForYou: false });
    if (it.state === "queued" || it.state === "future") {
      push({ ...base, at: tm.make! - MAKE_MS, step: "Make the video", waitsForYou: false });
      push({ ...base, at: tm.make!, step: "Your review: video", waitsForYou: true });
    }
    push({ ...base, at: tm.upload, step: "Upload (private)", waitsForYou: tm.waitsForYou });
  }

  tasks.sort((a, b) => a.at - b.at || Number(a.waitsForYou) - Number(b.waitsForYou));
  return {
    tasks,
    schedules: {
      topic: { everyHours: s.intervalHours, firstSlot: s.firstSlot, nextUpload: nextSlot(now, s), paused: s.paused },
      text: { everyMinutes: WRITE_EVERY_MS / MIN, next: writes[0] ?? Math.max(now, Date.parse(c.nextWriteAt)), waiting: toWrite.length },
      video: {
        makeEveryHours: RENDER_EVERY_MS / HOUR,
        nextMake: Math.max(now, Date.parse(v.nextRenderAt!)),
        uploadEveryHours: UPLOAD_EVERY_MS / HOUR,
        nextUpload: Math.max(now, Date.parse(v.nextUploadAt!)),
        connected: v.connected,
      },
    },
  };
}
