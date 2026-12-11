import "server-only";
import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { UserError } from "@/core/action";
import { askClaude } from "@/modules/chaos/generate";
import { getExplanation, getTopic, listTopics, topicDir, type ExplainStatus } from "./explain";
import { EDU_LIBRARY, logEvent, readJson, writeJson } from "./store";

// Explanation VIDEOS (Rahul, 11 Dec 2026: "inqueue Explanation videos to generate videos to approve. also add them in
// existing queue"). Every explanation whose text is approved (status text_ok) is queued here, and the Edu video queue
// (equation-queue.ts: one video made every 6 hours, equations and explanations in the order they were queued) makes it:
//   1. board    Claude writes diagram.py, the diagram panel's code (rules: src/Edu videos/prompts/explanation-diagram-instructions.md);
//               the rest of the board is the same for every video (src/Edu videos/whiteboard/explain_board.py)
//   2. checking a quick layout check (stills, no video): errors or overlaps go back to Claude, at most MAX_FIXES times
//   3. rendering the video (narration, board, joining) -> video.mp4
//   4. done     Rahul watches it on the explanation's page: approve (it joins the upload queue) or reject / make again
// Files: EDU_HOME\explain\<id>\video\ (state.json, explanation.json as approved, diagram.py, status.json, logs, video.mp4).

const LOCAL = process.env.LOCALAPPDATA || "";
const PYTHON = path.join(LOCAL, "RSC Classroom", "chaos", "venv", "Scripts", "python.exe");
const MAKE = path.join(EDU_LIBRARY, "whiteboard", "explain_make.py");
const RULES = path.join(EDU_LIBRARY, "prompts", "explanation-diagram-instructions.md");
const MAX_FIXES = 2;
const MAX_RESPAWNS = 2;

export type ExplainVideoStage = "queued" | "board" | "checking" | "rendering" | "done" | "failed";
export const EXPLAIN_VIDEO_STAGE: Record<ExplainVideoStage, string> = {
  queued: "In the video queue",
  board: "Claude is drawing the diagram",
  checking: "Checking the layout",
  rendering: "Making the video",
  done: "Video ready: review it",
  failed: "Video failed",
};

export type ExplainVideoState = {
  stage: ExplainVideoStage;
  queuedAt: string;
  startedAt?: string;
  fixes: number;
  respawns?: number;
  pid?: number;
  error?: string;
  /** layout warnings still there after the fixes (the video was made anyway) */
  problems?: string[];
  notes?: string;
  decision?: "approved" | "rejected";
  decidedAt?: string;
  seconds?: number;
  updated: string;
};

type PyStatus = { mode?: "still" | "full"; stage?: string; problems?: string[]; error?: string; seconds?: number; updated?: string };

const dirOf = (id: string) => path.join(topicDir(id), "video");
const stateFile = (id: string) => path.join(dirOf(id), "state.json");
export const readVideoState = (id: string) => readJson<ExplainVideoState>(stateFile(id));
function saveState(id: string, s: ExplainVideoState) {
  fs.mkdirSync(dirOf(id), { recursive: true });
  writeJson(stateFile(id), { ...s, updated: new Date().toISOString() });
}
export function explainVideoPath(id: string): string | null {
  const p = path.join(dirOf(id), "video.mp4");
  return fs.existsSync(p) ? p : null;
}

const g = globalThis as unknown as { eduExplainBoard?: Set<string> };
const boardJobs = () => (g.eduExplainBoard ??= new Set());

const alive = (pid?: number) => {
  if (!pid) return false;
  try {
    process.kill(pid, 0);
    return true;
  } catch {
    return false;
  }
};

/** Every approved topic whose explanation is written gets a place in the video queue, in line-up order. Rahul, 11 Dec 2026:
 *  "whichever is approved for video, should be queued to generate video": the text review is optional (edits made before
 *  the video slot are used; the video itself is still reviewed before upload). A topic sent back to be rewritten keeps its
 *  place; one that leaves the line-up (rejected, failed) leaves the queue, only while its video hasn't been started. */
const JOINS: ExplainStatus[] = ["written", "text_ok"];
const KEEPS: ExplainStatus[] = ["written", "text_ok", "writing", "approved"];
export function syncExplainVideos(now = Date.now()) {
  const topics = listTopics().sort((a, b) => (a.order ?? 1e9) - (b.order ?? 1e9));
  topics.forEach((t, k) => {
    const s = readVideoState(t.id);
    if (JOINS.includes(t.status) && !s && getExplanation(t.id)) {
      saveState(t.id, { stage: "queued", queuedAt: new Date(now + k).toISOString(), fixes: 0, updated: "" });
      logEvent("info", `"${t.topic}": explanation written, its video joins the video queue.`, t.id);
    } else if (!KEEPS.includes(t.status) && s?.stage === "queued") {
      fs.rmSync(stateFile(t.id), { force: true });
      logEvent("info", `"${t.topic}": no longer in the line-up, its video left the queue.`, t.id);
    }
  });
}

