import Link from "next/link";
import { ActionForm, FormMessage, SubmitButton } from "@/components/form";
import { approveSeriesLevelsAction, retrySeriesVideoAction, reviewSeriesVideoAction, seriesSwitchAction, startSeriesAction } from "@/modules/chaos/actions";
import { fmtDuration } from "@/modules/chaos/csv";
import { seriesView } from "@/modules/chaos/flags-series";

export const metadata = { title: "Flag Flash series" };
export const dynamic = "force-dynamic";

const ist = (t: number | string | null | undefined) =>
  t == null ? "" : new Date(t).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", weekday: "short", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });

const STATUS: Record<string, { label: string; cls: string }> = {
  waiting: { label: "Not made yet", cls: "bg-soft text-muted" },
  making: { label: "Being made", cls: "bg-warn/15 text-warn" },
  review: { label: "Waiting for you", cls: "bg-accent/15 text-accent" },
  approved: { label: "Approved, uploads next", cls: "bg-ok/15 text-ok" },
  uploading: { label: "Uploading", cls: "bg-warn/15 text-warn" },
  scheduled: { label: "On YouTube (scheduled)", cls: "bg-ok/15 text-ok" },
  failed: { label: "Failed", cls: "bg-bad/15 text-bad" },
};

/** The Flag Flash series: 25 levels × (Short + YouTube video), one going public every 20 hours (Rahul, 29 Nov). */
export default function FlagSeriesPage() {
  const v = seriesView();
  const s = v.state;
  const started = !!s.startedAt;
  const reviewed = v.items.filter((i) => i.approvedBy === "Rahul").length;
  const byLevel = new Map(v.levels.map((L) => [L.n, L]));
  const groups = [...new Set(v.recordings.map((r) => r.group))];

  return (
    <div className="max-w-5xl space-y-5">
      <div>
        <Link href="/chaos?type=flags" className="text-sm text-accent hover:underline">
          ← Flags tab
        </Link>
        <h1 className="text-2xl font-bold text-[#2a1260]">Flag Flash series</h1>
        <p className="text-sm text-muted">
          25 levels, each made as a Short (3 rounds) and a YouTube video (10 rounds, the first a warm-up). Each level&apos;s Short and YouTube video go public together, one level {v.howOften} (about {Math.ceil(((v.levels.length - 1) * (s.dailyAtIst ? 24 : s.slotHours)) / 24)} days for all {v.levels.length}). Videos are made one at a time with at least {s.makeGapMinutes} minutes&apos; break between them
          {v.nextMakeAt > Date.now() ? <> (next one can start {ist(v.nextMakeAt)})</> : null}. Videos are uploaded
          private with a publish time, so YouTube makes them public on time even when the laptop is off.
        </p>
      </div>

      {/* 1. levels */}
      <section className="card space-y-3">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="font-semibold text-[#2a1260]">1 · Levels</h2>
          <span className={`rounded-full px-3 py-0.5 text-xs font-medium ${v.levelsApproved ? "bg-ok/15 text-ok" : "bg-warn/15 text-warn"}`}>
            {v.levelsApproved ? `Approved ${ist(s.levelsApprovedAt)}` : s.levelsApprovedAt ? "Changed since you approved it" : "Not approved yet"}
          </span>
        </div>
        <p className="text-sm text-muted">From src\Chaos creators\flags\levels.csv. Edit it in Excel, then approve it here.</p>
        {v.problems.length > 0 && (
          <ul className="list-disc pl-5 text-sm text-bad">
            {v.problems.map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        )}
        <div className="overflow-x-auto">
          <table className="w-full min-w-[720px] text-sm">
            <thead className="text-left text-xs uppercase tracking-wide text-muted">
              <tr>
                <th className="py-1 pr-2">Level</th>
                <th className="pr-2">Name</th>
                <th className="pr-2">Shown / find / grid</th>
                <th className="pr-2">Per flag</th>
                <th className="pr-2">Search</th>
                <th className="pr-2">Flags</th>
                <th className="pr-2">Theme</th>
                <th>Warm-up</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {v.levels.map((L) => (
                <tr key={L.n} className={L.stage % 2 ? "" : "bg-soft/50"}>
                  <td className="py-1 pr-2 tabular-nums">
                    {L.n} <span className="text-xs text-muted">· {L.stageName}</span>
                  </td>
                  <td className="pr-2 font-medium">{L.name}</td>
                  <td className="pr-2 tabular-nums">
                    {L.show} / {L.find} / {L.grid}
                  </td>
                  <td className="pr-2 tabular-nums">{L.flagSeconds} s</td>
                  <td className="pr-2 tabular-nums">{L.searchSeconds} s</td>
                  <td className="pr-2">{L.type}</td>
                  <td className="pr-2">{L.theme}</td>
                  <td className="tabular-nums">{L.warmup || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!v.levelsApproved && v.problems.length === 0 && (
          <ActionForm action={approveSeriesLevelsAction}>
            <SubmitButton>Approve the levels</SubmitButton>
            <FormMessage />
          </ActionForm>
        )}
      </section>

      {/* 2. recordings */}
      <section className="card space-y-3">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="font-semibold text-[#2a1260]">2 · Kid voice recordings</h2>
          <span className={`rounded-full px-3 py-0.5 text-xs font-medium ${v.missingRecordings ? "bg-warn/15 text-warn" : "bg-ok/15 text-ok"}`}>
            {v.missingRecordings ? `${v.missingRecordings} of ${v.recordings.length} still to record` : "All recorded"}
          </span>
        </div>
        <p className="text-sm text-muted">
          Put each file in src\Chaos creators\sounds\kid voice sounds\7_flags\ with the name shown (any of .m4a, .wav, .mp3). A line without a recording is read by the narrator.
          The list is also in src\Chaos creators\flags\RECORDING-LIST.md.
        </p>
        {groups.map((g) => {
          const rs = v.recordings.filter((r) => r.group === g);
          return (
            <details key={g} open={rs.some((r) => !r.have)}>
              <summary className="cursor-pointer text-sm font-medium">
                {g} ({rs.filter((r) => r.have).length}/{rs.length})
              </summary>
              <ul className="mt-1 divide-y divide-line text-sm">
                {rs.map((r) => (
                  <li key={r.key} className="flex flex-wrap items-baseline gap-x-3 py-1">
                    <span className={r.have ? "text-ok" : "text-warn"}>{r.have ? "✓" : "○"}</span>
                    <code className="text-xs">{r.key}_.m4a</code>
                    <span>“{r.says}”</span>
                    <span className="text-xs text-muted">{r.usedBy}</span>
                  </li>
                ))}
              </ul>
            </details>
          );
        })}
      </section>

      {/* 3. start + switches */}
      <section className="card space-y-3">
        <h2 className="font-semibold text-[#2a1260]">3 · Schedule</h2>
        {!v.connected && <p className="text-sm text-bad">The YouTube channel isn&apos;t connected. Connect it on the YouTube page first.</p>}
        {s.rescheduleProblem && (
          <p className="text-sm text-bad">
            Uploaded videos can&apos;t be moved to their new time yet: {s.rescheduleProblem.text}{" "}
            <Link href="/chaos/youtube" className="underline">
              YouTube page
            </Link>
          </p>
        )}
        {!started ? (
          <>
            <p className="text-sm text-muted">
              Starting makes the first videos straight away. Level 1 (its Short and its YouTube video) goes public about 10 minutes after you approve both of them, then
              one level {v.howOften}. {v.missingRecordings > 0 && <b className="text-warn">{v.missingRecordings} kid lines aren&apos;t recorded yet: you asked to start after the recordings.</b>}
            </p>
            <ActionForm action={startSeriesAction} className="flex flex-wrap items-end gap-3">
              {v.levelsApproved && <SubmitButton>Start the series</SubmitButton>}
              <FormMessage />
            </ActionForm>
            {!v.levelsApproved && <p className="text-sm text-warn">Approve the levels first.</p>}
          </>
        ) : (
          <div className="flex flex-wrap items-center gap-3 text-sm">
            <span>
              Started {ist(s.startedAt)} · {s.firstSlot ? <>level 1 public {ist(s.firstSlot)}</> : "level 1 goes public as soon as you approve both of its videos"}
            </span>
            <Switch what="paused" on={s.paused} onLabel="Resume" offLabel="Pause" />
          </div>
        )}
        <div className="flex flex-wrap items-center gap-3 rounded-lg bg-soft p-3 text-sm">
          <div className="min-w-[16rem] flex-1">
            <b>Auto-approve</b>{" "}
            <span className={s.autoApprove ? "text-ok" : "text-muted"}>{s.autoApprove ? "on: new videos go to YouTube without waiting for you" : "off: each video waits for your OK"}</span>
            <span className="block text-xs text-muted">You&apos;ve checked {reviewed} so far. Turn it on once you&apos;re happy with the first 2–3.</span>
          </div>
          <Switch what="autoApprove" on={s.autoApprove} onLabel="Turn auto-approve off" offLabel="Auto-approve the rest" />
        </div>
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <span>
            Canva thumbnails for the YouTube videos: <b>{s.canvaThumbnails ? "on" : "off"}</b> <span className="text-xs text-muted">(1 Canva design per YouTube video; Shorts need none)</span>
          </span>
          <Switch what="canvaThumbnails" on={s.canvaThumbnails} onLabel="Turn off" offLabel="Turn on" />
        </div>
      </section>

      {/* 4. the videos */}
      <section className="card space-y-2">
        <h2 className="font-semibold text-[#2a1260]">4 · Videos</h2>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px] text-sm">
            <thead className="text-left text-xs uppercase tracking-wide text-muted">
              <tr>
                <th className="py-1 pr-2">Slot</th>
                <th className="pr-2">Video</th>
                <th className="pr-2">Status</th>
                <th>What to do</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {v.items.map((it) => {
                const L = byLevel.get(it.level);
                const st = STATUS[it.status]!;
                return (
                  <tr key={`${it.level}-${it.format}`}>
                    <td className="py-1.5 pr-2 tabular-nums text-muted">{ist(it.publishAt ?? it.slot) || `#${it.index + 1}`}</td>
                    <td className="pr-2">
                      {it.jobId ? (
                        <Link href={`/chaos/videos/${it.jobId}`} className="font-medium hover:underline">
                          Level {it.level} · {L?.name}
                        </Link>
                      ) : (
                        <span className="font-medium">
                          Level {it.level} · {L?.name}
                        </span>
                      )}{" "}
                      <span className="text-xs text-muted">
                        {it.format === "youtube" ? "YouTube · 10 rounds" : "Short · 3 rounds"}
                        {it.duration ? ` · ${fmtDuration(it.duration)}` : ""}
                      </span>
                    </td>
                    <td className="pr-2">
                      <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${st.cls}`}>{it.status === "making" && it.jobMessage ? it.jobMessage : st.label}</span>
                      {it.approvedBy && it.status !== "review" && <span className="ml-1 text-xs text-muted">({it.approvedBy === "auto" ? "auto" : "you"})</span>}
                      {it.error && <span className="block text-xs text-bad">{it.error}</span>}
                    </td>
                    <td>
                      {it.status === "review" && (
                        <div className="flex flex-wrap gap-2">
                          <Link href={`/chaos/videos/${it.jobId}`} className="btn text-xs">
                            Watch
                          </Link>
                          <ReviewButton level={it.level} format={it.format} ok />
                          <ReviewButton level={it.level} format={it.format} ok={false} />
                        </div>
                      )}
                      {it.status === "failed" && (
                        <ActionForm action={retrySeriesVideoAction}>
                          <input type="hidden" name="level" value={it.level} />
                          <input type="hidden" name="format" value={it.format} />
                          <SubmitButton variant="default" className="text-xs">
                            Try again
                          </SubmitButton>
                        </ActionForm>
                      )}
                      {it.status === "scheduled" && it.videoId && (
                        <a href={`https://studio.youtube.com/video/${it.videoId}/edit`} target="_blank" rel="noreferrer" className="text-xs text-accent hover:underline">
                          Open in YouTube Studio
                        </a>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      {s.log.length > 0 && (
        <section className="card">
          <h2 className="mb-1 font-semibold text-[#2a1260]">Log</h2>
          <ul className="space-y-0.5 text-sm">
            {[...s.log].reverse().slice(0, 30).map((l, i) => (
              <li key={i}>
                <span className="text-xs text-muted">{ist(l.at)}</span> {l.text}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

function Switch({ what, on, onLabel, offLabel }: { what: "autoApprove" | "paused" | "canvaThumbnails"; on: boolean; onLabel: string; offLabel: string }) {
  return (
    <ActionForm action={seriesSwitchAction}>
      <input type="hidden" name="what" value={what} />
      <input type="hidden" name="on" value={on ? "0" : "1"} />
      <SubmitButton variant={on ? "default" : undefined} className="text-xs">
        {on ? onLabel : offLabel}
      </SubmitButton>
    </ActionForm>
  );
}

function ReviewButton({ level, format, ok }: { level: number; format: string; ok: boolean }) {
  return (
    <ActionForm action={reviewSeriesVideoAction} confirm={ok ? undefined : "Make this video again with new flags?"}>
      <input type="hidden" name="level" value={level} />
      <input type="hidden" name="format" value={format} />
      <input type="hidden" name="ok" value={ok ? "1" : "0"} />
      <SubmitButton variant={ok ? undefined : "default"} className="text-xs">
        {ok ? "Approve" : "Make again"}
      </SubmitButton>
    </ActionForm>
  );
}
