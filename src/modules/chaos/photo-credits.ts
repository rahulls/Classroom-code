import "server-only";
import fs from "node:fs";
import path from "node:path";
import { jobDir } from "./jobs";

/**
 * Credit lines of the Wikimedia Commons photos picked for a video's pictures (8 Dec 2026), by
 * picture name (q3, s3, ...). They go into the YouTube description under "Photo credits:".
 * A picture uploaded over one of them takes its credit away.
 */
const file = (id: string) => path.join(jobDir(id), "photo-credits.json");

export function photoCredits(id: string): Record<string, string> {
  try {
    return JSON.parse(fs.readFileSync(file(id), "utf8")) as Record<string, string>;
  } catch {
    return {};
  }
}

export function setPhotoCredit(id: string, name: string, credit: string | null) {
  const all = photoCredits(id);
  if (credit?.trim()) all[name] = credit.trim();
  else if (name in all) delete all[name];
  else return;
  fs.writeFileSync(file(id), JSON.stringify(all, null, 1), "utf8");
}

/** The distinct credit lines, in picture order (q1, s1, q2, ...). */
export function photoCreditLines(id: string): string[] {
  const all = photoCredits(id);
  const num = (k: string) => Number(k.replace(/\D/g, "")) || 0;
  const keys = Object.keys(all).sort((a, b) => num(a) - num(b) || a.localeCompare(b));
  return [...new Set(keys.map((k) => all[k]!))];
}
