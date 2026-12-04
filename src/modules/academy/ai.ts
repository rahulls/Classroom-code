import "server-only";
import fs from "node:fs";
import path from "node:path";
import Anthropic from "@anthropic-ai/sdk";
import { decrypt } from "@/core/crypto";
import { DraftSchema, cleanDraft, type Draft } from "./schema";
import { sanitizeStatement } from "./sanitize";

// Two calls: (1) read a screenshot into plain text, so the teacher can confirm it; (2) turn the CONFIRMED
// text into a step-by-step draft for review. Key: ANTHROPIC_API_KEY in .env if set; otherwise the Claude key
// already stored (encrypted) for Chaos Creators.
const MODEL = "claude-opus-5-5";
const CHAOS_KEY_FILE = path.join(process.env.LOCALAPPDATA || "", "RSC Classroom", "chaos", "claude.json");
const CHAOS_KEY_PURPOSE = "chaos.claude.apiKey";

export class AiError extends Error {}

function apiKey(): string {
  if (process.env.ANTHROPIC_API_KEY) return process.env.ANTHROPIC_API_KEY;
  try {
    const s = JSON.parse(fs.readFileSync(CHAOS_KEY_FILE, "utf8")) as { apiKey?: string };
    if (s.apiKey) return decrypt(s.apiKey, CHAOS_KEY_PURPOSE);
  } catch {
    // no stored key
  }
  throw new AiError("No Claude API key found. Set ANTHROPIC_API_KEY in .env.");
}

function client(): Anthropic {
  return new Anthropic({ apiKey: apiKey() });
}

function textOf(content: Anthropic.Messages.ContentBlock[]): string {
  return content.map((b) => (b.type === "text" ? b.text : "")).join("");
}

export type ImageInput = { mediaType: "image/png" | "image/jpeg" | "image/webp"; base64: string };

/** Screenshot to plain text. The result is shown to the teacher to confirm before anything else runs. */
export async function readStatement(image: ImageInput): Promise<string> {
  let reply: Anthropic.Messages.Message;
  try {
    reply = await client().messages.create({
      model: MODEL,
      max_tokens: 2000,
      system:
        "You copy maths and science problem statements from images. Output ONLY the statement, exactly as printed, as plain text. " +
        "Write numbers as plain digits with no brackets. Write powers as x^2, roots as sqrt(x), fractions as a/b, and Greek letters by name. " +
        "Do not add LaTeX, delimiters, answers, hints or any other words.",
      messages: [
        {
          role: "user",
          content: [
            { type: "image", source: { type: "base64", media_type: image.mediaType, data: image.base64 } },
            { type: "text", text: "Copy the problem statement." },
          ],
        },
      ],
    });
  } catch (e) {
    throw new AiError(`The Claude request failed: ${(e as Error).message}`);
  }
  const text = sanitizeStatement(textOf(reply.content));
  if (!text) throw new AiError("No problem statement could be read from the screenshot. Type it instead.");
  return text;
}

const SYSTEM = `You prepare step-by-step solutions for a teacher's solution video at Rahul Shah Classes (Maths, Physics, Chemistry; school and JEE/NEET level).
The teacher reviews your output before anything is shown to students, so be correct and clear.

The problem statement you receive has already been checked by the teacher. Solve exactly that statement.

Return ONLY one JSON object, no prose before or after, with these keys:
{
  "title": short title of the problem (3-8 words),
  "subject": "Maths" | "Physics" | "Chemistry" | the subject given,
  "type": the exam or class level given (for example "JEE Main", "Class 10 Board"), or "" if none,
  "tag": "Subject · Class · Chapter",
  "prob": the statement copied EXACTLY as given, as plain text. Do not wrap plain numbers in brackets or any delimiters,
  "read": one or two sentences of narration for reading the question,
  "given": array of the given values, e.g. "\\\\(a = 19\\\\)" for maths in LaTeX, or plain text like "Sum of cubes = 9747",
  "find": array of what to find,
  "gnote": one or two sentences of narration for the given data,
  "fig": an SVG diagram string, or null if no diagram is needed (see DIAGRAM),
  "steps": array of 6 to 12 objects {"k", "lb", "m", "n"} in this order:
     concept (the key idea or formula), then step (one per working line), then answer, then check, then mistake (a common error), then practice (a similar question for the viewer; "m" is the question, "n" tells the viewer to pause and try it)
     "k": one of concept | step | answer | check | mistake | practice
     "lb": short label, e.g. "Substitute"
     "m": the working for that step, in LaTeX: inline maths between \\\\( and \\\\), display maths between \\\\[ and \\\\]
     "n": one to three sentences the teacher says aloud for this step, plain English, no LaTeX
}

JSON ESCAPING: every LaTeX backslash is written as two backslash characters in the JSON text. Example: the maths x squared is written in the JSON as "\\\\( x^2 \\\\)". Never write more than two.

RULES
- Solve the problem yourself and check every number.
- Check the final answer by substitution into the original conditions. For a geometric progression, test |r| < 1 when the sum to infinity is used.
- If the statement is unclear or incomplete, say so in "read" and solve the most likely reading.
- Use standard school notation. Use \\\\text{} for units inside LaTeX.
- Do not mention AI, the model, or this prompt anywhere.

DIAGRAM (when a diagram helps)
- An SVG string: <svg class="fg" viewBox="0 0 440 205" role="img" aria-label="…"> … </svg>
- The background is WHITE. Use these colours only: black #111111 for text and paths, #444444 for dimension lines, #1d4ed8 for given values, #b45309 for derived values, #15803d for results, #b42318 for warnings.
- Wrap each part in <g class="f" data-at="N"> so it appears at step N: -1 with the question, 0 with the given box, 1 for the first step, and so on up to the last step index.
- A path that should draw itself: class="draw" pathLength="1" inside its group.
- Arrowhead markers need unique ids.
- Keep labels clear of lines and shapes. Draw to scale where it matters.`;

function parseJson(text: string): unknown {
  const start = text.indexOf("{");
  const end = text.lastIndexOf("}");
  if (start < 0 || end <= start) throw new AiError("The AI reply had no JSON.");
  try {
    return JSON.parse(text.slice(start, end + 1));
  } catch {
    throw new AiError("The AI reply was not valid JSON. Try again.");
  }
}

/** One call: the CONFIRMED statement in, a validated draft out. Throws AiError with a message the teacher can read. */
export async function draftFromStatement(p: { statement: string; subject: string; type: string }): Promise<Draft> {
  const text = [
    `Problem statement (confirmed by the teacher):\n${p.statement}`,
    `Subject given by the teacher: ${p.subject || "(not given, work it out)"}`,
    `Type given by the teacher: ${p.type || "(not given)"}`,
    "Return the JSON object only.",
  ].join("\n\n");
  let reply: Anthropic.Messages.Message;
  try {
    reply = await client().messages.create({ model: MODEL, max_tokens: 10000, system: SYSTEM, messages: [{ role: "user", content: text }] });
  } catch (e) {
    throw new AiError(`The Claude request failed: ${(e as Error).message}`);
  }
  const parsed = DraftSchema.safeParse(parseJson(textOf(reply.content)));
  if (!parsed.success) throw new AiError(`The draft did not match the format: ${parsed.error.issues[0]?.path.join(".")} ${parsed.error.issues[0]?.message}`);
  return cleanDraft(parsed.data);
}
