import fs from "node:fs";
import path from "node:path";
import { requirePermission } from "@/core/auth/guard";
import { SCENE_TYPES } from "@/modules/satisfy/catalog";
import { previewDir } from "@/modules/satisfy/making";
import { sendFile } from "../../send-file";

/** A scene's preview video: ?type=<scene type>; its sample picture with &img=1. */
export async function GET(req: Request) {
  await requirePermission("settings.manage");
  const q = new URL(req.url).searchParams;
  const type = q.get("type") ?? "";
  if (!SCENE_TYPES.includes(type)) return new Response("Not found", { status: 404 });
  if (q.get("img")) {
    const img = path.join(previewDir(type), "sample.jpg");
    if (!fs.existsSync(img)) return new Response("Not found", { status: 404 });
    return sendFile(req, img, "image/jpeg", `${type}.jpg`, false);
  }
  const file = path.join(previewDir(type), "video.mp4");
  if (!fs.existsSync(file)) return new Response("Not found", { status: 404 });
  return sendFile(req, file, "video/mp4", `${type} preview.mp4`, false);
}
