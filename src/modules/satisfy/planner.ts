import "server-only";
import path from "node:path";
import { askClaude } from "@/modules/chaos/generate";
import { usageFor } from "@/modules/chaos/usage";
import { FRAME_SECONDS, KEYS, PALETTE_NAMES, SCENES, cleanPlan, planSeconds, type Plan } from "./catalog";
import { usableScenes } from "./scene-review";
import { getSettings, itemDir, listItems, readJson, writeJson, type Item } from "./store";

// The planner: Claude picks the scenes, their order, colours and settings for one video and writes
// the prompt Rahul approves, plus the YouTube title, description, tags and the thumbnail brief.
// One call per plan (about $0.03–0.06), logged in the Chaos usage report as "Satisfying: …".

export const draftFile = (id: string) => path.join(itemDir(id), "draft.json");
export const getDraft = (id: string) => readJson<Plan>(draftFile(id));
export const saveDraft = (id: string, p: Plan) => writeJson(draftFile(id), p);

const str = { type: "string" };

const schemaFor = (allowed: string[]) => ({
  type: "object",
  additionalProperties: false,
  required: ["prompt", "title", "description", "tags", "intro_text", "thumbnail_text", "thumbnail_brief", "scenes"],
  properties: {
    prompt: str,
    title: str,
    description: str,
    tags: { type: "array", items: str },
    intro_text: str,
    thumbnail_text: str,
    thumbnail_brief: str,
    scenes: {
      type: "array",
      items: {
        type: "object",
        additionalProperties: false,
        required: ["type", "title", "seconds", "palette", "key", "params"],
        properties: {
          type: { type: "string", enum: allowed },
          title: str,
          seconds: { type: "number" },
          palette: { type: "string", enum: PALETTE_NAMES },
          key: { type: "string", enum: KEYS },
          // a name/value list (a schema with every scene's own settings is too complex for structured output)
          params: { type: "array", items: { type: "object", additionalProperties: false, required: ["name", "value"], properties: { name: str, value: str } } },
        },
      },
    },
  },
});

function catalogText(allowed: string[]) {
  return SCENES.filter((s) => !allowed.length || allowed.includes(s.type))
    .map((s) => {
      const params = s.params.map((p) => ("options" in p ? `${p.key}: ${p.many ? "comma-separated list of " : "one of "}${p.options.join(" | ")} (${p.hint})` : `${p.key}: ${p.min}–${p.max}${p.int ? " whole number" : ""} (${p.hint})`));
      return `- ${s.type} — "${s.title}": ${s.idea} Sound: ${s.sound}\n  params: ${params.join("; ")}`;
    })
    .join("\n");
}

function history(skipId: string) {
  return listItems()
    .filter((r) => r.id !== skipId && r.status !== "planning")
    .sort((a, b) => b.number - a.number)
    .slice(0, 12)
    .map((r) => {
      const d = getDraft(r.id);
      if (!d) return null;
      const sc = d.scenes.map((s) => `${s.type}/${s.palette}`).join(", ");
      return `#${r.number} ${r.status === "rejected" ? "(REJECTED" + (r.rejectReason ? `: ${r.rejectReason}` : "") + ") " : ""}"${d.title}" — ${sc}`;
    })
    .filter(Boolean)
    .join("\n");
}

/** A random draw of the usable scenes for one video (scenes of the last 2 videos only if needed). */
function randomPool(usable: string[], skipId: string, size = 12) {
  if (usable.length <= size) return usable;
  const recent = new Set(
    listItems()
      .filter((r) => r.id !== skipId && r.status !== "rejected")
      .sort((a, b) => b.number - a.number)
      .slice(0, 2)
      .flatMap((r) => getDraft(r.id)?.scenes.map((x) => x.type) ?? []),
  );
  const shuffle = (a: string[]) => a.map((t) => [Math.random(), t] as const).sort((x, y) => x[0] - y[0]).map((x) => x[1]);
  return [...shuffle(usable.filter((t) => !recent.has(t))), ...shuffle(usable.filter((t) => recent.has(t)))].slice(0, size);
}

