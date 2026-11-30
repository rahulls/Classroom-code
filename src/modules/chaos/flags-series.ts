import "server-only";
import fs from "node:fs";
import path from "node:path";
import { createHash } from "node:crypto";
import { parseCsvRows, KID_VOICE_PACK } from "./csv";
import { COUNTRIES, FLAG_POOLS, TWIN_PAIRS, SERIES_ROUNDS, TYPE_POOL, levelOptions, pickSeriesRounds, twinMap, FLAG_GAME_NAME, type FlagRound, type SeriesLevel } from "./flags";
import { addFlagsLog } from "./flags-log";
import { CHAOS_ASSETS, createFlagsJob, getJob, isRunning, jobDir, listJobs, thumbPath, videoPath } from "./jobs";
import type { VideoFormat } from "./csv";
import { reschedulePublish, uploadVideoFile, youtubeConnection, type UploadState } from "./youtube";
import { canvaThumbnailForJob } from "./canva-jobs";

// The Flag Flash series (Rahul, 28 Nov 2026): 25 levels in levels.csv, each made as a Short (3 rounds)
// and a YouTube video (10 rounds), one going public every 12 hours. Rahul approves the levels CSV and
// checks the first videos; then "Auto-approve" lets the rest go without him. The first video waits for
// his kid voice recordings. The belt runs in the production server only (src/instrumentation.ts).
//
// Each video is uploaded PRIVATE with a publish time: YouTube itself makes it public at that time, so
// the laptop doesn't need to be on then. State lives in src\Chaos creators\flags\series.json.

const FLAGS = path.join(CHAOS_ASSETS, "flags");
const LEVELS_FILE = path.join(FLAGS, "levels.csv");
const STATE_FILE = path.join(FLAGS, "series.json");
const TWINS_FILE = path.join(FLAGS, "twin-pairs.csv");
const KID_DIR = path.join(CHAOS_ASSETS, "sounds", KID_VOICE_PACK, "7_flags");
const HOUR = 3600_000;
const IST = 5.5 * HOUR;

// ------------------------------ the levels ------------------------------
export function readLevels(): SeriesLevel[] {
  const rows = parseCsvRows(fs.readFileSync(LEVELS_FILE, "utf8")).filter((r) => r.some((c) => c.trim()));
  const head = rows[0]!.map((h) => h.trim().toLowerCase());
  const col = (r: string[], name: string) => (r[head.indexOf(name.toLowerCase())] ?? "").trim();
  return rows.slice(1).map((r) => {
    const codes = col(r, "Theme flag codes");
    return {
      n: Number(col(r, "Level")),
      stage: Number(col(r, "Stage")),
      stageName: col(r, "Stage name"),
      name: col(r, "Level name"),
      show: Number(col(r, "Flags shown")),
      find: Number(col(r, "To find")),
      grid: Number(col(r, "Grid")),
      flagSeconds: Number(col(r, "Seconds per flag")),
      searchSeconds: Number(col(r, "Search seconds")),
      type: col(r, "Flag type") as SeriesLevel["type"],
      theme: col(r, "Flag theme"),
      themeCodes: codes && codes !== "all" ? codes.split(/\s+/).filter((c) => c in COUNTRIES) : [],
      warmup: Number(col(r, "Warm-up level") || 0),
      title: col(r, "Title"),
    };
  });
}

/** Rahul's approved twin pairs (twin-pairs.csv, Twin = yes): the only twins the game uses (29 Nov). */
export function readTwinPairs(): [string, string][] {
  try {
    const rows = parseCsvRows(fs.readFileSync(TWINS_FILE, "utf8").replace(/^﻿/, "")).filter((r) => r.some((c) => c.trim()));
    const head = rows[0]!.map((h) => h.trim().toLowerCase());
    const at = (r: string[], name: string) => (r[head.indexOf(name)] ?? "").trim().toLowerCase();
    return rows
      .slice(1)
      .filter((r) => ["yes", "y"].includes(at(r, "twin")))
      .map((r) => [at(r, "code 1"), at(r, "code 2")] as [string, string])
      .filter(([a, b]) => a in COUNTRIES && b in COUNTRIES && a !== b);
  } catch {
    return TWIN_PAIRS;
  }
}

/** Changes when Rahul edits levels.csv (an approval is for one version of it). */
export const levelsHash = () => createHash("sha1").update(fs.readFileSync(LEVELS_FILE)).digest("hex").slice(0, 12);

/** Problems in levels.csv (empty = fine). */
export function levelProblems(levels: SeriesLevel[]): string[] {
  const p: string[] = [];
  levels.forEach((L, i) => {
    const at = `Level ${L.n || i + 1}`;
    if (L.n !== i + 1) p.push(`${at}: levels must be numbered 1, 2, 3… in order.`);
    if (!(L.stage >= 1 && L.stage <= 5)) p.push(`${at}: stage must be 1 to 5.`);
    if (!L.name) p.push(`${at}: no name.`);
    if (!(L.find >= 1 && L.find <= L.show)) p.push(`${at}: flags to find must be 1 to the flags shown.`);
    if (!(L.grid > L.find && L.grid <= 36)) p.push(`${at}: the grid must be bigger than the flags to find (and at most 36).`);
    if (!(L.flagSeconds >= 0.5 && L.flagSeconds <= 3)) p.push(`${at}: seconds per flag must be 0.5 to 3.`);
    if (!(L.searchSeconds >= 10 && L.searchSeconds <= 60)) p.push(`${at}: search seconds must be 10 to 60.`);
    if (!(L.type in TYPE_POOL)) p.push(`${at}: flag type must be famous, well-known or matching.`);
    if (L.warmup && !(L.warmup < L.n)) p.push(`${at}: the warm-up level must be an earlier level.`);
  });
  return p;
}

