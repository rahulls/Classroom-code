import "server-only";
import fs from "node:fs";
import { revalidatePath } from "next/cache";
import { z } from "zod";
import { UserError, defineAction } from "@/core/action";
import { audit } from "@/core/audit";
import { disconnect } from "@/modules/chaos/youtube";
import { SCENES, SCENE_TYPES } from "./catalog";
import { addSceneSuggestion, isUsable, sceneReviews, seeSuggestions, setSceneReview, withdrawSuggestion } from "./scene-review";
import { canvaThumbnail, frameThumbnail, needsVideoReview, startPreview, stopMaking, videoFile } from "./making";
import { getDraft, saveDraft } from "./planner";
import { resendThumbnail } from "./publish";
import { isPlanning, planNow } from "./scheduler";
import { dismissEvents, getItem, getSettings, logEvent, saveSettings, updateItem, type ItemStatus } from "./store";

// Satisfying videos (owner only, like Chaos Creators and Edu videos: nothing to do with the classroom).
const PERMISSION = "settings.manage" as const;
const id = z.string().regex(/^[a-z0-9]{6,40}$/);
const bool = z.preprocess((v) => v === "on" || v === "true" || v === true, z.boolean());

const done = (message: string) => {
  revalidatePath("/satisfy", "layout");
  return { ok: true as const, message };
};

function mustBe(itemId: string, allowed: ItemStatus[], what: string) {
  const r = getItem(itemId);
  if (!r) throw new UserError("That video no longer exists.");
  if (!allowed.includes(r.status)) throw new UserError(`You can't ${what} now: it is "${r.status.replace("_", " ")}".`);
  return r;
}

// ------------------------------------ the schedule ------------------------------------

export const startScheduleAction = defineAction({
  permission: PERMISSION,
  schema: z.object({}),
  run: async (_i, { user }) => {
    saveSettings({ paused: false, startedAt: getSettings().startedAt ?? new Date().toISOString() });
    logEvent("info", "Schedule started");
    await audit({ action: "satisfy.schedule.start", actor: user, entity: "satisfy", entityId: "schedule" });
    return done("Started: the first prompt is written within a minute or two.");
  },
});

export const pauseScheduleAction = defineAction({
  permission: PERMISSION,
  schema: z.object({}),
  run: async (_i, { user }) => {
    saveSettings({ paused: true });
    logEvent("info", "Schedule paused");
    await audit({ action: "satisfy.schedule.pause", actor: user, entity: "satisfy", entityId: "schedule" });
    return done("Paused. Videos already scheduled on YouTube still go public at their time.");
  },
});

export const planNowAction = defineAction({
  permission: PERMISSION,
  schema: z.object({}),
  run: async () => {
    if (isPlanning()) throw new UserError("A prompt is being written already: wait a minute.");
    void planNow();
    return done("Claude is writing a new prompt (about a minute). Refresh to see it.");
  },
});

// ------------------------------------ one video ------------------------------------

export const approvePromptAction = defineAction({
  permission: PERMISSION,
  schema: z.object({ id }),
  run: async ({ id }) => {
    const r = mustBe(id, ["prompt_review"], "approve the prompt");
    updateItem(id, (x) => ({ ...x, status: "approved", promptApprovedAt: new Date().toISOString() }));
    logEvent("info", `Prompt approved: #${r.number}`, id);
    return done(getSettings().paused ? "Approved. The schedule is paused: press Start on the dashboard to make it." : "Approved: it is made as soon as the engine is free.");
  },
});

export const changePromptAction = defineAction({
  permission: PERMISSION,
  schema: z.object({ id, note: z.string().trim().min(3, "Say what to change").max(1500) }),
  run: async ({ id, note }) => {
    const r = mustBe(id, ["prompt_review", "approved", "failed"], "change the prompt");
    updateItem(id, (x) => ({ ...x, changeNote: note, promptApprovedAt: undefined }));
    logEvent("info", `Asked for a new version of #${r.number}: ${note}`, id);
    void planNow(id);
    return done("Claude is rewriting the prompt (about a minute). Refresh to see it.");
  },
});

export const rejectAction = defineAction({
  permission: PERMISSION,
  schema: z.object({ id, reason: z.string().trim().max(500).optional() }),
  run: async ({ id, reason }) => {
    const r = mustBe(id, ["prompt_review", "approved", "review", "ready", "failed"], "reject it");
    stopMaking(id);
    updateItem(id, (x) => ({ ...x, status: "rejected", rejectReason: reason || undefined, pid: undefined }));
    logEvent("info", `Rejected #${r.number}${reason ? `: ${reason}` : ""}`, id);
    return done("Rejected. A new prompt is planned in its place.");
  },
});

