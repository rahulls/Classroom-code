import "server-only";
import fs from "node:fs";
import path from "node:path";
import { CHAOS_ASSETS, createGameJob, getJob, isRunning, jobDir, listJobs, thumbPath, videoPath } from "./jobs";
import { uploadVideoFile, youtubeConnection, type UploadState } from "./youtube";
import { GAME_NAMES, GAME_ORDER, HOUR, joinRound, makeDue, planSchedule, type Game } from "./games-plan";

// The game videos queue (Rahul, 7-8 Dec 2026, ideas.md "Chosen: first batch"). Rahul approves a game's whole
// series once (games/<game>/series.json, made by engine/games_content.py); then this belt runs on its own:
//   - one video is made every 2 hours, going round robin over the games with approved videos left, while
//     fewer than 3 of that game's videos wait for upload;
//   - each game uploads one video every 36 hours: PRIVATE with a publish time, so YouTube makes it public
//     itself and the laptop can be off then. Each game alternates between a morning and an evening time.
// Runs in the production server only (src/instrumentation.ts). State: src\Chaos creators\games\queue.json.

const GAMES_DIR = path.join(CHAOS_ASSETS, "games");
const STATE_FILE = path.join(GAMES_DIR, "queue.json");
const LOCK = path.join(GAMES_DIR, "queue.lock");

/** One video of a series. Every game has the common fields; its game data differs: maths games have rounds,
 *  Memory Chain a chain, Guess the Country its countries (+ photo credits). All of it goes to the engine. */
export type SeriesVideo = {
  video: number;
  title: string;
  levels?: string;
  level?: number;
  rage: boolean;
  thumbnail: string;
  sub_style: number;
  hook: { text: string; voice: string };
  ending: string;
  small: Record<string, { text: string; question?: string }>;
  rounds?: { level: number; target?: number; picture?: string; group?: string; change?: { mask?: string } }[];
  chain?: { steps: unknown[] };
  countries?: { code: string; name: string; photo?: string }[];
  credits?: Record<string, { file: string; license: string; artist: string; page: string }>;
};

/** How many rounds a video has (maths rounds, chain steps or countries). */
const roundCount = (v: SeriesVideo) => v.rounds?.length ?? v.chain?.steps.length ?? v.countries?.length ?? 0;

export type GameItemStatus = "waiting" | "making" | "ready" | "uploading" | "scheduled" | "failed";
export type GameItem = {
  game: Game;
  video: number;
  status: GameItemStatus;
  jobId?: string;
  /** when it goes public: the plan's time, or Rahul's own ("pinned"); fixed once it is on YouTube */
  publishAt?: string;
  pinned?: boolean;
  videoId?: string;
  error?: string;
  /** times its making was cut off by an app/PC restart and started again on its own */
  restarts?: number;
  updatedAt?: string;
};

/** Making cut off by a restart (not a fault in the video): it is made again on its own, this many times at most. */
const AUTO_RESTARTS = 3;
const cutOff = (error: string | undefined) => !!error && /stopped unexpectedly/i.test(error);
export type GamesState = {
  approved: Partial<Record<Game, { at: string; videos: number[] }>>;
  items: GameItem[];
  lastMadeAt?: string;
  lastGame?: Game;
  makeEveryHours: number;
  /** kept for older state files; the plan uses publishGapHours */
  uploadEveryHours: number;
  /** hours between two videos going public on the channel (12 = 2 a day) */
  publishGapHours: number;
  /** the day's first publish hour, India time */
  firstPublishHour: number;
  /** a game's videos made but not yet uploaded: at most this many */
  makeAhead: number;
  /** a game approved after others had started: the round its video 1 takes its turn in (games-plan.ts) */
  joinRank?: Partial<Record<Game, number>>;
  paused: boolean;
  log: { at: string; text: string }[];
};

// Rahul, 8 Dec: one video made every 4 hours; 2 videos public a day (every 12 hours), the games taking turns
const fresh = (): GamesState => ({ approved: {}, items: [], makeEveryHours: 4, uploadEveryHours: 48, publishGapHours: 12, firstPublishHour: 9, makeAhead: 4, paused: false, log: [] });

