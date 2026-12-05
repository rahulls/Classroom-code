import path from "node:path";
import { requirePermission } from "@/core/auth/guard";
import { sendFile } from "@/app/satisfy/send-file";
import { sampleVideo } from "@/modules/curious/making";

const IMG: Record<string, string> = { ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp" };

/** The Settings sample: ?f=video (HTTP Range for seeking) or ?f=thumb. */
export async function GET(req: Request) {
  await requirePermission("settings.manage");
  const s = sampleVideo();
  const f = new URL(req.url).searchParams.get("f");
  if (!s) return new Response("Not found", { status: 404 });
  if (f === "thumb") return s.thumb ? sendFile(req, s.thumb, IMG[path.extname(s.thumb).toLowerCase()] ?? "image/jpeg", `Sample thumbnail${path.extname(s.thumb)}`, false) : new Response("Not found", { status: 404 });
  return sendFile(req, s.video, "video/mp4", "Sample video.mp4", false);
}
