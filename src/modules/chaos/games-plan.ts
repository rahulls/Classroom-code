// Planning for the game videos queue (games-series.ts), kept free of file access so it can be tested.
// Rahul, 7-8 Dec 2026: the queue makes one game video every 2 hours, going round robin over the games
// that have an approved series; each game uploads one video every 36 hours, alternating between a
// morning and an evening time (ideas.md "Upload times").

export const GAME_ORDER = ["target", "speed", "memory", "country", "slow", "mirror"] as const;
export type Game = (typeof GAME_ORDER)[number];

export const GAME_NAMES: Record<Game, string> = {
  target: "Make the Target",
  speed: "Speed Maths",
  memory: "Memory Chain",
  country: "Guess the Country",
  slow: "The Slow Change",
  mirror: "Broken Mirror",
};

export const HOUR = 3_600_000;
const IST = 5.5 * HOUR;

/** Each game's first publish hour (India time); with 36 hours between uploads it then alternates with 12 hours later. */
export const FIRST_HOUR: Record<Game, number> = { target: 7, speed: 8, memory: 9, country: 10, slow: 11, mirror: 6 };

/** A game's first publish time: its hour, or 12 hours later, India time, at least `lead` from now. */
export function firstSlot(game: Game, now: number, lead = 2 * HOUR): number {
  const midnight = Math.floor((now + IST) / (24 * HOUR)) * 24 * HOUR - IST;
  for (let k = 0; k < 8; k++) {
    const t = midnight + FIRST_HOUR[game] * HOUR + k * 12 * HOUR;
    if (t >= now + lead) return t;
  }
  return now + lead;
}

/** When a game's next video goes public: `everyHours` after its last one (keeping the rhythm if a slot was
 *  missed, never in the past), or its first slot. */
export function nextSlot(game: Game, lastPublish: number | null, now: number, everyHours = 36): number {
  if (lastPublish == null) return firstSlot(game, now);
  let t = lastPublish + everyHours * HOUR;
  while (t < now + 15 * 60_000) t += everyHours * HOUR;
  return t;
}

/** Round robin: the first game after `last` (in GAME_ORDER, wrapping round) that is in `candidates`. */
export function pickGame(candidates: readonly Game[], last: Game | undefined): Game | undefined {
  if (!candidates.length) return undefined;
  const start = last ? GAME_ORDER.indexOf(last) + 1 : 0;
  for (let k = 0; k < GAME_ORDER.length; k++) {
    const g = GAME_ORDER[(start + k) % GAME_ORDER.length]!;
    if (candidates.includes(g)) return g;
  }
  return undefined;
}

/** True when it is time to make the next video: the first one at once, then every `everyHours`. */
export const makeDue = (lastMadeAt: number | null, now: number, everyHours = 2) => lastMadeAt == null || now >= lastMadeAt + everyHours * HOUR;

// ------------------------------ one plan for the whole channel (Rahul, 8 Dec) ------------------------------
// "Publish 2 videos in 24 hours only; with 4 games each game is uploaded once in 2 days. One video made every
// 4 hours. I should be able to change the date-time of videos not yet uploaded." So: publish slots are a grid
// (firstHour India time, then every gapHours); the games take turns (video 1 of each game, then video 2, ...);
// a video already on YouTube keeps its time, a video Rahul set by hand ("pinned") keeps his time, every other
// video takes the next free slot.

export type PlanInput = { game: Game; video: number; publishAt?: number; pinned?: boolean; onYoutube?: boolean };
/** joinRank: a game approved after the others had started (The Slow Change, 11 Dec) takes its turns from the
 *  round the others were on, so its video 1 doesn't jump ahead of everyone's video 3 (Rahul: "round robin"). */
export type PlanSettings = { gapHours: number; firstHour: number; leadHours?: number; joinRank?: Partial<Record<Game, number>> };

/** The round a game joining now starts at: the earliest round any other game still has a video waiting in. */
export function joinRound(items: readonly PlanInput[], game: Game, joinRank: Partial<Record<Game, number>> = {}): number {
  let best = Infinity;
  for (const g of GAME_ORDER) {
    if (g === game) continue;
    const mine = items.filter((x) => x.game === g).sort((a, b) => a.video - b.video);
    const i = mine.findIndex((x) => !x.onYoutube);
    if (i >= 0) best = Math.min(best, (joinRank[g] ?? 0) + i);
  }
  return Number.isFinite(best) ? best : 0;
}

/** The publish grid's slots from `from` on: firstHour (India time) and every gapHours after it. */
export function slotsFrom(from: number, s: PlanSettings, count: number): number[] {
  const day = 24 * HOUR;
  const midnight = Math.floor((from + IST) / day) * day - IST;
  const out: number[] = [];
  for (let t = midnight + s.firstHour * HOUR - day; out.length < count; t += s.gapHours * HOUR) if (t >= from) out.push(t);
  return out;
}

/** Publish times for every video: "game#video" -> time. */
export function planSchedule(items: readonly PlanInput[], s: PlanSettings, now: number): Map<string, number> {
  const key = (x: PlanInput) => `${x.game}#${x.video}`;
  const out = new Map<string, number>();
  const taken: number[] = [];
  for (const x of items) {
    if ((x.onYoutube || x.pinned) && x.publishAt) {
      out.set(key(x), x.publishAt);
      taken.push(x.publishAt);
    }
  }
  // the games take turns: the 1st waiting video of each game (in game order), then the 2nd of each, ...
  const rank = new Map<string, number>();
  // a game's turn counts ALL its videos, those already on YouTube too (9 Dec: counting only the waiting ones let
  // one game jump the queue again after each upload)
  for (const g of GAME_ORDER) {
    items.filter((x) => x.game === g).sort((a, b) => a.video - b.video).forEach((x, i) => rank.set(key(x), (s.joinRank?.[g] ?? 0) + i));
  }
  const rest = items.filter((x) => !out.has(key(x))).sort((a, b) => rank.get(key(a))! - rank.get(key(b))! || GAME_ORDER.indexOf(a.game) - GAME_ORDER.indexOf(b.game));
  const near = (t: number) => taken.some((u) => Math.abs(u - t) < (s.gapHours * HOUR) / 2);
  const slots = slotsFrom(now + (s.leadHours ?? 6) * HOUR, s, rest.length + taken.length + 8);
  let i = 0;
  for (const x of rest) {
    while (i < slots.length - 1 && near(slots[i]!)) i++;
    const t = slots[i] ?? (slots[slots.length - 1]! + s.gapHours * HOUR);
    out.set(key(x), t);
    taken.push(t);
    i++;
  }
  return out;
}