export function readGames(): GamesState {
  try {
    const raw = JSON.parse(fs.readFileSync(STATE_FILE, "utf8")) as Partial<GamesState>;
    // an older state file (per-game 36-hour rhythm): move it to the new plan's settings
    if (raw.publishGapHours == null) Object.assign(raw, { makeEveryHours: 4, makeAhead: 4 });
    return { ...fresh(), ...raw };
  } catch {
    return fresh();
  }
}

function writeGames(s: GamesState) {
  s.log = s.log.slice(-300);
  fs.mkdirSync(GAMES_DIR, { recursive: true });
  fs.writeFileSync(STATE_FILE + ".tmp", JSON.stringify(s, null, 1) + "\n", "utf8");
  fs.renameSync(STATE_FILE + ".tmp", STATE_FILE);
  try {
    fs.writeFileSync(path.join(GAMES_DIR, "schedule.csv"), planCsv(s), "utf8"); // the plan, in date order (Rahul, 8 Dec)
  } catch {
    /* the CSV is only a copy */
  }
}

const csvCell = (v: unknown) => `"${String(v ?? "").replace(/"/g, '""')}"`;
const istText = (t?: string) =>
  t ? new Date(t).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", weekday: "short", day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit" }) : "";

/** The whole plan as a CSV, in date order: when each video goes public, its game, number, title and status. */
export function planCsv(s: GamesState = readGames()): string {
  const titles = new Map<string, string>();
  for (const g of GAME_ORDER) for (const v of readGameSeries(g)) titles.set(`${g}#${v.video}`, v.title);
  const rows = [...s.items].sort((a, b) => Date.parse(a.publishAt ?? "9999") - Date.parse(b.publishAt ?? "9999"));
  const lines = [["goes public (IST)", "game", "video", "title", "status", "time set by hand", "youtube"].map(csvCell).join(",")];
  for (const it of rows) {
    lines.push(
      [istText(it.publishAt), GAME_NAMES[it.game], it.video, titles.get(`${it.game}#${it.video}`) ?? "", it.status, it.pinned ? "yes" : "", it.videoId ? `https://youtu.be/${it.videoId}` : ""]
        .map(csvCell)
        .join(","),
    );
  }
  return "﻿" + lines.join("\r\n") + "\r\n";
}

function logIt(s: GamesState, text: string) {
  s.log.push({ at: new Date().toISOString(), text });
  console.log("[games]", text);
}

const fmtIst = (t: number) => new Date(t).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", dateStyle: "medium", timeStyle: "short" });
const label = (it: Pick<GameItem, "game" | "video">) => `${GAME_NAMES[it.game]} #${it.video}`;

/** A game's series (games/<game>/series.json), or [] if it has none yet. */
export function readGameSeries(game: Game): SeriesVideo[] {
  try {
    return JSON.parse(fs.readFileSync(path.join(GAMES_DIR, game, "series.json"), "utf8")) as SeriesVideo[];
  } catch {
    return [];
  }
}

/** A game's series CSV (games/<game>/series.csv, written with its series.json), or null. */
export function gameSeriesCsvPath(game: Game): string | null {
  const p = path.join(GAMES_DIR, game, "series.csv");
  return fs.existsSync(p) ? p : null;
}

/** A small CSV reader (quoted fields, "" escapes, commas and line breaks inside quotes). */
export function parseCsv(text: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [];
  let cell = "";
  let q = false;
  const t = text.replace(/^﻿/, "");
  for (let i = 0; i < t.length; i++) {
    const ch = t[i];
    if (q) {
      if (ch === '"' && t[i + 1] === '"') { cell += '"'; i++; }
      else if (ch === '"') q = false;
      else cell += ch;
    } else if (ch === '"') q = true;
    else if (ch === ",") { row.push(cell); cell = ""; }
    else if (ch === "\n" || ch === "\r") {
      if (ch === "\r" && t[i + 1] === "\n") i++;
      row.push(cell); rows.push(row); row = []; cell = "";
    } else cell += ch;
  }
  if (cell || row.length) { row.push(cell); rows.push(row); }
  return rows.filter((r) => r.some((c) => c !== ""));
}

