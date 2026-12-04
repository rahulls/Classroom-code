import "server-only";
import fs from "node:fs";
import path from "node:path";
import { randomUUID } from "node:crypto";
import type { Draft, StoredProblem } from "./schema";

// Academy records live outside OneDrive, in %LOCALAPPDATA%\RSC Classroom\academy (or ACADEMY_STORAGE).
// One JSON file per problem; an uploaded screenshot sits beside it. No database is used.
export const ACADEMY_HOME = process.env.ACADEMY_STORAGE || path.join(process.env.LOCALAPPDATA || path.join(process.cwd(), "data"), "RSC Classroom", "academy");
const DIR = path.join(ACADEMY_HOME, "problems");
const ID = /^[0-9a-f-]{36}$/;

export function validId(id: string): boolean {
  return ID.test(id);
}

function file(id: string) {
  if (!validId(id)) throw new Error("Bad problem id");
  return path.join(DIR, `${id}.json`);
}

export function sourcePath(id: string, ext: string) {
  if (!validId(id)) throw new Error("Bad problem id");
  return path.join(DIR, `${id}.source.${ext}`);
}

function writeAtomic(p: string, text: string) {
  fs.mkdirSync(path.dirname(p), { recursive: true });
  fs.writeFileSync(`${p}.tmp`, text);
  fs.renameSync(`${p}.tmp`, p);
}

export function readStored(id: string): StoredProblem | null {
  try {
    return JSON.parse(fs.readFileSync(file(id), "utf8")) as StoredProblem;
  } catch {
    return null;
  }
}

export function writeStored(rec: StoredProblem) {
  writeAtomic(file(rec.id), JSON.stringify(rec, null, 2));
}

export function newRecord(input: { subject: string; type: string; sourceText: string; source: StoredProblem["source"] }): StoredProblem {
  const now = new Date().toISOString();
  return { id: randomUUID(), status: "processing", createdAt: now, updatedAt: now, error: null, draft: null, ...input };
}

export function listStored(): StoredProblem[] {
  try {
    return fs
      .readdirSync(DIR)
      .filter((f) => f.endsWith(".json") && validId(f.slice(0, -5)))
      .map((f) => readStored(f.slice(0, -5)))
      .filter((r): r is StoredProblem => r !== null)
      .sort((a, b) => b.createdAt.localeCompare(a.createdAt));
  } catch {
    return [];
  }
}

export function saveSourceBytes(id: string, ext: string, bytes: Buffer) {
  fs.mkdirSync(DIR, { recursive: true });
  fs.writeFileSync(sourcePath(id, ext), bytes);
}

export function readSourceBytes(id: string, ext: string): Buffer | null {
  try {
    return fs.readFileSync(sourcePath(id, ext));
  } catch {
    return null;
  }
}

/** Replaces the draft (teacher's edits) and keeps the status. */
export function setDraft(rec: StoredProblem, draft: Draft, status: StoredProblem["status"] = rec.status): StoredProblem {
  const next = { ...rec, draft, status, updatedAt: new Date().toISOString(), error: null, subject: draft.subject, type: draft.type };
  writeStored(next);
  return next;
}
