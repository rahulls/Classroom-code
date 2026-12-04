"use server";

import { redirect } from "next/navigation";
import { requireUser } from "@/core/auth/guard";
import { AiError, draftFromStatement, readStatement } from "./ai";
import { DraftSchema, cleanDraft, type Draft, type StoredProblem } from "./schema";
import { sanitizeStatement } from "./sanitize";
import { newRecord, readSourceBytes, readStored, saveSourceBytes, setDraft, validId, writeStored } from "./store";

// Flow: submit (typed text is sanitised; a screenshot is read into text) -> the teacher CONFIRMS the statement
// -> the AI drafts the steps from the confirmed text -> the teacher reviews -> approve -> Solution Player.

export type ActionResult = { ok?: boolean; error?: string };

const IMAGE_TYPES: Record<string, { ext: "png" | "jpg" | "webp"; mime: "image/png" | "image/jpeg" | "image/webp" }> = {
  "image/png": { ext: "png", mime: "image/png" },
  "image/jpeg": { ext: "jpg", mime: "image/jpeg" },
  "image/webp": { ext: "webp", mime: "image/webp" },
};
const MAX_BYTES = 8 * 1024 * 1024;

const now = () => new Date().toISOString();

/** Runs the AI drafter on the confirmed statement. The result is a draft for review, or the reason it failed. */
async function prepare(rec: StoredProblem): Promise<StoredProblem> {
  const processing: StoredProblem = { ...rec, status: "processing", error: null, updatedAt: now() };
  writeStored(processing);
  try {
    const draft = await draftFromStatement({ statement: rec.sourceText, subject: rec.subject, type: rec.type });
    return setDraft(processing, draft, "review");
  } catch (e) {
    const msg = e instanceof AiError ? e.message : "Something went wrong while preparing the steps.";
    const failed: StoredProblem = { ...processing, status: "failed", error: msg, updatedAt: now() };
    writeStored(failed);
    return failed;
  }
}

/** Reads a stored screenshot into text for the teacher to confirm. */
async function readImage(rec: StoredProblem): Promise<StoredProblem> {
  const bytes = rec.source ? readSourceBytes(rec.id, rec.source.ext) : null;
  if (!rec.source || !bytes) return failRecord(rec, "The screenshot could not be found. Upload it again.");
  const mediaType = rec.source.ext === "jpg" ? "image/jpeg" : rec.source.ext === "webp" ? "image/webp" : "image/png";
  try {
    const statement = await readStatement({ mediaType, base64: bytes.toString("base64") });
    const next: StoredProblem = { ...rec, sourceText: statement, status: "confirm", error: null, updatedAt: now() };
    writeStored(next);
    return next;
  } catch (e) {
    return failRecord(rec, e instanceof AiError ? e.message : "The screenshot could not be read.");
  }
}

function failRecord(rec: StoredProblem, error: string): StoredProblem {
  const failed: StoredProblem = { ...rec, status: "failed", error, updatedAt: now() };
  writeStored(failed);
  return failed;
}

/** New problem. Typed text is sanitised; a screenshot is read first. Either way the teacher confirms next. */
export async function submitAction(_prev: ActionResult, formData: FormData): Promise<ActionResult> {
  await requireUser();
  const typed = String(formData.get("text") ?? "");
  const subject = String(formData.get("subject") ?? "").trim();
  const type = String(formData.get("type") ?? "").trim().slice(0, 60);
  const file = formData.get("image");
  const hasFile = file instanceof File && file.size > 0;
  if (!typed.trim() && !hasFile) return { error: "Type the problem statement or upload a screenshot of it." };
  if (typed.length > 4000) return { error: "The typed statement is too long (4000 characters at most)." };
  if (!subject) return { error: "Choose the subject." };

  let source: StoredProblem["source"] = null;
  let bytes: Buffer | null = null;
  if (hasFile) {
    const kind = IMAGE_TYPES[file.type];
    if (!kind) return { error: "The screenshot must be a PNG, JPG or WEBP image." };
    if (file.size > MAX_BYTES) return { error: "The screenshot is larger than 8 MB." };
    bytes = Buffer.from(await file.arrayBuffer());
    source = { name: file.name.slice(0, 120), ext: kind.ext };
  }

  // Typed text wins: the screenshot is kept for reference, and the statement is taken from the text.
  const typedClean = sanitizeStatement(typed);
  let rec = newRecord({ subject, type, sourceText: typedClean, source });
  if (bytes && source) saveSourceBytes(rec.id, source.ext, bytes);
  rec = typedClean ? { ...rec, status: "confirm" } : rec;
  writeStored(rec);
  if (!typedClean) rec = await readImage(rec);
  redirect(`/academy/problems/${rec.id}`);
}