/** Every game's series CSV for the dashboard (Rahul, 8 Dec: "keep showing all csvs in dashboard UI"). */
export function gameSeriesCsvs() {
  return GAME_ORDER.flatMap((game) => {
    const p = gameSeriesCsvPath(game);
    if (!p) return [];
    const rows = parseCsv(fs.readFileSync(p, "utf8"));
    return [{ game, name: GAME_NAMES[game], header: rows[0] ?? [], rows: rows.slice(1), updatedAt: fs.statSync(p).mtime.toISOString(), videos: readGameSeries(game).length }];
  });
}

/** Rahul approved a game's series (all of it, or the listed videos): they join the queue in order. */
export function approveGameSeries(game: Game, videos?: number[]) {
  const series = readGameSeries(game);
  if (!series.length) throw new Error(`${GAME_NAMES[game]} has no series yet.`);
  const list = (videos ?? series.map((v) => v.video)).filter((n) => series.some((v) => v.video === n)).sort((a, b) => a - b);
  const s = readGames();
  // a game joining late takes its turn from the round the others are on, not from round 1 (Rahul, 11 Dec)
  if (!s.items.some((x) => x.game === game) && s.items.length) {
    s.joinRank = { ...s.joinRank, [game]: joinRound(planInputs(s, Date.now()), game, s.joinRank) };
  }
  s.approved[game] = { at: new Date().toISOString(), videos: list };
  let added = 0;
  for (const n of list) {
    if (!s.items.some((x) => x.game === game && x.video === n)) {
      s.items.push({ game, video: n, status: "waiting", updatedAt: new Date().toISOString() });
      added++;
    }
  }
  replan(s);
  logIt(s, `${GAME_NAMES[game]}: ${list.length} videos approved (${added} new in the queue).`);
  writeGames(s);
}

/** Work out every video's publish time again (after an approval, a settings change or a time set by hand). */
const planInputs = (s: GamesState, now: number) =>
  s.items.map((it) => ({ game: it.game, video: it.video, publishAt: it.publishAt ? Date.parse(it.publishAt) : undefined,
    pinned: it.pinned && !!it.publishAt && Date.parse(it.publishAt) > now + 30 * 60_000, onYoutube: it.status === "scheduled" }));

export function replan(s: GamesState, now = Date.now()) {
  const p = planSchedule(planInputs(s, now), { gapHours: s.publishGapHours, firstHour: s.firstPublishHour, joinRank: s.joinRank }, now);
  for (const it of s.items) {
    if (it.status === "scheduled" || it.status === "uploading") continue;
    const t = p.get(`${it.game}#${it.video}`);
    if (t != null) it.publishAt = new Date(t).toISOString();
  }
}

export function setGamesSettings(v: { makeEveryHours: number; publishGapHours: number; firstPublishHour: number }) {
  const s = readGames();
  Object.assign(s, v);
  replan(s);
  logIt(s, `Plan changed: a video made every ${v.makeEveryHours} h, one public every ${v.publishGapHours} h from ${v.firstPublishHour}:00.`);
  writeGames(s);
}

/** Rahul sets a video's publish time himself (null: back to the plan). Only before it is on YouTube. */
export function setGamePublishTime(game: Game, video: number, at: number | null) {
  const s = readGames();
  const it = s.items.find((x) => x.game === game && x.video === video);
  if (!it) throw new Error("That video isn't in the queue.");
  if (it.status === "scheduled" || it.status === "uploading") throw new Error("It is already on YouTube; change it there.");
  if (at != null && at < Date.now() + 60 * 60_000) throw new Error("Pick a time at least an hour from now.");
  if (at == null) Object.assign(it, { pinned: false });
  else Object.assign(it, { pinned: true, publishAt: new Date(at).toISOString() });
  replan(s);
  logIt(s, `${label(it)}: goes public ${it.publishAt ? fmtIst(Date.parse(it.publishAt)) : "per the plan"}${at == null ? " (back to the plan)" : " (set by hand)"}.`);
  writeGames(s);
}

