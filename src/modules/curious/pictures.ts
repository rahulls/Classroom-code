import "server-only";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import type Anthropic from "@anthropic-ai/sdk";
import { UserError } from "@/core/action";
import { canvaConnection, canvaPicture, withCanva, type PictureShape } from "@/modules/chaos/canva";
import { askClaude } from "@/modules/chaos/generate";
import { PYTHON } from "@/modules/chaos/jobs";
import { canvaToday, LIMIT_MESSAGE, usageFor } from "@/modules/chaos/usage";
import { getDraft, getItem, itemDir, logEvent, pictureFile, saveCredit, savePicture } from "./store";

// Pictures made for Rahul instead of uploaded (7 Dec 2026, "create images via Canva, create images via
// Claude, upload images"):
// - Canva: its AI image maker draws the picture from the picture's prompt (one Canva AI action each;
//   Canva allows about one every 5 minutes, so several pictures take a while).
// - Claude: Claude can't draw or generate pictures, so it finds a REAL photo instead: it picks search
//   words, the app searches Wikimedia Commons for free-licence photos (CC0, public domain, CC BY,
//   CC BY-SA), and Claude looks at them and picks the one that shows the fact, or none. The credit
//   line goes into the YouTube description (store.pictureCredits).
// One job per video at a time, in the background; the video page shows how it goes.

export type PicSource = "canva" | "claude";
export const PIC_SOURCE_LABEL: Record<PicSource, string> = { canva: "Canva", claude: "Claude (real photo)" };

export type PicJob = {
  source: PicSource;
  slots: string[];
  done: string[];
  failed: { slot: string; error: string }[];
  /** The picture being made now */
  current?: string;
  /** Why it's taking longer (Canva cooling down) */
  note?: string;
  startedAt: string;
  finishedAt?: string;
};

// Kept on globalThis so a dev-server reload doesn't lose a running job
const g = globalThis as unknown as { __curiousPictureJobs?: Map<string, PicJob> };
const jobs = (g.__curiousPictureJobs ??= new Map<string, PicJob>());

export const pictureJob = (id: string): PicJob | null => jobs.get(id) ?? null;
export const pictureJobRunning = (id: string) => !!jobs.get(id) && !jobs.get(id)!.finishedAt;

/** "3" → "fact 3", "3b" → "fact 3's second picture", "bg" → "the background" */
export function slotName(slot: string) {
  if (slot === "bg") return "the background";
  const m = /^(\d+)(b?)$/.exec(slot);
  return m ? (m[2] ? `fact ${m[1]}'s second picture` : `fact ${m[1]}`) : slot;
}

type Want = { prompt: string; title: string; headline: string; shape: PictureShape };

/** What a slot's picture should show, from the facts. */
function wanted(id: string, slot: string): Want {
  const item = getItem(id);
  const d = getDraft(id);
  if (!item || !d) throw new UserError("That video doesn't exist.");
  if (slot === "bg") {
    if (!d.bgPrompt) throw new UserError("The background has no prompt: write one in the facts first.");
    return { prompt: d.bgPrompt, title: d.bgTitle || "Background", headline: "", shape: item.format === "short" };
  }
  const m = /^(\d{1,2})(b?)$/.exec(slot);
  const f = m ? d.facts[Number(m[1]) - 1] : undefined;
  if (!m || !f) throw new UserError(`There is no ${slotName(slot)}.`);
  if (m[2]) {
    if (!f.image2Prompt && !f.image2Title) throw new UserError(`Fact ${m[1]} has no second-picture prompt.`);
    return { prompt: f.image2Prompt || f.image2Title, title: f.image2Title || f.headline, headline: f.headline, shape: "square" };
  }
  const prompt =
    f.imagePrompt || `${f.imageTitle || f.headline}. Photorealistic, one clear subject, simple background, square 1:1. No text, no letters, no numbers, no logos, no watermark.`;
  return { prompt, title: f.imageTitle || f.headline, headline: f.headline, shape: "square" };
}

/** The fact pictures (first pictures) still missing. */
export function missingSlots(id: string): string[] {
  const d = getDraft(id);
  return d ? d.facts.flatMap((_, i) => (pictureFile(id, i + 1) ? [] : [String(i + 1)])) : [];
}

/**
 * Starts making pictures for these slots in the background. Throws (before anything starts) when it
 * can't: another job running, Canva not connected or not enough of today's Canva limit left.
 */
