import "server-only";
import { UserError } from "@/core/action";

/**
 * Wikimedia Commons: free-licence photos for every place the app asks for a picture (Rahul, 8 Dec
 * 2026: "first search images from wikimedia, then ask to upload, then canva, then no image").
 * Only licences that allow use in a YouTube video with a credit line (CC0, public domain, CC BY,
 * CC BY-SA; never NC / ND). The credit line goes into the video's YouTube description.
 */

const COMMONS = "https://commons.wikimedia.org/w/api.php";
// Wikimedia asks automated clients to name themselves (no personal details here)
export const COMMONS_UA = { "User-Agent": "RSC-Classroom-Media/1.0 (private educational video tool)" };
const FREE = /^(cc0|public domain|pd\b|no restrictions|cc[ -]by(-sa)?[ -]\d)/i;
const NOT_FREE = /\bnc\b|\bnd\b|non-?commercial|no ?deriv/i;
const MAX_BYTES = 15 * 1024 * 1024;

export type CommonsPhoto = {
  title: string;
  /** Full-size picture (up to 1920 px wide), on upload.wikimedia.org */
  url: string;
  /** Small preview for choosing */
  preview: string;
  width: number;
  height: number;
  license: string;
  artist: string;
  /** The file's page on Commons (to check it) */
  page: string;
};

