import "server-only";
import fs from "node:fs";
import path from "node:path";
import { UserError } from "@/core/action";
import { setThumbnailFile, uploadVideoFile, youtubeConnection, type UploadState } from "@/modules/chaos/youtube";
import { thumbFile, videoFile, makeResult } from "./making";
import { getDraft } from "./planner";
import { getItem, getSettings, itemDir, listItems, logEvent, readJson, updateItem, writeJson, type SatSettings } from "./store";

// Uploading an approved video to the Satisfying channel and scheduling it: it goes up PRIVATE with a
// publish time (YouTube makes it public then), one video per day at settings.publishTime (India time).
// Uploads use the channel's own YouTube connection (Satisfying videos → Settings), never Chaos Creators'.

const IST = 5.5 * 3600_000;
const DAY = 86400_000;

/** The publish slot of the India-time day that contains t. */
export function slotOfDay(t: number, s: SatSettings = getSettings()) {
  const [h, m] = s.publishTime.split(":").map(Number);
  const dayStart = Math.floor((t + IST) / DAY) * DAY - IST; // midnight India time, as UTC ms
  return dayStart + ((h || 0) * 60 + (m || 0)) * 60_000;
}

/** Days (their slot times) that already have a video scheduled or being uploaded. */
function takenSlots() {
  const s = getSettings();
  return new Set(
    listItems()
      .filter((r) => (r.status === "scheduled" || r.status === "uploading") && r.publishAt)
      .map((r) => slotOfDay(Date.parse(r.publishAt!), s)),
  );
}

/** The next free daily slot at least 90 minutes away (YouTube needs time to process the video). */
export function nextFreeSlot(now = Date.now()) {
  const s = getSettings();
  const taken = takenSlots();
  let slot = slotOfDay(now, s);
  while (slot < now + 90 * 60_000 || taken.has(slot)) slot += DAY;
  return slot;
}

const stamp = (t: number) => {
  const s = Math.floor(t);
  const m = Math.floor(s / 60);
  return `${m}:${String(s % 60).padStart(2, "0")}`;
};

export type PublishMeta = { title: string; description: string; tags: string[] };

/** The approved title / description / tags, plus YouTube chapters (one per scene). */
export function publishMeta(id: string): PublishMeta | null {
  const d = getDraft(id);
  if (!d) return null;
  let description = d.description.replace(/[<>]/g, "").trim();
  const r = makeResult(id);
  if (r?.scenes?.length && r.scenes.length >= 2) {
    const ch = [`0:00 Intro`, ...r.scenes.map((s, i) => `${stamp(s.start)} ${i + 1}. ${s.title.replace(/[<>]/g, "")}`)];
    const lines = description.split("\n");
    const tagLine = lines.length && /^\s*#/.test(lines.at(-1)!) ? lines.pop()! : null;
    description = [...lines, "", "Chapters:", ...ch, ...(tagLine ? ["", tagLine] : [])].join("\n");
  }
  return { title: d.title.replace(/[<>]/g, "").trim().slice(0, 100), description: description.slice(0, 5000), tags: d.tags.slice(0, 18) };
}

const uploadFile = (id: string) => path.join(itemDir(id), "youtube.json");
export function getSatUpload(id: string): UploadState | null {
  const u = readJson<UploadState>(uploadFile(id));
  if (u?.state === "uploading" && Date.now() - u.updatedAt > 45_000) return { ...u, state: "error", error: "The upload was interrupted (the app restarted)." };
  return u;
}

const g = globalThis as unknown as { satUploading?: Set<string> };
const uploading = (g.satUploading ??= new Set<string>());
export const isUploadingHere = () => uploading.size > 0;