export function startPictures(id: string, slots: string[], source: PicSource) {
  const item = getItem(id);
  if (!item) throw new UserError("That video doesn't exist.");
  if (pictureJobRunning(id)) throw new UserError("Pictures are already being made for this video: wait for them to finish.");
  if (!slots.length) throw new UserError("No pictures to make: every fact already has one.");
  for (const s of slots) {
    if (source === "claude" && s === "bg") throw new UserError("Claude finds real photos for the facts only. Make the background with Canva or upload one.");
    wanted(id, s); // throws when a slot has nothing to go on
  }
  if (source === "canva") {
    if (!canvaConnection().connected) throw new UserError("Connect Canva first (Chaos Creators → Canva).");
    const t = canvaToday();
    if (t.left < slots.length) throw new UserError(`${t.left === 0 ? LIMIT_MESSAGE : `Only ${t.left} Canva pictures are left today`} (${t.made} of ${t.limit}). Raise the limit in Chaos Creators → Usage, or make fewer.`);
  }
  const job: PicJob = { source, slots, done: [], failed: [], startedAt: new Date().toISOString() };
  jobs.set(id, job);
  const who = `Curious #${item.number}`;
  logEvent("info", `#${item.number}: making ${slots.length} picture${slots.length > 1 ? "s" : ""} with ${PIC_SOURCE_LABEL[source]}`, id);
  const run = source === "canva" ? () => withCanvaPictures(id, job) : () => withClaudePhotos(id, job);
  void usageFor(who, run)
    .catch((e) => {
      const msg = e instanceof UserError ? e.message : (e as Error).message;
      for (const s of job.slots) if (!job.done.includes(s) && !job.failed.some((f) => f.slot === s)) job.failed.push({ slot: s, error: msg });
    })
    .finally(() => {
      job.current = undefined;
      job.note = undefined;
      job.finishedAt = new Date().toISOString();
      const failed = job.failed.length ? `, ${job.failed.length} failed (${job.failed.map((f) => `${slotName(f.slot)}: ${f.error}`).join("; ")})` : "";
      logEvent(job.failed.length ? "alert" : "info", `#${item.number}: ${job.done.length} picture${job.done.length === 1 ? "" : "s"} made with ${PIC_SOURCE_LABEL[source]}${failed}`, id);
    });
}

// ------------------------------------------ Canva ------------------------------------------

/** Canva's "credit usage is cooling down" and similar: worth waiting for */
const COOLING = /cool|rate|limit|429|busy|try again/i;
const RETRY_WAIT = 5 * 60_000;
const MAX_TRIES = 6;
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));
const clock = (t: number) => new Date(t).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Kolkata" });

async function withCanvaPictures(id: string, job: PicJob) {
  await withCanva(async (client) => {
    for (const slot of job.slots) {
      job.current = slot;
      job.note = undefined;
      const w = wanted(id, slot);
      // Keeps the image Canva already made, so a retry never pays for it twice
      const mediaFile = path.join(itemDir(id), `canva-${slot}.media.txt`);
      for (let k = 1; ; k++) {
        try {
          const pages = await canvaPicture(w.prompt, w.shape, client, mediaFile);
          const page = pages.reduce((a, b) => (b.length > a.length ? b : a)); // a blank extra page is the small one
          saveFitted(id, slot, page, w.shape === "square");
          fs.rmSync(mediaFile, { force: true });
          job.done.push(slot);
          break;
        } catch (e) {
          const msg = e instanceof Error ? e.message : String(e);
          // The daily limit or a sign-out stops everything; Canva cooling down is waited out
          if (msg.includes(LIMIT_MESSAGE) || /connect canva|signed the studio out/i.test(msg)) throw e;
          if (k >= MAX_TRIES || !COOLING.test(msg)) {
            job.failed.push({ slot, error: msg.slice(0, 200) });
            break;
          }
          job.note = `Canva is cooling down, trying again at ${clock(Date.now() + RETRY_WAIT)}`;
          await wait(RETRY_WAIT);
          job.note = undefined;
        }
      }
    }
  });
}

