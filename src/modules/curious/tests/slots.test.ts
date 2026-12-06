import { describe, expect, it } from "vitest";
import { istDay, nextSlot } from "../slots";

const ist = (s: string) => Date.parse(`${s}+05:30`);

describe("daily slots (India time)", () => {
  it("uses today's slot when it is more than 30 minutes away", () => {
    expect(nextSlot(new Set(), "18:00", ist("2026-12-07T10:00:00"))).toBe(new Date(ist("2026-12-07T18:00:00")).toISOString());
  });
  it("moves to tomorrow when today's slot is under 30 minutes away or past", () => {
    expect(nextSlot(new Set(), "18:00", ist("2026-12-07T17:45:00"))).toBe(new Date(ist("2026-12-08T18:00:00")).toISOString());
    expect(nextSlot(new Set(), "18:00", ist("2026-12-07T23:59:00"))).toBe(new Date(ist("2026-12-08T18:00:00")).toISOString());
  });
  it("skips days that already have a video, one a day", () => {
    const taken = new Set(["2026-12-07", "2026-12-08"]);
    expect(nextSlot(taken, "18:00", ist("2026-12-07T09:00:00"))).toBe(new Date(ist("2026-12-09T18:00:00")).toISOString());
  });
  it("crosses months and handles an early-morning India time", () => {
    expect(nextSlot(new Set(["2026-12-31"]), "05:30", ist("2026-12-31T01:00:00"))).toBe(new Date(ist("2027-01-01T05:30:00")).toISOString());
    expect(istDay(ist("2026-12-07T00:10:00"))).toBe("2026-12-07");
  });
  it("falls back to 6 pm for a bad time", () => {
    expect(nextSlot(new Set(), "25:99", ist("2026-12-07T08:00:00"))).toBe(new Date(ist("2026-12-07T18:00:00")).toISOString());
  });
});
