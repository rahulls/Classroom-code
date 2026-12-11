import "server-only";
import fs from "node:fs";
import path from "node:path";
import { DEFAULT_CATEGORY } from "@/modules/chaos/csv";
import { uploadVideoFile, youtubeConnection } from "@/modules/chaos/youtube";
import { EDU_HOME, logEvent, readJson, writeJson } from "./store";
import { type EquationView, type Stage, listEquations, startRender, videoPath } from "./equations";
import { advanceExplainVideos, explainVideoPath, explainYoutube, listExplainVideos, startExplainVideo, syncExplainVideos, type ExplainVideoStage } from "./explain-video";

// The Edu video queue: equation videos AND explanation videos (Rahul, 11 Dec: "add them in existing queue";
// explain-video.ts makes an explanation's video in several steps, this queue only gives it its slot).
//  - Every equation goes into the queue when it is created (status queued).
//  - One render starts every 6 hours, oldest queued first. Never two at once.
//  - One upload every 18 hours: the oldest APPROVED video goes to the Edu channel as PRIVATE.
//    Nothing unreviewed is uploaded. If nothing is approved at the slot, the slot is skipped.
// Checked once a minute by the Edu scheduler (scheduler.ts). Times are kept in queue.json, so a restart does not reset them.

const HOUR = 3600_000;
export const RENDER_EVERY_MS = 6 * HOUR;
export const UPLOAD_EVERY_MS = 18 * HOUR;
const UPLOAD_STUCK_MS = 3 * HOUR;
const RENDERING: EquationView["stage"][] = ["checking", "picture", "sound", "joining"];

type Uploaded = { videoId: string; at: string; channelTitle?: string };
type QueueFile = {
  lastRenderAt?: string;
  lastUploadAt?: string;
  uploaded: Record<string, Uploaded>;
  uploading?: { id: string; startedAt: string };
};

const QUEUE_FILE = () => path.join(EDU_HOME, "equations", "queue.json");
const loadQueue = (): QueueFile => readJson<QueueFile>(QUEUE_FILE()) ?? { uploaded: {} };
const saveQueue = (q: QueueFile) => writeJson(QUEUE_FILE(), q);

const g = globalThis as unknown as { eduEqUploading?: boolean };

/** One video of the queue: an equation video or an explanation video, in the equation's terms. */
export type QueueVideo = Pick<EquationView, "id" | "title" | "stage" | "error" | "hasVideo" | "decision" | "created"> & {
  kind: "equation" | "explanation";
  /** its page (review, approve) */
  href: string;
  equation?: EquationView;
};

const STAGE_OF: Record<ExplainVideoStage, Stage> = { queued: "queued", board: "checking", checking: "checking", rendering: "picture", done: "done", failed: "failed" };

function allVideos(): QueueVideo[] {
  const eq: QueueVideo[] = listEquations().map((v) => ({ id: v.id, title: v.title, stage: v.stage, error: v.error, hasVideo: v.hasVideo, decision: v.decision, created: v.created, kind: "equation", href: `/edu/equations/${v.id}`, equation: v }));
  const ex: QueueVideo[] = listExplainVideos().map((v) => ({
    id: v.id,
    title: v.title,
    stage: STAGE_OF[v.state.stage],
    error: v.state.error ?? null,
    hasVideo: v.hasVideo,
    decision: v.state.decision ?? null,
    created: v.state.queuedAt,
    kind: "explanation",
    href: `/edu/explain/${v.id}`,
  }));
  return [...eq, ...ex];
}

const byCreated = (a: QueueVideo, b: QueueVideo) => a.created.localeCompare(b.created);

export type QueueSnapshot = {
  renderEveryHours: number;
  uploadEveryHours: number;
  lastRenderAt: string | null;
  nextRenderAt: string | null;
  lastUploadAt: string | null;
  nextUploadAt: string | null;
  rendering: QueueVideo | null;
  queued: QueueVideo[];
  ready: QueueVideo[];
  approved: QueueVideo[];
  uploaded: (QueueVideo & { youtube: Uploaded })[];
  uploading: QueueVideo | null;
  connected: boolean;
};

export function queueSnapshot(now = Date.now()): QueueSnapshot {
  const q = loadQueue();
  const all = allVideos();
  const queued = all.filter((v) => v.stage === "queued").sort(byCreated);
  const rendering = all.find((v) => RENDERING.includes(v.stage)) ?? null;
  const ready = all.filter((v) => v.stage === "done" && v.hasVideo && v.decision === null).sort(byCreated);
  const approved = all.filter((v) => v.decision === "approved" && v.hasVideo && !q.uploaded[v.id]).sort(byCreated);
  const uploaded = all
    .flatMap((v) => {
      const y = q.uploaded[v.id];
      return y ? [{ ...v, youtube: y }] : [];
    })
    .sort((a, b) => b.youtube.at.localeCompare(a.youtube.at));
  const uploading = q.uploading ? all.find((v) => v.id === q.uploading!.id) ?? null : null;
  const nextRender = q.lastRenderAt ? new Date(Date.parse(q.lastRenderAt) + RENDER_EVERY_MS).toISOString() : null;
  const nextUpload = q.lastUploadAt ? new Date(Date.parse(q.lastUploadAt) + UPLOAD_EVERY_MS).toISOString() : null;
  return {
    renderEveryHours: RENDER_EVERY_MS / HOUR,
    uploadEveryHours: UPLOAD_EVERY_MS / HOUR,
    lastRenderAt: q.lastRenderAt ?? null,
    nextRenderAt: nextRender ?? new Date(now).toISOString(),
    lastUploadAt: q.lastUploadAt ?? null,
    nextUploadAt: nextUpload ?? new Date(now).toISOString(),
    rendering,
    queued,
    ready,
    approved,
    uploaded,
    uploading,
    connected: youtubeConnection("edu").connected,
  };
}