/** Canva's PNG as a JPG (the square picture cut from the middle of its tall page). */
function saveFitted(id: string, slot: string, png: Buffer, square: boolean) {
  const dir = itemDir(id);
  const src = path.join(dir, `canva-${slot}.tmp.png`);
  const out = path.join(dir, `canva-${slot}.tmp.jpg`);
  fs.writeFileSync(src, png);
  try {
    const script =
      "import sys\nfrom PIL import Image\nim = Image.open(sys.argv[1]).convert('RGB')\nif sys.argv[3] == 'square':\n" +
      "    w, h = im.size; s = min(w, h); l = (w - s) // 2; t = (h - s) // 2; im = im.crop((l, t, l + s, t + s))\nim.save(sys.argv[2], quality=92)\n";
    const r = spawnSync(PYTHON, ["-I", "-c", script, src, out, square ? "square" : "full"], { windowsHide: true, timeout: 60_000, encoding: "utf8" });
    if (r.status !== 0 || !fs.existsSync(out)) throw new UserError(`Couldn't save Canva's picture: ${(r.stderr || r.error?.message || "").slice(-200)}`);
    savePicture(id, slot, "canva.jpg", fs.readFileSync(out));
  } finally {
    fs.rmSync(src, { force: true });
    fs.rmSync(out, { force: true });
  }
}

// ------------------------------------- Claude: a real photo -------------------------------------

const COMMONS = "https://commons.wikimedia.org/w/api.php";
// Wikimedia asks automated clients to name themselves (no personal details here)
const UA = { "User-Agent": "RSC-Classroom-CuriousFacts/1.0 (private educational video tool)" };
/** Free licences that allow use in a YouTube video with a credit line (no NC / ND) */
const FREE = /^(cc0|public domain|pd\b|no restrictions|cc[ -]by(-sa)?[ -]\d)/i;
const NOT_FREE = /\bnc\b|\bnd\b|non-?commercial|no ?deriv/i;

type Candidate = { title: string; url: string; preview: string; width: number; height: number; license: string; artist: string };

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
        imageinfo?: { thumburl?: string; width: number; height: number; mime: string; extmetadata?: Record<string, { value?: string }> }[];
      }
    >;
  };
};

async function searchCommons(q: string): Promise<Candidate[]> {
  const u = new URL(COMMONS);
  for (const [k, v] of Object.entries({
    action: "query",
    format: "json",
    generator: "search",
    gsrsearch: `${q} filetype:bitmap`,
    gsrnamespace: "6",
    gsrlimit: "12",
    prop: "imageinfo",
    iiprop: "url|size|mime|extmetadata",
    iiurlwidth: "1280",
    iiextmetadatafilter: "LicenseShortName|Artist|ObjectName",
  }))
    u.searchParams.set(k, v);
  const r = await fetch(u, { headers: UA, signal: AbortSignal.timeout(30_000) });
  if (!r.ok) throw new UserError(`Wikimedia Commons didn't answer (${r.status}).`);
  const pages = Object.values(((await r.json()) as CommonsAnswer).query?.pages ?? {});
  const out: Candidate[] = [];
  for (const p of pages) {
    const ii = p.imageinfo?.[0];
    if (!ii?.thumburl || !/^image\/(jpeg|png|webp|tiff)$/.test(ii.mime)) continue;
    if (Math.min(ii.width, ii.height) < 700) continue; // too small for a video
    const meta = ii.extmetadata ?? {};
    const license = strip(meta.LicenseShortName?.value ?? "");
    if (!FREE.test(license) || NOT_FREE.test(license)) continue;
    const name = strip(meta.ObjectName?.value ?? "") || p.title.replace(/^File:/, "").replace(/\.\w+$/, "");
    out.push({
      title: name,
      url: ii.thumburl,
      // Wikimedia serves fixed thumbnail widths; 330 px is one of them and plenty for choosing
      preview: ii.thumburl.replace(/\/1280px-/, "/330px-"),
      width: ii.width,
      height: ii.height,
      license,
      artist: strip(meta.Artist?.value ?? "").replace(/^(image|photo(graph)?)\s*:\s*/i, "").slice(0, 80),
    });
  }
  return out;
}

const QUERY_SCHEMA = { type: "object", additionalProperties: false, required: ["queries"], properties: { queries: { type: "array", items: { type: "string" } } } };
const PICK_SCHEMA = { type: "object", additionalProperties: false, required: ["choice", "reason"], properties: { choice: { type: "integer" }, reason: { type: "string" } } };
const NO_KEY = "Add the Claude API key first (Chaos Creators → Make facts with Claude).";

