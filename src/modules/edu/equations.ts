import "server-only";
import { execFile, spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { EDU_HOME, EDU_LIBRARY, newId } from "./store";
import { channelName, logoFile } from "./brand";

// Equation videos: the teacher types an equation and an x range; the video is drawn with Manim (the same look as the
// cubic sweep) and the teacher reviews it (approve or reject). Nothing goes to YouTube from here.
//
// Files (no database), one folder per equation under %LOCALAPPDATA%\RSC Classroom\edu\equations\<id>\:
//   spec.json     the equation, the range and the title as typed (plus the crossings once checked)
//   status.json   written by render_equation.py as it works: stage checking | picture | sound | joining | done | failed
//   video.mp4     the finished video
//   decision.json the teacher's review: approved or rejected
//   work\         Manim's working files

const SCRIPT = path.join(EDU_LIBRARY, "equations", "render_equation.py");
const LOCAL = process.env.LOCALAPPDATA || "";
const PYTHON = path.join(LOCAL, "RSC Classroom", "chaos", "anim-venv", "Scripts", "python.exe");
const ROOT = path.join(EDU_HOME, "equations");
const ID = /^[a-z0-9]{6,40}$/;
const STALE_MS = 60 * 60 * 1000; // no progress for an hour: the render process has stopped

export type Stage = "queued" | "checking" | "picture" | "sound" | "joining" | "done" | "failed" | "stopped";

export type EquationView = {
  id: string;
  mode: "explicit" | "parametric";
  expr: string;
  xMin: number;
  xMax: number;
  title: string;
  stage: Stage;
  error: string | null;
  crossings: number | null;
  hasVideo: boolean;
  decision: "approved" | "rejected" | null;
  updated: string;
  created: string;
};

function dirOf(id: string) {
  if (!ID.test(id)) throw new Error("Bad equation id");
  return path.join(ROOT, id);
}

function readJson<T>(file: string): T | null {
  try {
    return JSON.parse(fs.readFileSync(file, "utf8")) as T;
  } catch {
    return null;
  }
}

export type EquationSpec =
  | { mode: "explicit"; expr: string; xMin: number; xMax: number; title: string; usedIn?: string }
  | { mode: "parametric"; xExpr: string; yExpr: string; params: Record<string, number>; tMin: number; tMax: number; title: string; usedIn?: string };

/** Checks an equation (explicit or parametric) with the Python maths module. */
export function checkSpec(spec: EquationSpec): Promise<{ ok: true; crossings: number[] } | { ok: false; error: string }> {
  const json =
    spec.mode === "parametric"
      ? { mode: "parametric", x_expr: spec.xExpr, y_expr: spec.yExpr, params: spec.params, t_min: spec.tMin, t_max: spec.tMax }
      : { mode: "explicit", expr: spec.expr, x_min: spec.xMin, x_max: spec.xMax };
  return new Promise((resolve) => {
    execFile(PYTHON, [SCRIPT, "checkjson", JSON.stringify(json)], { timeout: 120_000, windowsHide: true }, (err, stdout, stderr) => {
      if (err && !stdout) {
        resolve({ ok: false, error: "The check could not run: " + (stderr || err.message).slice(0, 300) });
        return;
      }
      try {
        const r = JSON.parse(stdout.trim().split("\n").pop() ?? "{}") as { ok: boolean; crossings?: number[]; error?: string };
        resolve(r.ok ? { ok: true, crossings: r.crossings ?? [] } : { ok: false, error: r.error ?? "Could not check the equation." });
      } catch {
        resolve({ ok: false, error: "The check returned something unexpected." });
      }
    });
  });
}

/** Starts the render in its own process; the page reads status.json to follow it. */
export function startRender(folder: string, quality: "720" | "1080" = "720") {
  // the welcome card names the Edu channel, and the logo goes bottom right of every frame
  try {
    const p = path.join(folder, "spec.json");
    const s = JSON.parse(fs.readFileSync(p, "utf8")) as Record<string, unknown>;
    s.channel = channelName() ?? "";
    s.logo = logoFile() ?? "";
    fs.writeFileSync(p, JSON.stringify(s, null, 1), "utf8");
  } catch {
    // no spec yet: the render will report it
  }
  const child = spawn(PYTHON, [SCRIPT, "render", folder, "--quality", quality], { detached: true, stdio: "ignore", windowsHide: true });
  child.unref();
}

export async function createEquation(input: EquationSpec): Promise<{ ok: true; id: string } | { ok: false; error: string }> {
  if (input.mode === "parametric") {
    if (!input.xExpr.trim() || !input.yExpr.trim()) return { ok: false, error: "Type both x(t) and y(t)." };
    if (!(input.tMax > input.tMin)) return { ok: false, error: "The t range needs t to be greater than t from." };
  } else {
    if (!input.expr.trim()) return { ok: false, error: "Type the equation, for example 2x^3 - 5x^2 + 2." };
    if (!(input.xMax > input.xMin)) return { ok: false, error: "The range needs x max greater than x min." };
  }
  const check = await checkSpec(input);
  if (!check.ok) return check;
  const id = newId();
  const folder = dirOf(id);
  fs.mkdirSync(folder, { recursive: true });
  const title = input.title.trim();
  const created = new Date().toISOString();
  const spec =
    input.mode === "parametric"
      ? { mode: "parametric", x_expr: input.xExpr.trim(), y_expr: input.yExpr.trim(), params: input.params, t_min: input.tMin, t_max: input.tMax, title: title || "x = " + input.xExpr.trim() + ", y = " + input.yExpr.trim(), used_in: (input.usedIn ?? "").trim(), created }
      : { mode: "explicit", expr: input.expr.trim(), x_min: input.xMin, x_max: input.xMax, title: title || input.expr.trim(), used_in: (input.usedIn ?? "").trim(), created };
  fs.writeFileSync(path.join(folder, "spec.json"), JSON.stringify(spec, null, 1), "utf8");
  // queued: the queue (equation-queue.ts) renders it at the next render slot, one every six hours
  fs.writeFileSync(path.join(folder, "status.json"), JSON.stringify({ stage: "queued", updated: new Date().toISOString() }), "utf8");
  return { ok: true, id };
}

export function rerenderEquation(id: string) {
  const folder = dirOf(id);
  fs.rmSync(path.join(folder, "video.mp4"), { force: true });
  fs.writeFileSync(path.join(folder, "status.json"), JSON.stringify({ stage: "queued", updated: new Date().toISOString() }), "utf8");
}

export function decideEquation(id: string, decision: "approved" | "rejected") {
  fs.writeFileSync(path.join(dirOf(id), "decision.json"), JSON.stringify({ decision, at: new Date().toISOString() }), "utf8");
}

export function deleteEquation(id: string) {
  const v = readEquation(id);
  if (v && (v.stage === "picture" || v.stage === "sound" || v.stage === "joining")) throw new Error("It is still rendering. Wait for it to finish.");
  fs.rmSync(dirOf(id), { recursive: true, force: true });
}

export function videoPath(id: string): string | null {
  const p = path.join(dirOf(id), "video.mp4");
  return fs.existsSync(p) ? p : null;
}

export function readEquation(id: string): EquationView | null {
  const folder = dirOf(id);
  const spec = readJson<{ mode?: string; expr?: string; x_min?: number; x_max?: number; x_expr?: string; y_expr?: string; t_min?: number; t_max?: number; title: string; created?: string }>(path.join(folder, "spec.json"));
  if (!spec) return null;
  const status = readJson<{ stage: Stage; error?: string; updated?: string; crossings?: number }>(path.join(folder, "status.json")) ?? { stage: "queued" as Stage };
  const decision = readJson<{ decision: "approved" | "rejected" }>(path.join(folder, "decision.json"));
  const hasVideo = fs.existsSync(path.join(folder, "video.mp4"));
  const updated = status.updated ?? new Date().toISOString();
  let stage = status.stage;
  // only a render that has stopped part-way can go stale; a queued item just waits for its slot
  const rendering = stage === "checking" || stage === "picture" || stage === "sound" || stage === "joining";
  if (rendering && Date.now() - new Date(updated).getTime() > STALE_MS) stage = "stopped";
  return {
    id,
    mode: spec.mode === "parametric" ? "parametric" : "explicit",
    expr: spec.mode === "parametric" ? "x(t) = " + spec.x_expr + ", y(t) = " + spec.y_expr : (spec.expr ?? ""),
    xMin: spec.mode === "parametric" ? (spec.t_min ?? 0) : (spec.x_min ?? 0),
    xMax: spec.mode === "parametric" ? (spec.t_max ?? 0) : (spec.x_max ?? 0),
    title: spec.title,
    stage,
    error: status.error ?? null,
    crossings: status.crossings ?? null,
    hasVideo,
    decision: decision?.decision ?? null,
    updated,
    created: spec.created ?? updated,
  };
}

export function listEquations(): EquationView[] {
  try {
    return fs
      .readdirSync(ROOT)
      .filter((d) => ID.test(d))
      .map((d) => readEquation(d))
      .filter((v): v is EquationView => v !== null)
      .sort((a, b) => b.updated.localeCompare(a.updated));
  } catch {
    return [];
  }
}
