import { requireUser } from "@/core/auth/guard";
import { readSourceBytes, readStored, validId } from "@/modules/academy/store";

// The screenshot a problem came from. Teacher sign-in only.
export async function GET(_req: Request, { params }: { params: Promise<{ id: string }> }) {
  await requireUser();
  const { id } = await params;
  if (!validId(id)) return new Response("Not found", { status: 404 });
  const rec = readStored(id);
  if (!rec?.source) return new Response("Not found", { status: 404 });
  const bytes = readSourceBytes(id, rec.source.ext);
  if (!bytes) return new Response("Not found", { status: 404 });
  const type = rec.source.ext === "jpg" ? "image/jpeg" : rec.source.ext === "webp" ? "image/webp" : "image/png";
  return new Response(new Uint8Array(bytes), { headers: { "Content-Type": type, "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff" } });
}