/** The explanation videos as the video queue lists them. */
export function listExplainVideos() {
  return listTopics().flatMap((t) => {
    const s = readVideoState(t.id);
    if (!s) return [];
    const e = getExplanation(t.id);
    return [{ id: t.id, topic: t.topic, title: e?.title ?? t.topic, state: s, hasVideo: !!explainVideoPath(t.id) }];
  });
}

// ------------------------------------------------------------------ the steps

/** The queue's render slot picked this explanation: freeze the approved text and let Claude draw the diagram. */
export function startExplainVideo(id: string) {
  const s = readVideoState(id);
  const e = getExplanation(id);
  if (!s || !e) throw new Error("That explanation isn't in the video queue.");
  fs.mkdirSync(dirOf(id), { recursive: true });
  writeJson(path.join(dirOf(id), "explanation.json"), e);
  for (const f of ["video.mp4", "status.json", "diagram.py"]) fs.rmSync(path.join(dirOf(id), f), { force: true });
  saveState(id, { ...s, stage: "board", startedAt: new Date().toISOString(), fixes: 0, respawns: 0, error: undefined, problems: undefined, decision: undefined, decidedAt: undefined, pid: undefined });
  void writeDiagram(id, null);
}

function rules() {
  const raw = fs.readFileSync(RULES, "utf8");
  return raw.replace(/<!--[\s\S]*?-->/g, "").trim();
}

const SCHEMA = {
  type: "object",
  properties: { code: { type: "string" }, notes: { type: "string" } },
  required: ["code", "notes"],
  additionalProperties: false,
};

/** Claude writes diagram.py (fix: the problems of the last check, and the code that had them). */
async function writeDiagram(id: string, fix: { problems: string[]; error?: string } | null) {
  if (boardJobs().has(id)) return;
  boardJobs().add(id);
  const t = getTopic(id);
  try {
    const e = readJson<Record<string, unknown> & { steps: { where?: string; board: string; say: string; diagram: string }[] }>(path.join(dirOf(id), "explanation.json"));
    if (!e) throw new Error("explanation.json is missing");
    const steps = e.steps.map((st, k) => ({ function: `step${k + 1}`, where: st.where ?? "proof", board: st.board, narration: st.say, seconds: Math.round(st.say.split(/\s+/).length / 2.5), diagram: st.diagram }));
    const brief = { title: e.title, question: e.question, steps, recap_board: e.recap_board, recap_narration: e.recap_say };
    let user = `Write diagram.py for this explanation video.\n\n${JSON.stringify(brief, null, 1)}`;
    const old = path.join(dirOf(id), "diagram.py");
    if (fix && fs.existsSync(old)) {
      user +=
        `\n\nYour last diagram.py is below. The layout check found these problems; fix them and keep everything else as it is.\n` +
        (fix.error ? `\nIt stopped with an error:\n${fix.error.slice(-2500)}\n` : "") +
        (fix.problems.length ? `\nProblems:\n${fix.problems.slice(0, 40).join("\n")}\n` : "") +
        `\nThe last diagram.py:\n${fs.readFileSync(old, "utf8")}`;
    }
    const raw = await askClaude(rules(), user, SCHEMA, 64000, undefined, { purpose: "Edu explanation video diagram" }); // 32000 cut off a 7-step diagram (Binomial, 11 Dec)
    const out = JSON.parse(raw) as { code: string; notes: string };
    const code = out.code.replace(/^```(?:python)?\s*/i, "").replace(/```\s*$/, "");
    if (!/from explain_kit import \*/.test(code)) throw new Error("Claude's diagram code doesn't use explain_kit.");
    fs.writeFileSync(old, code, "utf8");
    const s = readVideoState(id);
    if (!s || s.stage !== "board") return;                     // taken out of the queue meanwhile
    saveState(id, { ...s, stage: "checking", notes: out.notes, pid: run(id, true) });
    logEvent("info", `"${t?.topic ?? id}": diagram ${fix ? "fixed" : "drawn"} by Claude; checking the layout.`, id);
  } catch (err) {
    const s = readVideoState(id);
    if (s && s.stage === "board") saveState(id, { ...s, stage: "failed", error: `Claude couldn't draw the diagram: ${(err as Error).message}` });
    logEvent("alert", `"${t?.topic ?? id}": the video's diagram couldn't be written (${(err as Error).message}). Press "Make the video again" on its page.`, id);
  } finally {
    boardJobs().delete(id);
  }
}

/** Starts explain_make.py (still: the layout check only) in its own process; returns its pid. */
function run(id: string, still: boolean) {
  fs.rmSync(path.join(dirOf(id), "status.json"), { force: true });
  const args = [MAKE, dirOf(id), ...(still ? ["--still"] : [])];
  const child = spawn(PYTHON, args, { detached: true, stdio: "ignore", windowsHide: true, env: { ...process.env, PYTHONIOENCODING: "utf-8" } });
  child.unref();
  return child.pid;
}