/** Called once a minute by the Edu scheduler. Starts at most one render and at most one upload per slot. */
export async function tickEquations(now = Date.now()) {
  // explanation videos: newly approved texts join the queue; those being made move on a step
  syncExplainVideos(now);
  advanceExplainVideos();
  const q = loadQueue();
  const all = allVideos();

  // a stuck upload (the app restarted during it) is cleared after a while
  if (q.uploading && now - Date.parse(q.uploading.startedAt) > UPLOAD_STUCK_MS && !g.eduEqUploading) {
    logEvent("alert", "An Edu video upload was interrupted (the app restarted). It will be tried again at the next upload slot.", q.uploading.id);
    delete q.uploading;
    saveQueue(q);
  }

  // RENDER slot: every six hours, the oldest queued video (equation or explanation)
  const busy = all.some((v) => RENDERING.includes(v.stage));
  const renderDue = !q.lastRenderAt || now - Date.parse(q.lastRenderAt) >= RENDER_EVERY_MS;
  if (!busy && renderDue) {
    const next = all.filter((v) => v.stage === "queued").sort(byCreated)[0];
    if (next) {
      try {
        if (next.kind === "explanation") startExplainVideo(next.id);
        else {
          const folder = path.join(EDU_HOME, "equations", next.id);
          fs.writeFileSync(path.join(folder, "status.json"), JSON.stringify({ stage: "checking", updated: new Date(now).toISOString() }), "utf8");
          startRender(folder);
        }
        logEvent("info", `Started making "${next.title}" (${next.kind} video; video slot, every ${RENDER_EVERY_MS / HOUR} h).`, next.id);
      } catch (e) {
        logEvent("alert", `Couldn't start "${next.title}": ${(e as Error).message}`, next.id);
      }
      q.lastRenderAt = new Date(now).toISOString();
      saveQueue(q);
    }
  }

  // UPLOAD slot: every eighteen hours, the oldest approved video, private
  const uploadDue = !q.lastUploadAt || now - Date.parse(q.lastUploadAt) >= UPLOAD_EVERY_MS;
  if (uploadDue && !q.uploading && !g.eduEqUploading) {
    const next = all.filter((v) => v.decision === "approved" && v.hasVideo && !q.uploaded[v.id]).sort(byCreated)[0];
    if (next) {
      if (!youtubeConnection("edu").connected) {
        logEvent("alert", `Couldn't upload "${next.title}": the Edu channel's YouTube isn't connected (Edu videos → Settings). It stays in the queue.`, next.id);
        return;
      }
      q.lastUploadAt = new Date(now).toISOString();
      q.uploading = { id: next.id, startedAt: new Date(now).toISOString() };
      saveQueue(q);
      void uploadOne(next);
    } else {
      // nothing approved at this slot: skip it (logged) and wait for the next slot
      q.lastUploadAt = new Date(now).toISOString();
      saveQueue(q);
      logEvent("info", "Upload slot skipped: no approved video (equation or explanation) was waiting.");
    }
  }
}

async function uploadOne(v: QueueVideo) {
  g.eduEqUploading = true;
  try {
    const file = v.kind === "explanation" ? explainVideoPath(v.id) : videoPath(v.id);
    if (!file) throw new Error("the video file is missing");
    const ex = v.kind === "explanation" ? explainYoutube(v.id) : null;
    const eq = v.equation;
    logEvent("info", `Uploading "${v.title}" to the Edu channel as private`, v.id);
    const st = await uploadVideoFile(
      file,
      null,
      {
        title: (ex?.title ?? v.title).slice(0, 100),
        description: (ex?.description ?? `${v.title}\n\ny = ${eq?.expr ?? ""}, for x from ${eq?.xMin ?? ""} to ${eq?.xMax ?? ""}.\n\nMade with RSC Classroom, Edu videos.`).slice(0, 5000),
        tags: ex?.tags.length ? ex.tags : ["maths", "equation", "graph", "axis crossings"],
        privacy: "private",
        madeForKids: false,
        useThumbnail: false,
        categoryId: DEFAULT_CATEGORY,
      },
      () => undefined,
      "edu",
    );
    const q = loadQueue();
    if (st.state === "done" && st.videoId) {
      q.uploaded[v.id] = { videoId: st.videoId, at: new Date().toISOString(), channelTitle: st.channelTitle };
      logEvent("info", `Uploaded "${v.title}" as private (${st.videoId}).`, v.id);
    } else {
      logEvent("alert", `Upload of "${v.title}" failed: ${st.error ?? "unknown error"}. It stays approved for the next slot.`, v.id);
    }
    delete q.uploading;
    saveQueue(q);
  } catch (e) {
    const q = loadQueue();
    delete q.uploading;
    saveQueue(q);
    logEvent("alert", `Upload of "${v.title}" failed: ${(e as Error).message}. It stays approved for the next slot.`, v.id);
  } finally {
    g.eduEqUploading = false;
  }
}
