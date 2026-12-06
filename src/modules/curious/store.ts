import "server-only";
import { randomBytes } from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { youtubeConnection } from "@/modules/chaos/youtube";
import type { Draft, Format } from "./facts-csv";
import { DEFAULT_VOICES } from "./voices";

// Curious Facts (route /curious): amazing science facts (not school-syllabus science) for The Academy
// of Curious Minds YouTube channel: Shorts with 1-3 facts and long videos with 10.
// Flow per video: Claude writes the facts (or Rahul uploads a CSV) → Rahul approves the facts →
// Rahul makes the pictures outside the app from the prompts given and uploads them → the video is
// made with the Chaos studio's facts engine (same look and sound) → Rahul watches it and approves
// the title/description → it is uploaded to the channel.
//
// Nothing goes in the database. Everything lives in %LOCALAPPDATA%\RSC Classroom\curious:
//   settings.json   options (voices, look, YouTube defaults)
//   items.json      one row per video and its progress
//   events.jsonl    the log
//   items\<id>\     draft.json (the facts and YouTube lines), images\f<n>.<ext> (Rahul's pictures),
//                   thumb-own.<ext> (his own thumbnail, optional), render\ (the engine's job folder:
//                   job.json, facts.csv, progress.json, video.mp4, thumbnail.jpg), youtube.json
//   logo.<ext>      the channel logo (else the Edu videos logo, which is the same channel's)

export const CURIOUS_HOME = process.env.CURIOUS_HOME || path.join(process.env.LOCALAPPDATA || path.join(os.homedir(), "AppData", "Local"), "RSC Classroom", "curious");
export const CURIOUS_ASSETS = path.join(process.cwd(), "src", "Curious facts");
const ITEMS = path.join(CURIOUS_HOME, "items");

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

export type Look = "galaxy" | "synthwave" | "neon-burst" | "party" | "comic" | "random" | "off";
export const LOOKS: { value: Look; label: string }[] = [
  { value: "galaxy", label: "Galaxy (dark space)" },
  { value: "synthwave", label: "Synthwave" },
  { value: "neon-burst", label: "Neon burst" },
  { value: "party", label: "Party" },
  { value: "comic", label: "Comic" },
  { value: "random", label: "A different one each video" },
  { value: "off", label: "Plain purple (no picture)" },
];

export type CuriousSettings = {
  /** The channel's name, said in the ending and written in the description (empty: the connected channel's title) */
  channelName: string;
  /** Narrator voices, used in turn (one per video) */
  voices: string[];
  /** Intro, ending and (long videos) background picture look */
  look: Look;
  madeForKids: boolean;
  /** YouTube category id (28 = Science & Technology) */
  categoryId: string;
  /** What the upload form starts with: "daily" = the next free daily slot (one video a day) */
  privacy: "daily" | "private" | "unlisted" | "public";
  /** The daily slot, India time "HH:MM": approved videos go public one a day at this time */
  dailyTime: string;
  /** Extra wishes for Claude, added to every request (e.g. "more about animals") */
  writerNotes: string;
  updatedAt?: string;
};

export const DEFAULT_SETTINGS: CuriousSettings = {
  channelName: "",
  voices: DEFAULT_VOICES,
  look: "random",
  madeForKids: false,
  categoryId: "28",
  privacy: "daily",
  dailyTime: "18:00",
  writerNotes: "",
};

const SETTINGS = () => path.join(CURIOUS_HOME, "settings.json");
export const getSettings = (): CuriousSettings => ({ ...DEFAULT_SETTINGS, ...(readJson<Partial<CuriousSettings>>(SETTINGS()) ?? {}) });
export function saveSettings(patch: Partial<CuriousSettings>) {
  const s = { ...getSettings(), ...patch, updatedAt: new Date().toISOString() };
  writeJson(SETTINGS(), s);
  return s;
}

/** The name typed in Settings, else the connected channel's title, else the channel's known name. */
export function channelName(): string {
  return getSettings().channelName.trim() || youtubeConnection("curious").channelTitle || youtubeConnection("edu").channelTitle || "The Academy of Curious Minds";
}

// ------------------------------------- items -------------------------------------

export type ItemStatus =
  | "writing" // Claude is writing the facts
  | "facts" // waiting for Rahul to approve the facts (the CSV)
  | "pictures" // facts approved: waiting for Rahul's pictures, then "Make video"
  | "making" // the engine is making the video
  | "review" // made: Rahul watches it and approves the title/description
  | "uploading"
  | "uploaded"
  | "rejected"
  | "failed";

export const STATUS_LABEL: Record<ItemStatus, string> = {
  writing: "Claude is writing",
  facts: "Facts to approve",
  pictures: "Waiting for pictures",
  making: "Making the video",
  review: "Video to approve",
  uploading: "Uploading",
  uploaded: "On YouTube",
  rejected: "Rejected",
  failed: "Failed",
};

