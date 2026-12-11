import Link from "next/link";
import { Badge, Empty, PageHeader } from "@/components/ui";
import { canvaConnection } from "@/modules/chaos/canva";
import { claudeKeyStatus } from "@/modules/chaos/generate";
import { youtubeConnection } from "@/modules/chaos/youtube";
import { dismissAlertsAction, moveExplainAction, pauseScheduleAction, startScheduleAction, writeNowAction } from "@/modules/edu/actions";
import { EXPLAIN_STATUS, lineup, listTopics, type ExplainStatus } from "@/modules/edu/explain";
import { listExplainVideos } from "@/modules/edu/explain-video";
import { eduPlan, type PlanKind } from "@/modules/edu/plan";
import { engineProblem, makeProgress } from "@/modules/edu/making";
import { getEduUpload } from "@/modules/edu/publish";
import { timeline } from "@/modules/edu/scheduler";
import { channelName } from "@/modules/edu/brand";
import { STATUS_LABEL, getSettings, listEvents, listRows, type RowStatus, type TopicRow } from "@/modules/edu/store";
import { ActButton, AutoRefresh } from "./parts";
import { TONE } from "./tone";

export const metadata = { title: "Dashboard" };
export const dynamic = "force-dynamic";

const KIND: Record<PlanKind, { name: string; cls: string }> = {
  topic: { name: "Topic video", cls: "bg-[#e0f2fe] text-[#075985]" },
  explanation: { name: "Explanation", cls: "bg-[#ede9fe] text-[#5b21b6]" },
  equation: { name: "Equation", cls: "bg-[#fef3c7] text-[#92400e]" },
};

const when = (t: number | string | null | undefined) =>
  t == null ? "—" : new Date(t).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });


function progressOf(r: TopicRow) {
  if (r.status === "making") {
    const p = makeProgress(r.id);
    return p ? `${Math.round(p.percent)}% · ${p.message}` : "starting…";
  }
  if (r.status === "uploading") {
    const u = getEduUpload(r.id);
    return u?.total ? `${Math.round((100 * u.sent) / u.total)}% uploaded` : "starting…";
  }
  if (r.status === "writing") return "Claude is writing (about a minute)";
  return null;
}

function LatestCard({ label, row, empty, children }: { label: string; row?: TopicRow; empty: string; children?: React.ReactNode }) {
  return (
    <div className="card">
      <div className="text-xs text-muted">{label}</div>
      {row ? (
        <>
          <Link href={`/edu/item/${row.id}`} className="mt-0.5 block truncate font-medium hover:underline" title={row.title || row.topic}>
            {row.title || row.topic}
          </Link>
          <div className="text-xs text-muted">{children}</div>
        </>
      ) : (
        <div className="mt-0.5 text-sm text-muted">{empty}</div>
      )}
    </div>
  );
}