// Stamp continent (spec section 6): the level's own region, else one picked from the level number
const THEME_CONT: Record<number, string> = { 4: "EUROPE", 5: "ASIA", 9: "NORTH AMERICA", 12: "AFRICA", 14: "ASIA", 18: "EUROPE", 19: "SOUTH AMERICA" };
const CONTS = ["AFRICA", "ASIA", "EUROPE", "NORTH AMERICA", "SOUTH AMERICA", "AUSTRALIA"];
export const continentFor = (n: number) => THEME_CONT[n] ?? CONTS[(n * 5 + 3) % 6]!;

/** What the engine gets about a series video (job.json "series"). */
export function seriesMeta(L: SeriesLevel, levels: SeriesLevel[], ask?: string[]) {
  const next = levels.find((x) => x.n === L.n + 1);
  return { level: L.n, name: L.name, stage: L.stage, stage_name: L.stageName, theme: L.theme, continent: continentFor(L.n), next_name: next?.name ?? null, ...(ask ? { ask } : {}) };
}

/**
 * The closing question (Rahul, 28 Nov: "which two flags are these, comment here"): two flags the
 * video didn't use. Mirror Maze levels get a twin pair: makeItem sets one aside (askPairFor) before
 * the rounds are picked, so it never appears in the video.
 */
export function askPairFor(L: SeriesLevel, seed: number, pairs: [string, string][]): [string, string] | undefined {
  if (L.type !== "matching" || !pairs.length) return undefined;
  // not from the level's own theme, so its rounds keep all their themed twins
  const off = pairs.filter(([a, b]) => !L.themeCodes.includes(a) && !L.themeCodes.includes(b));
  const list = off.length ? off : pairs;
  return list[(seed >>> 0) % list.length];
}

export function pickAskFlags(L: SeriesLevel, rounds: FlagRound[], seed: number, pairs: [string, string][] = readTwinPairs()): string[] {
  const used = new Set(rounds.flatMap((r) => [...r.show, ...r.grid]));
  let a = seed >>> 0 || 1;
  const rnd = () => ((a = (a * 1664525 + 1013904223) >>> 0) / 4294967296);
  const shuffled = <T,>(xs: T[]) => xs.map((x) => [rnd(), x] as const).sort((p, q) => p[0] - q[0]).map((p) => p[1]);
  if (L.type === "matching") {
    // a twin pair the video never used; else one never shown to remember (at most a decoy in a grid)
    const shown = new Set(rounds.flatMap((r) => r.show));
    const order = shuffled(pairs);
    const pick = order.find(([a, b]) => !used.has(a) && !used.has(b)) ?? order.find(([a, b]) => !shown.has(a) && !shown.has(b));
    if (pick) return [...pick];
  }
  const pool = FLAG_POOLS[TYPE_POOL[L.type]].filter((c) => !used.has(c));
  const rest = Object.keys(COUNTRIES).filter((c) => !used.has(c));
  return shuffled(pool.length >= 2 ? pool : rest).slice(0, 2);
}

// ------------------------------ kid voice recordings ------------------------------
const W = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(" ");
const words = (n: number): string => (n < 20 ? W[n]! : n < 100 ? ["", "", "twenty", "thirty", "forty", "fifty"][Math.floor(n / 10)]! + (n % 10 ? `-${W[n % 10]}` : "") : String(n));
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

export type Recording = { key: string; says: string; usedBy: string; group: string; have: boolean; needed: boolean };

