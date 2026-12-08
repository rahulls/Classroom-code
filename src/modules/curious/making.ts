import "server-only";
import { spawn, spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { UserError } from "@/core/action";
import { CHAOS_HOME, PYTHON, engineReady } from "@/modules/chaos/jobs";
import { DEFAULT_CATEGORY, engineTexts, FORMATS, hookTexts, type Draft } from "./facts-csv";
import {
  BACKGROUNDS_DIR,
  CURIOUS_ASSETS,
  CURIOUS_HOME,
  channelName,
  getDraft,
  getItem,
  getSettings,
  itemDir,
  listItems,
  logEvent,
  logoFile,
  noPicture,
  ownThumbFile,
  picture2File,
  pictureFile,
  readJson,
  updateItem,
  videoBgFile,
  type Item,
} from "./store";

// Making a video: the Chaos studio's facts engine (facts_video.py) through a small wrapper
// ("src/Curious facts/engine/curious_video.py") that points it at this video's pictures and the
// channel's logo. The engine runs detached in items\<id>\render (its job folder) and writes
// progress.json there; pages check it and move the item on when the video is ready.

const WRAPPER = path.join(CURIOUS_ASSETS, "engine", "curious_video.py");
const CHAOS_ENGINE_DIR = path.join(process.cwd(), "src", "Chaos creators", "engine");
export const renderDir = (id: string) => path.join(itemDir(id), "render");
export const videoFile = (id: string) => path.join(renderDir(id), "video.mp4");
/** The thumbnail that is uploaded: Rahul's own, else the engine's design. */
export const thumbFile = (id: string) => ownThumbFile(id) ?? path.join(renderDir(id), "thumbnail.jpg");

// On-screen text: the engine's font (Poppins) has no emoji; drop them so no empty boxes appear
const screen = (s: string) => s.replace(/[\p{Extended_Pictographic}\u{FE0F}\u{200D}]/gu, "").replace(/\s+/g, " ").trim();
const csvCell = (v: string) => (/[",\n\r]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v);

export type Progress = { stage: string; percent: number; message: string; elapsed: number };
export const getProgress = (id: string) => readJson<Progress>(path.join(renderDir(id), "progress.json"));

function alive(pid?: number) {
  if (!pid) return false;
  try {
    process.kill(pid, 0);
    return true;
  } catch {
    return false;
  }
}

/** Pictures still missing (1-based fact numbers). */
// a fact marked "No picture" isn't missing (store.setNoPicture)
export const missingPictures = (id: string, d: Draft) => d.facts.map((_, i) => i + 1).filter((n) => !pictureFile(id, n) && !noPicture(id, n));

export function startMaking(item: Item) {
  const ready = engineReady();
  if (!ready.ok) throw new UserError(ready.problem ?? "The video engine isn't ready.");
  if (!fs.existsSync(WRAPPER)) throw new UserError("The Curious Facts engine script is missing.");
  const busy = listItems().find((r) => r.status === "making" && r.id !== item.id && alive(r.pid));
  if (busy) throw new UserError(`Video #${busy.number} is being made. Wait until it is ready (one at a time keeps the PC usable).`);
  const d = getDraft(item.id);
  if (!d?.facts.length) throw new UserError("This video has no facts.");
  const logo = logoFile();
  // Without a logo the engine would draw the Chaos Creators badge: never on this channel
  if (!logo) throw new UserError("Add the channel logo first (Curious Facts → Settings).");
  const dir = renderDir(item.id);
  fs.rmSync(dir, { recursive: true, force: true });
  fs.mkdirSync(dir, { recursive: true });
  // facts.csv as facts_video.load_facts() reads it (it ignores the extra columns, which curious_hook.py
  // reads); pictures by file name from images_dir
  const factfake = d.play === "factfake";
  // "Just facts": no question, so each fact comes up straight away (curious_hook.py)
  const asked = d.play !== "facts";
  const lines = ["headline,detail,narration,seconds,image,image2,question,verdict,tease,comment"];
  d.facts.forEach((f, i) => {
    const pic = pictureFile(item.id, i + 1);
    const pic2 = picture2File(item.id, i + 1);
    lines.push(
      [screen(f.headline), screen(f.detail), f.narration, "", pic ? path.basename(pic) : "", pic2 ? path.basename(pic2) : "", asked ? screen(f.question) : "", factfake ? f.verdict : "", screen(f.tease), screen(f.comment)]
        .map(csvCell)
        .join(","),
    );
  });
  fs.writeFileSync(path.join(dir, "facts.csv"), lines.join("\n") + "\n", "utf8");
  const s = getSettings();
  const category = item.category || DEFAULT_CATEGORY;
  const texts = engineTexts(d, d.facts.length, category);
  const hooked = s.style === "hooked";
  const hook = hookTexts(d, category);
  const settings: Record<string, unknown> = {
    ...texts,
    quiz_badge: screen(texts.quiz_badge),
    title_lines: texts.title_lines.map(screen),
    channel_name: channelName(),
    voice: item.voice || s.voices[0] || "af_heart",
    voice_pack: "off",
    templates: s.look,
    seed: item.id,
    ...(hooked
      ? { ...hook, hook_text: screen(hook.hook_text), hook_sub: screen(hook.hook_sub), end_text: screen(hook.end_text), end_question: screen(hook.end_question), voice2: item.voice2 || "" }
      : {}),
  };
  // The video's own background (uploaded with it): behind the hook and the ending instead of the look's
  const bg = videoBgFile(item.id);
  if (bg) settings.video_background = bg;
  settings.logo = path.join(dir, "logo-round.png");
  settings.logo_small = settings.logo;
  const spec = {
    id: item.id,
    kind: "facts",
    format: FORMATS[d.format].engine,
    narration: "ai",
    settings,
    images_dir: path.join(itemDir(item.id), "images"),
    source_logo: logo?.file,
    models_dir: path.join(CHAOS_HOME, "models"),
    // Rahul's own intro/ending backgrounds (Settings), used at random when the look is "random"
    backgrounds_dir: BACKGROUNDS_DIR(),
  };
  fs.writeFileSync(path.join(dir, "job.json"), JSON.stringify(spec, null, 1), "utf8");
  const log = fs.openSync(path.join(dir, "engine.log"), "a");
  const child = spawn(PYTHON, [WRAPPER, dir], {
    cwd: CHAOS_ENGINE_DIR,
    detached: true,
    windowsHide: true,
    stdio: ["ignore", log, log],
    env: { ...process.env, CHAOS_HOME, PYTHONIOENCODING: "utf-8" },
  });
  child.unref();
  fs.closeSync(log);
  updateItem(item.id, (r) => ({ ...r, status: "making", pid: child.pid, makeStartedAt: new Date().toISOString(), madeAt: undefined, error: undefined, failedAt: undefined }));
  logEvent("info", `Making video #${item.number}`, item.id);
}

export function stopMaking(id: string) {
  const r = getItem(id);
  if (r?.pid && alive(r.pid)) {
    if (process.platform === "win32") spawnSync("taskkill", ["/PID", String(r.pid), "/T", "/F"], { windowsHide: true });
    else process.kill(-r.pid, "SIGKILL");
  }
}

/** Moves videos that finished (or died) on: making → review / failed. Called when pages load. */
export function checkMaking() {
  for (const r of listItems()) {
    if (r.status !== "making") continue;
    const p = getProgress(r.id);
    const errFile = path.join(renderDir(r.id), "error.txt");
    if (p?.stage === "done" && fs.existsSync(videoFile(r.id))) {
      updateItem(r.id, (x) => ({ ...x, status: "review", madeAt: new Date().toISOString(), pid: undefined }));
      logEvent("info", `Video #${r.number} is ready to watch`, r.id);
    } else if (fs.existsSync(errFile) || p?.stage === "error") {
      const msg = fs.existsSync(errFile) ? fs.readFileSync(errFile, "utf8").split("\n\n")[0]! : p?.message || "The video maker failed.";
      updateItem(r.id, (x) => ({ ...x, status: "failed", failedAt: "making", error: msg, pid: undefined }));
      logEvent("error", `Video #${r.number} failed: ${msg}`, r.id);
    } else if (!alive(r.pid) && Date.now() - Date.parse(r.makeStartedAt ?? r.createdAt) > 20_000) {
      updateItem(r.id, (x) => ({ ...x, status: "failed", failedAt: "making", error: "The video maker stopped unexpectedly (the app or PC restarted?). Press Make video again.", pid: undefined }));
      logEvent("error", `Video #${r.number}: the video maker stopped unexpectedly`, r.id);
    }
  }
}

/** A new thumbnail design from the engine (a different seed gives a different pick and hook). */
export function redesignThumbnail(id: string) {
  const dir = renderDir(id);
  if (!fs.existsSync(path.join(dir, "job.json"))) throw new UserError("Make the video first.");
  const r = spawnSync(PYTHON, [WRAPPER, "thumbnail", dir, String(Math.floor(Math.random() * 1_000_000))], {
    cwd: CHAOS_ENGINE_DIR,
    windowsHide: true,
    timeout: 120_000,
    encoding: "utf8",
    env: { ...process.env, CHAOS_HOME, PYTHONIOENCODING: "utf-8" },
  });
  if (r.status !== 0) throw new UserError(`The thumbnail couldn't be made: ${(r.stderr || r.error?.message || "").slice(-300)}`);
}

/**
 * The sample video shown on Settings: the newest video made here, else the
 * starter sample in CURIOUS_HOME/sample (video.mp4 + thumbnail.jpg).
 */
export function sampleVideo(): { video: string; thumb: string | null; label: string; starter: boolean } | null {
  const made = listItems()
    .filter((x) => x.madeAt && fs.existsSync(videoFile(x.id)))
    .sort((a, b) => Date.parse(b.madeAt!) - Date.parse(a.madeAt!))[0];
  if (made) {
    const t = thumbFile(made.id);
    return { video: videoFile(made.id), thumb: fs.existsSync(t) ? t : null, label: `Video #${made.number}${made.title ? `: ${made.title}` : ""}`, starter: false };
  }
  const dir = path.join(CURIOUS_HOME, "sample");
  const v = path.join(dir, "video.mp4");
  if (!fs.existsSync(v)) return null;
  const t = path.join(dir, "thumbnail.jpg");
  return { video: v, thumb: fs.existsSync(t) ? t : null, label: "Starter sample", starter: true };
}

/**
 * YouTube takes JPG/PNG thumbnails up to 2 MB, not WEBP. Rahul's own thumbnail is turned into a JPG
 * (with the engine's Python/PIL) when it is a .webp or over 2 MB (a pasted PNG often is).
 */
export function fitThumbnail(file: string): string {
  const LIMIT = 2 * 1024 * 1024;
  const webp = path.extname(file).toLowerCase() === ".webp";
  if (!webp && fs.statSync(file).size <= LIMIT) return file;
  const out = file.replace(/\.\w+$/, ".jpg");
  const tmp = `${out}.tmp.jpg`;
  for (const quality of [90, 80, 70]) {
    const r = spawnSync(PYTHON, ["-I", "-c", "import sys; from PIL import Image; Image.open(sys.argv[1]).convert('RGB').save(sys.argv[2], quality=int(sys.argv[3]))", file, tmp, String(quality)], {
      windowsHide: true,
      timeout: 60_000,
      encoding: "utf8",
    });
    if (r.status !== 0 || !fs.existsSync(tmp)) throw new UserError(`The thumbnail couldn't be turned into a JPG: ${(r.stderr || r.error?.message || "").slice(-200)}`);
    if (fs.statSync(tmp).size <= LIMIT) {
      fs.rmSync(file, { force: true });
      fs.renameSync(tmp, out);
      return out;
    }
  }
  fs.rmSync(tmp, { force: true });
  fs.rmSync(file, { force: true });
  throw new UserError("Even as a JPG the thumbnail is over YouTube's 2 MB. Use a smaller picture.");
}
