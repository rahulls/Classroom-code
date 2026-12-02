import "server-only";
import path from "node:path";
import { SCENES, type SceneInfo } from "./catalog";
import { SAT_HOME, getSettings, readJson, writeJson } from "./store";

// New scene types wait for Rahul: he watches the preview on the Scenes page and approves it (or
// not). Only approved new scenes, plus the first eight, reach Claude's planner, the Settings list
// and the end-of-video promo tiles.

export type SceneVerdict = { status: "approved" | "rejected"; note?: string; at: string };

const FILE = () => path.join(SAT_HOME, "scene-review.json");

export const sceneReviews = () => readJson<Record<string, SceneVerdict>>(FILE()) ?? {};

export function setSceneReview(type: string, status: SceneVerdict["status"] | "undo", note?: string) {
  const all = sceneReviews();
  if (status === "undo") delete all[type];
  else all[type] = { status, note: note?.trim() || undefined, at: new Date().toISOString() };
  writeJson(FILE(), all);
  if (status !== "undo") seeSuggestions(type); // a fresh verdict = the applied changes were reviewed
}

// ------------------------------------------------------------------ suggestions
// Rahul writes a change he'd like (e.g. "slower cuts, more sparks"). Claude applies it in a session
// (scripts/satisfy-suggestions.mjs lists them and marks them applied / not possible with a reply).
// An applied suggestion shows a ✓ mark on the scene until Rahul reviews it again or presses "Got it".

export type SceneSuggestion = {
  id: string;
  type: string;
  text: string;
  at: string;
  status: "open" | "applied" | "declined";
  reply?: string;
  doneAt?: string;
  seenAt?: string;
};

const SUGG = () => path.join(SAT_HOME, "scene-suggestions.json");

export const sceneSuggestions = (): SceneSuggestion[] => readJson<SceneSuggestion[]>(SUGG()) ?? [];

export function addSceneSuggestion(type: string, text: string) {
  const all = sceneSuggestions();
  const id = `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
  all.push({ id, type, text: text.trim(), at: new Date().toISOString(), status: "open" });
  writeJson(SUGG(), all);
  return id;
}

export function seeSuggestions(type: string) {
  const all = sceneSuggestions();
  let changed = false;
  for (const s of all) {
    if (s.type === type && s.status !== "open" && !s.seenAt) {
      s.seenAt = new Date().toISOString();
      changed = true;
    }
  }
  if (changed) writeJson(SUGG(), all);
}

export function withdrawSuggestion(id: string) {
  const all = sceneSuggestions();
  const next = all.filter((s) => !(s.id === id && s.status === "open"));
  if (next.length !== all.length) writeJson(SUGG(), next);
  return next.length !== all.length;
}

export const isUsable = (s: SceneInfo, reviews = sceneReviews()) => !s.isNew || reviews[s.type]?.status === "approved";

/** Scene types the engine may be asked for: approved, and ticked in Settings (none ticked = all). */
export function usableScenes() {
  const reviews = sceneReviews();
  const usable = SCENES.filter((s) => isUsable(s, reviews)).map((s) => s.type);
  const chosen = getSettings().scenes.filter((t) => usable.includes(t));
  return chosen.length >= 3 ? chosen : usable;
}

export const waitingScenes = () => {
  const reviews = sceneReviews();
  return SCENES.filter((s) => s.isNew && !reviews[s.type]);
};