/** Every kid line the series uses, with the file it's looked for under (7_flags/<key>_.m4a). */
export function recordingList(levels: SeriesLevel[] = readLevels()): Recording[] {
  const have = new Set<string>();
  try {
    for (const f of fs.readdirSync(KID_DIR)) have.add(path.parse(f).name.replace(/_+$/, "").toLowerCase());
  } catch {
    /* no folder yet */
  }
  const out = new Map<string, Omit<Recording, "have">>();
  const put = (key: string, says: string, usedBy: string, group: string, needed = true) => {
    const e = out.get(key);
    if (e) e.usedBy = [...new Set([...e.usedBy.split(", "), usedBy])].join(", ");
    else out.set(key, { key, says, usedBy, group, needed });
  };
  // the game lines every video uses (recorded already, 26 Nov)
  put("flags_intro", "Let's play a memory game!", "every video", "Every video");
  put("flags_rule4", "Let's see how many you can find!", "every video", "Every video");
  put("flags_remember", "Remember these flags!", "every round", "Every video");
  put("flags_ten_left", "Ten seconds left!", "every round", "Every video");
  put("flags_times_up", "Time's up!", "every round", "Every video");
  put("flags_lets_see", "Let's see how you did!", "every round", "Every video");
  // new: shared lines
  put("flags_warmup", "Warm-up round!", "round 1 of levels 2–25", "New: rounds and score");
  for (let r = 1; r <= SERIES_ROUNDS.youtube; r++) put(`flags_round${r}`, `Round ${words(r)}!`, r <= 3 ? "Shorts and YouTube" : "YouTube", "New: rounds and score");
  put("flags_twins", "Twin alert! These two flags look almost the same. Here's how to tell them apart!", "levels 21–25 (look-alikes)", "New: rounds and score");
  // level complete + the ending (Rahul, 28 Nov: more text, a bit informal)
  put("flags_cleared", "Woohoo! Level complete!", "every video's score screen", "New: level complete and ending");
  put("flags_score", "How many did you spot? Tell me in the comments, and be honest!", "every video's score screen", "New: level complete and ending");
  put("flags_next", "Ready for the next level? It's even trickier!", "levels 1–24", "New: level complete and ending");
  put("flags_ask", "Which two flags are these? Comment below!", "every video's ending question", "New: level complete and ending");
  put("flags_subscribe", "Hit subscribe so you never miss a level!", "every video's last screen", "New: level complete and ending");
  // the stage intros (played only once recorded)
  const STAGE_INTRO: Record<number, string> = {
    1: "Welcome to Stage One, Take-off! Buckle up, we're flying around the world!",
    2: "Stage Two, Jet Stream! Hold on tight, the flags are zooming by!",
    3: "Stage Three, Open Seas! Grab your compass, we're sailing to new countries!",
    4: "Stage Four, Turbo City! Lights on, brains on, it's time to go turbo!",
    5: "Stage Five, Mirror Maze! Careful, these flags love to copy each other!",
  };
  for (const st of [1, 2, 3, 4, 5]) put(`flags_stage${st}`, STAGE_INTRO[st]!, `levels ${st * 5 - 4}–${st * 5}`, "New: stage intros");
  // per level: its name, and the how-to-play lines with its numbers (YouTube says them; a Short shows them)
  for (const L of levels) {
    put(`flags_level${L.n}`, `This is level ${words(L.n)}, and it's called ${L.name}!`, `level ${L.n}`, "New: level names");
    const N = L.show, K = L.find, G = L.grid, SS = L.searchSeconds;
    const r1 = N === 10 && L.flagSeconds <= 1 ? "flags_rule1" : `flags_rule1_n${N}`;
    put(r1, r1 === "flags_rule1" ? "Ten flags will flash on your screen, really fast." : `${cap(words(N))} flags will flash on your screen!`, `level ${L.n}`, "New: how to play (numbers)");
    const r2 = K === N ? `flags_rule2_all${K}g${G}` : K === 5 && G === 30 ? "flags_rule2" : `flags_rule2_k${K}g${G}`;
    const find = K === N && K === 2 ? "Then find both of them" : K === N ? `Then find all ${words(K)} of them` : K === 1 ? "Then find one of them" : `Then find ${words(K)} of them`;
    put(r2, `${find}, hidden in a grid of ${words(G)} flags.`, `level ${L.n}`, "New: how to play (numbers)");
    put(SS === 30 ? "flags_rule3" : `flags_rule3_s${SS}`, `You have only ${words(SS)} seconds.`, `level ${L.n}`, "New: how to play (numbers)");
    // a Short says the whole rule in one line (Rahul, 28 Nov)
    const sfind = K === N && K === 2 ? "find both of them" : K === N ? `find all ${words(K)} of them` : K === 1 ? "find one of them" : `find ${words(K)} of them`;
    put(`flags_short_n${N}k${K}s${SS}`, `Remember ${words(N)} flags, then ${sfind} in ${words(SS)} seconds!`, `level ${L.n} (Short)`, "New: Shorts how to play");
    put(K === 5 ? "flags_find" : `flags_find_k${K}`, K === 1 ? "Now find the flag you saw! Your time starts now!" : `Now find the ${words(K)} flags you saw! Your time starts now!`, `level ${L.n}`, "New: how to play (numbers)");
    if (L.warmup) {
      const Wl = levels.find((x) => x.n === L.warmup);
      if (Wl) put(Wl.find === 5 ? "flags_find" : `flags_find_k${Wl.find}`, Wl.find === 1 ? "Now find the flag you saw! Your time starts now!" : `Now find the ${words(Wl.find)} flags you saw! Your time starts now!`, `warm-up of level ${L.n}`, "New: how to play (numbers)");
    }
  }
  // the old 3-file "thirty seconds" names stay valid (flags_rule3s15 = flags_rule3_s15)
  const alias = (k: string) => [k, k.replace(/^flags_rule3_s(\d+)$/, "flags_rule3s$1")];
  return [...out.values()].map((r) => ({ ...r, have: alias(r.key).some((k) => have.has(k.toLowerCase())) }));
}

// ------------------------------ the schedule ------------------------------
/** When the last Chaos video (any kind, series or studio) finished being made, or 0. */
function lastVideoFinished(): number {
  let last = 0;
  for (const j of listJobs()) {
    if (!["done", "error", "stopped"].includes(j.status.stage)) continue;
    try {
      last = Math.max(last, fs.statSync(path.join(jobDir(j.id), "progress.json")).mtimeMs);
    } catch {
      /* never started */
    }
  }
  return last;
}

/** The earliest time the series may start making its next video (0 = now). */
export function nextMakeAt(s: SeriesState): number {
  const last = lastVideoFinished();
  return last ? last + s.makeGapMinutes * 60_000 : 0;
}
export type ItemStatus = "waiting" | "making" | "review" | "approved" | "uploading" | "scheduled" | "failed";
export type SeriesItem = {
  level: number;
  format: VideoFormat;
  status: ItemStatus;
  jobId?: string;
  publishAt?: string;
  videoId?: string;
  error?: string;
  approvedBy?: "Rahul" | "auto";
  updatedAt?: string;
};
export type SeriesState = {
  levelsApprovedAt?: string;
  levelsHash?: string;
  /** Started = the belt makes and uploads. firstSlot = when level 1's pair goes public: unset until
   *  Rahul has approved both level-1 videos, then about 10 minutes later ("zero hour", 29 Nov). */
  startedAt?: string;
  firstSlot?: string;
  slotHours: number;
  /** "HH:MM" India time: one level (its Short + YouTube video) goes public every night at this time,
   *  instead of every slotHours (Rahul, 30 Nov: 8 pm). Already-uploaded videos are moved to match. */
  dailyAtIst?: string;
  /** Why moving uploaded videos to their new time last failed (e.g. YouTube needs reconnecting) */
  rescheduleProblem?: { at: string; text: string };
  autoApprove: boolean;
  paused: boolean;
  /** Videos made ahead of the next upload */
  makeAhead: number;
  /** Break between two videos being made: never back to back (Rahul, 29 Nov) */
  makeGapMinutes: number;
  canvaThumbnails: boolean;
  items: SeriesItem[];
  log: { at: string; text: string }[];
};

const fresh = (): SeriesState => ({ slotHours: 24, dailyAtIst: "20:00", autoApprove: false, paused: false, makeAhead: 4, makeGapMinutes: 60, canvaThumbnails: true, items: [], log: [] });

export function readSeries(): SeriesState {
  try {
    return { ...fresh(), ...(JSON.parse(fs.readFileSync(STATE_FILE, "utf8")) as Partial<SeriesState>) };
  } catch {
    return fresh();
  }
}