export function setGamesPaused(paused: boolean) {
  const s = readGames();
  s.paused = paused;
  logIt(s, paused ? "Queue paused." : "Queue resumed.");
  writeGames(s);
}

export function retryGameItem(game: Game, video: number) {
  const s = readGames();
  const it = s.items.find((x) => x.game === game && x.video === video);
  if (!it || it.status !== "failed") throw new Error("That video hasn't failed.");
  const done = it.jobId && getJob(it.jobId)?.status.stage === "done";
  Object.assign(it, { status: done ? "ready" : "waiting", error: undefined, restarts: 0, jobId: done ? it.jobId : undefined, updatedAt: new Date().toISOString() });
  logIt(s, `${label(it)}: tried again.`);
  writeGames(s);
}

// ------------------------------ YouTube lines ------------------------------
const HASHTAGS: Record<Game, string> = {
  target: "#maths #mathspuzzle #mentalmaths #brainteaser #quiz",
  speed: "#maths #mentalmaths #speedmaths #brainteaser #quiz",
  memory: "#memorygame #braingames #colours #puzzle",
  country: "#geography #countries #quiz #guessthecountry",
  slow: "#spotthedifference #braingames #puzzle #attention",
  mirror: "#spotthedifference #mirror #braingames #puzzle",
};

const TAGS: Record<Game, string[]> = {
  target: ["maths puzzle", "mental maths"],
  speed: ["maths puzzle", "mental maths"],
  memory: ["memory game", "colour memory"],
  country: ["geography quiz", "guess the country", "countries"],
  slow: ["spot the difference", "attention test"],
  mirror: ["spot the difference", "mirror puzzle"],
};

export function gameYoutube(game: Game, v: SeriesVideo, everyHours: number) {
  const pop = v.small?.["3"];
  const how: Record<Game, string[]> = {
    target: [
      "🎯 Four equations, one target number. Only ONE equation makes the target. Can you find it before the timer runs out? ⏱️",
      `🔢 10 rounds, levels ${(v.levels ?? "").replace("-", " to ")}: it gets harder every 2 rounds, from plus and minus to times, divide, powers, square roots, factorials and percentages.`,
      ...(pop?.question ? [`⚡ Pop quiz in the middle: what is ${pop.question}? Watch the trick that solves it in seconds!`] : []),
    ],
    speed: ["⚡ Numbers flash one by one. Do the maths in your head and pick the answer in 10 seconds!"],
    memory: ["🧠 Remember the colours in order, then find the same chain hiding in the grid. It grows every round!"],
    country: ["🌍 Three clues, a few letters, one country. Can you guess it before the answer?"],
    slow: ["👀 One thing on the screen changes very, very slowly. Can you spot it before the replay?"],
    mirror: ["🪞 The right side is a mirror of the left, but one piece is broken. Find it in 15 seconds!"],
  };
  const description = [
    `${GAME_NAMES[game].toUpperCase()} #${v.video}`,
    "",
    ...how[game],
    "",
    "👇 Comment your score! Then challenge your friends to beat it.",
    `🔔 Subscribe to Chaos Creators: a new ${GAME_NAMES[game]} puzzle every ${everyHours} hours.`,
    "",
    HASHTAGS[game],
    // Wikimedia photos need their credit (CC BY / BY-SA); it is on screen too
    ...(v.credits && Object.keys(v.credits).length
      ? ["", "📷 Photos from Wikimedia Commons:", ...Object.values(v.credits).map((c) => `${c.file.replace(/\.[a-z]+$/i, "")} by ${c.artist}, ${c.license}: ${c.page}`)]
      : []),
  ].join("\n");
  const tags = [GAME_NAMES[game].toLowerCase(), ...TAGS[game], "brain games", "quiz", "chaos creators", `${GAME_NAMES[game].toLowerCase()} ${v.video}`];
  return { title: v.title.slice(0, 100), description, tags, category: "27" };
}

