import fs from "node:fs";
import path from "node:path";
import { requirePermission } from "@/core/auth/guard";
import { logoFile } from "@/modules/curious/store";

const TYPES: Record<string, string> = { ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp" };

/** The channel logo (Curious Facts' own, else the Edu videos one), for the header and Settings. */
export async function GET() {
  await requirePermission("settings.manage");
  const f = logoFile();
  if (!f) return new Response("Not found", { status: 404 });
  return new Response(new Uint8Array(fs.readFileSync(f.file)), { headers: { "Content-Type": TYPES[path.extname(f.file).toLowerCase()] ?? "application/octet-stream", "Cache-Control": "private, no-store" } });
}