function writeSeries(s: SeriesState) {
  s.log = s.log.slice(-200);
  fs.writeFileSync(STATE_FILE + ".tmp", JSON.stringify(s, null, 1) + "\n", "utf8");
  fs.renameSync(STATE_FILE + ".tmp", STATE_FILE);
}

function logIt(s: SeriesState, text: string) {
  s.log.push({ at: new Date().toISOString(), text });
  console.log("[flag series]", text);
}

/** Level by level: the Short, then the YouTube video. */
const itemsFor = (levels: SeriesLevel[]): SeriesItem[] => levels.flatMap((L) => (["shorts", "youtube"] as const).map((format) => ({ level: L.n, format, status: "waiting" as const })));

export function approveLevels() {
  const levels = readLevels();
  const p = levelProblems(levels);
  if (p.length) throw new Error(p.join(" "));
  const s = readSeries();
  s.levelsApprovedAt = new Date().toISOString();
  s.levelsHash = levelsHash();
  if (!s.items.length || !s.startedAt) s.items = itemsFor(levels);
  logIt(s, "Levels CSV approved.");
  writeSeries(s);
}

/** Next 9 am / 9 pm India time at least 2 hours from now (the default first slot). */
export function defaultFirstSlot(now = Date.now()) {
  const day = Math.floor((now + IST) / (24 * HOUR)) * 24 * HOUR - IST;
  for (let k = 0; k < 6; k++) {
    const t = day + 9 * HOUR + k * 12 * HOUR;
    if (t >= now + 2 * HOUR) return new Date(t).toISOString();
  }
  return new Date(now + 12 * HOUR).toISOString();
}

/** Starts the belt. With no firstSlot (the default since 29 Nov) level 1's Short + YouTube video go
 *  public as soon as Rahul has approved both of them; every next level follows slotHours later. */
export function startSeries(firstSlot?: string) {
  const s = readSeries();
  if (!s.levelsApprovedAt || s.levelsHash !== levelsHash()) throw new Error("Approve the levels CSV first (it changed since it was approved).");
  s.startedAt = new Date().toISOString();
  s.firstSlot = undefined;
  if (firstSlot) {
    const t = Date.parse(firstSlot);
    if (!(t > Date.now() + 30 * 60_000)) throw new Error("Pick a first publishing time at least 30 minutes from now.");
    s.firstSlot = new Date(t).toISOString();
  }
  s.paused = false;
  if (!s.items.length) s.items = itemsFor(readLevels());
  logIt(s, s.firstSlot ? `Series started: level 1 goes public ${fmtIst(Date.parse(s.firstSlot))}.` : "Series started: level 1 (Short + YouTube) goes public as soon as you approve both.");
  writeSeries(s);
}

export function setSeriesFlags(patch: Partial<Pick<SeriesState, "autoApprove" | "paused" | "canvaThumbnails">>) {
  const s = readSeries();
  Object.assign(s, patch);
  if (patch.autoApprove) {
    for (const it of s.items) if (it.status === "review") Object.assign(it, { status: "approved", approvedBy: "auto", updatedAt: new Date().toISOString() });
    logIt(s, "Auto-approve turned on: new videos go straight to YouTube.");
  }
  if (patch.autoApprove === false) logIt(s, "Auto-approve turned off: each video waits for you.");
  if (patch.paused !== undefined) logIt(s, patch.paused ? "Series paused." : "Series resumed.");
  writeSeries(s);
}

export function reviewItem(level: number, format: VideoFormat, ok: boolean) {
  const s = readSeries();
  const it = s.items.find((x) => x.level === level && x.format === format);
  if (!it || it.status !== "review") throw new Error("That video isn't waiting for review.");
  if (ok) Object.assign(it, { status: "approved", approvedBy: "Rahul", updatedAt: new Date().toISOString() });
  else Object.assign(it, { status: "waiting", jobId: undefined, updatedAt: new Date().toISOString() }); // made again with new flags
  logIt(s, `Level ${level} ${format === "youtube" ? "YouTube video" : "Short"} ${ok ? "approved" : "sent back to be made again"}.`);
  writeSeries(s);
}

export function retryItem(level: number, format: VideoFormat) {
  const s = readSeries();
  const it = s.items.find((x) => x.level === level && x.format === format);
  if (!it || it.status !== "failed") throw new Error("That video hasn't failed.");
  Object.assign(it, { status: it.jobId && getJob(it.jobId)?.status.stage === "done" ? (s.autoApprove ? "approved" : "review") : "waiting", error: undefined, updatedAt: new Date().toISOString() });
  writeSeries(s);
}

const fmtIst = (t: number) => new Date(t).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", dateStyle: "medium", timeStyle: "short" });

/** Slot number of item i: a level's Short and YouTube video share one slot (Rahul, 29 Nov). */
const slotNo = (s: SeriesState, i: number) => [...new Set(s.items.map((x) => x.level))].indexOf(s.items[i]!.level);

/** The publish time for item i: the same time as its pair if that one is already up; else its level's
 *  slot (firstSlot + n x slotHours), never sooner than slotHours after the previous level and never in
 *  the past (a late video goes out about 10 minutes after it's uploaded rather than a whole slot later). */
function slotFor(s: SeriesState, i: number, now: number) {
  const it = s.items[i]!;
  const mate = s.items.find((x) => x !== it && x.level === it.level && x.publishAt);
  if (mate) return Math.max(Date.parse(mate.publishAt!), now + 5 * 60_000);
  if (s.dailyAtIst) {
    const prevD = s.items.slice(0, i).reverse().find((x) => x.publishAt && x.level !== it.level);
    // level 1 keeps its zero hour; every next level: the first night after the one before it
    return prevD ? nextDaily(s.dailyAtIst, Math.max(Date.parse(prevD.publishAt!) + HOUR, now + 10 * 60_000)) : Math.max(Date.parse(s.firstSlot!), now + 10 * 60_000);
  }
  let t = Date.parse(s.firstSlot!) + slotNo(s, i) * s.slotHours * HOUR;
  const prev = s.items.slice(0, i).reverse().find((x) => x.publishAt && x.level !== it.level);
  if (prev) t = Math.max(t, Date.parse(prev.publishAt!) + s.slotHours * HOUR);
  return Math.max(t, now + 10 * 60_000);
}

