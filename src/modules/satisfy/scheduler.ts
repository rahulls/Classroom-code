import "server-only";
import fs from "node:fs";
import path from "node:path";
import { isRunning, listJobs } from "@/modules/chaos/jobs";
import { youtubeConnection } from "@/modules/chaos/youtube";
import { checkMaking, isMakingHere, startMaking, tidyOldVideos } from "./making";
import { writePlan } from "./planner";
import { checkUploading, isUploadingHere, nextFreeSlot, retryThumbnails, slotOfDay, startPublish } from "./publish";
import { SAT_HOME, addItem, getItem, getSettings, listItems, logEvent, readJson, updateItem, writeJson, type Item, type ItemStatus } from "./store";

// The conveyor belt (started from src/instrumentation.ts in the production server only):
//  1. PLANNER  — keeps keepAhead videos (default 3) planned / being made / scheduled for future days:
//                when fewer, Claude writes the next plan (one at a time; after a failure it waits 30 min).
//                Rahul approves the prompt (and the title/description, any time before the upload).
//  2. MAKER    — renders the oldest approved prompt when nothing else is rendering (Chaos Creators and
//                Edu renders go first: they share the CPU), at most one start every makeEveryHours (6).
//  3. UPLOADER — uploads each ready video straight away, scheduled for the next free daily slot
//                (settings.publishTime): one video goes public per day. Nothing unapproved goes up.

const RETRY_MS = 30 * 60_000;

type Schedule = { planFailedAt?: number; emptyDayAlerted?: string; channelAlerted?: boolean; tidiedAt?: number };
const SCHEDULE = () => path.join(SAT_HOME, "schedule.json");
const getSchedule = () => readJson<Schedule>(SCHEDULE()) ?? {};
const saveSchedule = (patch: Schedule) => writeJson(SCHEDULE(), { ...getSchedule(), ...patch });

/** Waiting for Rahul or for the machine, before it goes public. */
const PIPELINE: ItemStatus[] = ["planning", "prompt_review", "approved", "making", "review", "ready", "uploading"];
export const ahead = (items: Item[], now = Date.now()) =>
  items.filter((r) => PIPELINE.includes(r.status) || (r.status === "scheduled" && r.publishAt && Date.parse(r.publishAt) > now)).length;

const g = globalThis as unknown as { satPlanning?: Set<string>; satTimer?: ReturnType<typeof setInterval>; satTicking?: boolean };
const planning = (g.satPlanning ??= new Set<string>());
export const isPlanning = () => planning.size > 0;

/** Writes a plan for an item (a new one when no id). Resolves when done. */
export async function planNow(id?: string): Promise<Item | null> {
  const item = id ? getItem(id) : addItem();
  if (!item || planning.has(item.id)) return null;
  planning.add(item.id);
  updateItem(item.id, (r) => ({ ...r, status: "planning", error: undefined, failedAt: undefined }));
  try {
    const plan = await writePlan(item);
    if (getSchedule().planFailedAt) saveSchedule({ planFailedAt: undefined });
    const done = updateItem(item.id, (r) => ({ ...r, status: "prompt_review", title: plan.title, planAt: new Date().toISOString(), changeNote: undefined, metaApprovedAt: undefined }));
    logEvent("alert", `Prompt ready to approve: #${item.number} "${plan.title}"`, item.id);
    return done;
  } catch (e) {
    const msg = e instanceof Error ? e.message : String(e);
    updateItem(item.id, (r) => ({ ...r, status: "failed", failedAt: "planning", error: msg }));
    saveSchedule({ planFailedAt: Date.now() });
    logEvent("error", `Couldn't write the plan of #${item.number}: ${msg}`, item.id);
    return null;
  } finally {
    planning.delete(item.id);
  }
}

const otherEngineBusy = () => {
  try {
    if (listJobs().some(isRunning)) return true; // a Chaos Creators video is rendering
  } catch {
    /* no Chaos jobs */
  }
  try {
    const edu = readJson<{ rows?: { status: string }[] }>(path.join(path.dirname(SAT_HOME), "edu", "topics.json"));
    if (edu?.rows?.some((r) => r.status === "making")) return true; // an Edu video is rendering
  } catch {
    /* no Edu list */
  }
  return false;
};