export default async function EduDashboard() {
  const s = getSettings();
  const rows = listRows();
  const tl = timeline();
  const events = listEvents(200);
  const alerts = events.filter((e) => e.kind !== "info" && !e.dismissed);
  const yt = youtubeConnection("edu");
  const name = channelName();
  const canva = canvaConnection();
  const claude = claudeKeyStatus();
  const engine = engineProblem();
  const needs = rows.filter((r) => r.status === "script_review" || r.status === "video_review" || r.status === "failed");
  const active = rows.filter((r) => ["writing", "approved", "making", "ready", "uploading"].includes(r.status));
  const published = rows.filter((r) => r.status === "published").sort((a, b) => (b.publishedAt ?? "").localeCompare(a.publishedAt ?? ""));
  const count = (st: RowStatus) => rows.filter((r) => r.status === st).length;
  const running = rows.some((r) => ["writing", "making", "uploading"].includes(r.status));
  const ready = rows.filter((r) => r.status === "ready").sort((a, b) => (a.videoApprovedAt ?? "").localeCompare(b.videoApprovedAt ?? ""));
  const latest = (key: "scriptApprovedAt" | "videoApprovedAt") =>
    rows.filter((r) => r[key] && r.status !== "rejected").sort((a, b) => (b[key] ?? "").localeCompare(a[key] ?? ""))[0];
  const lastScript = latest("scriptApprovedAt");
  const lastVideo = latest("videoApprovedAt");
  const making = rows.find((r) => r.status === "making");
  const writingRow = rows.find((r) => r.status === "writing");
  const uploadingRow = rows.find((r) => r.status === "uploading");
  const approvedWaiting = count("approved");
  const slots = Array.from({ length: 5 }, (_, k) => tl.nextPublish + k * s.intervalHours * 3600_000);
  // explanation videos (whiteboard): tracked and lined up here too (Rahul, 11 Dec 2026)
  const xTopics = listTopics();
  const xLine = lineup();
  const xCount = (st: ExplainStatus) => xTopics.filter((t) => t.status === st).length;
  const xNeeds = xTopics.filter((t) => t.status === "failed"); // written texts no longer wait for you: their videos are queued
  const xToReview = xCount("review");
  // finished explanation videos to watch, and ones that failed (Rahul, 11 Dec 2026)
  // everything coming up, with times: topic videos, explanation texts and videos, equation videos (Rahul, 11 Dec 2026)
  const plan = eduPlan();
  const nextFor = new Map<string, (typeof plan.tasks)[number]>();
  for (const t of plan.tasks) if (!nextFor.has(t.href)) nextFor.set(t.href, t);
  const xVideos = listExplainVideos().filter((v) => (v.state.stage === "done" && v.hasVideo && !v.state.decision) || v.state.stage === "failed");

  return (
    <>
      <AutoRefresh every={running ? 10 : 30} />
      <PageHeader
        title="Edu videos"
        subtitle={`A video every ${s.intervalHours} hours, uploaded to YouTube as private after your two reviews (script, then video).`}
        actions={
          s.paused ? (
            <ActButton action={startScheduleAction} variant="primary">
              ▶ Start schedule
            </ActButton>
          ) : (
            <ActButton action={pauseScheduleAction}>⏸ Pause</ActButton>
          )
        }
      />

      {/* status strip */}
      <div className="mb-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div className="card">
          <div className="text-xs text-muted">Schedule</div>
          <div className={`text-lg font-semibold ${s.paused ? "text-warn" : "text-ok"}`}>{s.paused ? "Paused" : "Running"}</div>
          <div className="text-xs text-muted">
            every {s.intervalHours} h from {s.firstSlot} · keeps {s.keepAhead} topics ahead · wants {s.minReady} approved ready
          </div>
        </div>
        <div className="card">
          <div className="text-xs text-muted">Next publishing slot</div>
          <div className="text-lg font-semibold">{when(tl.nextPublish)}</div>
          <div className="text-xs text-muted">{ready.length ? `“${ready[0]!.title}” goes up then` : "No approved video yet: the slot will be skipped"}</div>
          <div className={`mt-1 text-xs font-medium ${ready.length >= s.minReady ? "text-ok" : "text-warn"}`}>
            {ready.length} approved video{ready.length === 1 ? "" : "s"} ready (want {s.minReady})
          </div>
        </div>
        <div className="card">
          <div className="text-xs text-muted">Next script</div>
          <div className="text-lg font-semibold">{s.paused || tl.nextWrite == null ? "—" : tl.nextWrite <= Date.now() + 90_000 ? "Now" : when(tl.nextWrite)}</div>
          <div className="text-xs text-muted">
            {tl.nextWrite == null ? "The list is finished. " : tl.ahead >= s.keepAhead ? `${tl.ahead} topics already ahead: the next is written when one goes up. ` : `${tl.ahead} of ${s.keepAhead} ahead. `}
            {tl.queued} topic{tl.queued === 1 ? "" : "s"} in the list{tl.runsOutAt ? ` · lasts until about ${when(tl.runsOutAt)}` : ""}
          </div>
        </div>
        <div className="card">
          <div className="text-xs text-muted">Connections</div>
          <ul className="mt-1 space-y-0.5 text-xs">
            <li className={yt.connected ? "text-ok" : "text-warn"}>{yt.connected ? `✓ YouTube: ${yt.channelTitle}` : `! YouTube not connected: uploads on hold${rows.some((r) => r.status === "ready") ? ` (${rows.filter((r) => r.status === "ready").length} ready)` : ""}`}</li>
            <li className={name ? "text-ok" : "text-warn"}>{name ? `✓ Channel name: ${name}` : "! No channel name yet (endings say “Subscribe for more”)"}</li>
            <li className={canva.connected ? "text-ok" : "text-warn"}>{canva.connected ? "✓ Canva" : "! Canva not connected (simple thumbnails)"}</li>
            <li className={claude.ok ? "text-ok" : "text-bad"}>{claude.ok ? "✓ Claude key" : "✗ No Claude API key"}</li>
            <li className={engine ? "text-bad" : "text-ok"}>{engine ? `✗ ${engine}` : "✓ Video engine"}</li>
          </ul>
          {(!yt.connected || !canva.connected || !claude.ok || !name) && (
            <div className="mt-1 text-xs">
              <Link className="text-accent underline" href={!claude.ok || !yt.connected || !name ? "/edu/settings" : "/chaos/canva"}>
                {!claude.ok ? "Add the Claude key in Settings" : !yt.connected || !name ? "Set up the channel in Settings" : "Connect Canva in Chaos Creators"}
              </Link>
            </div>
          )}
        </div>
      </div>

      {/* alerts */}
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
                <span className="flex-1">
                  <span className="text-muted">{when(a.at)} · </span>
                  {a.text}
                  {a.rowId && (
                    <>
                      {" "}
                      <Link href={`/edu/item/${a.rowId}`} className="text-accent underline">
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

      {/* latest progress */}
      <section className="mb-5">
        <h2 className="mb-2 font-semibold">Latest</h2>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <LatestCard label="Being made now" row={making ?? writingRow} empty={approvedWaiting ? `${approvedWaiting} approved script${approvedWaiting === 1 ? "" : "s"} waiting to be made` : "Nothing being made"}>
            {making ? progressOf(making) : writingRow ? "Claude is writing the script" : null}
          </LatestCard>
          <LatestCard label="Latest upload" row={uploadingRow ?? published[0]} empty="Nothing uploaded yet">
            {uploadingRow ? progressOf(uploadingRow) : published[0] ? (
              <>
                {when(published[0].publishedAt)} ·{" "}
                {published[0].youtube && (
                  <a className="text-accent underline" href={`https://studio.youtube.com/video/${published[0].youtube.videoId}/edit`} target="_blank" rel="noreferrer">
                    YouTube Studio
                  </a>
                )}
              </>
            ) : null}
          </LatestCard>
          <LatestCard label="Latest script approved" row={lastScript} empty="No script approved yet">
            {lastScript ? `${when(lastScript.scriptApprovedAt)} · now: ${STATUS_LABEL[lastScript.status]}` : null}
          </LatestCard>
          <LatestCard label="Latest video approved" row={lastVideo} empty="No video approved yet">
            {lastVideo ? `${when(lastVideo.videoApprovedAt)} · now: ${STATUS_LABEL[lastVideo.status]}` : null}
          </LatestCard>
        </div>
        <p className="mt-2 text-xs text-muted">
          Ahead of upload: {tl.ahead} of {s.keepAhead} ({count("script_review")} script{count("script_review") === 1 ? "" : "s"} to review, {count("approved") + count("making")} to make, {count("video_review")} video{count("video_review") === 1 ? "" : "s"} to review, {ready.length} ready)
        </p>
      </section>

      {/* needs you */}
      <section className="mb-5">
        <h2 className="mb-2 font-semibold">Waiting for you</h2>
        {needs.length || xNeeds.length || xToReview || xVideos.length ? (
          <div className="grid gap-2 md:grid-cols-2">
            {needs.map((r) => (
              <Link key={r.id} href={`/edu/item/${r.id}`} className="card flex items-center gap-3 hover:border-accent">
                <span className="text-2xl">{r.status === "script_review" ? "📝" : r.status === "video_review" ? "🎬" : "⚠️"}</span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium">{r.title || r.topic}</span>
                  <span className="text-xs text-muted">
                    {r.status === "script_review" ? "Read and approve the script" : r.status === "video_review" ? "Watch and approve the video" : `Failed: ${r.error?.slice(0, 90)}`} · {r.format}
                  </span>
                </span>
                <Badge tone={TONE[r.status]}>{STATUS_LABEL[r.status]}</Badge>
              </Link>
            ))}
            {xVideos.map((v) => (
              <Link key={`v-${v.id}`} href={`/edu/explain/${v.id}`} className="card flex items-center gap-3 hover:border-accent">
                <span className="text-2xl">{v.state.stage === "done" ? "🎬" : "⚠️"}</span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium">{v.title}</span>
                  <span className="text-xs text-muted">{v.state.stage === "done" ? "Watch and approve the explanation video" : `Video failed: ${v.state.error?.slice(0, 90) ?? "see the page"}`}</span>
                </span>
                <Badge tone={v.state.stage === "done" ? "warn" : "bad"}>Explanation video</Badge>
              </Link>
            ))}
            {xToReview > 0 && (
              <Link href="/edu/explain" className="card flex items-center gap-3 hover:border-accent">
                <span className="text-2xl">🗂️</span>
                <span className="min-w-0 flex-1">
                  <span className="block font-medium">
                    {xToReview} explanation topic{xToReview === 1 ? "" : "s"} to approve or reject
                  </span>
                  <span className="text-xs text-muted">Explanation videos · topics list</span>
                </span>
                <Badge tone="warn">Explanations</Badge>
              </Link>
            )}
            {xNeeds.map((t) => (
              <Link key={t.id} href={t.status === "written" ? `/edu/explain/${t.id}` : "/edu/explain"} className="card flex items-center gap-3 hover:border-accent">
                <span className="text-2xl">{t.status === "written" ? "🧑‍🏫" : "⚠️"}</span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium">{t.topic}</span>
                  <span className="text-xs text-muted">{t.status === "written" ? "Read, edit or improve the explanation, then approve it" : `Failed: ${t.error?.slice(0, 90)}`} · {t.chapter}</span>
                </span>
                <Badge tone={t.status === "written" ? "warn" : "bad"}>Explanation</Badge>
              </Link>
            ))}
          </div>
        ) : (
          <Empty>Nothing to review right now.</Empty>
        )}
      </section>

      {/* everything coming up, in time order */}
      <section className="mb-5">
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <h2 className="font-semibold">Line-up: everything coming up</h2>
          <Link href="/edu/schedule" className="text-sm text-accent underline">
            schedule details
          </Link>
        </div>
        <div className="mb-3 grid gap-3 sm:grid-cols-3">
          <div className="card text-xs">
            <div className="mb-1"><span className={`rounded-full px-2 py-0.5 font-medium ${KIND.topic.cls}`}>Topic videos</span></div>
            <div>One upload every {plan.schedules.topic.everyHours} h from {plan.schedules.topic.firstSlot}</div>
            <div className="text-muted">Next upload slot {when(plan.schedules.topic.nextUpload)}{plan.schedules.topic.paused ? " · PAUSED" : ""}</div>
          </div>
          <div className="card text-xs">
            <div className="mb-1"><span className={`rounded-full px-2 py-0.5 font-medium ${KIND.explanation.cls}`}>Explanation texts</span></div>
            <div>Claude writes one every {plan.schedules.text.everyMinutes} min</div>
            <div className="text-muted">{plan.schedules.text.waiting ? `Next ${when(plan.schedules.text.next)} · ${plan.schedules.text.waiting} approved to write` : "Nothing approved to write"}</div>
          </div>
          <div className="card text-xs">
            <div className="mb-1">
              <span className={`rounded-full px-2 py-0.5 font-medium ${KIND.explanation.cls}`}>Explanation</span>{" "}
              <span className={`rounded-full px-2 py-0.5 font-medium ${KIND.equation.cls}`}>Equation</span> videos
            </div>
            <div>One made every {plan.schedules.video.makeEveryHours} h · one uploaded every {plan.schedules.video.uploadEveryHours} h</div>
            <div className="text-muted">
              Next made {when(plan.schedules.video.nextMake)} · next upload {when(plan.schedules.video.nextUpload)}
              {plan.schedules.video.connected ? "" : <span className="text-warn"> · YouTube not connected</span>}
            </div>
          </div>
        </div>
        {plan.tasks.length ? (
          <div className="card max-h-[32rem] overflow-auto p-0">
            <table className="table">
              <tbody>
                {plan.tasks.slice(0, 120).map((t, k) => (
                  <tr key={k} className={t.paused ? "opacity-60" : ""}>
                    <td className="w-44 whitespace-nowrap text-sm font-medium">{t.waitsForYou && t.at <= Date.now() + 60_000 ? "Now" : when(t.at)}</td>
                    <td className="w-28"><span className={`whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ${KIND[t.kind].cls}`}>{KIND[t.kind].name}</span></td>
                    <td className="text-sm">
                      <span className={t.waitsForYou && t.step.startsWith("Your review") ? "font-medium text-warn" : "text-muted"}>{t.step}</span>
                      {" · "}
                      <Link href={t.href} className="hover:underline">
                        {t.title}
                      </Link>
                      {t.paused && <span className="text-xs text-muted"> (schedule paused)</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty>Nothing coming up: nothing is approved or queued.</Empty>
        )}
        <p className="mt-1 text-xs text-muted">
          India time, estimated. Your reviews are assumed to be done straight away; a later review moves that item (and the ones after it) later. {plan.tasks.length > 120 ? `First 120 of ${plan.tasks.length} steps.` : ""}
        </p>
      </section>

      {/* counts */}
      <div className="mb-5 grid grid-cols-2 gap-3 sm:grid-cols-5">
        {(
          [
            ["In the list", count("queued")],
            ["In progress", tl.inProgress],
            ["Published", count("published")],
            ["Rejected", count("rejected")],
            ["Failed", count("failed")],
          ] as const
        ).map(([l, v]) => (
          <div key={l} className="card">
            <div className="text-2xl font-semibold">{v}</div>
            <div className="text-xs text-muted">{l}</div>
          </div>
        ))}
      </div>

      {/* explanation videos: counts and the line-up */}
      <section className="mb-5">
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <h2 className="font-semibold">Explanation videos (whiteboard)</h2>
          <Link href="/edu/explain" className="text-sm text-accent underline">
            open the topics
          </Link>
        </div>
        {xTopics.length ? (
          <>
            <div className="mb-3 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
              {(
                [
                  ["Topics to review", xToReview],
                  ["Approved, not written", xCount("approved") + xCount("failed")],
                  ["Being written", xCount("writing")],
                  ["Explanations to review", xCount("written")],
                  ["Ready for video", xCount("text_ok")],
                  ["Rejected", xCount("rejected")],
                ] as const
              ).map(([l, v]) => (
                <div key={l} className="card">
                  <div className="text-2xl font-semibold">{v}</div>
                  <div className="text-xs text-muted">{l}</div>
                </div>
              ))}
            </div>
            <h3 className="mb-1 text-sm font-semibold">Line-up</h3>
            <p className="mb-2 text-xs text-muted">The approved topics in the order their videos will be made. Move them with ↑ ↓.</p>
            {xLine.length ? (
              <div className="card max-h-[28rem] overflow-auto p-0">
                <table className="table">
                  <tbody>
                    {xLine.map((t, k) => (
                      <tr key={t.id}>
                        <td className="w-8 text-xs text-muted">{k + 1}</td>
                        <td className="w-44 whitespace-nowrap text-xs">
                          {(() => {
                            const n = nextFor.get(`/edu/explain/${t.id}`);
                            return n ? (
                              <>
                                <span className="font-medium">{n.waitsForYou && n.at <= Date.now() + 60_000 ? "Now" : when(n.at)}</span>
                                <span className="block text-muted">{n.step}</span>
                              </>
                            ) : (
                              <span className="text-muted">—</span>
                            );
                          })()}
                        </td>
                        <td>
                          <Link href={`/edu/explain/${t.id}`} className="font-medium hover:underline">
                            {t.topic}
                          </Link>
                          <div className="text-xs text-muted">
                            Chapter {t.chapterNo}: {t.chapter}
                          </div>
                        </td>
                        <td className="text-right">
                          <Badge tone={t.status === "text_ok" ? "ok" : t.status === "failed" ? "bad" : t.status === "written" ? "warn" : "accent"}>{EXPLAIN_STATUS[t.status]}</Badge>
                        </td>
                        <td className="w-24 whitespace-nowrap text-right">
                          {k > 0 && (
                            <ActButton action={moveExplainAction} fields={{ id: t.id, dir: "up" }}>
                              ↑
                            </ActButton>
                          )}
                          {k < xLine.length - 1 && (
                            <ActButton action={moveExplainAction} fields={{ id: t.id, dir: "down" }}>
                              ↓
                            </ActButton>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <Empty>No approved topics yet: approve some on the topics page.</Empty>
            )}
          </>
        ) : (
          <Empty>
            No explanation topics yet. <Link href="/edu/explain" className="text-accent underline">Add the topics CSV</Link>.
          </Empty>
        )}
      </section>

      <div className="mb-5 grid gap-5 lg:grid-cols-2">
        {/* pipeline */}
        <section>
          <h2 className="mb-2 font-semibold">On the belt</h2>
          {active.length ? (
            <div className="card p-0">
              <table className="table">
                <tbody>
                  {active.map((r) => (
                    <tr key={r.id}>
                      <td className="w-40 whitespace-nowrap text-xs">
                        {(() => {
                          const n = nextFor.get(`/edu/item/${r.id}`);
                          return n ? (
                            <>
                              <span className="font-medium">{n.waitsForYou && n.at <= Date.now() + 60_000 ? "Now" : when(n.at)}</span>
                              <span className="block text-muted">{n.step}</span>
                            </>
                          ) : null;
                        })()}
                      </td>
                      <td>
                        <Link href={`/edu/item/${r.id}`} className="font-medium hover:underline">
                          {r.title || r.topic}
                        </Link>
                        <div className="text-xs text-muted">{progressOf(r) ?? r.format}</div>
                      </td>
                      <td className="text-right">
                        <Badge tone={TONE[r.status]}>{STATUS_LABEL[r.status]}</Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty>
              Nothing in progress.{" "}
              {tl.queued > 0 && (
                <span className="mt-2 block">
                  <ActButton action={writeNowAction}>Write the next script now</ActButton>
                </span>
              )}
            </Empty>
          )}
        </section>

        {/* upcoming slots */}
        <section>
          <h2 className="mb-2 font-semibold">Next publishing slots</h2>
          <div className="card p-0">
            <table className="table">
              <tbody>
                {slots.map((t, k) => (
                  <tr key={t}>
                    <td className="whitespace-nowrap">{when(t)}</td>
                    <td className="text-sm">{ready[k] ? <span className="text-ok">{ready[k]!.title}</span> : <span className="text-muted">needs an approved video</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>

      {/* published */}
      <section className="mb-5">
        <h2 className="mb-2 font-semibold">On YouTube (private)</h2>
        {published.length ? (
          <div className="card p-0">
            <table className="table">
              <tbody>
                {published.slice(0, 20).map((r) => (
                  <tr key={r.id}>
                    <td>
                      <Link href={`/edu/item/${r.id}`} className="font-medium hover:underline">
                        {r.title}
                      </Link>
                      <div className="text-xs text-muted">
                        {r.format} · {when(r.publishedAt)}
                      </div>
                    </td>
                    <td className="text-right text-sm">
                      {r.youtube && (
                        <a className="text-accent underline" href={`https://studio.youtube.com/video/${r.youtube.videoId}/edit`} target="_blank" rel="noreferrer">
                          Open in YouTube Studio
                        </a>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty>Nothing published yet.</Empty>
        )}
      </section>

      {/* log */}
      <section>
        <h2 className="mb-2 font-semibold">Log</h2>
        <div className="card max-h-96 overflow-auto p-0">
          <table className="table">
            <tbody>
              {events.slice(0, 60).map((e) => (
                <tr key={e.id}>
                  <td className="whitespace-nowrap text-xs text-muted">{when(e.at)}</td>
                  <td className={`text-sm ${e.kind === "error" ? "text-bad" : e.kind === "alert" ? "" : "text-muted"}`}>{e.text}</td>
                </tr>
              ))}
              {!events.length && (
                <tr>
                  <td className="text-sm text-muted">Nothing yet. Add topics, then press Start.</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
