// Flag Memory Challenge videos (the studio's Flags tab; engine: src/Chaos creators/engine/flags_video.py).
// A round: `show` flags flash one by one (1 s each), then a grid of `grid` flags with only `find` of
// them hidden in it; viewers have `searchSeconds` to spot them, then the found flags pop in the grid.
// Shared by the studio page (preview + Shuffle) and the server (it checks what the page sends), so
// what Rahul sees in the preview is exactly what the video shows.

import COUNTRIES_JSON from "@/Chaos creators/flags/countries.json";

export const COUNTRIES = COUNTRIES_JSON as Record<string, string>;
export const flagName = (code: string) => COUNTRIES[code] ?? code.toUpperCase();
export const FLAG_CODE_RE = /^[a-z]{2}$/;

export const FLAG_LEVELS = {
  easy: { label: "Easy", detail: "Well-known flags, no look-alikes" },
  medium: { label: "Medium", detail: "More countries, a few look-alikes in the grid" },
  hard: { label: "Hard", detail: "Look-alike flags hidden among the decoys (Chad and Romania…)" },
} as const;
export type FlagLevel = keyof typeof FLAG_LEVELS;

export const FLAG_DEFAULTS = { show: 10, find: 5, grid: 30, flagSeconds: 1, searchSeconds: 30 };
/** Rahul's planned series (26 Nov 2026): 12 flag memory videos. */
export const FLAG_SERIES: Record<FlagLevel, number> = { easy: 4, medium: 3, hard: 5 };
/** A made video, for the series panel and for not repeating flags (from flags-log.ts). */
export type MadeFlagsVideo = { jobId: string; title: string; level: FlagLevel; createdAt: string; shown: string[] };
// The 25-level series (28 Nov 2026) starts at 2 shown, 1 to find, a grid of 5
export const FLAG_LIMITS = { show: [2, 15], find: [1, 10], grid: [5, 36], flagSeconds: [0.5, 3], searchSeconds: [10, 60], rounds: [1, 10] } as const;
export type FlagOptions = typeof FLAG_DEFAULTS;
/** One round. A series video's warm-up round has its own sizes and times (an earlier level's). */
export type FlagRound = { show: string[]; find: string[]; grid: string[]; flagSeconds?: number; searchSeconds?: number; warmup?: number };

/** Flags most viewers know (easy). */
const EASY = (
  "in us gb fr de it es jp cn br ca au ru mx ar za eg ng ke sa ae tr kr pk bd lk np nz ie ch se no fi dk nl be pt gr pl ua il " +
  "jm cu cl co pe th vn my sg ph qa gh"
).split(" ");
/** Added for medium: well-travelled countries with distinctive or tricky flags. */
const MEDIUM_MORE = (
  "at hu cz sk ro bg hr rs si ee lv lt is lu mc ma dz tn et tz ug ci sn cm jo kw bh om lb sy iq ir af kz uz mn kh la mm bt mv " +
  "ve ec bo py uy cr pa do ht bs tt hn gt sv ni td md ad ml gn id ye ly sd zw zm ao mz na bw cy mt ge am az by al mk ba me ne pw lr cg cd"
).split(" ");

/**
 * Twin flags: the pairs Rahul approved as easily confused (src/Chaos creators/flags/twin-pairs.csv,
 * Twin = yes; 29 Nov 2026). The CSV is the one source: the server re-reads it for every series video
 * (flags-series.ts readTwinPairs) and the engine reads it for the twin alert. This copy is the
 * studio page's default; refresh it when the CSV changes.
 */
