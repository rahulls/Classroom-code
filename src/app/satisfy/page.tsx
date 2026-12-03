import Link from "next/link";
import { Badge, PageHeader } from "@/components/ui";
import { canvaConnection } from "@/modules/chaos/canva";
import { claudeKeyStatus } from "@/modules/chaos/generate";
import { youtubeConnection } from "@/modules/chaos/youtube";
import { dismissAlertsAction, pauseScheduleAction, planNowAction, startScheduleAction } from "@/modules/satisfy/actions";
import { engineProblem, makeProgress, needsVideoReview } from "@/modules/satisfy/making";
import { getSatUpload } from "@/modules/satisfy/publish";
import { ahead, isPlanning, nextMakeAt, reviewHint, upcoming } from "@/modules/satisfy/scheduler";
import { STATUS_LABEL, getSettings, isLive, listEvents, listItems, type Item, type ItemStatus } from "@/modules/satisfy/store";
import { when } from "./fmt";
import { ActButton, AutoRefresh } from "./parts";

export const metadata = { title: "Dashboard" };
export const dynamic = "force-dynamic";


const TONE: Record<ItemStatus, "ok" | "warn" | "bad" | "neutral" | "accent"> = {
  planning: "accent",
  prompt_review: "warn",
  approved: "accent",
  making: "accent",
  review: "warn",
  ready: "ok",
  uploading: "accent",
  scheduled: "ok",
  rejected: "neutral",
  failed: "bad",
};

function progressOf(r: Item, makeAt: number) {
  if (r.status === "approved" && makeAt > Date.now()) return `Waits: the next video starts being made ${when(makeAt)}`;
  if (r.status === "making") {
    const p = makeProgress(r.id);
    return p ? `${Math.round(p.percent)}% · ${p.message}` : "starting…";
  }
  if (r.status === "uploading") {
    const u = getSatUpload(r.id);
    return u?.total ? `${Math.round((100 * u.sent) / u.total)}% uploaded` : "starting…";
  }
  if (r.status === "planning") return "Claude is writing the prompt (about a minute)";
  return null;
}

/** What Rahul has to do for this video, if anything. */
function todo(r: Item) {
  if (r.status === "prompt_review") return "Approve the prompt";
  if (r.status === "review") {
    const t = [r.needsVideoReview && !r.videoApprovedAt && "watch the video", !r.metaApprovedAt && "approve the title"].filter(Boolean);
    return t.length ? `Please ${t.join(" and ")}` : null;
  }
  if (["approved", "making"].includes(r.status) && !r.metaApprovedAt) return "Title can be approved now";
  if (r.status === "failed") return "Failed: open it";
  return null;
}

