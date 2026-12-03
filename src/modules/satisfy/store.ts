import "server-only";
import { randomBytes } from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

// Satisfying videos (route /satisfy): one long (8–9 minute) physics-animation video a day for its own
// YouTube channel. A separate module: it shares only the Google OAuth client, Canva (thumbnails only)
// and the Claude key with Chaos Creators. Rahul approves each video's prompt and its title/description;
// rendering, the thumbnail, uploading and scheduling then happen by themselves (the first few finished
// videos also wait for him to watch them: settings.reviewFirst).
//
// Nothing goes in the database. Everything lives in %LOCALAPPDATA%\RSC Classroom\satisfy:
//   settings.json   schedule and options
//   items.json      one row per video with its progress
//   schedule.json   the belt's own notes (planner pause, alerts already sent)
//   events.jsonl    the log; "alert" entries show on the dashboard until dismissed
//   items\<id>\     plan.json (the approved plan, the engine's input), video.mp4, frames\, thumbnail.jpg,
//                   progress.json, result.json, error.txt, youtube.json
//   previews\<type>\ the 20-second scene previews on the Ideas page
// Videos are big (300–600 MB): a video's MP4 is deleted keepDays after it went live (frames and thumbnail stay).

export const SAT_HOME = process.env.SATISFY_HOME || path.join(process.env.LOCALAPPDATA || path.join(os.homedir(), "AppData", "Local"), "RSC Classroom", "satisfy");
export const SAT_ENGINE = path.join(process.cwd(), "src", "Satisfying videos", "engine");
const ITEMS = path.join(SAT_HOME, "items");

export function readJson<T>(file: string): T | null {
  try {
    return JSON.parse(fs.readFileSync(file, "utf8")) as T;
  } catch {
    return null;
  }
}

/** Writes atomically (temp file + rename), retrying while Windows has the file open for reading. */
export function writeJson(file: string, data: unknown) {
  fs.mkdirSync(path.dirname(file), { recursive: true });
  const tmp = `${file}.${process.pid}.tmp`;
  fs.writeFileSync(tmp, JSON.stringify(data, null, 1), "utf8");
  for (let i = 0; i < 30; i++) {
    try {
      fs.renameSync(tmp, file);
      return;
    } catch {
      const until = Date.now() + 20;
      while (Date.now() < until) {
        /* brief wait */
      }
    }
  }
  fs.writeFileSync(file, JSON.stringify(data, null, 1), "utf8");
  fs.rmSync(tmp, { force: true });
}

const ID_RE = /^[a-z0-9]{6,40}$/;
export const isId = (id: string) => ID_RE.test(id);
export const newId = () => `${Date.now().toString(36)}${randomBytes(3).toString("hex")}`;
export function itemDir(id: string) {
  if (!ID_RE.test(id)) throw new Error("Bad item id");
  return path.join(ITEMS, id);
}

// ------------------------------------ settings ------------------------------------

export type SatSettings = {
  /** Nothing new is planned, made or uploaded while paused (running work finishes) */
  paused: boolean;
  /** When each day's video goes public, India time, "HH:MM" */
  publishTime: string;
  /** Keep this many videos planned / being made / scheduled ahead (the planner tops it up) */
  keepAhead: number;
  /** Hours between the starts of two automatic renders (they share the CPU with everything else) */
  makeEveryHours: number;
  /** About how long each video is, in minutes */
  minutes: number;
  /** Frames per second of the videos */
  fps: 30 | 60;
  /** The first N finished videos wait for Rahul to watch them before they are uploaded */
  reviewFirst: number;
  /** Every finished video waits for Rahul to watch and approve it before it is uploaded (Rahul, 3 Dec 2026) */
  watchAll: boolean;
  /** Canva makes the thumbnail (else a frame of the video with the thumbnail text) */
  canvaThumbnail: boolean;
  /** Scene types the planner may use (empty = all) */
  scenes: string[];
  /** The channel's name, for the description and the ending (empty: the connected channel's title) */
  channelName: string;
  /** YouTube "made for kids" */
  madeForKids: boolean;
  /** YouTube category id (24 = Entertainment) */
  categoryId: string;
  /** Delete a video's MP4 this many days after it went live (0 = never) */
  keepDays: number;
  /** Extra wishes for the planner (Claude), e.g. "more paint battles" */
  plannerNotes: string;
  startedAt?: string;
  updatedAt?: string;
};

export const DEFAULT_SETTINGS: SatSettings = {
  paused: true,
  publishTime: "18:00",
  keepAhead: 3,
  makeEveryHours: 6,
  minutes: 8.5,
  fps: 60,
  reviewFirst: 3,
  watchAll: true,
  canvaThumbnail: true,
  scenes: [],
  channelName: "",
  madeForKids: false,
  categoryId: "24",
  keepDays: 14,
  plannerNotes: "",
};

const SETTINGS = () => path.join(SAT_HOME, "settings.json");
export const getSettings = (): SatSettings => ({ ...DEFAULT_SETTINGS, ...(readJson<Partial<SatSettings>>(SETTINGS()) ?? {}) });
export function saveSettings(patch: Partial<SatSettings>) {
  const s = { ...getSettings(), ...patch, updatedAt: new Date().toISOString() };
  writeJson(SETTINGS(), s);
  return s;
}