/** The first dailyAt ("HH:MM" India time) at or after t. */
function nextDaily(dailyAt: string, t: number) {
  const [h, m] = dailyAt.split(":").map(Number);
  const day = Math.floor((t + IST) / (24 * HOUR)) * 24 * HOUR - IST; // midnight India time
  let at = day + (h! * 60 + (m ?? 0)) * 60_000;
  while (at < t) at += 24 * HOUR;
  return at;
}

/** Nightly mode: when each level should go public. A level whose video is public (or about to be) keeps
 *  its time; every later level gets the first night after the level before it. index -> time. */
export function plannedTimes(s: SeriesState, now: number): Map<number, number> {
  const out = new Map<number, number>();
  const byLevel = new Map<number, number>();
  let prev = 0;
  s.items.forEach((it, i) => {
    let t = byLevel.get(it.level);
    if (t === undefined) {
      const fixed = s.items.filter((x) => x.level === it.level && x.publishAt && Date.parse(x.publishAt) <= now + 15 * 60_000);
      if (fixed.length) t = Math.min(...fixed.map((x) => Date.parse(x.publishAt!)));
      else if (!prev) t = s.firstSlot ? Date.parse(s.firstSlot) : NaN;
      else t = nextDaily(s.dailyAtIst!, Math.max(prev + HOUR, now + 15 * 60_000));
      byLevel.set(it.level, t);
      if (!Number.isNaN(t)) prev = t;
    }
    if (!Number.isNaN(t)) out.set(i, t);
  });
  return out;
}

const ampm = (hhmm: string) => {
  const [h, m] = hhmm.split(":").map(Number);
  return `${((h! + 11) % 12) + 1}${m ? `:${String(m).padStart(2, "0")}` : ""} ${h! < 12 ? "am" : "pm"}`;
};

/** "every night at 8 pm (India time)" / "every 20 hours", for the descriptions and the page. */
export const howOften = (s: Pick<SeriesState, "dailyAtIst" | "slotHours">) => (s.dailyAtIst ? `every night at ${ampm(s.dailyAtIst)} (India time)` : everyText(s.slotHours));

/** The "📅 HOW OFTEN" sentence of a full video's description (the line it is in also says how to climb). */
const oftenSentence = (often: string, fullRounds: number) => `A new Flag Flash level ${often}, as a quick Short and a full ${fullRounds}-round video.`;
const OFTEN_RE = /^A new Flag Flash (?:video|level) .*?(?= Start at level 1)/m;

/**
 * Nightly mode: moves uploaded, still-private videos to their planned night (Rahul, 30 Nov: "the ones
 * which are uploaded also") and brings their "how often" line up to date. A few per tick; reads and
 * writes the state fresh around every YouTube call so nothing else's change is lost.
 */
async function rescheduleUploaded() {
  let s = readSeries();
  if (!s.dailyAtIst || !s.firstSlot || !youtubeConnection().connected || s.items.some((x) => x.status === "uploading")) return;
  const p = s.rescheduleProblem;
  const conn = youtubeConnection();
  // after a failure wait 30 minutes, or until YouTube is connected again
  if (p && Date.now() - Date.parse(p.at) < 30 * 60_000 && !(conn.connectedAt && conn.connectedAt > p.at)) return;
  const now = Date.now();
  const plan = plannedTimes(s, now);
  const often = howOften(s);
  let moved = 0;
  for (let i = 0; i < s.items.length && moved < 6; i++) {
    const it = s.items[i]!;
    const at = plan.get(i);
    if (it.status !== "scheduled" || !it.videoId || !it.publishAt || at === undefined || Date.parse(it.publishAt) <= now + 15 * 60_000) continue;
    const metaFile = it.jobId ? path.join(jobDir(it.jobId), "youtube-meta.json") : "";
    let meta: { description: string } | null = null;
    try {
      meta = metaFile ? (JSON.parse(fs.readFileSync(metaFile, "utf8")) as { description: string }) : null;
    } catch {
      /* no meta: only the time is moved */
    }
    const newDesc = meta && it.format === "youtube" ? meta.description.replace(OFTEN_RE, oftenSentence(often, SERIES_ROUNDS.youtube)) : undefined;
    const descChanged = newDesc !== undefined && newDesc !== meta!.description;
    if (Math.abs(Date.parse(it.publishAt) - at) < 60_000 && !descChanged) continue;
    try {
      const r = await reschedulePublish(it.videoId, new Date(at).toISOString(), descChanged ? newDesc : undefined);
      s = readSeries();
      const it2 = s.items.find((x) => x.level === it.level && x.format === it.format)!;
      if (r === "public") {
        it2.publishAt = new Date(Math.min(now, Date.parse(it2.publishAt!))).toISOString(); // went public some other way: keep it
        logIt(s, `Level ${it.level} ${it.format === "youtube" ? "YouTube video" : "Short"} is already public, so its time stays.`);
      } else {
        const was = it2.publishAt!;
        Object.assign(it2, { publishAt: new Date(at).toISOString(), updatedAt: new Date().toISOString() });
        if (descChanged) fs.writeFileSync(metaFile, JSON.stringify({ ...meta, description: newDesc }, null, 1), "utf8");
        logIt(s, `Level ${it.level} ${it.format === "youtube" ? "YouTube video" : "Short"} moved: public ${fmtIst(at)} (was ${fmtIst(Date.parse(was))}).`);
      }
      s.rescheduleProblem = undefined;
      writeSeries(s);
      moved++;
    } catch (e) {
      s = readSeries();
      const text = e instanceof Error ? e.message : String(e);
      if (s.rescheduleProblem?.text !== text) logIt(s, `Couldn't move uploaded videos to their new time: ${text}`);
      s.rescheduleProblem = { at: new Date().toISOString(), text };
      writeSeries(s);
      return;
    }
  }
}