function makeItem(it: GameItem, everyHours: number) {
  const v = readGameSeries(it.game).find((x) => x.video === it.video);
  if (!v) throw new Error(`${label(it)} is no longer in its series.`);
  // everything but the series' own bookkeeping goes to the engine (rounds, chain, countries, credits...)
  const { video: _v, title: _t, levels: _l, rage: _r, ...content } = v;
  // Guess the Country: the countries' photos go with the job (photos/<code>.jpg)
  const files = (v.countries ?? [])
    .map((c) => ({ from: path.join(GAMES_DIR, "country", "photos", `${c.code}.jpg`), to: path.join("photos", `${c.code}.jpg`) }))
    .filter((f) => fs.existsSync(f.from));
  // The Slow Change: Rahul's pictures and the cut-out masks go with the job (pictures/<file>)
  if (it.game === "slow") {
    for (const r of v.rounds ?? []) {
      if (r.picture && r.group) files.push({ from: path.join(GAMES_DIR, "slow", "pictures", r.group, r.picture), to: path.join("pictures", r.picture) });
      if (r.change?.mask) files.push({ from: path.join(GAMES_DIR, "slow", "masks", r.change.mask), to: path.join("pictures", r.change.mask) });
    }
    const missing = files.filter((f) => !fs.existsSync(f.from));
    if (missing.length) throw new Error(`${label(it)}: missing ${missing.map((f) => path.basename(f.from)).join(", ")}`);
  }
  return createGameJob({
    game: it.game,
    title: v.title,
    content,
    files,
    rage: !!v.rage,
    rounds: roundCount(v),
    settings: { voice: "af_heart", voice_pack: "off", quiz_badge: GAME_NAMES[it.game].toUpperCase() },
    userId: "games-queue",
    youtube: gameYoutube(it.game, v, everyHours),
  });
}

// ------------------------------ the belt ------------------------------
const WAITING_FOR_UPLOAD: GameItemStatus[] = ["making", "ready", "uploading"];

