import fs from "node:fs";
import path from "node:path";
import { requirePermission } from "@/core/auth/guard";
import { frameFile, thumbFile, videoFile } from "@/modules/satisfy/making";
import { getItem, isId } from "@/modules/satisfy/store";
import { sendFile } from "../../../send-file";

/** A video's files: ?f=video (with HTTP Range, so the player can seek), thumb, or frame&n=<scene>. ?download=1 saves it. */
export async function GET(req: Request, { params }: { params: Promise<{ id: string }> }) {
  await requirePermission("settings.manage");
  const { id } = await params;
  if (!isId(id)) return new Response("Not found", { status: 404 });
  const item = getItem(id);
  if (!item) return new Response("Not found", { status: 404 });
  const q = new URL(req.url).searchParams;
  const f = q.get("f");
  let file: string;
  let type: string;
  if (f === "video") {
    file = videoFile(id);
    type = "video/mp4";
  } else if (f === "thumb") {
    file = thumbFile(id);
    type = "image/jpeg";
  } else if (f === "frame") {
    const n = Number(q.get("n"));
    if (!Number.isInteger(n) || n < 1 || n > 30) return new Response("Not found", { status: 404 });
    file = frameFile(id, n);
    type = "image/png";
  } else return new Response("Not found", { status: 404 });
  if (!fs.existsSync(file)) return new Response("Not found", { status: 404 });
  return sendFile(req, file, type, `Satisfying ${item.number}${path.extname(file)}`, q.get("download") === "1");
}
