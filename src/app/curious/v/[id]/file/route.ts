import fs from "node:fs";
import path from "node:path";
import { requirePermission } from "@/core/auth/guard";
import { sendFile } from "@/app/satisfy/send-file";
import { draftToCsv } from "@/modules/curious/facts-csv";
import { renderDir, thumbFile, videoFile } from "@/modules/curious/making";
import { getDraft, getItem, isId, ownThumbFile, pictureFile } from "@/modules/curious/store";

const TYPES: Record<string, string> = { ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".mp4": "video/mp4" };

/** A video's files: ?f=video (HTTP Range for seeking), thumb (what is uploaded), ownthumb, pic&n=<fact>, csv. ?download=1 saves it. */
export async function GET(req: Request, { params }: { params: Promise<{ id: string }> }) {
  await requirePermission("settings.manage");
  const { id } = await params;
  if (!isId(id)) return new Response("Not found", { status: 404 });
  const item = getItem(id);
  if (!item) return new Response("Not found", { status: 404 });
  const q = new URL(req.url).searchParams;
  const f = q.get("f");
  const name = `Curious Facts ${item.number}`;
  if (f === "csv") {
    const d = getDraft(id);
    if (!d) return new Response("Not found", { status: 404 });
    return new Response("﻿" + draftToCsv(d), {
      headers: { "Content-Type": "text/csv; charset=utf-8", "Cache-Control": "private, no-store", "Content-Disposition": `attachment; filename*=UTF-8''${encodeURIComponent(`${name}.csv`)}` },
    });
  }
  let file: string | null = null;
  if (f === "video") file = videoFile(id);
  else if (f === "thumb") file = thumbFile(id);
  else if (f === "enginethumb") file = path.join(renderDir(id), "thumbnail.jpg");
  else if (f === "ownthumb") file = ownThumbFile(id);
  else if (f === "pic") {
    const n = Number(q.get("n"));
    if (!Number.isInteger(n) || n < 1 || n > 15) return new Response("Not found", { status: 404 });
    file = pictureFile(id, n);
  }
  if (!file || !fs.existsSync(file)) return new Response("Not found", { status: 404 });
  const ext = path.extname(file).toLowerCase();
  return sendFile(req, file, TYPES[ext] ?? "application/octet-stream", `${name}${ext}`, q.get("download") === "1");
}