const strip = (html: string) =>
  html
    .replace(/<[^>]*>/g, " ")
    .replace(/&amp;/g, "&")
    .replace(/&quot;/g, '"')
    .replace(/&#0?39;/g, "'")
    .replace(/&nbsp;/g, " ")
    .replace(/\s+/g, " ")
    .trim();

type CommonsAnswer = {
  query?: {
    pages?: Record<
      string,
      {
        title: string;
        index?: number;
        imageinfo?: { url?: string; thumburl?: string; width: number; height: number; mime: string; descriptionurl?: string; extmetadata?: Record<string, { value?: string }> }[];
      }
    >;
  };
};

/**
 * Free-licence photos on Wikimedia Commons for a search, best matches first (at most `limit`).
 * Previews are the API's own thumbnail addresses: Wikimedia refuses (429) thumbnails asked for
 * any other way. `url` is the original file; downloadCommons asks the API for a 1920 px copy of it.
 */
export async function searchCommons(q: string, limit = 12, previewWidth = 330): Promise<CommonsPhoto[]> {
  const words = q.trim().slice(0, 120);
  if (!words) return [];
  const u = new URL(COMMONS);
  for (const [k, v] of Object.entries({
    action: "query",
    format: "json",
    generator: "search",
    gsrsearch: `${words} filetype:bitmap`,
    gsrnamespace: "6",
    gsrlimit: String(Math.min(50, limit * 2)), // some are dropped (licence, size)
    prop: "imageinfo",
    iiprop: "url|size|mime|extmetadata",
    iiurlwidth: String(previewWidth),
    iiextmetadatafilter: "LicenseShortName|Artist|ObjectName",
  }))
    u.searchParams.set(k, v);
  const r = await fetch(u, { headers: COMMONS_UA, signal: AbortSignal.timeout(30_000) }).catch(() => null);
  if (!r?.ok) throw new UserError(`Wikimedia Commons didn't answer${r ? ` (${r.status})` : ""}. Try again.`);
  const pages = Object.values(((await r.json()) as CommonsAnswer).query?.pages ?? {}).sort((a, b) => (a.index ?? 0) - (b.index ?? 0));
  const out: CommonsPhoto[] = [];
  for (const p of pages) {
    const ii = p.imageinfo?.[0];
    if (!ii?.url || !ii.thumburl || !/^image\/(jpeg|png|webp|tiff)$/.test(ii.mime)) continue;
    const full = ii.url.split("?")[0]!; // the original, without Wikimedia's tracking parameters
    if (Math.min(ii.width, ii.height) < 600) continue; // too small for a video
    const meta = ii.extmetadata ?? {};
    const license = strip(meta.LicenseShortName?.value ?? "");
    if (!FREE.test(license) || NOT_FREE.test(license)) continue;
    const name = strip(meta.ObjectName?.value ?? "") || p.title.replace(/^File:/, "").replace(/\.\w+$/, "");
    out.push({
      title: name.slice(0, 120),
      url: full,
      preview: ii.thumburl,
      width: ii.width,
      height: ii.height,
      license,
      artist: strip(meta.Artist?.value ?? "").replace(/^(image|photo(graph)?)\s*:\s*/i, "").slice(0, 80),
      page: ii.descriptionurl ?? `https://commons.wikimedia.org/wiki/${encodeURIComponent(p.title)}`,
    });
    if (out.length >= limit) break;
  }
  return out;
}

/** Only pictures from Wikimedia's own file servers are fetched (never any other address). */
export function isCommonsUrl(url: string) {
  try {
    const u = new URL(url);
    return u.protocol === "https:" && (u.hostname === "upload.wikimedia.org" || u.hostname === "thumb.wikimedia.org") && !u.username && !u.port;
  } catch {
    return false;
  }
}

/** The API's own 1920 px copy of a Commons file (from its original's address), or null. */
async function videoSizeCopy(original: string): Promise<string | null> {
  const m = /\/wikipedia\/commons\/(?:thumb\/)?[0-9a-f]\/[0-9a-f]{2}\/([^/?]+)/.exec(new URL(original).pathname);
  if (!m) return null;
  const u = new URL(COMMONS);
  for (const [k, v] of Object.entries({ action: "query", format: "json", titles: `File:${decodeURIComponent(m[1]!)}`, prop: "imageinfo", iiprop: "url", iiurlwidth: "1920" }))
    u.searchParams.set(k, v);
  const r = await fetch(u, { headers: COMMONS_UA, signal: AbortSignal.timeout(30_000) }).catch(() => null);
  if (!r?.ok) return null;
  const ii = Object.values(((await r.json().catch(() => ({}))) as CommonsAnswer).query?.pages ?? {})[0]?.imageinfo?.[0];
  return ii?.thumburl && isCommonsUrl(ii.thumburl) ? ii.thumburl : null;
}

/** Downloads a chosen Commons picture (at most 1920 px wide): its bytes and file extension. */
export async function downloadCommons(original: string): Promise<{ data: Buffer; ext: ".jpg" | ".png" | ".webp" }> {
  if (!isCommonsUrl(original)) throw new UserError("That picture isn't from Wikimedia Commons.");
  const url = (await videoSizeCopy(original)) ?? original;
  const r = await fetch(url, { headers: COMMONS_UA, signal: AbortSignal.timeout(60_000), redirect: "error" }).catch(() => null);
  const type = r?.headers.get("content-type")?.split(";")[0] ?? "";
  const ext = ({ "image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp" } as const)[type as "image/jpeg"];
  if (!r?.ok || !ext) throw new UserError(`Couldn't download the photo from Wikimedia Commons${r ? ` (${r.status})` : ""}.`);
  const data = Buffer.from(await r.arrayBuffer());
  if (data.length > MAX_BYTES) throw new UserError("That photo is too big.");
  return { data, ext };
}

/** "Photo: “Title” by Artist, CC BY-SA 4.0, via Wikimedia Commons" */
export function commonsCredit(p: { title: string; artist?: string; license: string }) {
  const pd = /^(cc0|public domain|pd\b|no restrictions)/i.test(p.license);
  return `Photo: “${p.title.slice(0, 120)}”${p.artist ? ` by ${p.artist.slice(0, 80)}` : ""}, ${pd ? "public domain" : p.license.slice(0, 40)}, via Wikimedia Commons`;
}

/** The fields a "Use this photo" form sends (checked: the URL must be on Wikimedia's server). */
export function photoFromForm(fd: { url: string; title: string; artist?: string; license: string }) {
  if (!isCommonsUrl(fd.url)) throw new UserError("That picture isn't from Wikimedia Commons.");
  if (!FREE.test(fd.license) || NOT_FREE.test(fd.license)) throw new UserError("That photo's licence doesn't allow it in a video.");
  return { url: fd.url, credit: commonsCredit(fd) };
}