export const TWIN_PAIRS: [string, string][] = [
  ["td", "ro"], ["td", "ad"], ["ro", "ad"], ["ro", "md"], ["ad", "md"], ["id", "mc"], ["id", "pl"], ["mc", "pl"],
  ["ie", "ci"], ["ie", "it"], ["it", "mx"], ["nl", "lu"], ["nl", "py"], ["py", "hr"], ["au", "nz"], ["sn", "ml"],
  ["sn", "gn"], ["ml", "gn"], ["no", "dk"], ["co", "ec"], ["sk", "ru"], ["be", "de"], ["in", "ne"], ["ni", "sv"],
  ["kw", "ae"], ["jo", "ps"], ["jo", "sd"], ["ps", "sd"], ["at", "lv"], ["ye", "eg"], ["ye", "iq"], ["eg", "iq"],
  ["tr", "tn"], ["us", "lr"], ["us", "my"], ["lr", "my"],
];
/** Each flag's twins. */
export type Twins = Map<string, string[]>;
export function twinMap(pairs: [string, string][]): Twins {
  const m: Twins = new Map();
  for (const [a, b] of pairs) {
    if (a === b) continue;
    if (!m.get(a)?.includes(b)) m.set(a, [...(m.get(a) ?? []), b]);
    if (!m.get(b)?.includes(a)) m.set(b, [...(m.get(b) ?? []), a]);
  }
  return m;
}
const DEFAULT_TWINS = twinMap(TWIN_PAIRS);

const known = (codes: string[]) => codes.filter((c) => c in COUNTRIES);
export const FLAG_POOLS: Record<FlagLevel, string[]> = {
  easy: known(EASY),
  medium: known([...new Set([...EASY, ...MEDIUM_MORE])]),
  hard: Object.keys(COUNTRIES),
};

/** A small seeded random generator (the same seed always picks the same flags). */
function rng(seed: number) {
  let a = seed >>> 0 || 1;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const shuffle = <T,>(list: T[], r: () => number) => {
  const a = [...list];
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(r() * (i + 1));
    [a[i], a[j]] = [a[j]!, a[i]!];
  }
  return a;
};

/**
 * One round's flags. Two twins are never both shown. Easy: no twin of a shown flag in the grid.
 * Medium: a few twins of the shown flags among the decoys. Hard: most shown flags have a twin, and
 * every shown flag's twin is in the grid (a twin of a flag that is NOT hidden is the nastiest decoy).
 * Twins = Rahul's approved pairs (`more.twins`, else TWIN_PAIRS).
 */
export function pickRound(
  level: FlagLevel,
  seed: number,
  opt: FlagOptions = FLAG_DEFAULTS,
  avoid: Set<string> = new Set(),
  more: { theme?: string[]; seen?: Set<string>; twins?: Twins; reserve?: Set<string> } = {},
): FlagRound {
  const r = rng(seed);
  const T = more.twins ?? DEFAULT_TWINS;
  const isTwin = (a: string, b: string) => T.get(a)?.includes(b) ?? false;
  // flags kept out of the video completely (the closing question's pair)
  const reserve = more.reserve ?? new Set<string>();
  if (reserve.size) avoid = new Set([...avoid, ...reserve]);
  // a level's theme flags come first; then the rest of the level's flags; never one in `avoid`
  const theme = (more.theme ?? []).filter((c) => c in COUNTRIES && !avoid.has(c));
  const pool = [...shuffle(theme, r), ...shuffle(FLAG_POOLS[level].filter((c) => !avoid.has(c) && !theme.includes(c)), r)];
  const show: string[] = [];
  const canShow = (c: string) => !show.includes(c) && !show.some((s) => isTwin(s, c));
  const take = (c: string) => show.push(c);
  if (level === "hard") {
    // about 7 of 10 flags that have a twin (the theme's own first), no two of them twins
    const hasTwin = (c: string) => c in COUNTRIES && !avoid.has(c) && (T.get(c) ?? []).some((x) => x in COUNTRIES);
    const withTwin = [...T.keys()].filter(hasTwin);
    const order = [...shuffle(withTwin.filter((c) => theme.includes(c)), r), ...shuffle(withTwin.filter((c) => !theme.includes(c)), r)];
    for (const c of order) {
      if (show.length >= Math.ceil(opt.show * 0.7)) break;
      if (canShow(c)) take(c);
    }
  }
  for (const c of pool) {
    if (show.length >= opt.show) break;
    if (canShow(c)) take(c);
  }
  const shownSet = new Set(show);
  const find = shuffle(show, r).slice(0, opt.find);
  const grid = [...find];
  const inGrid = new Set(grid);
  const add = (c: string) => {
    if (grid.length < opt.grid && !inGrid.has(c) && !shownSet.has(c) && !reserve.has(c) && c in COUNTRIES) {
      grid.push(c);
      inGrid.add(c);
    }
  };
  const twins = (c: string) => shuffle(T.get(c) ?? [], r);
  if (level === "hard") {
    const notHidden = show.filter((c) => !find.includes(c));
    for (const c of [...notHidden, ...find]) twins(c).slice(0, 1).forEach(add);
  } else if (level === "medium") {
    for (const c of shuffle(show, r).slice(0, 3)) twins(c).slice(0, 1).forEach(add);
  }
  // Easy: no decoy is a twin of a shown flag. A flag shown in an earlier round of the video is a
  // decoy only when nothing else is left (viewers would think they saw it here).
  const okDecoy = (c: string) => level !== "easy" || !show.some((s) => isTwin(s, c));
  const seen = more.seen ?? new Set<string>();
  const decoys = shuffle(FLAG_POOLS[level === "hard" ? "medium" : level], r).filter(okDecoy);
  for (const c of decoys) if (!seen.has(c)) add(c);
  for (const c of decoys) add(c);
  for (const c of shuffle(Object.keys(COUNTRIES), r)) add(c); // a tiny pool (custom sizes): fill from all
  return { show, find, grid: shuffle(grid, r) };
}