/** Uploads a ready item now, scheduled for the next free daily slot. Returns at once. */
export function startPublish(id: string, why: string) {
  const item = getItem(id);
  const meta = publishMeta(id);
  if (!item || !meta || uploading.has(id)) return false;
  if (!fs.existsSync(videoFile(id))) {
    updateItem(id, (r) => ({ ...r, status: "failed", failedAt: "ready", error: "The video file is missing." }));
    return false;
  }
  if (!youtubeConnection("satisfy").connected) return false;
  const s = getSettings();
  const publishAt = new Date(nextFreeSlot()).toISOString();
  uploading.add(id);
  updateItem(id, (r) => ({ ...r, status: "uploading", publishAt, uploadAttempts: (r.uploadAttempts ?? 0) + 1 }));
  const when = new Date(publishAt).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  logEvent("info", `Uploading #${item.number} "${meta.title}", to go public ${when} (${why})`, id);
  void (async () => {
    try {
      const st = await uploadVideoFile(
        videoFile(id),
        fs.existsSync(thumbFile(id)) ? thumbFile(id) : null,
        { ...meta, privacy: "private", publishAt, madeForKids: s.madeForKids, useThumbnail: true, categoryId: s.categoryId || "24" },
        (state) => writeJson(uploadFile(id), state),
        "satisfy",
      );
      if (st.state === "done" && st.videoId) {
        updateItem(id, (r) => ({
          ...r,
          status: "scheduled",
          uploadedAt: new Date().toISOString(),
          error: undefined,
          youtube: { videoId: st.videoId!, channelTitle: st.channelTitle, thumbnail: st.thumbnail, thumbnailError: st.thumbnailError },
        }));
        logEvent("alert", `#${item.number} "${meta.title}" is on YouTube, scheduled to go public ${when}. https://studio.youtube.com/video/${st.videoId}/edit`, id);
        if (st.thumbnail === "failed") logEvent("alert", `YouTube didn't take the thumbnail of #${item.number}: ${st.thumbnailError} It is sent again every hour (or use "Send the thumbnail again").`, id);
      } else {
        const giveUp = (getItem(id)?.uploadAttempts ?? 1) >= 3;
        updateItem(id, (r) => ({ ...r, status: giveUp ? "failed" : "ready", failedAt: giveUp ? "ready" : undefined, publishAt: undefined, error: st.error, uploadFailedAt: new Date().toISOString() }));
        logEvent(giveUp ? "error" : "alert", `Upload of #${item.number} failed${giveUp ? " 3 times" : ""}: ${st.error}${giveUp ? "" : " It will try again in 30 minutes."}`, id);
      }
    } finally {
      uploading.delete(id);
    }
  })();
  return true;
}

/** An item stuck in "uploading" after a restart goes back to ready (or on to scheduled if it got there). */
export function checkUploading(id: string) {
  if (uploading.has(id)) return;
  const u = getSatUpload(id);
  if (u?.state === "done" && u.videoId) {
    updateItem(id, (r) => ({ ...r, status: "scheduled", uploadedAt: u.finishedAt ?? new Date().toISOString(), youtube: { videoId: u.videoId!, channelTitle: u.channelTitle } }));
    return;
  }
  if (!u || u.state !== "uploading") updateItem(id, (r) => ({ ...r, status: "ready", publishAt: undefined, error: u?.error ?? "The upload was interrupted." }));
}

// ------------------------------------ thumbnails YouTube refused ------------------------------------
// A new channel can't set custom thumbnails until it is phone-verified (youtube.com/verify).

const THUMB_RETRY_MS = 60 * 60 * 1000;
const sendingThumb = new Set<string>();

export async function resendThumbnail(id: string) {
  const item = getItem(id);
  const videoId = item?.youtube?.videoId;
  if (!item || !videoId) throw new UserError("This video hasn't been uploaded yet.");
  if (!fs.existsSync(thumbFile(id))) throw new UserError("There's no thumbnail file for this video.");
  if (sendingThumb.has(id)) throw new UserError("The thumbnail is being sent already.");
  sendingThumb.add(id);
  const at = new Date().toISOString();
  try {
    await setThumbnailFile(videoId, thumbFile(id), "satisfy");
    updateItem(id, (r) => (r.youtube ? { ...r, youtube: { ...r.youtube, thumbnail: "set", thumbnailError: undefined, thumbTriedAt: at } } : r));
    logEvent("info", `Thumbnail set on YouTube: #${item.number}`, id);
  } catch (e) {
    const msg = e instanceof UserError ? e.message : String(e);
    updateItem(id, (r) => (r.youtube ? { ...r, youtube: { ...r.youtube, thumbnail: "failed", thumbnailError: msg, thumbTriedAt: at } } : r));
    throw e instanceof UserError ? e : new UserError(msg);
  } finally {
    sendingThumb.delete(id);
  }
}

export async function retryThumbnails(now = Date.now()) {
  for (const r of listItems()) {
    const y = r.youtube;
    if (r.status !== "scheduled" || !y?.videoId || y.thumbnail !== "failed") continue;
    if (y.thumbTriedAt && now - Date.parse(y.thumbTriedAt) < THUMB_RETRY_MS) continue;
    try {
      await resendThumbnail(r.id);
    } catch {
      /* still refused: try again in an hour */
    }
  }
}
