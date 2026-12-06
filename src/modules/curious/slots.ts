// Daily publish slots in India time (UTC+5:30, no daylight saving). Pure, so it is unit-tested.

const IST_MS = 330 * 60_000;

/** The India-time date ("2026-12-07") of a moment. */
export const istDay = (ms: number) => new Date(ms + IST_MS).toISOString().slice(0, 10);
const nextDay = (day: string) => new Date(Date.parse(`${day}T00:00:00Z`) + 86_400_000).toISOString().slice(0, 10);

/**
 * The first day's slot at `time` ("HH:MM", India time) that is at least 30 minutes after `now` and
 * whose day has no video yet (`taken` holds India-time dates).
 */
export function nextSlot(taken: Set<string>, time: string, now: number): string {
  const t = /^([01]\d|2[0-3]):[0-5]\d$/.test(time) ? time : "18:00";
  const at = (day: string) => Date.parse(`${day}T${t}:00+05:30`);
  let day = istDay(now);
  if (at(day) < now + 30 * 60_000) day = nextDay(day);
  while (taken.has(day)) day = nextDay(day);
  return new Date(at(day)).toISOString();
}