export default async function SatisfyDashboard() {
  const s = getSettings();
  const items = listItems().sort((a, b) => b.number - a.number);
  const makeAt = nextMakeAt(items, s);
  const events = listEvents(200);
  const alerts = events.filter((e) => e.kind !== "info" && !e.dismissed);
  const yt = youtubeConnection("satisfy");
  const canva = canvaConnection();
  const claude = claudeKeyStatus();
  const engine = engineProblem();
  const running = items.some((r) => ["planning", "making", "uploading"].includes(r.status)) || isPlanning();
  const needs = items.filter((r) => todo(r));
  const days = upcoming(7);
  const live = items.filter((r) => isLive(r));
  const inPipe = ahead(items);
  const firstReviews = needsVideoReview();

  return (
    <>
      <AutoRefresh every={running ? 10 : 30} />
      <PageHeader
        title="Satisfying videos"
        subtitle={`One ${s.minutes}-minute physics animation a day, public at ${s.publishTime}. You approve each prompt and its title; making, the thumbnail, uploading and scheduling happen by themselves.`}
        actions={
          <div className="flex flex-wrap items-start gap-2">
            <ActButton action={planNowAction}>✎ Plan a video now</ActButton>
            {s.paused ? (
              <ActButton action={startScheduleAction} variant="primary">
                ▶ Start
              </ActButton>
            ) : (
              <ActButton action={pauseScheduleAction}>⏸ Pause</ActButton>
            )}
          </div>
        }
      />

      <div className="mb-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div className="card">
          <div className="text-xs text-muted">Schedule</div>
          <div className={`text-lg font-semibold ${s.paused ? "text-warn" : "text-ok"}`}>{s.paused ? "Paused" : "Running"}</div>
          <div className="text-xs text-muted">
            keeps {s.keepAhead} videos ahead (now {inPipe}) · {s.fps} fps
            {s.watchAll ? " · you watch every video before it goes up" : firstReviews ? ` · you watch the first ${s.reviewFirst} videos` : " · finished videos go up by themselves"}
          </div>
        </div>
        <div className="card">
          <div className="text-xs text-muted">Next to go public</div>
          {days.find((d) => d.item) ? (
            <>
              <div className="text-lg font-semibold">{when(days.find((d) => d.item)!.at)}</div>
              <div className="truncate text-xs text-muted">#{days.find((d) => d.item)!.item!.number} {days.find((d) => d.item)!.item!.title}</div>
            </>
          ) : (
            <>
              <div className="text-lg font-semibold">Nothing scheduled</div>
              <div className="text-xs text-muted">{reviewHint(items)}</div>
            </>
          )}
        </div>
        <div className="card">
          <div className="text-xs text-muted">Waiting for you</div>
          <div className={`text-lg font-semibold ${needs.length ? "text-warn" : "text-ok"}`}>{needs.length ? `${needs.length} video${needs.length === 1 ? "" : "s"}` : "Nothing"}</div>
          <div className="text-xs text-muted">{reviewHint(items)}</div>
        </div>
        <div className="card">
          <div className="text-xs text-muted">Connections</div>
          <ul className="mt-1 space-y-0.5 text-xs">
            <li className={yt.connected ? "text-ok" : "text-warn"}>{yt.connected ? `✓ YouTube: ${yt.channelTitle}` : "! YouTube not connected (videos wait as ready)"}</li>
            <li className={canva.connected || !s.canvaThumbnail ? "text-ok" : "text-warn"}>
              {!s.canvaThumbnail ? "✓ Thumbnails from video frames" : canva.connected ? "✓ Canva (thumbnails)" : "! Canva not connected (frame thumbnails)"}
            </li>
            <li className={claude.ok ? "text-ok" : "text-bad"}>{claude.ok ? "✓ Claude key" : "✗ No Claude API key"}</li>
            <li className={engine ? "text-bad" : "text-ok"}>{engine ? `✗ ${engine}` : "✓ Video engine"}</li>
          </ul>
          {!yt.connected && (
            <Link className="mt-1 inline-block text-xs text-accent underline" href="/satisfy/settings">
              Connect the channel in Settings
            </Link>
          )}
        </div>
      </div>

      {alerts.length > 0 && (
        <section className="mb-5 rounded-lg border border-warn/40 bg-warn/5 p-4">
          <div className="mb-2 flex items-center gap-2">
            <h2 className="font-semibold">Alerts ({alerts.length})</h2>
            <ActButton action={dismissAlertsAction} fields={{ ids: alerts.map((a) => a.id) }} className="ml-auto">
              Dismiss all
            </ActButton>
          </div>
          <ul className="space-y-2 text-sm">
            {alerts.slice(0, 15).map((a) => (
              <li key={a.id} className="flex items-start gap-2">
                <span className={a.kind === "error" ? "text-bad" : "text-warn"}>{a.kind === "error" ? "✗" : "!"}</span>
                <span className="flex-1 break-words">
                  <span className="text-muted">{when(a.at)} · </span>
                  {a.text}
                  {a.itemId && (
                    <>
                      {" "}
                      <Link href={`/satisfy/v/${a.itemId}`} className="text-accent underline">
                        open
                      </Link>
                    </>
                  )}
                </span>
                <ActButton action={dismissAlertsAction} fields={{ ids: [a.id] }}>
                  ✓
                </ActButton>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="mb-5">
        <h2 className="mb-2 font-semibold">The next 7 days</h2>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-7">
          {days.map((d) => (
            <div key={d.at} className={`card p-3 text-xs ${d.item ? "border-ok/40" : ""}`}>
              <div className="font-medium">{when(d.at).replace(/, \d\d:\d\d.*$/, "")}</div>
              {d.item ? (
                <Link href={`/satisfy/v/${d.item.id}`} className="mt-1 block truncate text-accent hover:underline" title={d.item.title}>
                  #{d.item.number} {d.item.title}
                </Link>
              ) : (
                <div className="mt-1 text-muted">no video yet</div>
              )}
            </div>
          ))}
        </div>
      </section>

      <section className="mb-5">
        <h2 className="mb-2 font-semibold">Videos</h2>
        {items.length === 0 ? (
          <div className="card text-sm text-muted">
            No videos yet. Press <b>Plan a video now</b> to see Claude&apos;s first prompt, or <b>Start</b> to let the schedule plan them. Have a look at the{" "}
            <Link href="/satisfy/ideas" className="text-accent underline">
              scenes
            </Link>{" "}
            first (each has a 20-second preview).
          </div>
        ) : (
          <div className="card overflow-x-auto p-0">
            <table className="w-full text-sm">
              <thead className="text-left text-xs text-muted">
                <tr>
                  <th className="px-3 py-2">#</th>
                  <th className="px-3 py-2">Title</th>
                  <th className="px-3 py-2">Step</th>
                  <th className="px-3 py-2">Next</th>
                  <th className="px-3 py-2">Public</th>
                </tr>
              </thead>
              <tbody>
                {items.slice(0, 60).map((r) => {
                  const t = todo(r);
                  return (
                    <tr key={r.id} className="border-t border-black/5 align-top">
                      <td className="px-3 py-2 text-muted">{r.number}</td>
                      <td className="max-w-[22rem] px-3 py-2">
                        <Link href={`/satisfy/v/${r.id}`} className="font-medium hover:underline">
                          {r.title || (r.status === "planning" ? "Being planned…" : "(no title yet)")}
                        </Link>
                      </td>
                      <td className="px-3 py-2">
                        <Badge tone={isLive(r) ? "ok" : TONE[r.status]}>{isLive(r) ? "Live" : STATUS_LABEL[r.status]}</Badge>
                        {progressOf(r, makeAt) && <div className="mt-1 text-xs text-muted">{progressOf(r, makeAt)}</div>}
                      </td>
                      <td className={`px-3 py-2 text-xs ${t ? "font-medium text-warn" : "text-muted"}`}>{t ?? "—"}</td>
                      <td className="px-3 py-2 text-xs text-muted">{r.publishAt ? when(r.publishAt) : "—"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        {live.length > 0 && <p className="mt-2 text-xs text-muted">{live.length} video{live.length === 1 ? " is" : "s are"} live on YouTube.</p>}
      </section>

      <section>
        <h2 className="mb-2 font-semibold">Log</h2>
        <ul className="card max-h-72 space-y-1 overflow-y-auto text-xs">
          {events.slice(0, 80).map((e) => (
            <li key={e.id} className={e.kind === "error" ? "text-bad" : e.kind === "alert" ? "" : "text-muted"}>
              {when(e.at)} · {e.text}
            </li>
          ))}
          {!events.length && <li className="text-muted">Nothing yet.</li>}
        </ul>
      </section>
    </>
  );
}
