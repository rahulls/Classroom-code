import { ActionForm, FormMessage, SubmitButton } from "@/components/form";
import { approveGameSeriesAction, approveGameVideoAction, gamePublishTimeAction, gamesPauseAction, gamesSettingsAction, retryGameVideoAction } from "@/modules/chaos/actions";
import { gameSeriesCsvs, gamesView, pendingApprovals } from "@/modules/chaos/games-series";

export const metadata = { title: "Game videos" };
export const dynamic = "force-dynamic";

const ist = (t: number | string | null | undefined) =>
  t == null ? "" : new Date(t).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", weekday: "short", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });

/** "YYYY-MM-DDTHH:mm" in India time, for a datetime-local box */
const istInput = (t: string | undefined) => (t ? new Date(Date.parse(t) + 5.5 * 3_600_000).toISOString().slice(0, 16) : "");

const STATUS: Record<string, { label: string; cls: string }> = {
  waiting: { label: "In the queue", cls: "bg-soft text-muted" },
  making: { label: "Being made", cls: "bg-warn/15 text-warn" },
  ready: { label: "Made, uploads next", cls: "bg-accent/15 text-accent" },
  uploading: { label: "Uploading", cls: "bg-warn/15 text-warn" },
  scheduled: { label: "On YouTube (scheduled)", cls: "bg-ok/15 text-ok" },
  failed: { label: "Failed", cls: "bg-bad/15 text-bad" },
};

