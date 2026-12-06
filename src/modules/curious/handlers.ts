import "server-only";
import fs from "node:fs";
import { revalidatePath } from "next/cache";
import { z } from "zod";
import { UserError, defineAction } from "@/core/action";
import { audit } from "@/core/audit";
import { MAX_CSV_BYTES, parseTags, YT_DESCRIPTION_MAX, YT_TITLE_MAX } from "@/modules/chaos/csv";
import { disconnect } from "@/modules/chaos/youtube";
import { VOICES } from "./voices";
import { checkDraft, FORMATS, isFormat, LIMITS, parseCuriousCsv, type Draft, type Fact } from "./facts-csv";
import { missingPictures, redesignThumbnail, startMaking, stopMaking, fitThumbnail } from "./making";
import { istLabel, nextDailySlot, startUpload } from "./publish";
import {
  addItem,
  backgroundFile,
  saveBackground,
  deleteItem,
  getDraft,
  getItem,
  getSettings,
  logEvent,
  ownThumbFile,
  LOOKS,
  MAX_LOGO_BYTES,
  MAX_PICTURE_BYTES,
  removeLogo,
  removePicture,
  reorderPictures,
  saveDraft,
  saveLogo,
  savePicture,
  saveSettings,
  updateItem,
  type ItemStatus,
} from "./store";
import { isWriting, replaceFact, writeFacts } from "./writer";

// Curious Facts (owner only, like Chaos Creators, Edu videos and Satisfying videos).
const PERMISSION = "settings.manage" as const;
const id = z.string().regex(/^[a-z0-9]{6,40}$/);
const bool = z.preprocess((v) => v === "on" || v === "true" || v === true, z.boolean());
const list = z.preprocess((v) => (Array.isArray(v) ? v : v == null ? [] : [v]), z.array(z.string()));

const done = (message: string) => {
  revalidatePath("/curious", "layout");
  return { ok: true as const, message };
};

function mustBe(itemId: string, allowed: ItemStatus[], what: string) {
  const r = getItem(itemId);
  if (!r) throw new UserError("That video no longer exists.");
  if (!allowed.includes(r.status)) throw new UserError(`You can't ${what} now: it is "${r.status}".`);
  return r;
}

const picture = z
  .instanceof(File, { message: "Choose a picture" })
  .refine((f) => f.size > 0, "Choose a picture")
  .refine((f) => f.size <= MAX_PICTURE_BYTES, "The picture must be under 11 MB")
  .refine((f) => /\.(png|jpe?g|webp)$/i.test(f.name), "Use a .jpg, .png or .webp picture");

// ------------------------------------ new videos ------------------------------------

export const newVideoAction = defineAction({
  permission: PERMISSION,
  schema: z.object({
    kind: z.string().regex(/^(short|long)-\d{1,2}$/, "Choose the kind of video"),
    topic: z.string().trim().max(200, "At most 200 characters").optional(),
  }),
  run: async ({ kind, topic }, { user }) => {
    const [format, n] = kind.split("-") as [string, string];
    if (!isFormat(format) || !FORMATS[format].counts.includes(Number(n))) throw new UserError("Choose the kind of video.");
    const it = addItem({ format, count: Number(n), topic: topic ?? "", status: "writing" });
    logEvent("info", `New ${format === "short" ? "Short" : "long video"} #${it.number}${topic ? ` about ${topic}` : ""}: Claude is writing the facts`, it.id);
    await audit({ action: "curious.video.new", actor: user, entity: "curious", entityId: it.id, after: { format, count: Number(n), topic } });
    void writeFacts(it.id);
    return done(`Claude is writing video #${it.number} (about a minute). It appears below when ready.`);
  },
});

