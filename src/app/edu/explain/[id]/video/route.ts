import fs from "node:fs";
import { requirePermission } from "@/core/auth/guard";
import { explainVideoPath as videoPath } from "@/modules/edu/explain-video";

// The finished explanation video (explain-video.ts). Only for the teacher (settings.manage).
export async function GET(req: Request, { params }: { params: Promise<{ id: string }> }) {
  await requirePermission("settings.manage");
  const { id } = await params;
  let file: string | null = null;
  try {
    file = videoPath(id);
  } catch {
    file = null;
  }
  if (!file) return new Response("Not found", { status: 404 });
  const size = fs.statSync(file).size;
  const range = req.headers.get("range");
  const common = { "Content-Type": "video/mp4", "Accept-Ranges": "bytes", "Cache-Control": "private, no-store" };
  if (range) {
    const m = /bytes=(\d*)-(\d*)/.exec(range);
    const start = m && m[1] ? Number(m[1]) : 0;
    const end = m && m[2] ? Math.min(Number(m[2]), size - 1) : size - 1;
    const stream = fs.createReadStream(file, { start, end });
    return new Response(stream as unknown as ReadableStream, {
      status: 206,
      headers: { ...common, "Content-Range": `bytes ${start}-${end}/${size}`, "Content-Length": String(end - start + 1) },
    });
  }
  return new Response(fs.createReadStream(file) as unknown as ReadableStream, { headers: { ...common, "Content-Length": String(size) } });
}