/** Several rounds: no flag is shown twice in one video. */
export function pickRounds(level: FlagLevel, seed: number, rounds: number, opt: FlagOptions = FLAG_DEFAULTS): FlagRound[] {
  const out: FlagRound[] = [];
  const avoid = new Set<string>();
  for (let i = 0; i < rounds; i++) {
    const rd = pickRound(level, seed + i * 7919, opt, avoid);
    rd.show.forEach((c) => avoid.add(c));
    out.push(rd);
  }
  return out;
}

/** What's wrong with a round sent by the page (empty = fine). */
export function roundProblems(rd: FlagRound, opt: FlagOptions): string[] {
  const p: string[] = [];
  if (rd.warmup) opt = { ...opt, show: rd.show.length, find: rd.find.length, grid: rd.grid.length };
  const all = [...rd.show, ...rd.grid];
  if (all.some((c) => !(c in COUNTRIES))) p.push("unknown flag");
  if (rd.show.length !== opt.show) p.push(`${opt.show} flags to show`);
  if (rd.find.length !== opt.find) p.push(`${opt.find} flags to find`);
  if (rd.grid.length !== opt.grid) p.push(`${opt.grid} flags in the grid`);
  if (new Set(rd.show).size !== rd.show.length || new Set(rd.grid).size !== rd.grid.length) p.push("a flag twice");
  if (rd.find.some((c) => !rd.show.includes(c) || !rd.grid.includes(c))) p.push("a flag to find that isn't shown or isn't in the grid");
  if (rd.grid.some((c) => rd.show.includes(c) && !rd.find.includes(c))) p.push("a shown flag in the grid that isn't one to find");
  return p;
}

// ============================== the 25-level series ==============================
/** One row of src/Chaos creators/flags/levels.csv (read by flags-series.ts). */
export type SeriesLevel = {
  n: number;
  stage: number;
  stageName: string;
  name: string;
  show: number;
  find: number;
  grid: number;
  flagSeconds: number;
  searchSeconds: number;
  type: "famous" | "well-known" | "matching";
  theme: string;
  themeCodes: string[]; // empty = the whole type
  warmup: number; // 0 = none
  title: string;
};
export const SERIES_ROUNDS = { youtube: 10, shorts: 3 } as const;
export const TYPE_POOL: Record<SeriesLevel["type"], FlagLevel> = { famous: "easy", "well-known": "medium", matching: "hard" };
export const levelOptions = (L: SeriesLevel): FlagOptions => ({ show: L.show, find: L.find, grid: L.grid, flagSeconds: L.flagSeconds, searchSeconds: L.searchSeconds });

/**
 * A series video's rounds: round 1 is a warm-up at the level's warm-up level (so nobody fails the
 * first round), the rest at the level itself. No flag is shown twice in the video while the pool
 * lasts; the level's theme flags are used first; flags shown earlier stay out of later grids.
 */