export async function writePlan(item: Item): Promise<Plan> {
  const s = getSettings();
  const allowed = randomPool(usableScenes(), item.id);
  const sceneSeconds = Math.round(s.minutes * 60 - FRAME_SECONDS);
  const previous = getDraft(item.id);
  const system = [
    `You plan one video a day for a YouTube channel of oddly satisfying physics animations${s.channelName ? ` called "${s.channelName}"` : ""}. Each video is about ${s.minutes} minutes long: a 4-second intro, then several animated scenes, then a 7-second ending card and a 9-second channel promo. There is no narration and no music: every bounce, pop and click makes a musical sound (pentatonic notes in the scene's key), so the visuals and sounds carry the video.`,
    `The engine can render only these scene types:\n${catalogText(allowed)}`,
    `Colour palettes: ${PALETTE_NAMES.join(", ")} (pastel is the only light one). Musical keys: ${KEYS.join(", ")}.`,
    [
      "Rules for the plan:",
      "- These scene types were drawn at random for this video: build it from them (a fresh mix every day).",
      `- 7 to 9 scenes whose seconds add up to about ${sceneSeconds} (each 45–90 seconds). A scene type may appear twice only with clearly different settings and palette.`,
      "- Order them for a good watch: a strong, instantly satisfying opener; vary calm and chaotic scenes; end on something with a big payoff (a winner, a full shape, everything lining up).",
      "- params: a list of {name, value} using only that scene's params (values as text, e.g. {name: \"gap_deg\", value: \"28\"} or {name: \"shapes\", value: \"heart,star\"}); leave a param out to use its default.",
      "- Neighbouring scenes use different palettes and keys. Use the params to make each scene feel fresh (do not always use the middle of a range).",
      "- Scene titles: short (max 28 characters), may be playful (e.g. \"Can It Escape?\").",
      "- Be different from the recent videos listed below: other openers, combinations, palettes and titles.",
      "",
      "Write for Rahul, who approves it:",
      '- "prompt": the whole video in plain words, 6–12 short lines: the idea of this episode, then one line per scene (what happens, the look, the sound), and what makes it satisfying. No jargon, no parameter names.',
      "",
      "YouTube (honest, no clickbait lies, no emojis in the title, no #shorts):",
      "- title: max 70 characters, curiosity + search words (oddly satisfying, relaxing, physics simulation, ASMR…). Include the episode number only if it reads naturally.",
      "- description: 4–8 short lines: what's in the video (it may list the scenes with their order), a question that invites comments (e.g. which was the most satisfying), subscribe for a new one every day, then a line of 3–5 hashtags.",
      "- tags: 10–15 search phrases.",
      "- intro_text: shown big at the start, max 40 characters.",
      "- thumbnail_text: 2–4 big words for the thumbnail (e.g. \"CAN IT ESCAPE?\").",
      "- thumbnail_brief: what Canva should draw for a 16:9 YouTube thumbnail: describe ONE scene of this video exactly as it looks (shapes, glowing balls, the palette's colours, a dark or light background), bold and simple, readable as a tiny phone thumbnail, with the thumbnail_text as the only text, big, with a thick outline. No people, faces, logos, brand names or watermarks. Keep the bottom-right corner free (YouTube shows the length there).",
    ].join("\n"),
    s.plannerNotes ? `Rahul's standing wishes: ${s.plannerNotes}` : "",
  ]
    .filter(Boolean)
    .join("\n\n");
  const recent = history(item.id);
  const user = [
    `Plan video #${item.number}.`,
    recent ? `Recent videos (newest first):\n${recent}` : "This is the channel's first video.",
    item.changeNote && previous ? `Rahul asked for changes to this plan:\n"${item.changeNote}"\n\nThe plan he saw:\n${JSON.stringify({ prompt: previous.prompt, title: previous.title, scenes: previous.scenes })}` : "",
  ]
    .filter(Boolean)
    .join("\n\n");
  const text = await usageFor(`Satisfying: video #${item.number}`, () =>
    askClaude(system, user, schemaFor(allowed), 12000, "No Claude API key yet: add it in Chaos Creators (Make facts → Claude key).", { purpose: "Satisfying video plan" }),
  );
  const raw = JSON.parse(text) as Omit<Partial<Plan>, "scenes"> & { scenes?: (Omit<Plan["scenes"][number], "params"> & { params?: { name: string; value: string }[] })[] };
  const scenes = (raw.scenes ?? []).map((sc) => ({ ...sc, params: Object.fromEntries((sc.params ?? []).map((p) => [p.name.trim(), p.value.includes(",") ? p.value.split(",").map((x) => x.trim()) : p.value.trim()])) }));
  const { plan, problems } = cleanPlan({ ...raw, scenes }, s.minutes, allowed);
  if (plan.scenes.length < 3) throw new Error(`Claude's plan wasn't usable: ${problems.join("; ")}`);
  saveDraft(item.id, plan);
  return plan;
}

export const minutesOf = (p: Plan) => Math.round((planSeconds(p) / 60) * 10) / 10;