export const uploadCsvAction = defineAction({
  permission: PERMISSION,
  schema: z.object({
    file: z
      .instanceof(File, { message: "Choose the CSV file" })
      .refine((f) => f.size > 0 && f.size <= MAX_CSV_BYTES, "Choose a CSV file under 2 MB")
      .refine((f) => /\.csv$/i.test(f.name), "Use a .csv file"),
    format: z.enum(["short", "long"]),
  }),
  run: async ({ file, format }) => {
    const { draft, issues } = parseCuriousCsv(await file.text(), format);
    const errors = issues.filter((i) => i.level === "error");
    if (errors.length) throw new UserError(errors.map((e) => (e.row ? `Row ${e.row}: ${e.message}` : e.message)).join(" "));
    const it = addItem({ format: draft.format, count: draft.facts.length, topic: "", status: "facts", fromCsv: file.name });
    saveDraft(it.id, draft);
    logEvent("info", `Video #${it.number} from ${file.name} (${draft.facts.length} facts)`, it.id);
    const warn = issues.length;
    return done(`Video #${it.number} made from the CSV: ${draft.facts.length} fact${draft.facts.length > 1 ? "s" : ""} to approve${warn ? ` (${warn} note${warn > 1 ? "s" : ""} on its page)` : ""}.`);
  },
});

// ------------------------------------ the facts ------------------------------------

export const rewriteAction = defineAction({
  permission: PERMISSION,
  schema: z.object({ id, note: z.string().trim().max(1500).optional() }),
  run: async ({ id, note }) => {
    const r = mustBe(id, ["facts", "failed"], "rewrite the facts");
    if (isWriting(id)) throw new UserError("Claude is writing it already.");
    if (r.status === "failed" && r.failedAt !== "writing") throw new UserError("Only facts that failed to be written can be written again here.");
    void writeFacts(id, note || undefined);
    return done(note ? "Claude is rewriting the facts with your note (about a minute)." : "Claude is writing the facts again (about a minute).");
  },
});

export const replaceFactAction = defineAction({
  permission: PERMISSION,
  schema: z.object({ id, n: z.coerce.number().int().min(1).max(15), note: z.string().trim().max(500).optional() }),
  run: async ({ id, n, note }) => {
    mustBe(id, ["facts", "pictures", "review", "failed"], "change a fact");
    const f = await replaceFact(id, n, note || undefined);
    removePicture(id, n);
    logEvent("info", `Fact ${n} replaced: ${f.headline}`, id);
    return done(`New fact ${n}: “${f.headline}”. Its old picture was removed.`);
  },
});

function factsFrom(input: { headline: string[]; detail: string[]; narration: string[]; imageTitle: string[]; imagePrompt: string[]; source: string[] }): Fact[] {
  const cut = (s: string | undefined, n: number) => (s ?? "").replace(/\s+/g, " ").trim().slice(0, n);
  return input.headline.map((h, i) => ({
    headline: cut(h, LIMITS.headline),
    detail: cut(input.detail[i], LIMITS.detail),
    narration: cut(input.narration[i], LIMITS.narration),
    imageTitle: cut(input.imageTitle[i], LIMITS.imageTitle),
    imagePrompt: cut(input.imagePrompt[i], LIMITS.imagePrompt),
    source: cut(input.source[i], LIMITS.source),
  }));
}

