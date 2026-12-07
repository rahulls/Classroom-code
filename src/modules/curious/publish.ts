import "server-only";
import fs from "node:fs";
import path from "node:path";
import { UserError } from "@/core/action";
import { uploadVideoFile, youtubeConnection, type UploadState } from "@/modules/chaos/youtube";
import type { Draft } from "./facts-csv";
import { renderDir, thumbFile, videoFile } from "./making";
import { istDay, nextSlot } from "./slots";
import { getDraft, getItem, getSettings, itemDir, listItems, logEvent, pictureCredits, readJson, updateItem, writeJson } from "./store";

// Uploading an approved video to the channel (Curious Facts' own YouTube connection, which may be the
// same channel as Edu videos). The privacy and an optional publish time are chosen on the review page.

const stamp = (t: number) => `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, "0")}`;

/** YouTube chapters for long videos: at 0:00 first, each at least 10 s, at least 3 (else none). */
function chapterLines(id: string, d: Draft): string[] | null {
  const r = readJson<{ duration: number; chapters?: { t: number; kind: string; q?: number }[] }>(path.join(renderDir(id), "result.json"));
  if (!r?.chapters?.length) return null;
  const named = r.chapters.map((c) => ({
    t: c.t,
    title: c.kind === "intro" ? "Intro" : c.kind === "outro" ? "Which fact surprised you?" : `${(c.q ?? 0) + 1}. ${d.facts[c.q ?? 0]?.headline ?? "Fact"}`,
  }));
  named[0] = { ...named[0]!, t: 0 };
  const keep: typeof named = [];
  for (const c of named) {
    if (keep.length && c.t - keep.at(-1)!.t < 10) continue;
    keep.push(c);
  }
  if (keep.length > 1 && r.duration - keep.at(-1)!.t < 10) keep.pop();
  if (keep.length < 3) return null;
  return keep.map((c) => `${stamp(c.t)} ${c.title.replace(/[<>]/g, "").slice(0, 90)}`);
}

export type PublishMeta = { title: string; description: string; tags: string[] };