const range = (a: number, b: number, unit = "") => (a === b ? `${a}${unit}` : `${a}–${b}${unit}`);

/** One line per stage, worked out from levels.csv, so it stays true when Rahul edits the levels. */
export function stageLines(levels: SeriesLevel[]): string[] {
  const kinds: Record<SeriesLevel["type"], string> = { famous: "famous flags", "well-known": "well-known flags", matching: "look-alike twin flags" };
  return [...new Set(levels.map((l) => l.stage))].sort((a, b) => a - b).map((st) => {
    const ls = levels.filter((l) => l.stage === st);
    const mn = (f: (l: SeriesLevel) => number) => Math.min(...ls.map(f));
    const mx = (f: (l: SeriesLevel) => number) => Math.max(...ls.map(f));
    const types = [...new Set(ls.map((l) => kinds[l.type]))].join(" and ");
    const secs = range(mn((l) => l.flagSeconds), mx((l) => l.flagSeconds));
    const themes = ls.map((l) => l.theme).filter((t) => !/\(.*final\)|^mix of/i.test(t)).slice(0, 3);
    const parts = [
      `${types.charAt(0).toUpperCase() + types.slice(1)}${themes.length ? ` (${themes.join(" · ")})` : ""}`,
      `remember ${range(mn((l) => l.show), mx((l) => l.show))} flags and find ${range(mn((l) => l.find), mx((l) => l.find))}`,
      `${secs} second${secs === "1" ? "" : "s"} each`,
      `grids of up to ${mx((l) => l.grid)}`,
      `${range(mn((l) => l.searchSeconds), mx((l) => l.searchSeconds))} seconds to search`,
    ];
    return `${st}. ${ls[0]!.stageName} (levels ${range(ls[0]!.n, ls[ls.length - 1]!.n)}): ${parts.join(", ")}.`;
  });
}

/** "every 20 hours", "every day", ... */
const everyText = (h: number) => (h === 24 ? "every day" : h % 24 === 0 ? `every ${h / 24} days` : `every ${h} hours`);

/** YouTube lines for a series video (description elaborated on 29 Nov at Rahul's request). */
export function seriesYoutube(L: SeriesLevel, format: VideoFormat, rounds: number, levels: SeriesLevel[] = [L], often = "every night at 8 pm (India time)") {
  const shorts = format !== "youtube";
  const total = L.find * (rounds - (L.warmup ? 1 : 0));
  const each = L.flagSeconds === 1 ? "one second each" : `${L.flagSeconds} seconds each`;
  const ask = L.find === 1 ? "the flag" : L.find === L.show ? (L.find === 2 ? "both flags" : `all ${L.find} flags`) : `${L.find} of ${L.show} flags`;
  const find = L.find === L.show ? (L.find === 2 ? "both of them" : "all of them") : L.find === 1 ? "one of them" : `${L.find} of them`;
  const title = `${FLAG_GAME_NAME} Level ${L.n}: ${L.name} | Can you find ${ask} in ${L.searchSeconds} seconds?${shorts ? " #shorts" : ""}`.slice(0, 100);
  const last = Math.max(...levels.map((l) => l.n));
  const fullRounds = SERIES_ROUNDS.youtube;
  const description = [
    `🚩⚡ ${FLAG_GAME_NAME.toUpperCase()} · LEVEL ${L.n}: ${L.name.toUpperCase()} (Stage ${L.stage}: ${L.stageName})`,
    "",
    `${L.show} flags flash on your screen, ${each}. Then find ${find} in a grid of ${L.grid} flags, in just ${L.searchSeconds} seconds! ⏱️`,
    `Theme: ${L.theme}.`,
    `🏁 ${rounds} rounds${L.warmup ? ", starting with a warm-up" : ""}. Every flag in the grid has a number: shout it out when you spot one!`,
    "",
    `👇 Comment your score${total > 0 ? ` out of ${total}` : ""}! Then challenge your friends to beat it.`,
    "🤔 And the two flags at the very end: which countries are they? Answer in the comments!",
    // Shorts stay short; the full YouTube video carries the long story (Rahul, 29 Nov)
    ...(shorts
      ? ["", `🔔 Subscribe to Chaos Creators and climb all ${last} levels of ${FLAG_GAME_NAME}! Every level also has a full ${fullRounds}-round video on the channel.`]
      : [
    "",
    "🧠 HOW FLAG FLASH WORKS",
    "Flag Flash is a flag memory game that grows one small step at a time. A few flags flash on screen, they disappear, and then you hunt for them in a bigger grid before the timer runs out.",
    `It starts with just two famous flags and slowly builds up to ${Math.max(...levels.map((l) => l.show))} flags at ${Math.min(...levels.map((l) => l.flagSeconds)) === 1 ? "one second" : `${Math.min(...levels.map((l) => l.flagSeconds))} seconds`} each, hidden in a grid of ${Math.max(...levels.map((l) => l.grid))}. Every level has a theme (stars, stripes, crescent moons, Africa, island nations and more), so flags that look alike are learned side by side. Harder levels open with an easy warm-up round to get your eyes ready.`,
    "",
    "📚 WHY YOU LEARN FLAGS FAST",
    "• You recall, not just read: each flag vanishes and you have to bring it back from memory. Recalling is one of the strongest ways to make something stick.",
    "• Quick rounds, many tries: every round takes about a minute, so one video gives you lots of practice.",
    "• Instant answers: after every search the hidden flags pop up with their number and country name, so you check yourself straight away.",
    "• Twins explained: in the last stage, look-alike flags are shown together with the one detail that tells them apart.",
    "",
    "💪 WHAT IT TRAINS",
    "• Short-term (working) memory: holding several pictures in your mind at once",
    "• Focus and attention to detail: colours, stripes, stars and emblems",
    "• Visual scanning: finding a target fast in a busy grid",
    "• Staying calm and thinking clearly against a timer",
    "Like any brain game, the more often you play, the faster you get. Try a level again tomorrow and beat your own score!",
    "",
    `🗺️ THE ${new Set(levels.map((l) => l.stage)).size} STAGES OF FLAG FLASH (${last} levels)`,
    ...stageLines(levels),
    "Every stage ends with a final level that mixes all its flags.",
    "",
    "📅 HOW OFTEN",
    `${oftenSentence(often, fullRounds)} Start at level 1 and climb all ${last} levels to become a Flag Flash Legend!`,
    "",
    "🔔 Subscribe to Chaos Creators so you never miss a level.",
        ]),
    "",
    `#flagquiz #memorygame #flagflash #geography #braingames${shorts ? " #shorts" : ""}`,
  ].join("\n");
  const tags = ["flag flash", "flag memory challenge", "flag quiz", "guess the flag", "memory game", "flags of the world", "geography quiz", "brain games", `flag flash level ${L.n}`, "chaos creators"];
  return { title, description, tags };
}