async function tick() {
  const s = readGames();
  if (s.paused) return;
  const now = Date.now();
  replan(s, now);
  let changed = true;
  // 1. videos being made: finished -> ready to upload (the series is approved), failed -> failed
  for (const it of s.items.filter((x) => x.status === "making")) {
    const job = it.jobId ? getJob(it.jobId) : null;
    if (!job) Object.assign(it, { status: "waiting", jobId: undefined });
    else if (job.status.stage === "done") {
      it.status = "ready";
      logIt(s, `${label(it)} made (${Math.round((job.status.result?.duration ?? 0) / 6) / 10} min).`);
    } else if (job.status.stage === "error" || job.status.stage === "stopped") {
      const error = job.status.error || job.status.message || "The video couldn't be made.";
      // the app or PC restarted mid-way (Rahul, 11 Dec: "restart them, or mention that they have failed"):
      // make it again at once, a few times; anything else waits for "Try again" on the page
      if (job.status.stage === "error" && cutOff(error) && (it.restarts ?? 0) < AUTO_RESTARTS) {
        Object.assign(it, { status: "waiting", jobId: undefined, error: undefined, restarts: (it.restarts ?? 0) + 1 });
        s.lastMadeAt = undefined;
        logIt(s, `${label(it)}: making was cut off (the app restarted); making it again (${it.restarts} of ${AUTO_RESTARTS}).`);
      } else {
        Object.assign(it, { status: "failed", error });
        logIt(s, `${label(it)}: making failed (${error}). Press Try again on the Game videos page.`);
      }
    } else continue;
    it.updatedAt = new Date().toISOString();
    changed = true;
  }
  // 2. make the next video: every 2 hours, one game after another, only while no other video is being made
  if (makeDue(s.lastMadeAt ? Date.parse(s.lastMadeAt) : null, now, s.makeEveryHours) && !listJobs().some(isRunning)) {
    const byTime = (a: GameItem, b: GameItem) => Date.parse(a.publishAt ?? "9999") - Date.parse(b.publishAt ?? "9999");
    const next = s.items.filter((x) => x.status === "waiting").sort(byTime)[0];
    const ahead = s.items.filter((x) => WAITING_FOR_UPLOAD.includes(x.status)).length;
    const game = next && ahead < s.makeAhead ? next.game : undefined;
    if (game && next) {
      const it = next;
      try {
        const job = makeItem(it, Math.round((s.publishGapHours * GAME_ORDER.filter((g) => s.approved[g]).length) || 48));
        Object.assign(it, { status: "making", jobId: job.id, error: undefined, updatedAt: new Date().toISOString() });
        logIt(s, `Making ${label(it)}.`);
      } catch (e) {
        Object.assign(it, { status: "failed", error: e instanceof Error ? e.message : String(e), updatedAt: new Date().toISOString() });
        logIt(s, `${label(it)}: couldn't start (${it.error}).`);
      }
      s.lastMadeAt = new Date(now).toISOString();
      s.lastGame = game;
      changed = true;
    }
  }
  if (changed) writeGames(s);
  // 3. upload one made video (private, with its planned publish time), the earliest first
  if (s.items.some((x) => x.status === "uploading") || !youtubeConnection().connected) return;
  for (const it of s.items.filter((x) => x.status === "ready").sort((a, b) => Date.parse(a.publishAt ?? "9999") - Date.parse(b.publishAt ?? "9999"))) {
    const job = it.jobId ? getJob(it.jobId) : null;
    if (!job || !fs.existsSync(videoPath(job.id)) || !it.publishAt) continue;
    const publishAt = Date.parse(it.publishAt);
    if (publishAt < now + 20 * 60_000) continue;                    // the next replan moves it to a later slot
    Object.assign(it, { status: "uploading", publishAt: new Date(publishAt).toISOString(), updatedAt: new Date().toISOString() });
    writeGames(s);
    const meta = JSON.parse(fs.readFileSync(path.join(jobDir(job.id), "youtube-meta.json"), "utf8")) as { title: string; description: string; tags: string[]; category?: string };
    const save = (u: UploadState) => fs.writeFileSync(path.join(jobDir(job.id), "youtube.json"), JSON.stringify(u), "utf8");
    const res = await uploadVideoFile(videoPath(job.id), thumbPath(job.id), {
      title: meta.title, description: meta.description, tags: meta.tags, privacy: "private", madeForKids: false, useThumbnail: true,
      categoryId: meta.category || "27", publishAt: new Date(publishAt).toISOString(),
    }, save);
    const s2 = readGames();
    const it2 = s2.items.find((x) => x.game === it.game && x.video === it.video)!;
    if (res.state === "done") {
      Object.assign(it2, { status: "scheduled", videoId: res.videoId, publishAt: new Date(publishAt).toISOString(), updatedAt: new Date().toISOString() });
      logIt(s2, `${label(it)} uploaded; public ${fmtIst(publishAt)}.`);
    } else {
      Object.assign(it2, { status: "failed", error: res.error, publishAt: undefined, updatedAt: new Date().toISOString() });
      logIt(s2, `${label(it)}: upload failed (${res.error}).`);
    }
    writeGames(s2);
    return;
  }
}

// a restart mid-upload: put the video back to "ready" so it goes again
function recover() {
  const s = readGames();
  let changed = false;
  for (const it of s.items) if (it.status === "uploading") Object.assign(it, { status: "ready", publishAt: undefined }), (changed = true);
  if (changed) writeGames(s);
}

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
  fs.mkdirSync(GAMES_DIR, { recursive: true });
  fs.writeFileSync(LOCK, JSON.stringify({ pid: process.pid, beat: Date.now() }), "utf8");
  return true;
}