function moveOnIfApproved(itemId: string) {
  updateItem(itemId, (x) => {
    if (x.status !== "review") return x;
    const videoOk = !x.needsVideoReview || !!x.videoApprovedAt;
    return videoOk && x.metaApprovedAt ? { ...x, status: "ready" } : x;
  });
}

export const saveMetaAction = defineAction({
  permission: PERMISSION,
  schema: z.object({
    id,
    title: z.string().trim().min(5, "Give it a title").max(100, "At most 100 characters"),
    description: z.string().trim().min(10, "Write a description").max(4500),
    tags: z.string().trim().max(500).optional(),
    approve: bool,
  }),
  run: async ({ id, title, description, tags, approve }) => {
    const r = mustBe(id, ["prompt_review", "approved", "making", "review", "ready", "failed"], "change the title");
    const d = getDraft(id);
    if (!d) throw new UserError("This video has no plan yet.");
    const tagList = (tags ?? "")
      .split(",")
      .map((t) => t.replace(/[<>#]/g, "").trim())
      .filter(Boolean)
      .slice(0, 18);
    saveDraft(id, { ...d, title: title.replace(/[<>]/g, ""), description: description.replace(/[<>]/g, ""), tags: tagList });
    updateItem(id, (x) => ({ ...x, title, metaApprovedAt: approve ? new Date().toISOString() : x.metaApprovedAt }));
    if (approve) {
      moveOnIfApproved(id);
      logEvent("info", `Title and description approved: #${r.number}`, id);
    }
    return done(approve ? "Saved and approved." : "Saved.");
  },
});

export const approveVideoAction = defineAction({
  permission: PERMISSION,
  schema: z.object({ id }),
  run: async ({ id }) => {
    const r = mustBe(id, ["review"], "approve the video");
    updateItem(id, (x) => ({ ...x, videoApprovedAt: new Date().toISOString() }));
    moveOnIfApproved(id);
    logEvent("info", `Video approved: #${r.number}`, id);
    const left = needsVideoReview();
    return done(`Approved.${getItem(id)?.metaApprovedAt ? " It is uploaded and scheduled by itself." : " Approve the title and description too."}${left ? "" : " From now on finished videos go up without waiting for you."}`);
  },
});

export const remakeAction = defineAction({
  permission: PERMISSION,
  schema: z.object({ id }),
  run: async ({ id }) => {
    const r = mustBe(id, ["review", "ready", "failed"], "make it again");
    if (r.status === "failed" && r.failedAt === "planning") throw new UserError("Use Try again: this one has no prompt yet.");
    stopMaking(id);
    updateItem(id, (x) => ({ ...x, status: "approved", videoApprovedAt: undefined, error: undefined, failedAt: undefined }));
    logEvent("info", `Making #${r.number} again`, id);
    return done("It is made again (new random details, same prompt) as soon as the engine is free.");
  },
});

export const retryAction = defineAction({
  permission: PERMISSION,
  schema: z.object({ id }),
  run: async ({ id }) => {
    const r = mustBe(id, ["failed"], "try again");
    if (r.failedAt === "planning" || !getDraft(id)) {
      void planNow(id);
      return done("Claude is writing the prompt again.");
    }
    const back: ItemStatus = r.failedAt === "ready" ? (fs.existsSync(videoFile(id)) ? "ready" : "approved") : "approved";
    updateItem(id, (x) => ({ ...x, status: back, error: undefined, failedAt: undefined, uploadAttempts: 0, uploadFailedAt: undefined }));
    return done(back === "ready" ? "It will be uploaded again." : "It will be made again.");
  },
});

export const frameThumbAction = defineAction({
  permission: PERMISSION,
  schema: z.object({ id }),
  run: async ({ id }) => {
    mustBe(id, ["review", "ready", "failed"], "change the thumbnail");
    try {
      frameThumbnail(id);
    } catch (e) {
      throw new UserError(`Couldn't make it: ${e instanceof Error ? e.message : String(e)}`);
    }
    return done("The thumbnail is now a frame of the video.");
  },
});

export const canvaThumbAction = defineAction({
  permission: PERMISSION,
  schema: z.object({ id }),
  run: async ({ id }) => {
    mustBe(id, ["review", "ready", "failed"], "change the thumbnail");
    const ok = await canvaThumbnail(id);
    if (!ok) throw new UserError("Canva couldn't make it (see the alert on the dashboard).");
    return done("Canva made a new thumbnail.");
  },
});

export const resendThumbAction = defineAction({
  permission: PERMISSION,
  schema: z.object({ id }),
  run: async ({ id }) => {
    await resendThumbnail(id);
    return done("YouTube took the thumbnail.");
  },
});

// ------------------------------------ settings ------------------------------------

export const saveSettingsAction = defineAction({
  permission: PERMISSION,
  schema: z.object({
    publishTime: z.string().regex(/^([01]\d|2[0-3]):[0-5]\d$/, "Use HH:MM, e.g. 18:00"),
    keepAhead: z.coerce.number().int().min(1).max(10),
    makeEveryHours: z.coerce.number().min(0).max(48),
    minutes: z.coerce.number().min(4).max(15),
    fps: z.enum(["30", "60"]),
    reviewFirst: z.coerce.number().int().min(0).max(30),
    watchAll: bool,
    keepDays: z.coerce.number().int().min(0).max(365),
    canvaThumbnail: bool,
    madeForKids: bool,
    categoryId: z.enum(["24", "28", "27", "22", "1", "10"]),
    channelName: z.string().trim().max(60).optional(),
    plannerNotes: z.string().trim().max(1000).optional(),
    scenes: z.array(z.enum(SCENE_TYPES as [string, ...string[]])).optional(),
  }),
  run: async (i, { user }) => {
    const scenes = i.scenes ?? [];
    if (scenes.length && scenes.length < 3) throw new UserError("Tick at least 3 scene types (or none for all).");
    saveSettings({
      publishTime: i.publishTime,
      keepAhead: i.keepAhead,
      makeEveryHours: i.makeEveryHours,
      minutes: i.minutes,
      fps: i.fps === "30" ? 30 : 60,
      reviewFirst: i.reviewFirst,
      watchAll: i.watchAll,
      keepDays: i.keepDays,
      canvaThumbnail: i.canvaThumbnail,
      madeForKids: i.madeForKids,
      categoryId: i.categoryId,
      channelName: i.channelName ?? "",
      plannerNotes: i.plannerNotes ?? "",
      scenes: scenes.length >= SCENES.filter((x) => isUsable(x, sceneReviews())).length ? [] : scenes,
    });
    await audit({ action: "satisfy.settings.save", actor: user, entity: "satisfy", entityId: "settings" });
    return done("Saved.");
  },
});

export const disconnectYoutubeAction = defineAction({
  permission: PERMISSION,
  schema: z.object({}),
  run: async (_i, { user }) => {
    await disconnect("satisfy");
    await audit({ action: "satisfy.youtube.disconnect", actor: user, entity: "satisfy_youtube", entityId: "channel" });
    return done("Disconnected.");
  },
});

export const previewSceneAction = defineAction({
  permission: PERMISSION,
  schema: z.object({ type: z.enum(SCENE_TYPES as [string, ...string[]]) }),
  run: async ({ type }) => {
    try {
      if (!startPreview(type)) throw new UserError("That preview is being made already.");
    } catch (e) {
      if (e instanceof UserError) throw e;
      throw new UserError(e instanceof Error ? e.message : String(e));
    }
    return done("Making a 20-second preview (about half a minute).");
  },
});

export const dismissAlertsAction = defineAction({
  permission: PERMISSION,
  schema: z.object({ ids: z.array(z.string().max(60)).max(500) }),
  run: async ({ ids }) => {
    dismissEvents(ids);
    return done("Cleared.");
  },
});


// ------------------------------------ new scenes: Rahul's review ------------------------------------

export const reviewSceneAction = defineAction({
  permission: PERMISSION,
  schema: z.object({ type: z.enum(SCENE_TYPES as [string, ...string[]]), decision: z.enum(["approved", "rejected", "undo"]), note: z.string().trim().max(300).optional() }),
  run: async (i, { user }) => {
    setSceneReview(i.type, i.decision, i.note);
    await audit({ action: `satisfy.scene.${i.decision}`, actor: user, entity: "satisfy", entityId: i.type });
    return done(i.decision === "approved" ? "Approved: Claude can use it from the next plan." : i.decision === "rejected" ? "Left out." : "Back to review.");
  },
});

export const suggestSceneAction = defineAction({
  permission: PERMISSION,
  schema: z.object({ type: z.enum(SCENE_TYPES as [string, ...string[]]), text: z.string().trim().min(3, "Write what you'd like changed.").max(600) }),
  run: async (i, { user }) => {
    addSceneSuggestion(i.type, i.text);
    await audit({ action: "satisfy.scene.suggest", actor: user, entity: "satisfy", entityId: i.type });
    return done("Suggestion saved. Ask Claude to apply your scene suggestions; it gets a ✓ here when done.");
  },
});

export const sceneSuggestionAction = defineAction({
  permission: PERMISSION,
  schema: z.object({ type: z.enum(SCENE_TYPES as [string, ...string[]]), op: z.enum(["seen", "withdraw"]), id: z.string().regex(/^[a-z0-9]{4,30}$/).optional() }),
  run: async (i) => {
    if (i.op === "seen") {
      seeSuggestions(i.type);
      return done("Marked as reviewed.");
    }
    if (!i.id || !withdrawSuggestion(i.id)) throw new UserError("That suggestion is already being handled.");
    return done("Suggestion withdrawn.");
  },
});