/** About how long a Short runs (fitted to the engine's timeline: intro, rounds, score + question). */
export function shortSeconds(L: SeriesLevel, warm: SeriesLevel | null, rounds: number) {
  const round = (x: SeriesLevel) => 15 + x.show * x.flagSeconds + x.searchSeconds + 1.5 * x.find;
  return 39 + (warm ? round(warm) + (rounds - 1) * round(L) : rounds * round(L));
}

function makeItem(it: SeriesItem, levels: SeriesLevel[], often: string) {
  const L = levels.find((x) => x.n === it.level)!;
  const warm = L.warmup ? levels.find((x) => x.n === L.warmup) ?? null : null;
  let n: number = SERIES_ROUNDS[it.format === "youtube" ? "youtube" : "shorts"];
  // A Short must stay under YouTube's 3 minutes: the slow levels get one round less
  if (it.format !== "youtube") while (n > 1 && shortSeconds(L, warm, n) > 172) n--;
  const seed = Math.floor(Math.random() * 1e9);
  const pairs = readTwinPairs();
  const kept = askPairFor(L, seed, pairs);
  const rounds = pickSeriesRounds(L, warm, n, seed, twinMap(pairs), kept && new Set(kept));
  const ask = kept ? [...kept] : pickAskFlags(L, rounds, seed, pairs);
  const yt = seriesYoutube(L, it.format, n, levels, often);
  const job = createFlagsJob({
    title: `Flag Flash Level ${L.n}: ${L.name}`,
    format: it.format,
    level: TYPE_POOL[L.type],
    options: levelOptions(L),
    rounds,
    userId: "flag-series",
    settings: { voice: "af_heart", quiz_badge: "FLAG FLASH", voice_pack: KID_VOICE_PACK },
    youtube: { ...yt, category: "24" },
    series: seriesMeta(L, levels, ask),
    lookalikes: pairs,
  });
  addFlagsLog({ jobId: job.id, title: job.title, level: TYPE_POOL[L.type], format: job.format, createdAt: job.createdAt, rounds });
  return job;
}

const g = globalThis as unknown as { flagSeriesTimer?: ReturnType<typeof setInterval>; flagSeriesTicking?: boolean };