/** The game videos queue (games-series.ts): the plan in date order, its timing, and a time per video that can be changed until it is on YouTube. */
export default function GamesPage() {
  const v = gamesView();
  const s = v.state;
  const csvs = gameSeriesCsvs();
  const pending = pendingApprovals();
  const left = v.items.filter((i) => i.status === "waiting").length;
  const failed = v.plan.filter((i) => i.status === "failed");

  return (
    <div className="max-w-5xl space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-[#2a1260]">Game videos</h1>
        <p className="text-sm text-muted">
          Each game&apos;s series is approved once. Then one video is made every {s.makeEveryHours} hours and one goes public every {s.publishGapHours} hours, the games
          taking turns. Each is uploaded as private with its publish time, so YouTube makes it public on its own. At most {s.makeAhead} made videos wait for upload.
        </p>
      </div>

      <section className="card flex flex-wrap items-center gap-4">
        <div className="text-sm">
          {s.paused ? (
            <b className="text-bad">Paused.</b>
          ) : left ? (
            <span>
              Next video: <b>{v.running ? "after the video being made now" : ist(v.nextMakeAt)}</b> · {left} in the queue
            </span>
          ) : (
            <span>Nothing left in the queue.</span>
          )}
          {!v.connected && <span className="ml-2 text-bad">YouTube isn&apos;t connected: videos are made but wait for upload.</span>}
        </div>
        <ActionForm action={gamesPauseAction} className="ml-auto">
          <input type="hidden" name="on" value={s.paused ? "0" : "1"} />
          <SubmitButton className="text-xs">{s.paused ? "Resume" : "Pause"}</SubmitButton>
        </ActionForm>
      </section>

      {/* failed videos are not made again until Rahul says so (a restart cut-off is retried on its own first), so they stand out here (11 Dec) */}
      {failed.length > 0 && (
        <section className="card space-y-2 border-bad/60 bg-bad/5">
          <h2 className="font-semibold text-bad">
            {failed.length === 1 ? "1 video failed" : `${failed.length} videos failed`}: press Try again to put it back in the queue
          </h2>
          {failed.map((it) => (
            <div key={`${it.game}-${it.video}`} className="flex flex-wrap items-center gap-2 rounded-lg border border-line bg-white p-2 text-sm">
              <div className="min-w-0 flex-1">
                <b>{it.title}</b>
                <span className="ml-2 text-xs text-muted">was due {ist(it.publishAt)}</span>
                {it.error && <div className="text-xs text-bad">{it.error}</div>}
              </div>
              <ActionForm action={retryGameVideoAction} className="flex items-center gap-2">
                <input type="hidden" name="game" value={it.game} />
                <input type="hidden" name="video" value={it.video} />
                <SubmitButton className="text-xs">Try again</SubmitButton>
                <FormMessage />
              </ActionForm>
            </div>
          ))}
        </section>
      )}

      <section className="card overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-muted">
              <th className="py-1 pr-3">Game</th>
              <th className="py-1 pr-3 text-right">Series</th>
              <th className="py-1 pr-3 text-right">Approved</th>
              <th className="py-1 pr-3 text-right">Made</th>
              <th className="py-1 pr-3 text-right">On YouTube</th>
              <th className="py-1" />
            </tr>
          </thead>
          <tbody>
            {v.games.map((g) => (
              <tr key={g.game} className="border-t border-line">
                <td className="py-1.5 pr-3 font-medium">{g.name}</td>
                <td className="py-1.5 pr-3 text-right tabular-nums">{g.series || "—"}</td>
                <td className="py-1.5 pr-3 text-right tabular-nums">{g.approved || "—"}</td>
                <td className="py-1.5 pr-3 text-right tabular-nums">{g.made}</td>
                <td className="py-1.5 pr-3 text-right tabular-nums">{g.scheduled}</td>
                <td className="py-1.5 text-right">
                  {g.series > 0 && g.approved < g.series && (
                    <ActionForm action={approveGameSeriesAction}>
                      <input type="hidden" name="game" value={g.game} />
                      <SubmitButton className="text-xs">Approve all {g.series}</SubmitButton>
                      <FormMessage />
                    </ActionForm>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      {pending.length > 0 && (
        <section className="card space-y-3 border-warn/50">
          <h2 className="font-semibold text-[#2a1260]">Waiting for your approval</h2>
          {pending.map((p) => (
            <div key={`${p.game}-${p.video}`} className="space-y-1 rounded-lg border border-line p-3 text-sm">
              <div className="flex flex-wrap items-center gap-2">
                <b>{p.title}</b>
                {p.levels && <span className="text-muted">levels {p.levels}</span>}
                <ActionForm action={approveGameVideoAction} className="ml-auto flex items-center gap-2">
                  <input type="hidden" name="game" value={p.game} />
                  <input type="hidden" name="video" value={p.video} />
                  <SubmitButton className="text-xs">Approve</SubmitButton>
                  <FormMessage />
                </ActionForm>
              </div>
              <div className="text-muted">
                Hook: {p.hook} · Thumbnail: {p.thumbnail}
              </div>
              {p.detail.length > 0 && <div className="font-mono text-xs leading-relaxed">{p.detail.join("   ")}</div>}
            </div>
          ))}
        </section>
      )}

      <section className="card space-y-3">
        <h2 className="font-semibold text-[#2a1260]">Timing</h2>
        <ActionForm action={gamesSettingsAction} className="flex flex-wrap items-end gap-3 text-sm">
          <label className="space-y-1">
            <span className="block text-muted">Make a video every (hours)</span>
            <input name="makeEveryHours" type="number" min={1} max={48} step={0.5} defaultValue={s.makeEveryHours} className="input w-28" />
          </label>
          <label className="space-y-1">
            <span className="block text-muted">One video public every (hours)</span>
            <input name="publishGapHours" type="number" min={2} max={168} step={1} defaultValue={s.publishGapHours} className="input w-28" />
          </label>
          <label className="space-y-1">
            <span className="block text-muted">First publish hour (India time)</span>
            <input name="firstPublishHour" type="number" min={0} max={23} step={1} defaultValue={s.firstPublishHour} className="input w-28" />
          </label>
          <SubmitButton className="text-xs">Save and re-plan</SubmitButton>
          <FormMessage />
        </ActionForm>
        <p className="text-xs text-muted">
          Now: {Math.round((24 / s.publishGapHours) * 10) / 10} videos public a day, the games taking turns, so each of the {v.games.filter((g) => g.approved > 0).length} games
          with approved videos goes public about every {Math.round((s.publishGapHours * Math.max(1, v.games.filter((g) => g.approved > 0).length)) / 24 * 10) / 10} days.
          Times you set by hand stay; the rest follow the plan.
        </p>
      </section>

      <section className="card overflow-x-auto">
        <div className="mb-2 flex flex-wrap items-center gap-3">
          <h2 className="font-semibold text-[#2a1260]">The plan, in date order</h2>
          <a href="/chaos/games/csv/plan" className="ml-auto text-sm text-accent hover:underline">
            Download as CSV
          </a>
        </div>
        {v.plan.length === 0 ? (
          <p className="text-sm text-muted">No approved videos yet.</p>
        ) : (
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-muted">
                <th className="py-1 pr-3">Goes public (IST)</th>
                <th className="py-1 pr-3">Video</th>
                <th className="py-1 pr-3">Status</th>
                <th className="py-1 pr-3">Made (about)</th>
                <th className="py-1">Change the time</th>
              </tr>
            </thead>
            <tbody>
              {v.plan.map((it) => {
                const st = STATUS[it.status]!;
                const fixed = it.status === "scheduled" || it.status === "uploading";
                return (
                  <tr key={`${it.game}-${it.video}`} className="border-t border-line align-top">
                    <td className="py-1.5 pr-3 whitespace-nowrap">
                      {it.videoId ? (
                        <a href={`https://youtu.be/${it.videoId}`} target="_blank" rel="noreferrer" className="text-accent hover:underline">
                          {ist(it.publishAt)}
                        </a>
                      ) : (
                        ist(it.publishAt)
                      )}
                      {it.pinned && !fixed && <span className="ml-1 rounded bg-accent/15 px-1 text-xs text-accent">set by you</span>}
                    </td>
                    <td className="py-1.5 pr-3">
                      {it.jobId ? (
                        <a href={`/chaos/videos/${it.jobId}`} className="text-accent hover:underline">
                          {it.title}
                        </a>
                      ) : (
                        it.title
                      )}
                    </td>
                    <td className="py-1.5 pr-3">
                      <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${st.cls}`}>{st.label}</span>
                      {it.status === "making" && it.percent != null && <span className="ml-1 text-xs text-muted">{it.percent}%</span>}
                      {it.error && <div className="text-xs text-bad">{it.error}</div>}
                      {it.status === "failed" && (
                        <ActionForm action={retryGameVideoAction} className="mt-1">
                          <input type="hidden" name="game" value={it.game} />
                          <input type="hidden" name="video" value={it.video} />
                          <SubmitButton className="text-xs">Try again</SubmitButton>
                        </ActionForm>
                      )}
                    </td>
                    <td className={`py-1.5 pr-3 whitespace-nowrap ${it.late ? "text-bad" : "text-muted"}`}>{it.makeAt ? ist(it.makeAt) : ""}</td>
                    <td className="py-1.5">
                      {fixed ? (
                        <span className="text-xs text-muted">On YouTube</span>
                      ) : (
                        <ActionForm action={gamePublishTimeAction} className="flex flex-wrap items-center gap-1">
                          <input type="hidden" name="game" value={it.game} />
                          <input type="hidden" name="video" value={it.video} />
                          <input name="at" type="datetime-local" defaultValue={istInput(it.publishAt)} className="input py-0.5 text-xs" />
                          <SubmitButton className="text-xs">Save</SubmitButton>
                          <FormMessage />
                        </ActionForm>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </section>

      <section className="card space-y-2">
        <h2 className="font-semibold text-[#2a1260]">Series CSVs</h2>
        <p className="text-sm text-muted">Every game&apos;s series, one row per round, as it was approved (or is waiting for approval). Open one to read it here, or download it.</p>
        {csvs.length === 0 ? (
          <p className="text-sm text-muted">No series CSVs yet.</p>
        ) : (
          csvs.map((c) => (
            <details key={c.game} className="rounded-lg border border-line">
              <summary className="flex cursor-pointer flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2 text-sm">
                <b>{c.name}</b>
                <span className="text-muted">
                  {c.videos} videos · {c.rows.length} rows · updated {ist(c.updatedAt)}
                </span>
                <a href={`/chaos/games/csv/${c.game}`} className="ml-auto text-accent hover:underline">
                  Download CSV
                </a>
              </summary>
              <div className="max-h-[28rem] overflow-auto border-t border-line">
                <table className="w-full text-xs">
                  <thead className="sticky top-0 bg-white">
                    <tr className="text-left text-muted">
                      {c.header.map((h, i) => (
                        <th key={i} className="whitespace-nowrap px-2 py-1 font-medium">
                          {h.replace(/_/g, " ")}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {c.rows.map((r, i) => (
                      <tr key={i} className={`border-t border-line align-top ${i > 0 && r[0] !== c.rows[i - 1]![0] ? "border-t-2 border-t-[#2a1260]/30" : ""}`}>
                        {r.map((cell, j) => (
                          <td key={j} className="max-w-[22rem] px-2 py-1">
                            {cell}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </details>
          ))
        )}
      </section>

      {s.log.length > 0 && (
        <section className="card">
          <h2 className="mb-2 font-semibold text-[#2a1260]">What happened</h2>
          <ul className="space-y-0.5 text-sm">
            {[...s.log].reverse().slice(0, 30).map((l, i) => (
              <li key={i}>
                <span className="text-muted">{ist(l.at)}</span> · {l.text}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