const g = globalThis as unknown as { gamesTimer?: ReturnType<typeof setInterval>; gamesTicking?: boolean };

export function startGamesQueue(everyMs = 60_000) {
  if (g.gamesTimer) return;
  recover();
  const run = async () => {
    if (g.gamesTicking || !holdLock()) return;
    g.gamesTicking = true;
    try {
      await tick();
    } catch (e) {
      console.error("[games]", e);
    } finally {
      g.gamesTicking = false;
    }
  };
  setTimeout(run, 45_000);
  g.gamesTimer = setInterval(run, everyMs);
}

/** Everything the /chaos/games page shows. */
export function gamesView() {
  const s = readGames();
  const now = Date.now();
  replan(s, now);
  const next = s.lastMadeAt ? Date.parse(s.lastMadeAt) + s.makeEveryHours * HOUR : now;
  const titles = new Map<string, string>();
  for (const game of GAME_ORDER) for (const v of readGameSeries(game)) titles.set(`${game}#${v.video}`, v.title);
  const items = s.items.map((it) => {
    const job = it.jobId ? getJob(it.jobId) : null;
    return { ...it, title: titles.get(`${it.game}#${it.video}`) ?? label(it), jobStage: job?.status.stage ?? null, percent: job ? Math.round(job.status.percent) : null };
  });
  const games = GAME_ORDER.map((game) => ({
    game,
    name: GAME_NAMES[game],
    series: readGameSeries(game).length,
    approved: s.approved[game]?.videos.length ?? 0,
    made: items.filter((x) => x.game === game && ["ready", "uploading", "scheduled"].includes(x.status)).length,
    scheduled: items.filter((x) => x.game === game && x.status === "scheduled").length,
  }));
  // the whole plan, in date order: when each video is made (estimated) and when it goes public
  const sorted = [...items].sort((a, b) => Date.parse(a.publishAt ?? "9999") - Date.parse(b.publishAt ?? "9999"));
  let makeAt = Math.max(now, s.lastMadeAt ? Date.parse(s.lastMadeAt) + s.makeEveryHours * HOUR : now);
  const plan = sorted.map((it) => {
    let madeAt: number | null = null;
    if (it.status === "waiting" || it.status === "failed") {
      madeAt = makeAt;
      makeAt += s.makeEveryHours * HOUR;
    }
    return { ...it, name: GAME_NAMES[it.game], makeAt: madeAt, late: madeAt != null && it.publishAt != null && madeAt + HOUR > Date.parse(it.publishAt) };
  });
  return { state: { ...s, items: undefined }, items, games, plan, nextMakeAt: Math.max(next, now), running: listJobs().some(isRunning), connected: youtubeConnection().connected };
}

/** Rahul approves one more video of a series (the others stay as they are). */
export function approveGameVideo(game: Game, video: number) {
  const s = readGames();
  const have = s.approved[game]?.videos ?? [];
  approveGameSeries(game, [...new Set([...have, video])]);
}

/** Series videos not approved yet, with what Rahul needs to judge them (for the page). */
export function pendingApprovals() {
  const s = readGames();
  return GAME_ORDER.flatMap((game) => {
    if (!s.approved[game]) return [];
    const ok = new Set(s.approved[game]!.videos);
    return readGameSeries(game)
      .filter((v) => !ok.has(v.video))
      .map((v) => {
        const rounds = (v.rounds ?? []) as { level?: number; start?: number; steps?: { show: string }[]; answer_value?: number; target?: number }[];
        const detail = rounds
          .map((r, i) => (r.steps ? `${i + 1}. ${[String(r.start ?? ""), ...r.steps.map((x) => x.show)].join(" ")} = ${r.answer_value}` : r.target != null ? `${i + 1}. target ${r.target}` : ""))
          .filter(Boolean);
        return { game, name: GAME_NAMES[game], video: v.video, title: v.title, levels: v.levels ?? "", hook: v.hook.text, thumbnail: v.thumbnail, detail };
      });
  });
}