/** One pass of the belt. Safe to call any number of times. */
export async function tick(now = Date.now()) {
  const s = getSettings();
  for (const r of listItems()) {
    if (r.status === "planning" && !planning.has(r.id)) updateItem(r.id, (x) => ({ ...x, status: "failed", failedAt: "planning", error: "Writing the plan was interrupted (restart). Press Try again." }));
    if (r.status === "making") checkMaking(r);
    if (r.status === "uploading") checkUploading(r.id);
  }
  void retryThumbnails(now);
  if (now - (getSchedule().tidiedAt ?? 0) > 3600_000) {
    saveSchedule({ tidiedAt: now });
    tidyOldVideos(now);
  }
  if (s.paused) return;
  const items = listItems();

  // 2. MAKER (not back to back: a new render starts makeEveryHours after the last one started)
  if (!items.some((r) => r.status === "making" || isMakingHere(r.id)) && now >= nextMakeAt(items, s) && !otherEngineBusy()) {
    const next = items.filter((r) => r.status === "approved").sort((a, b) => (a.promptApprovedAt ?? "").localeCompare(b.promptApprovedAt ?? ""))[0];
    if (next) startMaking(next.id);
  }

  // 3. UPLOADER
  const ready = items.filter((r) => r.status === "ready").sort((a, b) => a.number - b.number)[0];
  const linked = youtubeConnection("satisfy").connected;
  if (ready && !linked) {
    if (!getSchedule().channelAlerted) {
      saveSchedule({ channelAlerted: true });
      logEvent("alert", "Videos are ready but the Satisfying channel's YouTube isn't connected. Connect it in Settings and they go up by themselves.");
    }
  } else if (linked && getSchedule().channelAlerted) saveSchedule({ channelAlerted: false });
  if (ready && linked && !isUploadingHere() && !items.some((r) => r.status === "uploading")) {
    const failed = ready.uploadFailedAt ? Date.parse(ready.uploadFailedAt) : 0;
    if (now - failed > RETRY_MS) startPublish(ready.id, "ready");
  }

  // A day without a video: one alert per day, once today's slot has passed
  const today = slotOfDay(now, s);
  const dayKey = new Date(today).toISOString().slice(0, 10);
  if (now > today && getSchedule().emptyDayAlerted !== dayKey && s.startedAt && Date.parse(s.startedAt) < today - 86400_000) {
    const hasToday = items.some((r) => r.publishAt && slotOfDay(Date.parse(r.publishAt), s) === today && (r.status === "scheduled" || r.status === "uploading"));
    if (!hasToday) {
      saveSchedule({ emptyDayAlerted: dayKey });
      logEvent("alert", `No video went public today. ${reviewHint(items)}`);
    }
  }

  // 1. PLANNER
  const failedAt = getSchedule().planFailedAt ?? 0;
  if (!planning.size && ahead(listItems(), now) < s.keepAhead && now - failedAt > RETRY_MS) void planNow();
}

/** The earliest time the maker may start the next render. */
export function nextMakeAt(items = listItems(), s = getSettings()) {
  const last = Math.max(0, ...items.map((r) => (r.makeStartedAt ? Date.parse(r.makeStartedAt) : 0)).filter(Number.isFinite));
  return last + Math.max(0, s.makeEveryHours ?? 6) * 3600_000;
}

/** "Waiting for you: 1 prompt, 2 titles." */
export function reviewHint(items = listItems()) {
  const pr = items.filter((r) => r.status === "prompt_review").length;
  const rv = items.filter((r) => r.status === "review").length;
  const early = items.filter((r) => !r.metaApprovedAt && ["approved", "making"].includes(r.status)).length;
  const parts = [pr && `${pr} prompt${pr === 1 ? "" : "s"}`, rv && `${rv} finished video${rv === 1 ? "" : "s"}`, early && `${early} title${early === 1 ? "" : "s"} (can be approved now)`].filter(Boolean);
  return parts.length ? `Waiting for you: ${parts.join(", ")}.` : "Nothing is waiting for you.";
}

const LOCK = () => path.join(SAT_HOME, "scheduler.lock");

/** Only one app process runs the belt (the production server); a second one stays idle. */
function holdLock() {
  const l = readJson<{ pid: number; beat: number }>(LOCK());
  if (l && l.pid !== process.pid && Date.now() - l.beat < 3 * 60_000) {
    try {
      process.kill(l.pid, 0);
      return false;
    } catch {
      /* that process is gone */
    }
  }
  fs.mkdirSync(SAT_HOME, { recursive: true });
  writeJson(LOCK(), { pid: process.pid, beat: Date.now() });
  return true;
}

export function startSatisfyScheduler(everyMs = 60_000) {
  if (g.satTimer) return;
  const run = async () => {
    if (g.satTicking || !holdLock()) return;
    g.satTicking = true;
    try {
      await tick();
    } catch (e) {
      console.error("[satisfy] scheduler:", e);
    } finally {
      g.satTicking = false;
    }
  };
  setTimeout(run, 25_000);
  g.satTimer = setInterval(run, everyMs);
}

export const schedulerRunning = () => !!g.satTimer;

/** For the dashboard: the next days' slots and what goes up in each. */
export function upcoming(days = 7, now = Date.now()) {
  const s = getSettings();
  const items = listItems();
  const first = slotOfDay(now, s) + (now > slotOfDay(now, s) ? 86400_000 : 0);
  return Array.from({ length: days }, (_, k) => {
    const at = first + k * 86400_000;
    const it = items.find((r) => r.publishAt && slotOfDay(Date.parse(r.publishAt), s) === at && (r.status === "scheduled" || r.status === "uploading"));
    return { at, item: it ?? null };
  });
}

export { nextFreeSlot };