export type Item = {
  id: string;
  /** 1, 2, 3… */
  number: number;
  format: Format;
  /** Facts asked for */
  count: number;
  /** What Rahul asked for ("" = Claude picks) */
  topic: string;
  createdAt: string;
  status: ItemStatus;
  /** The step that failed (writing / making / uploading) */
  failedAt?: ItemStatus;
  error?: string;
  /** From a CSV upload instead of Claude */
  fromCsv?: string;
  /** Title for lists (the YouTube title once there is one) */
  title?: string;
  factsApprovedAt?: string;
  voice?: string;
  pid?: number;
  makeStartedAt?: string;
  madeAt?: string;
  approvedAt?: string;
  /** When it goes public (a daily slot or a chosen time), set when the upload starts */
  publishAt?: string;
  youtube?: { videoId: string; channelTitle?: string; privacy?: string; publishAt?: string; thumbnail?: string; thumbnailError?: string };
  uploadedAt?: string;
  rejectReason?: string;
};

const ITEMS_FILE = () => path.join(CURIOUS_HOME, "items.json");
export const listItems = (): Item[] => readJson<{ items: Item[] }>(ITEMS_FILE())?.items ?? [];
const saveItems = (items: Item[]) => writeJson(ITEMS_FILE(), { items });
export const getItem = (id: string) => (isId(id) ? (listItems().find((r) => r.id === id) ?? null) : null);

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

export function addItem(input: Pick<Item, "format" | "count" | "topic" | "status"> & { fromCsv?: string }): Item {
  const items = listItems();
  const number = items.reduce((m, r) => Math.max(m, r.number), 0) + 1;
  const s = getSettings();
  const voices = s.voices.length ? s.voices : DEFAULT_SETTINGS.voices;
  const it: Item = { id: newId(), number, createdAt: new Date().toISOString(), voice: voices[(number - 1) % voices.length], ...input };
  saveItems([...items, it]);
  return it;
}

export function deleteItem(id: string) {
  saveItems(listItems().filter((r) => r.id !== id));
  fs.rmSync(itemDir(id), { recursive: true, force: true });
}

// ------------------------------------- drafts -------------------------------------

export const draftFile = (id: string) => path.join(itemDir(id), "draft.json");
export const getDraft = (id: string) => readJson<Draft>(draftFile(id));
export function saveDraft(id: string, d: Draft) {
  writeJson(draftFile(id), d);
  updateItem(id, (r) => ({ ...r, title: d.youtubeTitle || r.title }));
}

/** Every fact headline already used (not rejected videos): Claude must not repeat them. */
export function usedHeadlines(exceptId?: string): string[] {
  const out: string[] = [];
  for (const r of listItems()) {
    if (r.id === exceptId || r.status === "rejected") continue;
    for (const f of getDraft(r.id)?.facts ?? []) out.push(f.headline);
  }
  return out;
}

// ------------------------------------- pictures -------------------------------------

export const PICTURE_EXTS = [".jpg", ".jpeg", ".png", ".webp"] as const;
export const MAX_PICTURE_BYTES = 11 * 1024 * 1024;
export const imagesDir = (id: string) => path.join(itemDir(id), "images");

function findWithExt(base: string): string | null {
  for (const ext of PICTURE_EXTS) if (fs.existsSync(base + ext)) return base + ext;
  return null;
}

/** Fact n's picture (1-based), or null. */
export const pictureFile = (id: string, n: number) => findWithExt(path.join(imagesDir(id), `f${n}`));
/** Rahul's own thumbnail, or null (then the engine's design is used). */
export const ownThumbFile = (id: string) => findWithExt(path.join(itemDir(id), "thumb-own"));

export function savePicture(id: string, which: number | "thumb", fileName: string, bytes: Buffer) {
  const ext = path.extname(fileName).toLowerCase();
  if (!(PICTURE_EXTS as readonly string[]).includes(ext)) throw new Error("Bad picture type");
  const base = which === "thumb" ? path.join(itemDir(id), "thumb-own") : path.join(imagesDir(id), `f${which}`);
  removePicture(id, which);
  fs.mkdirSync(path.dirname(base), { recursive: true });
  fs.writeFileSync(base + (ext === ".jpeg" ? ".jpg" : ext), bytes);
}

export function removePicture(id: string, which: number | "thumb") {
  const base = which === "thumb" ? path.join(itemDir(id), "thumb-own") : path.join(imagesDir(id), `f${which}`);
  for (const ext of PICTURE_EXTS) fs.rmSync(base + ext, { force: true });
}

