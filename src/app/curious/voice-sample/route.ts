import path from "node:path";
import { requirePermission } from "@/core/auth/guard";
import { sendFile } from "@/app/satisfy/send-file";
import { CURIOUS_HOME } from "@/modules/curious/store";
import { sampleName, VOICES } from "@/modules/curious/voices";

/** A narrator's listening sample for Settings: ?id=<voice id>. */
export async function GET(req: Request) {
  await requirePermission("settings.manage");
  const id = new URL(req.url).searchParams.get("id") ?? "";
  if (!VOICES.some((v) => v.id === id)) return new Response("Not found", { status: 404 });
  const file = path.join(CURIOUS_HOME, "voice-samples", sampleName(id));
  try {
    return sendFile(req, file, "audio/wav", sampleName(id), false);
  } catch {
    return new Response("Not found", { status: 404 });
  }
}