/** The teacher's check of the statement. Saves the confirmed text (and subject/type), then the AI drafts the steps. */
export async function confirmAction(id: string, _prev: ActionResult, formData: FormData): Promise<ActionResult> {
  await requireUser();
  const rec = validId(id) ? readStored(id) : null;
  if (!rec) return { error: "Problem not found." };
  const statement = sanitizeStatement(String(formData.get("statement") ?? ""));
  if (statement.length < 5) return { error: "The statement is too short to solve." };
  if (statement.length > 4000) return { error: "The statement is too long (4000 characters at most)." };
  const subject = String(formData.get("subject") ?? rec.subject).trim() || rec.subject;
  const type = String(formData.get("type") ?? rec.type).trim().slice(0, 60);
  const confirmed = await prepare({ ...rec, sourceText: statement, subject, type });
  if (confirmed.status === "failed") return { error: confirmed.error ?? "The steps could not be prepared." };
  redirect(`/academy/problems/${id}`);
}

/** Try again: re-reads a screenshot that failed, or re-drafts from the confirmed statement. Teacher edits to the draft are replaced. */
export async function retryAction(id: string): Promise<ActionResult> {
  await requireUser();
  const rec = validId(id) ? readStored(id) : null;
  if (!rec) return { error: "Problem not found." };
  if (!rec.sourceText && rec.source) {
    const next = await readImage(rec);
    return next.status === "failed" ? { error: next.error ?? "Could not read the screenshot." } : { ok: true };
  }
  if (rec.status === "confirm") return { ok: true }; // waiting for the teacher to confirm
  const next = await prepare(rec);
  return next.status === "failed" ? { error: next.error ?? "Could not prepare the steps." } : { ok: true };
}

/** Reads the review form. Steps arrive as step_k_0, step_lb_0, … with stepCount giving how many. */
function draftFromForm(fd: FormData): Draft {
  const lines = (k: string) =>
    String(fd.get(k) ?? "")
      .split("\n")
      .map((s) => s.trim())
      .filter(Boolean);
  const count = Math.min(30, Number(fd.get("stepCount") ?? 0) || 0);
  const steps = [];
  for (let i = 0; i < count; i++) {
    steps.push({ k: String(fd.get(`step_k_${i}`) ?? "step"), lb: String(fd.get(`step_lb_${i}`) ?? ""), m: String(fd.get(`step_m_${i}`) ?? ""), n: String(fd.get(`step_n_${i}`) ?? "") });
  }
  const fig = String(fd.get("fig") ?? "").trim();
  const parsed = DraftSchema.safeParse({
    title: fd.get("title"),
    subject: fd.get("subject"),
    type: fd.get("type"),
    tag: fd.get("tag"),
    prob: fd.get("prob"),
    read: fd.get("read"),
    given: lines("given"),
    find: lines("find"),
    gnote: fd.get("gnote"),
    fig: fig || null,
    steps,
  });
  if (!parsed.success) {
    const issue = parsed.error.issues[0];
    throw new AiError(`${issue?.path.join(" › ") || "A field"}: ${issue?.message ?? "is not valid"}`);
  }
  return cleanDraft(parsed.data);
}

export async function saveDraftAction(id: string, _prev: ActionResult, formData: FormData): Promise<ActionResult> {
  await requireUser();
  const rec = validId(id) ? readStored(id) : null;
  if (!rec) return { error: "Problem not found." };
  try {
    setDraft(rec, draftFromForm(formData), rec.status === "approved" ? "review" : rec.status);
    return { ok: true };
  } catch (e) {
    return { error: (e as Error).message };
  }
}

/** Approves the saved draft and opens it in the Solution Player. */
export async function approveAction(id: string): Promise<ActionResult> {
  await requireUser();
  const rec = validId(id) ? readStored(id) : null;
  if (!rec?.draft) return { error: "Nothing to approve yet." };
  writeStored({ ...rec, status: "approved", updatedAt: now() });
  redirect(`/academy/solution-player/${id}`);
}
