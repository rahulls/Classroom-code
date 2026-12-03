import "server-only";
import { spawn, spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { canvaConnection, canvaDesign, withCanva } from "@/modules/chaos/canva";
import { CHAOS_HOME } from "@/modules/chaos/jobs";
import { usageFor } from "@/modules/chaos/usage";
import { youtubeConnection } from "@/modules/chaos/youtube";
import { KEYS, PALETTE_NAMES, sceneInfo, type Plan } from "./catalog";
import { usableScenes } from "./scene-review";
import { getDraft } from "./planner";
import { SAT_ENGINE, SAT_HOME, getItem, getSettings, itemDir, listItems, logEvent, readJson, updateItem, writeJson, type Item } from "./store";

// Making a video from an approved prompt: the engine (src/Satisfying videos/engine/run.py: physics
// scenes -> picture + collision sounds -> MP4) runs in a detached process that keeps going if the page
// is closed, while Canva makes the thumbnail at the same time (Canva is used for nothing else). When
// Canva can't, the thumbnail is a frame of the video with the thumbnail text, and Rahul gets an alert.

export const ANIM_PYTHON = path.join(CHAOS_HOME, "anim-venv", process.platform === "win32" ? "Scripts\\python.exe" : "bin/python");
const RUNNER = path.join(SAT_ENGINE, "run.py");

export function engineProblem(): string | null {
  if (!fs.existsSync(ANIM_PYTHON)) return `The animation engine isn't installed (no ${ANIM_PYTHON}).`;
  if (!fs.existsSync(RUNNER)) return "The Satisfying videos engine script is missing.";
  return null;
}

const g = globalThis as unknown as { satMaking?: Set<string>; satThumbing?: Set<string>; satPreviews?: Map<string, number> };
const active = (g.satMaking ??= new Set<string>());
const thumbing = (g.satThumbing ??= new Set<string>());
export const isMakingHere = (id: string) => active.has(id);

export function alive(pid?: number) {
  if (!pid) return false;
  try {
    process.kill(pid, 0);
    return true;
  } catch {
    return false;
  }
}

export type MakeProgress = { stage: string; percent: number; message: string; updated?: number };
export const makeProgress = (id: string) => readJson<MakeProgress>(path.join(itemDir(id), "progress.json"));
export const videoFile = (id: string) => path.join(itemDir(id), "video.mp4");
export const thumbFile = (id: string) => path.join(itemDir(id), "thumbnail.jpg");
export const frameFile = (id: string, n: number) => path.join(itemDir(id), "frames", `scene${n}.png`);
export type MakeResult = { duration: number; fps: number; frames: number; sounds: number; render_seconds: number; scenes: { type: string; title: string; start: number; seconds: number }[] };
export const makeResult = (id: string) => readJson<MakeResult>(path.join(itemDir(id), "result.json"));
export function makeError(id: string) {
  try {
    return fs.readFileSync(path.join(itemDir(id), "error.txt"), "utf8").split("\n\n")[0]!.slice(0, 600);
  } catch {
    return null;
  }
}

function notice(id: string, text: string) {
  updateItem(id, (r) => ({ ...r, notices: [...(r.notices ?? []), text].slice(-20) }));
  logEvent("alert", text, id);
}

const channelTitle = () => getSettings().channelName || youtubeConnection("satisfy").channelTitle || "";

/** The engine's input: the approved plan plus size, frame rate and a seed. */
function enginePlan(item: Item, d: Plan) {
  const s = getSettings();
  return {
    title: d.title,
    intro_text: d.intro_text || d.title,
    channel: channelTitle(),
    fps: s.fps,
    width: 1920,
    height: 1080,
    seed: item.number * 7919 + 13,
    scenes: d.scenes,
    promo_scenes: usableScenes(),
  };
}

function runEngine(dir: string, args: string[]) {
  const r = spawnSync(ANIM_PYTHON, [RUNNER, dir, ...args], { cwd: SAT_ENGINE, windowsHide: true, encoding: "utf8", timeout: 120_000, env: { ...process.env, CHAOS_HOME, PYTHONIOENCODING: "utf-8" } });
  if (r.status !== 0) {
    let why = "";
    try {
      why = fs.readFileSync(path.join(dir, "error.txt"), "utf8").split("\n\n")[0] ?? "";
      fs.rmSync(path.join(dir, "error.txt"), { force: true });
    } catch {
      /* none */
    }
    throw new Error(why || r.stderr?.slice(-300) || "the engine failed");
  }
}

function thumbnailBrief(d: Plan) {
  return [
    `Create a 16:9 YouTube video thumbnail, exactly 1280x720 pixels, for an oddly satisfying physics animation video, "${d.title}".`,
    d.thumbnail_brief,
    `Text, spelled exactly: "${d.thumbnail_text || d.title}". No other text. Big bold letters with a thick outline, readable as a tiny phone thumbnail; one clear focal point; strong contrast; no clutter.`,
    "Keep all text well inside the edges and keep the bottom-right corner free (YouTube shows the video length there). No people, faces, logos, brand names or watermarks.",
  ].join("\n");
}

const COOLING = /cool|rate|limit|429|busy/i;

/** Canva's thumbnail for one video. Never throws: a failure becomes a notice (the frame thumbnail is used). */
export async function canvaThumbnail(id: string): Promise<boolean> {
  const item = getItem(id);
  const d = getDraft(id);
  if (!item || !d) return false;
  if (!canvaConnection().connected) {
    notice(id, `Video #${item.number}: Canva isn't connected, so the thumbnail is a frame of the video. Connect Canva in Chaos Creators → Canva.`);
    return false;
  }
  if (thumbing.has(id)) return false;
  thumbing.add(id);
  const dir = itemDir(id);
  try {
    let last = "";
    for (let k = 0; k < 2; k++) {
      try {
        const design = await usageFor(`Satisfying: ${d.title}`, () => withCanva((client) => canvaDesign(thumbnailBrief(d), "YouTube Thumbnail", client)));
        const page = design.pages[0];
        if (!page) throw new Error("Canva sent no picture");
        fs.mkdirSync(path.join(dir, "canva"), { recursive: true });
        const png = path.join(dir, "canva", "thumbnail.png");
        fs.writeFileSync(png, page);
        runEngine(dir, ["--fit", png]);
        updateItem(id, (r) => ({ ...r, thumbSource: "canva" }));
        logEvent("info", `Canva made the thumbnail of #${item.number}`, id);
        return true;
      } catch (e) {
        last = e instanceof Error ? e.message : String(e);
        if (k === 0 && COOLING.test(last)) {
          await new Promise((r) => setTimeout(r, 90_000)); // Canva's "cooling down" usually clears in a minute or two
          continue;
        }
        break;
      }
    }
    notice(id, `Video #${item.number}: Canva couldn't make the thumbnail (${last.slice(0, 160)}). A frame of the video is used instead; you can ask Canva again on the video's page.`);
    return false;
  } finally {
    thumbing.delete(id);
  }
}

/** The thumbnail from a frame of the video (when Canva is off or failed, or Rahul prefers it). */
export function frameThumbnail(id: string) {
  const d = getDraft(id);
  runEngine(itemDir(id), ["--thumb", d?.thumbnail_text || d?.title || "Oddly satisfying"]);
  updateItem(id, (r) => ({ ...r, thumbSource: "frame" }));
}

/** Starts making the video of an approved item (returns at once; the work goes on in the background). */
export function startMaking(id: string) {
  const item = getItem(id);
  const d = getDraft(id);
  if (!item || !d || active.has(id)) return false;
  const problem = engineProblem();
  if (problem) {
    updateItem(id, (r) => ({ ...r, status: "failed", failedAt: "approved", error: problem }));
    logEvent("error", `Couldn't make #${item.number}: ${problem}`, id);
    return false;
  }
  const dir = itemDir(id);
  for (const f of ["video.mp4", "video_noaudio.mp4", "audio.wav", "result.json", "error.txt", "progress.json", "engine.log"]) fs.rmSync(path.join(dir, f), { force: true });
  fs.rmSync(path.join(dir, "frames"), { recursive: true, force: true });
  writeJson(path.join(dir, "plan.json"), enginePlan(item, d));
  updateItem(id, (r) => ({ ...r, status: "making", makeStartedAt: new Date().toISOString(), madeAt: undefined, error: undefined, failedAt: undefined, notices: [], pid: undefined }));
  writeJson(path.join(dir, "progress.json"), { stage: "start", percent: 0, message: "Starting the engine", updated: Date.now() / 1000 });
  active.add(id);
  try {
    const log = fs.openSync(path.join(dir, "engine.log"), "a");
    const child = spawn(ANIM_PYTHON, [RUNNER, dir], { cwd: SAT_ENGINE, detached: true, windowsHide: true, stdio: ["ignore", log, log], env: { ...process.env, CHAOS_HOME, PYTHONIOENCODING: "utf-8" } });
    child.unref();
    fs.closeSync(log);
    updateItem(id, (r) => ({ ...r, pid: child.pid }));
    logEvent("info", `Making video #${item.number}: "${d.title}"`, id);
  } catch (e) {
    updateItem(id, (r) => ({ ...r, status: "failed", failedAt: "approved", error: e instanceof Error ? e.message : String(e) }));
    logEvent("error", `Couldn't start making #${item.number}: ${e instanceof Error ? e.message : String(e)}`, id);
    active.delete(id);
    return false;
  }
  active.delete(id);
  // the thumbnail is made while the picture renders (Canva works over the network, the engine on the CPU)
  const hasThumb = fs.existsSync(thumbFile(id)) && item.thumbSource === "canva";
  if (getSettings().canvaThumbnail && !hasThumb) void canvaThumbnail(id);
  return true;
}

export function stopMaking(id: string) {
  const item = getItem(id);
  if (item?.pid && alive(item.pid)) {
    if (process.platform === "win32") spawnSync("taskkill", ["/PID", String(item.pid), "/T", "/F"], { windowsHide: true });
    else process.kill(-item.pid, "SIGKILL");
  }
}

/** True while the first videos still need Rahul to watch them before upload. */
export function needsVideoReview() {
  const s = getSettings();
  if (s.watchAll) return true;
  const seen = listItems().filter((r) => r.videoApprovedAt || r.youtube?.videoId).length;
  return seen < s.reviewFirst;
}

/** Called by the scheduler for items being made: moves them on when the engine has finished. */
export function checkMaking(item: Item) {
  if (item.status !== "making" || active.has(item.id)) return;
  const result = makeResult(item.id);
  if (result && fs.existsSync(videoFile(item.id))) {
    if (thumbing.has(item.id)) return; // Canva is still on the thumbnail
    if (!fs.existsSync(thumbFile(item.id))) {
      try {
        frameThumbnail(item.id);
        if (getSettings().canvaThumbnail && !item.notices?.some((n) => /thumbnail/i.test(n))) notice(item.id, `Video #${item.number}: the thumbnail is a frame of the video (Canva's wasn't there).`);
      } catch (e) {
        notice(item.id, `Video #${item.number}: couldn't make a thumbnail (${e instanceof Error ? e.message : String(e)}). It will go up with YouTube's own frame.`);
      }
    }
    const review = needsVideoReview();
    const next = updateItem(item.id, (r) => {
      const waits = review || !r.metaApprovedAt;
      return { ...r, status: waits ? "review" : "ready", needsVideoReview: review, madeAt: new Date().toISOString(), pid: undefined };
    });
    const d = getDraft(item.id);
    const what = [review && "watch the video", !next?.metaApprovedAt && "approve the title and description"].filter(Boolean).join(" and ");
    logEvent(what ? "alert" : "info", `Video #${item.number} is made ("${d?.title}", ${Math.round(result.duration / 60)} min, rendered in ${Math.round(result.render_seconds / 60)} min).${what ? ` Please ${what}.` : " It goes up at its slot."}`, item.id);
    return;
  }
  const err = makeError(item.id);
  if (err) {
    updateItem(item.id, (r) => ({ ...r, status: "failed", failedAt: "approved", error: err, pid: undefined }));
    logEvent("error", `Making video #${item.number} failed: ${err}`, item.id);
    return;
  }
  // Neither finished nor failed, and the engine isn't running: the app or PC restarted mid-way
  const p = makeProgress(item.id);
  const quiet = !p?.updated || Date.now() / 1000 - p.updated > 120;
  if (!alive(item.pid) && quiet) {
    updateItem(item.id, (r) => ({ ...r, status: "approved", pid: undefined }));
    logEvent("info", `Making #${item.number} was interrupted (restart); it will start again.`, item.id);
  }
}

// ------------------------------------ scene previews (Ideas page) ------------------------------------

const PREVIEWS = path.join(SAT_HOME, "previews");
const previewPids = (g.satPreviews ??= new Map<string, number>());
export const previewDir = (type: string) => {
  if (!sceneInfo(type)) throw new Error("Unknown scene");
  return path.join(PREVIEWS, type);
};

export type PreviewState = { state: "none" | "making" | "done" | "failed"; percent?: number; error?: string; at?: number };

export function previewState(type: string): PreviewState {
  const dir = previewDir(type);
  const pid = previewPids.get(type);
  if (pid && alive(pid)) return { state: "making", percent: readJson<MakeProgress>(path.join(dir, "progress.json"))?.percent ?? 0 };
  if (fs.existsSync(path.join(dir, "error.txt"))) return { state: "failed", error: fs.readFileSync(path.join(dir, "error.txt"), "utf8").split("\n\n")[0]?.slice(0, 300) };
  if (fs.existsSync(path.join(dir, "video.mp4"))) return { state: "done", at: fs.statSync(path.join(dir, "video.mp4")).mtimeMs };
  return { state: "none" };
}

/** A 20-second, half-size preview of one scene type with a random palette and settings. */
export function startPreview(type: string) {
  const dir = previewDir(type);
  if (previewState(type).state === "making") return false;
  if (engineProblem()) throw new Error(engineProblem()!);
  fs.rmSync(dir, { recursive: true, force: true });
  fs.mkdirSync(dir, { recursive: true });
  const pal = PALETTE_NAMES[Math.floor(Math.random() * PALETTE_NAMES.length)]!;
  const key = KEYS[Math.floor(Math.random() * KEYS.length)]!;
  writeJson(path.join(dir, "plan.json"), { preview: true, fps: 30, width: 960, height: 540, seed: Math.floor(Math.random() * 1e6), scenes: [{ type, seconds: 20, palette: pal, key, params: {} }] });
  const child = spawn(ANIM_PYTHON, [RUNNER, dir], { cwd: SAT_ENGINE, detached: true, windowsHide: true, stdio: "ignore", env: { ...process.env, CHAOS_HOME, PYTHONIOENCODING: "utf-8" } });
  child.unref();
  if (child.pid) previewPids.set(type, child.pid);
  return true;
}

/** Deletes the MP4 of videos that went live more than keepDays ago (they are on YouTube; frames and thumbnail stay). */
export function tidyOldVideos(now = Date.now()) {
  const days = getSettings().keepDays;
  if (!days) return;
  for (const r of listItems()) {
    if (r.status !== "scheduled" || r.videoDeletedAt || !r.publishAt) continue;
    if (now - Date.parse(r.publishAt) < days * 86400_000) continue;
    fs.rmSync(videoFile(r.id), { force: true });
    updateItem(r.id, (x) => ({ ...x, videoDeletedAt: new Date().toISOString() }));
    logEvent("info", `Deleted the local copy of #${r.number} (live on YouTube for ${days} days)`, r.id);
  }
}
