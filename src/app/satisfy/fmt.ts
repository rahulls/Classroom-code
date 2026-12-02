/** A date-time in India time, e.g. "Wed, 3 Dec, 18:00". */
export const when = (t: number | string | null | undefined) =>
  t == null ? "—" : new Date(t).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

export const mmss = (s: number) => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")}`;