export const saveFactsAction = defineAction({
  permission: PERMISSION,
  schema: z.object({
    id,
    intent: z.enum(["save", "approve"]).default("save"),
    badge: z.string().trim().max(LIMITS.badge, `Badge: at most ${LIMITS.badge} characters`),
    titleLine1: z.string().trim().max(LIMITS.titleLine),
    titleLine2: z.string().trim().max(LIMITS.titleLine),
    youtubeTitle: z.string().trim().max(YT_TITLE_MAX, `At most ${YT_TITLE_MAX} characters`),
    youtubeDescription: z.string().trim().max(YT_DESCRIPTION_MAX),
    youtubeTags: z.string().trim().max(600).optional(),
    thumbTitle: z.string().trim().max(LIMITS.imageTitle).optional(),
    thumbPrompt: z.string().trim().max(LIMITS.imagePrompt).optional(),
    headline: list,
    detail: list,
    narration: list,
    imageTitle: list,
    imagePrompt: list,
    source: list,
    /** For each row, the fact number it had when the page was loaded (0 = a new row): pictures follow their fact */
    from: list,
  }),
  run: async (i) => {
    const r = mustBe(i.id, ["facts", "pictures", "review", "failed"], "change the facts");
    const old = getDraft(i.id);
    const facts = factsFrom(i).filter((f) => f.headline);
    const from = factsFrom(i)
      .map((f, k) => (f.headline ? Number(i.from[k] ?? 0) || 0 : -1))
      .filter((n) => n >= 0);
    const draft: Draft = {
      format: old?.format ?? r.format,
      badge: i.badge.toUpperCase(),
      titleLine1: i.titleLine1,
      titleLine2: i.titleLine2,
      youtubeTitle: i.youtubeTitle,
      youtubeDescription: i.youtubeDescription.replace(/\r\n?/g, "\n"),
      youtubeTags: parseTags(i.youtubeTags ?? ""),
      thumbTitle: i.thumbTitle ?? "",
      thumbPrompt: i.thumbPrompt ?? "",
      facts,
    };
    const errors = checkDraft(draft).filter((x) => x.level === "error");
    if (errors.length) throw new UserError(errors.map((e) => e.message).join(" "));
    if (i.intent === "approve" && !draft.youtubeTitle) throw new UserError("Give it a YouTube title before approving.");
    saveDraft(i.id, draft);
    if (from.some((n, k) => n !== k + 1) || from.length !== (old?.facts.length ?? 0)) reorderPictures(i.id, from);
    if (i.intent === "approve" && r.status === "facts") {
      updateItem(i.id, (x) => ({ ...x, status: "pictures", factsApprovedAt: new Date().toISOString(), count: facts.length }));
      logEvent("info", `Facts approved: #${r.number}`, i.id);
      return done("Facts approved. Now make the pictures from the prompts below and upload them.");
    }
    updateItem(i.id, (x) => ({ ...x, count: facts.length }));
    return done("Saved.");
  },
});

export const replaceCsvAction = defineAction({
  permission: PERMISSION,
  schema: z.object({
    id,
    file: z
      .instanceof(File, { message: "Choose the CSV file" })
      .refine((f) => f.size > 0 && f.size <= MAX_CSV_BYTES, "Choose a CSV file under 2 MB")
      .refine((f) => /\.csv$/i.test(f.name), "Use a .csv file"),
  }),
  run: async ({ id, file }) => {
    const r = mustBe(id, ["facts", "pictures", "review", "failed"], "replace the facts");
    const { draft, issues } = parseCuriousCsv(await file.text(), r.format);
    const errors = issues.filter((i) => i.level === "error");
    if (errors.length) throw new UserError(errors.map((e) => (e.row ? `Row ${e.row}: ${e.message}` : e.message)).join(" "));
    saveDraft(id, draft);
    updateItem(id, (x) => ({ ...x, format: draft.format, count: draft.facts.length, status: x.status === "failed" && x.failedAt === "writing" ? "facts" : x.status, error: undefined }));
    logEvent("info", `Facts replaced from ${file.name}`, id);
    return done(`Facts replaced from ${file.name} (${draft.facts.length}). Pictures stay with their fact numbers: check them.`);
  },
});

export const backToFactsAction = defineAction({
  permission: PERMISSION,
  schema: z.object({ id }),
  run: async ({ id }) => {
    mustBe(id, ["pictures", "review", "failed"], "go back to the facts");
    updateItem(id, (x) => ({ ...x, status: "facts", factsApprovedAt: undefined, error: undefined, failedAt: undefined }));
    return done("Back to the facts: change them, then approve again. Pictures are kept.");
  },
});

// ------------------------------------ pictures ------------------------------------

export const uploadPictureAction = defineAction({
  permission: PERMISSION,
  schema: z.object({ id, n: z.string().regex(/^(thumb|\d{1,2})$/), file: picture }),
  run: async ({ id, n, file }) => {
    mustBe(id, ["facts", "pictures", "review", "failed"], "add a picture");
    const d = getDraft(id);
    const which = n === "thumb" ? "thumb" : Number(n);
    if (which !== "thumb" && (!d || which < 1 || which > d.facts.length)) throw new UserError("That fact doesn't exist.");
    savePicture(id, which, file.name, Buffer.from(await file.arrayBuffer()));
    if (which === "thumb") fitThumbnail(ownThumbFile(id)!);
    return done(which === "thumb" ? "Thumbnail saved." : `Picture for fact ${which} saved.`);
  },
});