/** Called every minute by the video queue: moves each explanation video on to its next step. */
export function advanceExplainVideos() {
  for (const v of listExplainVideos()) {
    const { id } = v;
    const s = v.state;
    if (s.stage === "board") {
      if (!boardJobs().has(id)) void writeDiagram(id, s.fixes > 0 ? { problems: s.problems ?? [] } : null); // the app restarted mid-way
      continue;
    }
    if (s.stage !== "checking" && s.stage !== "rendering") continue;
    const st = readJson<PyStatus>(path.join(dirOf(id), "status.json"));
    const wantMode = s.stage === "checking" ? "still" : "full";
    const finished = st?.mode === wantMode && (st.stage === "done" || st.stage === "failed");
    if (!finished) {
      if (!alive(s.pid)) {
        // the render process is gone without a result (PC or app restart): start it again, a few times
        if ((s.respawns ?? 0) < MAX_RESPAWNS) {
          saveState(id, { ...s, respawns: (s.respawns ?? 0) + 1, pid: run(id, s.stage === "checking") });
          logEvent("info", `"${v.topic}": the video maker had stopped; started again.`, id);
        } else {
          saveState(id, { ...s, stage: "failed", error: "The video maker stopped unexpectedly (the app or PC restarted?)." });
          logEvent("alert", `"${v.topic}": the video maker stopped unexpectedly. Press "Make the video again" on its page.`, id);
        }
      }
      continue;
    }
    const problems = st?.problems ?? [];
    if (s.stage === "checking") {
      if (st!.stage === "done" && problems.length === 0) {
        saveState(id, { ...s, stage: "rendering", problems: undefined, respawns: 0, pid: run(id, false) });
        logEvent("info", `"${v.topic}": layout OK, making the video.`, id);
      } else if (s.fixes < MAX_FIXES) {
        saveState(id, { ...s, stage: "board", fixes: s.fixes + 1, problems, pid: undefined });
        void writeDiagram(id, { problems, error: st!.stage === "failed" ? st!.error : undefined });
      } else if (st!.stage === "done") {
        // only layout warnings left: make the video anyway and show them on the review page
        saveState(id, { ...s, stage: "rendering", problems, respawns: 0, pid: run(id, false) });
        logEvent("alert", `"${v.topic}": ${problems.length} layout warning(s) left after ${MAX_FIXES} fixes; the video is made anyway, check it.`, id);
      } else {
        saveState(id, { ...s, stage: "failed", error: st!.error ?? "The diagram code failed." });
        logEvent("alert", `"${v.topic}": the diagram code still fails after ${MAX_FIXES} fixes. Press "Make the video again" on its page.`, id);
      }
    } else if (st!.stage === "done" && explainVideoPath(id)) {
      saveState(id, { ...s, stage: "done", seconds: st!.seconds, pid: undefined });
      logEvent("alert", `Explanation video ready to review: "${v.title}".`, id);
    } else {
      saveState(id, { ...s, stage: "failed", error: st!.error ?? "The video couldn't be made.", pid: undefined });
      logEvent("alert", `"${v.topic}": making the video failed. Press "Make the video again" on its page.`, id);
    }
  }
}

// ------------------------------------------------------------------ Rahul's review

export function decideExplainVideo(id: string, decision: "approved" | "rejected") {
  const s = readVideoState(id);
  if (!s || s.stage !== "done" || !explainVideoPath(id)) throw new UserError("There is no finished video to review yet.");
  saveState(id, { ...s, decision, decidedAt: new Date().toISOString() });
}

/** Back to the queue (after a reject, a failure, or a change of the text): made again at the next video slot. */
export function remakeExplainVideo(id: string) {
  const s = readVideoState(id);
  if (!s) throw new UserError("This explanation isn't in the video queue (approve its text first).");
  if (s.stage === "board" || s.stage === "checking" || s.stage === "rendering") throw new UserError("Its video is being made right now.");
  if (alive(s.pid)) throw new UserError("Its video is being made right now.");
  fs.rmSync(path.join(dirOf(id), "video.mp4"), { force: true });
  saveState(id, { stage: "queued", queuedAt: new Date().toISOString(), fixes: 0, updated: "" });
}

/** What YouTube gets for an approved explanation video. */
export function explainYoutube(id: string) {
  const e = readJson<{ youtube_title?: string; youtube_description?: string; tags?: string[]; title: string }>(path.join(dirOf(id), "explanation.json"));
  if (!e) return null;
  return { title: (e.youtube_title || e.title).slice(0, 100), description: (e.youtube_description || e.title).slice(0, 5000), tags: (e.tags ?? []).slice(0, 20) };
}