export function pickSeriesRounds(L: SeriesLevel, warm: SeriesLevel | null, rounds: number, seed: number, twins?: Twins, reserve?: Set<string>): FlagRound[] {
  const out: FlagRound[] = [];
  const shown = new Set<string>();
  for (let i = 0; i < rounds; i++) {
    const lv = i === 0 && warm ? warm : L;
    const pool = TYPE_POOL[lv.type];
    const opt = levelOptions(lv);
    // the pool ran out: let earlier flags come back rather than fail
    const avoid = FLAG_POOLS[pool].filter((c) => !shown.has(c)).length >= opt.show + 2 ? new Set(shown) : new Set<string>();
    const rd = pickRound(pool, seed + i * 7919, opt, avoid, { theme: lv.themeCodes, seen: shown, twins, reserve });
    rd.show.forEach((c) => shown.add(c));
    out.push(lv === L ? rd : { ...rd, flagSeconds: lv.flagSeconds, searchSeconds: lv.searchSeconds, warmup: lv.n });
  }
  return out;
}

/** The game's name in the YouTube lines (a suggestion; Rahul may pick another). */
export const FLAG_GAME_NAME = "Flag Flash";

/** Ready-made YouTube lines (editable in the studio). */
export function flagsYoutubeDefaults(level: FlagLevel, rounds: number, opt: FlagOptions, shorts: boolean) {
  const lv = FLAG_LEVELS[level].label;
  const title = `Flag Memory Challenge (${lv}): Can You Find ${opt.find} of ${opt.show} Flags in ${opt.searchSeconds} Seconds?${shorts ? " #shorts" : ""}`;
  // Rahul's fun description (26 Nov 2026), filled in with this video's sizes, level and rounds
  const each = opt.flagSeconds === 1 ? "one second each" : `${opt.flagSeconds} seconds each`;
  const total = opt.find * rounds;
  const levelLine =
    level === "hard"
      ? "🔴 This one is HARD: look-alike flags are hiding in the grid to trick you! 😱 Think you can tell Chad from Romania? 😉"
      : level === "medium"
        ? "🟠 This one is MEDIUM: more countries, and a few sneaky look-alikes! 😏"
        : "🟢 This one is EASY: perfect for warming up your brain! 😄";
  const description = [
    `🚩⚡ ${FLAG_GAME_NAME.toUpperCase()}: The Flag Memory Challenge! Can YOU find ${opt.find} flags in ${opt.searchSeconds} seconds?`,
    "",
    `Get ready to test your brain! 🧠 ${opt.show} flags will FLASH on your screen, ${each}, super fast! Then the real challenge begins: ${opt.find} of them are hiding in a giant grid of ${opt.grid} flags. You've got just ${opt.searchSeconds} seconds to spot them all! ⏱️`,
    "",
    "👀 Watch closely… remember the colours, the stars, the stripes…",
    "🔍 Hunt them down in the grid. Every flag has a number, so shout it out when you find one!",
    "⏰ Beat the clock before time's up!",
    "✨ Then watch the hidden flags POP out and see how many you got right!",
    ...(rounds > 1 ? [`🏁 ${rounds} rounds, ${rounds * opt.show} different flags. Keep count as you go!`] : []),
    "",
    "Are you a 🥇 Flag Genius, a 🥈 Map Master, a 🥉 Explorer… or a lost traveller? 😄",
    "",
    levelLine,
    "",
    `👇 Comment your score out of ${total}! Then challenge your friends and family to beat it!`,
    "🔔 Subscribe to Chaos Creators for more fun brain games!",
    "",
    `#flagquiz #memorygame #${FLAG_GAME_NAME.toLowerCase().replace(/[^a-z0-9]/g, "")} #geography #braingames${shorts ? " #shorts" : ""}`,
  ].join("\n");
  const tags = [FLAG_GAME_NAME.toLowerCase(), "flag memory challenge", "flag quiz", "guess the flag", "memory game", "flags of the world", "geography quiz", "country flags", "brain games", "memory test", "flag game", `${lv.toLowerCase()} flag quiz`, "chaos creators"];
  return { title, description, tags };
}