// ------------------------------------- items -------------------------------------

export type ItemStatus =
  | "planning" // Claude is writing the plan
  | "prompt_review" // waiting for Rahul to approve the prompt
  | "approved" // prompt approved, waiting for its turn to be rendered
  | "making" // rendering (and the Canva thumbnail)
  | "review" // made: waiting for the title/description approval (and, for the first videos, the video)
  | "ready" // everything approved, waiting to be uploaded
  | "uploading"
  | "scheduled" // on YouTube, private until its publish time (then public)
  | "rejected"
  | "failed";

export const STATUS_LABEL: Record<ItemStatus, string> = {
  planning: "Writing the prompt",
  prompt_review: "Prompt to approve",
  approved: "Prompt approved",
  making: "Making the video",
  review: "Waiting for you",
  ready: "Ready to upload",
  uploading: "Uploading",
  scheduled: "Scheduled",
  rejected: "Rejected",
  failed: "Failed",
};

export type Item = {
  id: string;
  /** Episode number (1, 2, 3…) */
  number: number;
  createdAt: string;
  status: ItemStatus;
  failedAt?: ItemStatus;
  error?: string;
  title?: string;
  /** Rahul's note for the next version of the plan */
  changeNote?: string;
  planAt?: string;
  promptApprovedAt?: string;
  metaApprovedAt?: string;
  /** The first videos wait for Rahul to watch them (decided when the video is made) */
  needsVideoReview?: boolean;
  videoApprovedAt?: string;
  makeStartedAt?: string;
  madeAt?: string;
  pid?: number;
  thumbSource?: "canva" | "frame";
  /** When it goes public (ISO) */
  publishAt?: string;
  uploadAttempts?: number;
  /** Last failed upload (the next try waits 30 minutes) */
  uploadFailedAt?: string;
  youtube?: { videoId: string; channelTitle?: string; thumbnail?: string; thumbnailError?: string; thumbTriedAt?: string };
  uploadedAt?: string;
  videoDeletedAt?: string;
  notices?: string[];
  rejectReason?: string;
};

const ITEMS_FILE = () => path.join(SAT_HOME, "items.json");
export const listItems = (): Item[] => readJson<{ items: Item[] }>(ITEMS_FILE())?.items ?? [];
const saveItems = (items: Item[]) => writeJson(ITEMS_FILE(), { items });
export const getItem = (id: string) => listItems().find((r) => r.id === id) ?? null;

/** Changes one item (synchronous read-modify-write, so two changes never overwrite each other). */
export function updateItem(id: string, fn: (r: Item) => Item | void): Item | null {
  const items = listItems();
  const i = items.findIndex((r) => r.id === id);
  if (i < 0) return null;
  const next = fn({ ...items[i]! }) ?? items[i]!;
  items[i] = next;
  saveItems(items);
  return next;
}

export function addItem(): Item {
  const items = listItems();
  const number = items.reduce((m, r) => Math.max(m, r.number), 0) + 1;
  const it: Item = { id: newId(), number, createdAt: new Date().toISOString(), status: "planning" };
  saveItems([...items, it]);
  return it;
}

/** "Live" when a scheduled video's publish time has passed. */
export const isLive = (r: Item, now = Date.now()) => r.status === "scheduled" && !!r.publishAt && Date.parse(r.publishAt) <= now;

// ------------------------------------ the log ------------------------------------

export type SatEvent = { id: string; at: string; kind: "info" | "alert" | "error"; text: string; itemId?: string; dismissed?: boolean };
const EVENTS = () => path.join(SAT_HOME, "events.jsonl");

export function logEvent(kind: SatEvent["kind"], text: string, itemId?: string) {
  fs.mkdirSync(SAT_HOME, { recursive: true });
  const e: SatEvent = { id: newId(), at: new Date().toISOString(), kind, text, itemId };
  fs.appendFileSync(EVENTS(), JSON.stringify(e) + "\n", "utf8");
  if (kind !== "info") console.log(`[satisfy] ${kind}: ${text}`);
  return e;
}

export function listEvents(limit = 300): SatEvent[] {
  let lines: string[] = [];
  try {
    lines = fs.readFileSync(EVENTS(), "utf8").split("\n").filter(Boolean);
  } catch {
    return [];
  }
  const dismissed = new Set(readJson<string[]>(path.join(SAT_HOME, "dismissed.json")) ?? []);
  const out: SatEvent[] = [];
  for (const l of lines.slice(-limit)) {
    try {
      const e = JSON.parse(l) as SatEvent;
      out.push({ ...e, dismissed: dismissed.has(e.id) });
    } catch {
      /* a half-written line */
    }
  }
  return out.reverse();
}

export function dismissEvents(ids: string[]) {
  const file = path.join(SAT_HOME, "dismissed.json");
  const all = new Set(readJson<string[]>(file) ?? []);
  for (const id of ids) all.add(id);
  writeJson(file, [...all].slice(-2000));
}