export const removePictureAction = defineAction({
  permission: PERMISSION,
  schema: z.object({ id, n: z.string().regex(/^(thumb|\d{1,2})$/) }),
  run: async ({ id, n }) => {
    mustBe(id, ["facts", "pictures", "review", "failed"], "remove a picture");
    removePicture(id, n === "thumb" ? "thumb" : Number(n));
    return done("Removed.");
  },
});

// ------------------------------------ the video ------------------------------------

export const makeVideoAction = defineAction({
  permission: PERMISSION,
  schema: z.object({ id, anyway: bool }),
  run: async ({ id, anyway }) => {
    const r = mustBe(id, ["pictures", "review", "failed"], "make the video");
    if (!r.factsApprovedAt) throw new UserError("Approve the facts first.");
    const d = getDraft(id);
    if (!d) throw new UserError("This video has no facts.");
    const missing = missingPictures(id, d);
    if (missing.length && !anyway) throw new UserError(`Pictures missing for fact ${missing.join(", ")}. Upload them, or press “Make it without them”.`);
    startMaking(r);
    return done(`Making the video (about ${d.format === "short" ? "3 to 5" : "10 to 15"} minutes). This page updates by itself.`);
  },
});

export const stopMakingAction = defineAction({
  permission: PERMISSION,
  schema: z.object({ id }),
  run: async ({ id }) => {
    mustBe(id, ["making"], "stop it");
    stopMaking(id);
    updateItem(id, (x) => ({ ...x, status: "pictures", pid: undefined }));
    return done("Stopped.");
  },
});

export const redesignThumbAction = defineAction({
  permission: PERMISSION,
  schema: z.object({ id }),
  run: async ({ id }) => {
    mustBe(id, ["review", "failed"], "design a new thumbnail");
    redesignThumbnail(id);
    return done("New thumbnail design made.");
  },
});

export const saveYoutubeAction = defineAction({
  permission: PERMISSION,
  schema: z.object({
    id,
    youtubeTitle: z.string().trim().min(3, "Give it a title").max(YT_TITLE_MAX, `At most ${YT_TITLE_MAX} characters`),
    youtubeDescription: z.string().trim().max(YT_DESCRIPTION_MAX),
    youtubeTags: z.string().trim().max(600).optional(),
  }),
  run: async ({ id, youtubeTitle, youtubeDescription, youtubeTags }) => {
    mustBe(id, ["facts", "pictures", "making", "review", "failed"], "change the YouTube lines");
    const d = getDraft(id);
    if (!d) throw new UserError("This video has no facts.");
    saveDraft(id, { ...d, youtubeTitle, youtubeDescription: youtubeDescription.replace(/\r\n?/g, "\n"), youtubeTags: parseTags(youtubeTags ?? "") });
    return done("Saved.");
  },
});

/** "2026-12-06T18:00" typed as India time → ISO (UTC). */
function istToIso(v: string) {
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})$/.exec(v);
  if (!m) return null;
  const t = Date.UTC(+m[1]!, +m[2]! - 1, +m[3]!, +m[4]!, +m[5]!) - 330 * 60_000;
  return Number.isFinite(t) ? new Date(t).toISOString() : null;
}

export const uploadAction = defineAction({
  permission: PERMISSION,
  schema: z.object({ id, privacy: z.enum(["daily", "private", "unlisted", "public", "scheduled"]), publishAt: z.string().trim().optional() }),
  run: async ({ id, privacy, publishAt }, { user }) => {
    const r = mustBe(id, ["review", "failed"], "upload it");
    if (r.status === "failed" && r.failedAt !== "uploading") throw new UserError("Make the video first.");
    let at: string | undefined;
    if (privacy === "scheduled") {
      at = publishAt ? (istToIso(publishAt) ?? undefined) : undefined;
      if (!at) throw new UserError("Choose when it goes public.");
      if (Date.parse(at) < Date.now() + 15 * 60_000) throw new UserError("Pick a publish time at least 15 minutes from now.");
    } else if (privacy === "daily") at = nextDailySlot(id);
    startUpload(id, { privacy: privacy === "scheduled" || privacy === "daily" ? "private" : privacy, publishAt: at });
    await audit({ action: "curious.video.upload", actor: user, entity: "curious", entityId: id, after: { privacy, publishAt: at } });
    return done(privacy === "daily" && at ? `Uploading… it goes public ${istLabel(at)}. This page updates by itself.` : "Uploading… this page updates by itself.");
  },
});

