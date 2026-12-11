import { describe, expect, it } from "vitest";
import { planVideos, planWrites } from "../plan-core";

const H = 3600_000;
const M = 60_000;
const now = Date.parse("2026-12-11T11:00:00Z");

describe("Edu line-up timing", () => {
  it("makes one video per render slot and uploads one per upload slot, in queue order", () => {
    const t = planVideos({
      now,
      renderNext: now + 2 * H, // last render 4 h ago, every 6 h
      uploadNext: now + 10 * H,
      renderEveryMs: 6 * H,
      uploadEveryMs: 18 * H,
      makeMs: 15 * M,
      items: [
        { id: "a", state: "ready" },
        { id: "b", state: "queued" },
        { id: "c", state: "queued" },
        { id: "x", state: "future", availableAt: now + 30 * H },
      ],
    });
    expect(t.get("a")).toEqual({ make: undefined, upload: now + 10 * H, waitsForYou: true });
    expect(t.get("b")!.make).toBe(now + 2 * H + 15 * M);
    expect(t.get("c")!.make).toBe(now + 8 * H + 15 * M);
    // x is only available at +30 h: its render waits for it (an unused slot is not lost)
    expect(t.get("x")!.make).toBe(now + 30 * H + 15 * M);
    expect(t.get("b")!.upload).toBe(now + 28 * H);
    expect(t.get("c")!.upload).toBe(now + 46 * H);
    expect(t.get("x")!.upload).toBe(now + 64 * H);
  });

  it("skips upload slots until a video is made, and waits for the one being made", () => {
    const t = planVideos({
      now,
      renderNext: now + 5 * H,
      uploadNext: now - H, // overdue: next tick
      renderEveryMs: 6 * H,
      uploadEveryMs: 18 * H,
      makeMs: 15 * M,
      items: [
        { id: "r", state: "rendering", startedAt: now - 10 * M },
        { id: "q", state: "queued" },
      ],
    });
    expect(t.get("r")!.make).toBe(now + 5 * M);
    expect(t.get("r")!.upload).toBe(now + 18 * H); // the slot now is skipped (nothing approved yet)
    expect(t.get("q")!.make).toBe(now + 5 * H + 15 * M);
    expect(t.get("q")!.upload).toBe(now + 36 * H);
  });

  it("writes explanation texts one per slot", () => {
    expect(planWrites({ now, writeNext: now - H, writeEveryMs: 15 * M, writingNow: false, writeMs: 3 * M, count: 3 })).toEqual([now, now + 15 * M, now + 30 * M]);
    expect(planWrites({ now, writeNext: now - H, writeEveryMs: 15 * M, writingNow: true, writeMs: 3 * M, count: 1 })).toEqual([now + 3 * M]);
  });
});
