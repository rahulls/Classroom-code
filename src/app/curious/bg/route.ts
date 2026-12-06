import path from "node:path";
import { requirePermission } from "@/core/auth/guard";
import { sendFile } from "@/app/satisfy/send-file";
import { backgroundFile } from "@/modules/curious/store";

const TYPES: Record<string, string> = { ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp" };

/** One of Rahul's intro/ending backgrounds, for the Settings grid: ?name=<file name>. */
export async function GET(req: Request) {
  await requirePermission("settings.manage");
  const name = new URL(req.url).searchParams.get("name") ?? "";
  const file = backgroundFile(name);
  if (!file) return new Response("Not found", { status: 404 });
  return sendFile(req, file, TYPES[path.extname(file).toLowerCase()] ?? "application/octet-stream", name, false);
}