export const rejectAction = defineAction({
  permission: PERMISSION,
  schema: z.object({ id, reason: z.string().trim().max(500).optional() }),
  run: async ({ id, reason }) => {
    const r = mustBe(id, ["writing", "facts", "pictures", "making", "review", "failed"], "reject it");
    stopMaking(id);
    updateItem(id, (x) => ({ ...x, status: "rejected", rejectReason: reason || undefined, pid: undefined }));
    logEvent("info", `Rejected #${r.number}${reason ? `: ${reason}` : ""}`, id);
    return done("Rejected. Its facts may be written again in another video.");
  },
});

export const deleteAction = defineAction({
  permission: PERMISSION,
  schema: z.object({ id }),
  run: async ({ id }) => {
    const r = mustBe(id, ["rejected"], "delete it");
    deleteItem(id);
    logEvent("info", `Deleted #${r.number}`);
    return done("Deleted.");
  },
});

// ------------------------------------ settings ------------------------------------

export const saveSettingsAction = defineAction({
  permission: PERMISSION,
  schema: z.object({
    channelName: z.string().trim().max(80),
    voices: list,
    look: z.enum(LOOKS.map((l) => l.value) as [string, ...string[]]),
    madeForKids: bool,
    categoryId: z.string().regex(/^\d{1,2}$/),
    privacy: z.enum(["daily", "private", "unlisted", "public"]),
    dailyTime: z.string().regex(/^([01]\d|2[0-3]):[0-5]\d$/, "Pick a daily time"),
    writerNotes: z.string().trim().max(1500),
  }),
  run: async (i) => {
    const voices = i.voices.filter((v) => VOICES.some((x) => x.id === v));
    if (!voices.length) throw new UserError("Tick at least one voice.");
    saveSettings({ ...i, voices, look: i.look as ReturnType<typeof getSettings>["look"] });
    return done("Settings saved.");
  },
});

export const saveLogoAction = defineAction({
  permission: PERMISSION,
  schema: z.object({
    file: z
      .instanceof(File)
      .refine((f) => f.size > 0, "Choose the logo file")
      .refine((f) => f.size <= MAX_LOGO_BYTES, "The logo must be under 5 MB")
      .refine((f) => /\.(png|jpe?g|webp)$/i.test(f.name), "Use a .png, .jpg or .webp image")
      .optional(),
    remove: z.string().optional(),
  }),
  run: async ({ file, remove }) => {
    if (remove) {
      removeLogo();
      return done("Own logo removed: the Edu videos logo is used.");
    }
    if (!file) throw new UserError("Choose the logo file.");
    saveLogo(file.name, Buffer.from(await file.arrayBuffer()));
    return done("Logo saved. Videos made from now on use it.");
  },
});

// ---------------------------------- backgrounds ----------------------------------

export const uploadBackgroundAction = defineAction({
  permission: PERMISSION,
  schema: z.object({ file: picture }),
  run: async ({ file }) => {
    const name = saveBackground(file.name, Buffer.from(await file.arrayBuffer()));
    return done(`Background ${name} saved.`);
  },
});

export const removeBackgroundAction = defineAction({
  permission: PERMISSION,
  schema: z.object({ name: z.string().max(80) }),
  run: async ({ name }) => {
    const f = backgroundFile(name);
    if (!f) throw new UserError("That background is gone already.");
    fs.rmSync(f, { force: true });
    return done("Background removed.");
  },
});

export const disconnectYoutubeAction = defineAction({
  permission: PERMISSION,
  schema: z.object({}),
  run: async (_i, { user }) => {
    await disconnect("curious");
    await audit({ action: "curious.youtube.disconnected", actor: user, entity: "curious_youtube", entityId: "channel" });
    return done("Disconnected.");
  },
});