async function tick() {
  const s0 = readSeries();
  if (!s0.startedAt || s0.paused) return;
  if (s0.levelsHash !== levelsHash()) {
    if (!s0.log.at(-1)?.text.startsWith("levels.csv changed")) {
      logIt(s0, "levels.csv changed since it was approved: the series waits until you approve it again.");
      writeSeries(s0);
    }
    return;
  }
  // 0. nightly mode: move already-uploaded videos to their night (reads and writes its own state)
  await rescheduleUploaded();
  const s = readSeries();
  const levels = readLevels();
  const now = Date.now();
  let changed = false;
  // 1. videos being made: finished → review (or approved), failed → failed
  for (const it of s.items.filter((x) => x.status === "making")) {
    const job = it.jobId ? getJob(it.jobId) : null;
    if (!job) Object.assign(it, { status: "waiting", jobId: undefined });
    else if (job.status.stage === "done") {
      Object.assign(it, s.autoApprove ? { status: "approved", approvedBy: "auto" } : { status: "review" });
      logIt(s, `Level ${it.level} ${it.format === "youtube" ? "YouTube video" : "Short"} made${s.autoApprove ? " (auto-approved)" : ": waiting for your review"}.`);
    } else if (job.status.stage === "error" || job.status.stage === "stopped") {
      Object.assign(it, { status: "failed", error: job.status.message || "The video couldn't be made." });
      logIt(s, `Level ${it.level} ${it.format}: making failed (${it.error}).`);
    } else continue;
    it.updatedAt = new Date().toISOString();
    changed = true;
  }
  // 2. make the next one: one at a time, only while nothing else is being made, at most makeAhead ahead,
  //    and never back to back: at least makeGapMinutes after the last video finished (29 Nov)
  const firstOpen = s.items.findIndex((x) => x.status !== "scheduled");
  const ahead = s.items.filter((x) => ["review", "approved", "uploading", "making"].includes(x.status)).length;
  const next = s.items.findIndex((x) => x.status === "waiting");
  if (next >= 0 && ahead < s.makeAhead && next < firstOpen + s.makeAhead + 1 && !listJobs().some(isRunning) && now >= nextMakeAt(s)) {
    const it = s.items[next]!;
    try {
      const job = makeItem(it, levels, howOften(s));
      Object.assign(it, { status: "making", jobId: job.id, error: undefined, updatedAt: new Date().toISOString() });
      logIt(s, `Making level ${it.level} ${it.format === "youtube" ? "YouTube video (10 rounds)" : "Short (3 rounds)"}.`);
      if (it.format === "youtube" && s.canvaThumbnails) void canvaThumbnailForJob(job.id);
    } catch (e) {
      Object.assign(it, { status: "failed", error: e instanceof Error ? e.message : String(e) });
    }
    changed = true;
  }
  // 3a. zero hour: once both level-1 videos are approved, level 1 goes public ~10 minutes later
  //     (YouTube needs a publish time in the future when the upload starts)
  if (!s.firstSlot && s.items.length) {
    const first = s.items.filter((x) => x.level === s.items[0]!.level);
    if (first.every((x) => x.status === "approved")) {
      s.firstSlot = new Date(now + 10 * 60_000).toISOString();
      logIt(s, `Level ${first[0]!.level} approved: its Short and YouTube video go public ${fmtIst(Date.parse(s.firstSlot))}, then one level ${howOften(s)}.`);
      changed = true;
    }
  }
  // 3. upload approved videos in order (private, with their publish time), one at a time
  if (s.firstSlot && !s.items.some((x) => x.status === "uploading") && youtubeConnection().connected) {
    const i = s.items.findIndex((x) => x.status === "approved");
    // never let a later video go up before an earlier one
    if (i >= 0 && s.items.slice(0, i).every((x) => x.status === "scheduled")) {
      const it = s.items[i]!;
      const job = getJob(it.jobId!);
      if (job && fs.existsSync(videoPath(job.id))) {
        const publishAt = slotFor(s, i, now);
        Object.assign(it, { status: "uploading", publishAt: new Date(publishAt).toISOString(), updatedAt: new Date().toISOString() });
        writeSeries(s);
        const meta = JSON.parse(fs.readFileSync(path.join(jobDir(job.id), "youtube-meta.json"), "utf8")) as { title: string; description: string; tags: string[] };
        const save = (u: UploadState) => fs.writeFileSync(path.join(jobDir(job.id), "youtube.json"), JSON.stringify(u), "utf8");
        const res = await uploadVideoFile(videoPath(job.id), it.format === "youtube" ? thumbPath(job.id) : null,
          { title: meta.title, description: meta.description, tags: meta.tags, privacy: "private", madeForKids: false, useThumbnail: it.format === "youtube", categoryId: "24", publishAt: new Date(publishAt).toISOString() }, save);
        const s2 = readSeries();
        const it2 = s2.items.find((x) => x.level === it.level && x.format === it.format)!;
        if (res.state === "done") {
          Object.assign(it2, { status: "scheduled", videoId: res.videoId, publishAt: new Date(publishAt).toISOString(), updatedAt: new Date().toISOString() });
          logIt(s2, `Level ${it.level} ${it.format === "youtube" ? "YouTube video" : "Short"} uploaded; public ${fmtIst(publishAt)}.`);
        } else {
          Object.assign(it2, { status: "failed", error: res.error, publishAt: undefined, updatedAt: new Date().toISOString() });
          logIt(s2, `Level ${it.level} ${it.format}: upload failed (${res.error}).`);
        }
        writeSeries(s2);
        return;
      }
    }
  }
  if (changed) writeSeries(s);
}

// a restart mid-upload: put the video back to "approved" so it goes again
function recover() {
  const s = readSeries();
  let changed = false;
  for (const it of s.items) if (it.status === "uploading") Object.assign(it, { status: "approved", publishAt: undefined }), (changed = true);
  if (changed) writeSeries(s);
}

const LOCK = path.join(FLAGS, "series.lock");

function holdLock() {
  try {
    const l = JSON.parse(fs.readFileSync(LOCK, "utf8")) as { pid: number; beat: number };
    if (l.pid !== process.pid && Date.now() - l.beat < 3 * 60_000) {
      try {
        process.kill(l.pid, 0);
        return false;
      } catch {
        /* gone */
      }
    }
  } catch {
    /* no lock */
  }
  fs.writeFileSync(LOCK, JSON.stringify({ pid: process.pid, beat: Date.now() }), "utf8");
  return true;
}

export function startFlagSeries(everyMs = 60_000) {
  if (g.flagSeriesTimer) return;
  recover();
  const run = async () => {
    if (g.flagSeriesTicking || !holdLock()) return;
    g.flagSeriesTicking = true;
    try {
      await tick();
    } catch (e) {
      console.error("[flag series]", e);
    } finally {
      g.flagSeriesTicking = false;
    }
  };
  setTimeout(run, 30_000);
  g.flagSeriesTimer = setInterval(run, everyMs);
}

/** The whole picture for the Flags tab's Series panel. */
export function seriesView() {
  const s = readSeries();
  let levels: SeriesLevel[] = [];
  let problems: string[] = [];
  try {
    levels = readLevels();
    problems = levelProblems(levels);
  } catch (e) {
    problems = [`levels.csv can't be read: ${e instanceof Error ? e.message : String(e)}`];
  }
  const recs = levels.length ? recordingList(levels) : [];
  const hash = fs.existsSync(LEVELS_FILE) ? levelsHash() : "";
  const plan = s.dailyAtIst ? plannedTimes(s, Date.now()) : null;
  const items = (s.items.length ? s.items : itemsFor(levels)).map((it, i) => {
    const job = it.jobId ? getJob(it.jobId) : null;
    return {
      ...it,
      index: i,
      slot: !s.firstSlot || !s.items.length ? null : plan ? plan.get(i) ?? null : Date.parse(s.firstSlot) + slotNo(s, i) * s.slotHours * HOUR,
      jobStage: job?.status.stage ?? null,
      jobMessage: job?.status.message ?? null,
      duration: job?.status.result?.duration ?? null,
    };
  });
  return {
    state: { ...s, items: undefined },
    levels,
    problems,
    levelsApproved: !!s.levelsApprovedAt && s.levelsHash === hash,
    recordings: recs,
    missingRecordings: recs.filter((r) => !r.have).length,
    items,
    connected: youtubeConnection().connected,
    defaultFirstSlot: defaultFirstSlot(),
    nextMakeAt: nextMakeAt(s),
    howOften: howOften(s),
  };
}