async function findPhoto(id: string, slot: string, avoid: Set<string>) {
  const w = wanted(id, slot);
  const about = `Fact: ${w.headline}\nPicture wanted: ${w.title}\nWhat the picture should show: ${w.prompt}`;
  const terms = JSON.parse(
    await askClaude(
      "You find real photos on Wikimedia Commons for a YouTube facts video. Give 3 short search queries (2 to 4 words each, English, the most specific first) that would find a real photograph of the picture's main subject on Wikimedia Commons. Name the thing itself (an animal, object, place, natural phenomenon), not the fact's wording.",
      about,
      QUERY_SCHEMA,
      2000,
      NO_KEY,
      { purpose: "Curious photo search" },
    ),
  ) as { queries: string[] };
  const seen = new Set<string>();
  const found: Candidate[] = [];
  for (const q of terms.queries.slice(0, 4)) {
    for (const c of await searchCommons(q).catch(() => [])) {
      if (seen.has(c.url) || avoid.has(c.url)) continue;
      seen.add(c.url);
      found.push(c);
    }
    if (found.length >= 8) break;
  }
  if (!found.length) throw new UserError("no free-licence photo found on Wikimedia Commons");
  // Claude looks at the photos (small previews) and picks one
  const shown: Candidate[] = [];
  const blocks: Anthropic.Beta.BetaContentBlockParam[] = [];
  for (const c of found.slice(0, 8)) {
    const r = await fetch(c.preview, { headers: UA, signal: AbortSignal.timeout(30_000) }).catch(() => null);
    const type = r?.headers.get("content-type")?.split(";")[0] ?? "";
    if (!r?.ok || !/^image\/(jpeg|png|webp|gif)$/.test(type)) continue;
    shown.push(c);
    blocks.push({ type: "text", text: `Photo ${shown.length}: "${c.title}"` });
    blocks.push({ type: "image", source: { type: "base64", media_type: type as "image/jpeg" | "image/png" | "image/webp" | "image/gif", data: Buffer.from(await r.arrayBuffer()).toString("base64") } });
  }
  if (!shown.length) throw new UserError("couldn't load the photos from Wikimedia Commons");
  blocks.push({
    type: "text",
    text:
      `${about}\n\nWhich photo is the best picture for this fact? It is shown as a sticker next to the fact, and blurred behind it.\n` +
      "A good one: a real photograph, one clear subject that matches what the picture should show, sharp and well lit. " +
      "Not: diagrams, maps, charts, drawings or scans of old pages (unless that is the subject), photos with text, watermarks or frames, " +
      "or a close-up of an identifiable person. Answer with its number, or 0 if none of them fits.",
  });
  const pick = JSON.parse(await askClaude("You choose pictures for a family-friendly YouTube facts channel.", blocks, PICK_SCHEMA, 2000, NO_KEY, { purpose: "Curious photo pick" })) as {
    choice: number;
    reason: string;
  };
  const chosen = shown[pick.choice - 1];
  if (!chosen) throw new UserError(`none of the photos fits (${pick.reason.slice(0, 120)})`);
  const r = await fetch(chosen.url, { headers: UA, signal: AbortSignal.timeout(60_000) });
  const type = r.headers.get("content-type")?.split(";")[0] ?? "";
  const ext = { "image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp" }[type];
  if (!r.ok || !ext) throw new UserError(`couldn't download the photo (${r.status})`);
  savePicture(id, slot, `photo${ext}`, Buffer.from(await r.arrayBuffer()));
  const pd = /^(cc0|public domain|pd\b|no restrictions)/i.test(chosen.license);
  saveCredit(id, slot, `Photo: “${chosen.title}”${chosen.artist ? ` by ${chosen.artist}` : ""}, ${pd ? "public domain" : chosen.license}, via Wikimedia Commons`);
  avoid.add(chosen.url);
}

async function withClaudePhotos(id: string, job: PicJob) {
  const avoid = new Set<string>(); // never the same photo twice in one video
  for (const slot of job.slots) {
    job.current = slot;
    try {
      await findPhoto(id, slot, avoid);
      job.done.push(slot);
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      // No key, no credit and the like stop everything; a fact without a good photo doesn't
      if (/API key|credit|Couldn't reach Claude/i.test(msg)) throw e;
      job.failed.push({ slot, error: msg.slice(0, 200) });
    }
  }
}
