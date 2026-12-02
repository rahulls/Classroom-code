import fs from "node:fs";
import path from "node:path";
import { requirePermission } from "@/core/auth/guard";
import { SCENE_TYPES } from "@/modules/satisfy/catalog";
import { previewDir } from "@/modules/satisfy/making";
import { sendFile } from "../../send-file";

/** A scene's 20-second preview video: ?type=<scene type>. */
export async function GET(req: Request) {
  await requirePermission("settings.manage");
  const type = new URL(req.url).searchParams.get("type") ?? "";
  if (!SCENE_TYPES.includes(type)) return new Response("Not found", { status: 404 });
  const file = path.join(previewDir(type), "video.mp4");
  if (!fs.existsSync(file)) return new Response("Not found", { status: 404 });
  return sendFile(req, file, "video/mp4", `${type} preview.mp4`, false);
}
