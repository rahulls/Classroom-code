// Pure timing for the Edu line-up (no files, no server): when each video of the equation/explanation video queue
// is made and uploaded, and when each approved explanation text is written. Rahul, 11 Dec 2026: "show date time in
// front of each line up task (include explanation and equation also)". plan.ts feeds it the real state.
//
// It follows the queues' own rules (equation-queue.ts, content-queue.ts):
//  - text: one explanation is written per slot, every writeEveryMs, never two at once;
//  - video: one video is started per render slot (every renderEveryMs), only when nothing else is being made;
//    a slot with nothing queued is not used up (the next queued video starts as soon as it arrives);
//  - upload: one approved video per upload slot (every uploadEveryMs); a slot with nothing approved is skipped,
//    so the slot grid keeps going from the last slot.
// Rahul's reviews take an unknown time: the plan assumes he reviews promptly (those steps are marked waitsForYou).

export type VideoItemState =
  | "approved" // made and approved, waiting for its upload slot
  | "ready" // made, waiting for Rahul's review
  | "rendering" // being made now
  | "queued" // in the queue, waiting for a render slot
  | "future"; // an explanation whose text is not approved yet: joins the queue at availableAt

export type VideoItem = { id: string; state: VideoItemState; startedAt?: number; availableAt?: number };
export type VideoTimes = { make?: number; upload: number; waitsForYou: boolean };

export type VideoPlanInput = {
  now: number;
  /** when the next render may start (last start + renderEveryMs; now if already due) */
  renderNext: number;
  /** when the next upload slot is (last slot + uploadEveryMs; now if already due) */
  uploadNext: number;
  renderEveryMs: number;
  uploadEveryMs: number;
  /** how long making one video takes */
  makeMs: number;
  /** in queue order: approved first, then ready, rendering, queued (oldest first), future (line-up order) */
  items: VideoItem[];
};

export function planVideos(p: VideoPlanInput): Map<string, VideoTimes> {
  const out = new Map<string, VideoTimes>();
  let renderAt = Math.max(p.now, p.renderNext);
  let makerFree = p.now;
  const madeAt = new Map<string, number>();

  // making: the one being made, then the queued ones in order, then the explanations still to come
  for (const it of p.items) {
    if (it.state === "rendering") {
      makerFree = Math.max(p.now + 60_000, (it.startedAt ?? p.now) + p.makeMs);
      madeAt.set(it.id, makerFree);
    }
  }
  for (const it of p.items) {
    if (it.state !== "queued" && it.state !== "future") continue;
    const start = Math.max(renderAt, makerFree, it.state === "future" ? (it.availableAt ?? p.now) : p.now);
    const made = start + p.makeMs;
    madeAt.set(it.id, made);
    makerFree = made;
    renderAt = start + p.renderEveryMs;
  }

  // uploading: one per slot, in the same order, each no earlier than it is made (and reviewed)
  let slot = Math.max(p.now, p.uploadNext);
  const grid = (t: number) => (t <= slot ? slot : slot + Math.ceil((t - slot) / p.uploadEveryMs) * p.uploadEveryMs);
  for (const it of p.items) {
    const made = madeAt.get(it.id);
    const ready = it.state === "approved" || it.state === "ready" ? p.now : made!;
    const upload = grid(ready);
    out.set(it.id, { make: it.state === "approved" || it.state === "ready" ? undefined : made, upload, waitsForYou: it.state !== "approved" });
    slot = upload + p.uploadEveryMs;
  }
  return out;
}

/** When each approved explanation text is written: one per slot, in line-up order. */
export function planWrites(p: { now: number; writeNext: number; writeEveryMs: number; writingNow: boolean; writeMs: number; count: number }): number[] {
  const out: number[] = [];
  let at = Math.max(p.now, p.writeNext, p.writingNow ? p.now + p.writeMs : 0);
  for (let k = 0; k < p.count; k++) {
    out.push(at);
    at = Math.max(at + p.writeEveryMs, at + p.writeMs);
  }
  return out;
}