/** Moves the pictures along when facts are reordered or removed: order[i] = the old 1-based number now at i+1 (0 = new fact). */
export function reorderPictures(id: string, order: number[]) {
  const dir = imagesDir(id);
  if (!fs.existsSync(dir)) return;
  const old = new Map<number, string>();
  for (const name of fs.readdirSync(dir)) {
    const m = /^f(\d+)(\.\w+)$/.exec(name);
    if (!m) continue;
    const tmp = path.join(dir, `old-${m[1]}${m[2]}`);
    fs.renameSync(path.join(dir, name), tmp);
    old.set(Number(m[1]), tmp);
  }
  order.forEach((from, i) => {
    const f = from ? old.get(from) : undefined;
    if (!f) return;
    fs.renameSync(f, path.join(dir, `f${i + 1}${path.extname(f)}`));
    old.delete(from);
  });
  for (const f of old.values()) fs.rmSync(f, { force: true });
}

// ------------------------------------ the log ------------------------------------

export type CuriousEvent = { at: string; kind: "info" | "alert" | "error"; text: string; itemId?: string };
const EVENTS = () => path.join(CURIOUS_HOME, "events.jsonl");

export function logEvent(kind: CuriousEvent["kind"], text: string, itemId?: string) {
  fs.mkdirSync(CURIOUS_HOME, { recursive: true });
  fs.appendFileSync(EVENTS(), JSON.stringify({ at: new Date().toISOString(), kind, text, itemId }) + "\n", "utf8");
  if (kind !== "info") console.log(`[curious] ${kind}: ${text}`);
}

export function listEvents(limit = 100): CuriousEvent[] {
  try {
    return fs
      .readFileSync(EVENTS(), "utf8")
      .split("\n")
      .filter(Boolean)
      .slice(-limit)
      .flatMap((l) => {
        try {
          return [JSON.parse(l) as CuriousEvent];
        } catch {
          return [];
        }
      })
      .reverse();
  } catch {
    return [];
  }
}

// ---------------------------------- backgrounds ----------------------------------
// Rahul's own backgrounds for the intro and ending: portrait ones go to Shorts, landscape ones to
// long videos. With the look "random" each video picks its own (curious_video.py).

export const BACKGROUNDS_DIR = () => path.join(CURIOUS_HOME, "backgrounds");
export const BACKGROUND_EXTS = [".jpg", ".jpeg", ".png", ".webp"] as const;

export function listBackgrounds(): string[] {
  const dir = BACKGROUNDS_DIR();
  if (!fs.existsSync(dir)) return [];
  return fs
    .readdirSync(dir)
    .filter((f) => (BACKGROUND_EXTS as readonly string[]).includes(path.extname(f).toLowerCase()))
    .sort();
}

export function saveBackground(fileName: string, bytes: Buffer): string {
  const ext = path.extname(fileName).toLowerCase();
  if (!(BACKGROUND_EXTS as readonly string[]).includes(ext)) throw new Error("Bad picture type");
  const base = path.basename(fileName, path.extname(fileName)).replace(/[^\w-]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 40) || "background";
  fs.mkdirSync(BACKGROUNDS_DIR(), { recursive: true });
  let name = `${base}${ext}`;
  for (let i = 2; fs.existsSync(path.join(BACKGROUNDS_DIR(), name)); i++) name = `${base}-${i}${ext}`;
  fs.writeFileSync(path.join(BACKGROUNDS_DIR(), name), bytes);
  return name;
}

/** A background's file, or null for a name that isn't one (no paths). */
export function backgroundFile(name: string): string | null {
  if (!listBackgrounds().includes(name)) return null;
  return path.join(BACKGROUNDS_DIR(), name);
}

// ------------------------------------- logo -------------------------------------

export const LOGO_EXTS = [".png", ".jpg", ".jpeg", ".webp"] as const;
export const MAX_LOGO_BYTES = 5 * 1024 * 1024;
const EDU_HOME = process.env.EDU_HOME || path.join(path.dirname(CURIOUS_HOME), "edu");

/** The channel logo: this module's own (Settings), else the Edu videos logo (same channel), else null. */
export function logoFile(): { file: string; own: boolean } | null {
  for (const ext of LOGO_EXTS) {
    const f = path.join(CURIOUS_HOME, `logo${ext}`);
    if (fs.existsSync(f)) return { file: f, own: true };
  }
  for (const ext of LOGO_EXTS) {
    const f = path.join(EDU_HOME, `logo${ext}`);
    if (fs.existsSync(f)) return { file: f, own: false };
  }
  return null;
}

export function saveLogo(name: string, data: Buffer) {
  const ext = path.extname(name).toLowerCase();
  if (!(LOGO_EXTS as readonly string[]).includes(ext)) throw new Error("Bad logo type");
  removeLogo();
  fs.mkdirSync(CURIOUS_HOME, { recursive: true });
  fs.writeFileSync(path.join(CURIOUS_HOME, `logo${ext}`), data);
}

export function removeLogo() {
  for (const ext of LOGO_EXTS) fs.rmSync(path.join(CURIOUS_HOME, `logo${ext}`), { force: true });
}
