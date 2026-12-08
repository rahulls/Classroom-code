import { UserError } from "@/core/action";
import { requirePermission } from "@/core/auth/guard";
import { searchCommons, type CommonsPhoto } from "@/modules/media/wikimedia";

// Words that describe a picture's look, not the thing in it: picture titles and prompts are often
// artistic ("Glowing equation of light in a dark void"), which finds nothing on Commons
const STYLE = new Set(
  ("a an the of in on at to with and or for from into over under by its his her their this that " +
    "glowing glowing bright dark dramatic cinematic mysterious magical beautiful stunning epic vivid colourful colorful " +
    "render rendered photo photograph photorealistic realistic image picture illustration art artwork style scene view shot " +
    "close up closeup macro wide aerial night light lighting void background simple clean minimal golden tiny giant huge small big " +
    "high quality 3d detailed sharp soft blurry glowing").split(" "),
);

/** The search words, then plainer and shorter versions of them, for when the first finds nothing. */
function variants(q: string): string[] {
  const words = q.toLowerCase().replace(/[^a-z0-9\s'-]/g, " ").split(/\s+/).filter(Boolean);
  const plain = words.filter((w) => !STYLE.has(w));
  const out = [q.trim(), plain.join(" "), plain.slice(-3).join(" "), plain.slice(0, 2).join(" "), plain.slice(-2).join(" "), plain.slice(-1).join(" ")];
  return [...new Set(out.filter((x) => x.length >= 3))].slice(0, 5);
}

/**
 * The Wikimedia picker's search: GET ?q=words → free-licence photos (see modules/media/wikimedia.ts),
 * with the words that found them (`used`), which the picker shows in its search box.
 */
export async function GET(req: Request) {
  await requirePermission("settings.manage");
  const q = (new URL(req.url).searchParams.get("q") ?? "").slice(0, 200);
  try {
    let photos: CommonsPhoto[] = [];
    let used = q.trim();
    for (const v of variants(q)) {
      photos = await searchCommons(v, 18);
      used = v;
      if (photos.length) break;
    }
    return Response.json({ photos, used });
  } catch (e) {
    if (e instanceof UserError) return Response.json({ error: e.message }, { status: 502 });
    console.error("[wikimedia search]", e);
    return Response.json({ error: "The search didn't work. Try again." }, { status: 500 });
  }
}
