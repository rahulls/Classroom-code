import { describe, expect, it } from "vitest";
import { HOUR, firstSlot, joinRound, makeDue, nextSlot, pickGame, planSchedule, type Game, type PlanInput } from "../games-plan";

const ist = (iso: string) => Date.parse(iso + "+05:30");

describe("game videos queue planning", () => {
  it("puts a game's first video at its hour (or 12 h later), at least 2 hours ahead", () => {
    // Make the Target publishes at 07:00 or 19:00 India time
    expect(firstSlot("target", ist("2026-12-08T03:00:00"))).toBe(ist("2026-12-08T07:00:00"));
    expect(firstSlot("target", ist("2026-12-08T05:30:00"))).toBe(ist("2026-12-08T19:00:00"));
    expect(firstSlot("target", ist("2026-12-08T18:00:00"))).toBe(ist("2026-12-09T07:00:00"));
    expect(firstSlot("speed", ist("2026-12-08T03:00:00"))).toBe(ist("2026-12-08T08:00:00"));
  });

  it("uploads every 36 hours, alternating morning and evening, and never in the past", () => {
    const first = ist("2026-12-08T07:00:00");
    const second = nextSlot("target", first, ist("2026-12-08T09:00:00"));
    expect(second).toBe(ist("2026-12-09T19:00:00"));
    expect(nextSlot("target", second, ist("2026-12-09T09:00:00"))).toBe(ist("2026-12-11T07:00:00"));
    // a missed slot keeps the rhythm: the next 36-hour step that is still ahead
    expect(nextSlot("target", first, ist("2026-12-12T00:00:00"))).toBe(ist("2026-12-12T19:00:00"));
    expect(ist("2026-12-12T19:00:00")).toBe(first + 3 * 36 * HOUR);
    expect(nextSlot("target", null, ist("2026-12-08T03:00:00"))).toBe(first);
  });

  it("takes the games in turn, skipping the ones that can't take a video", () => {
    expect(pickGame(["target"], undefined)).toBe("target");
    expect(pickGame(["target"], "target")).toBe("target");
    expect(pickGame(["target", "speed", "memory"], "target")).toBe("speed");
    expect(pickGame(["target", "memory"], "speed")).toBe("memory");
    expect(pickGame(["target", "speed"], "mirror")).toBe("target");
    expect(pickGame([], "target")).toBeUndefined();
  });

  it("makes a video every 2 hours", () => {
    const t = ist("2026-12-08T10:00:00");
    expect(makeDue(null, t)).toBe(true);
    expect(makeDue(t, t + 1.9 * HOUR)).toBe(false);
    expect(makeDue(t, t + 2 * HOUR)).toBe(true);
  });
});

describe("planSchedule (2 a day, the games take turns)", () => {
  const H = 3_600_000;
  const now = Date.parse("2026-12-08T12:00:00Z");          // 5:30 pm India time
  const s = { gapHours: 12, firstHour: 9, leadHours: 6 };
  it("gives slots 12 hours apart and takes the games in turn", () => {
    const items = (["target", "speed", "memory", "country"] as const).flatMap((g) => [1, 2].map((v) => ({ game: g, video: v })));
    const p = planSchedule(items, s, now);
    const order = [...p.entries()].sort((a, b) => a[1] - b[1]).map(([k]) => k);
    expect(order.slice(0, 5)).toEqual(["target#1", "speed#1", "memory#1", "country#1", "target#2"]);
    const times = [...p.values()].sort((a, b) => a - b);
    for (let i = 1; i < times.length; i++) expect(times[i]! - times[i - 1]!).toBe(12 * H);
    // each game every 2 days
    expect(p.get("target#2")! - p.get("target#1")!).toBe(48 * H);
  });
  it("keeps a time set by hand and works round it", () => {
    const pin = Date.parse("2026-12-09T03:30:00Z");       // 9 am India time, the first slot
    const items = [{ game: "speed" as const, video: 1, pinned: true, publishAt: pin }, { game: "target" as const, video: 1 }];
    const p = planSchedule(items, s, now);
    expect(p.get("speed#1")).toBe(pin);
    expect(p.get("target#1")).toBe(pin + 12 * H);
  });
});

describe("planSchedule after uploads", () => {
  it("lets the other games have their turn once one game's first videos are on YouTube", () => {
    const H = 3_600_000;
    const now = Date.parse("2026-12-09T02:00:00Z");
    const s = { gapHours: 12, firstHour: 9, leadHours: 6 };
    const on = (v: number, t: string) => ({ game: "target" as const, video: v, onYoutube: true, publishAt: Date.parse(t) });
    const items = [on(1, "2026-12-09T03:30:00Z"), on(2, "2026-12-09T15:30:00Z"), on(3, "2026-12-10T03:30:00Z"),
      { game: "target" as const, video: 4 }, { game: "speed" as const, video: 1 }, { game: "memory" as const, video: 1 }];
    const p = planSchedule(items, s, now);
    const next = [...p.entries()].filter(([k]) => !["target#1", "target#2", "target#3"].includes(k)).sort((a, b) => a[1] - b[1]).map(([k]) => k);
    expect(next).toEqual(["speed#1", "memory#1", "target#4"]);
    expect(p.get("speed#1")).toBe(Date.parse("2026-12-10T15:30:00Z"));
    void H;
  });
});

describe("a game approved late (The Slow Change, 11 Dec)", () => {
  it("joins the round the others are on instead of jumping ahead with its video 1", () => {
    const now = Date.parse("2026-12-11T03:00:00Z");
    const s = { gapHours: 12, firstHour: 9, leadHours: 6 };
    const yt = (game: Game, video: number, iso: string): PlanInput => ({ game, video, onYoutube: true, publishAt: Date.parse(iso) });
    const items: PlanInput[] = [
      ...Array.from({ length: 8 }, (_, i) => yt("target", i + 1, `2026-12-${String(9 + Math.floor(i / 2)).padStart(2, "0")}T${i % 2 ? "15" : "03"}:30:00Z`)),
      yt("speed", 1, "2026-12-13T03:30:00Z"), yt("memory", 1, "2026-12-13T15:30:00Z"), yt("country", 1, "2026-12-14T03:30:00Z"),
      yt("speed", 2, "2026-12-14T15:30:00Z"), yt("memory", 2, "2026-12-15T03:30:00Z"), yt("country", 2, "2026-12-15T15:30:00Z"),
      ...[9, 10].map((video) => ({ game: "target" as Game, video })),
      ...(["speed", "memory", "country"] as Game[]).flatMap((game) => [3, 4].map((video) => ({ game, video }))),
    ];
    const join = joinRound(items, "slow");
    expect(join).toBe(2);
    const all = [...items, ...[1, 2].map((video) => ({ game: "slow" as Game, video }))];
    const p = planSchedule(all, { ...s, joinRank: { slow: join } }, now);
    const waiting = [...p.entries()].filter(([k]) => !items.some((x) => x.onYoutube && `${x.game}#${x.video}` === k)).sort((a, b) => a[1] - b[1]).map(([k]) => k);
    expect(waiting.slice(0, 8)).toEqual(["speed#3", "memory#3", "country#3", "slow#1", "speed#4", "memory#4", "country#4", "slow#2"]);
    expect(p.get("speed#3")).toBe(Date.parse("2026-12-16T03:30:00Z"));
    expect(p.get("slow#1")).toBe(Date.parse("2026-12-17T15:30:00Z"));
    // without joinRank the new game would jump the queue
    const old = planSchedule(all, s, now);
    expect(old.get("slow#1")!).toBeLessThan(old.get("speed#3")!);
  });
});