/** The title, description (with #shorts or chapters) and tags the video is uploaded with. */
export function publishMeta(id: string): PublishMeta | null {
  const d = getDraft(id);
  if (!d) return null;
  let title = d.youtubeTitle.replace(/[<>]/g, "").trim();
  let description = d.youtubeDescription.replace(/[<>]/g, "").trim();
  if (d.format === "short") {
    if (!/#shorts\b/i.test(title) && title.length + 8 <= 100) title += " #shorts";
    if (!/#shorts\b/i.test(`${title}\n${description}`)) description += "\n#shorts";
  } else {
    const ch = chapterLines(id, d);
    if (ch) {
      const lines = description.split("\n");
      const tagLine = lines.length && /^\s*#/.test(lines.at(-1)!) ? lines.pop()! : null;
      description = [...lines, "", "Chapters:", ...ch, ...(tagLine ? ["", tagLine] : [])].join("\n");
    }
  }
  // Free-licence photos (found by Claude on Wikimedia Commons) must be credited: above the hashtags
  const credits = pictureCredits(id, d.facts.length);
  if (credits.length) {
    const lines = description.split("\n");
    const tags: string[] = [];
    while (lines.length && /^\s*#/.test(lines.at(-1)!)) tags.unshift(lines.pop()!);
    description = [...lines, "", "Photo credits:", ...credits, ...(tags.length ? ["", ...tags] : [])].join("\n");
  }
  return { title: title.slice(0, 100), description: description.slice(0, 5000), tags: d.youtubeTags.slice(0, 20) };
}

// ---------------------------------- daily slots ----------------------------------
// One video a day (Rahul, 6 Dec 2026): an approved video is uploaded at once as private with a
// publish time, the next daily slot (Settings → daily time, India time) that has no video yet, so
// YouTube makes them public one per day even when this PC is off.

/** The India-time days that already have a video going (or gone) public. */
function takenDays(exceptId?: string): Set<string> {
  const days = new Set<string>();
  for (const it of listItems()) {
    if (it.id === exceptId || !["uploading", "uploaded"].includes(it.status)) continue;
    const at = it.publishAt ?? it.youtube?.publishAt;
    if (at) days.add(istDay(Date.parse(at)));
    else if (it.youtube?.privacy === "public" && it.uploadedAt) days.add(istDay(Date.parse(it.uploadedAt)));
  }
  return days;
}

/** The next free daily slot (ISO), at least 30 minutes from now. */
export const nextDailySlot = (exceptId?: string, now = Date.now()) => nextSlot(takenDays(exceptId), getSettings().dailyTime, now);

/** "Sun 7 Dec, 6:00 pm" in India time. */
export const istLabel = (iso: string) =>
  new Date(iso).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", weekday: "short", day: "numeric", month: "short", hour: "numeric", minute: "2-digit", hour12: true });

const uploadFile = (id: string) => path.join(itemDir(id), "youtube.json");
export function getUpload(id: string): UploadState | null {
  const u = readJson<UploadState>(uploadFile(id));
  if (u?.state === "uploading" && Date.now() - u.updatedAt > 45_000) return { ...u, state: "error", error: "The upload was interrupted (the app restarted). Try again." };
  return u;
}

const g = globalThis as unknown as { curiousUploading?: Set<string> };
const uploading = (g.curiousUploading ??= new Set<string>());

/** Starts the upload (returns at once; progress is in youtube.json and the page refreshes). */
export function startUpload(id: string, opts: { privacy: "private" | "unlisted" | "public"; publishAt?: string }) {
  const item = getItem(id);
  const meta = publishMeta(id);
  if (!item || !meta) throw new UserError("That video no longer exists.");
  if (uploading.has(id)) throw new UserError("It is being uploaded already.");
  if (!youtubeConnection("curious").connected) throw new UserError("Connect the YouTube channel first (Curious Facts → Settings).");
  if (!fs.existsSync(videoFile(id))) throw new UserError("The video file is missing. Make the video again.");
  if (meta.title.length < 3) throw new UserError("Give the video a YouTube title first.");
  const s = getSettings();
  const thumb = thumbFile(id);
  if (fs.existsSync(thumb) && fs.statSync(thumb).size > 2 * 1024 * 1024) throw new UserError("The thumbnail is over 2 MB (YouTube's limit). Upload a smaller one.");
  uploading.add(id);
  updateItem(id, (r) => ({ ...r, status: "uploading", approvedAt: new Date().toISOString(), publishAt: opts.publishAt, error: undefined, failedAt: undefined }));
  logEvent("info", `Uploading #${item.number}: ${meta.title}`, id);
  void uploadVideoFile(
    videoFile(id),
    fs.existsSync(thumb) ? thumb : null,
    { ...meta, privacy: opts.privacy, publishAt: opts.publishAt, madeForKids: s.madeForKids, useThumbnail: true, categoryId: s.categoryId },
    (st) => writeJson(uploadFile(id), st),
    "curious",
  )
    .then((st) => {
      if (st.state === "done" && st.videoId) {
        updateItem(id, (r) => ({
          ...r,
          status: "uploaded",
          uploadedAt: st.finishedAt,
          youtube: { videoId: st.videoId!, channelTitle: st.channelTitle, privacy: opts.publishAt ? "scheduled" : opts.privacy, publishAt: opts.publishAt, thumbnail: st.thumbnail, thumbnailError: st.thumbnailError },
        }));
        logEvent(st.thumbnail === "failed" ? "alert" : "info", `Uploaded #${item.number} (${st.videoId})${st.thumbnail === "failed" ? `, but the thumbnail failed: ${st.thumbnailError}` : ""}`, id);
      } else {
        updateItem(id, (r) => ({ ...r, status: "failed", failedAt: "uploading", error: st.error ?? "The upload failed." }));
        logEvent("error", `Upload of #${item.number} failed: ${st.error}`, id);
      }
    })
    .finally(() => uploading.delete(id));
}

/** After an app restart mid-upload: the item says "uploading" but nothing runs. */
export function checkUpload(id: string) {
  const item = getItem(id);
  if (item?.status !== "uploading" || uploading.has(id)) return;
  const u = getUpload(id);
  if (u && u.state === "uploading") return; // still beating (another server process)
  updateItem(id, (r) => ({ ...r, status: "failed", failedAt: "uploading", error: u?.error ?? "The upload was interrupted. Try again." }));
}
