import Link from "next/link";
import { contentSnapshot } from "@/modules/edu/content-queue";
import { queueSnapshot } from "@/modules/edu/equation-queue";
import { eduPlan } from "@/modules/edu/plan";

export const metadata = { title: "Schedule" };
export const dynamic = "force-dynamic";

const IST = { timeZone: "Asia/Kolkata", weekday: "short", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" } as const;
const when = (iso: string | null) => (iso ? new Date(iso).toLocaleString("en-IN", IST) : "—");

type Event = { at: number; lane: "content" | "video" | "upload"; text: string };
const LANE = {
  content: { name: "AI content", cls: "bg-[#ede9fe] text-[#5b21b6]" },
  video: { name: "Video making", cls: "bg-[#e0e7ff] text-[#3730a3]" },
  upload: { name: "Upload", cls: "bg-[#dcfce7] text-[#166534]" },
} as const;

export default function SchedulePage() {
  const now = Date.now();
  const c = contentSnapshot(now);
  const v = queueSnapshot(now);

  // The merged timeline: the same line-up as the dashboard (plan.ts), every genre with its own timer.
  const LANE_OF = { topic: "upload", explanation: "content", equation: "video" } as const;
  const events: Event[] = eduPlan(now).tasks.slice(0, 40).map((t) => ({
    at: t.at,
    lane: t.step.startsWith("Upload") ? "upload" : t.step.includes("video") || t.step.startsWith("Make") ? "video" : LANE_OF[t.kind],
    text: `${t.step}: ${t.title}${t.kind === "equation" ? " (equation)" : t.kind === "topic" ? " (topic video)" : " (explanation)"}`,
  }));

  return (
    <div className="grid gap-6 rounded-2xl bg-white p-6 text-[#0b1026] shadow-sm">
      <div>
        <h1 className="text-xl font-semibold text-[#13306b]">Schedule</h1>
        <p className="mt-1 text-sm text-[#44556b]">
          Three queues, kept separate: AI explanations are written every {c.everyMinutes} minutes, videos (equations, and explanations as soon as their text is written) are made every {v.renderEveryHours} hours,
          and approved videos are uploaded (private) every {v.uploadEveryHours} hours. This page shows them together.
        </p>
      </div>

      <section className="grid gap-2 rounded-xl border border-[#b9cbe6] bg-white p-5">
        <h2 className="text-lg font-semibold text-[#13306b]">Coming up</h2>
        {events.length === 0 ? (
          <p className="text-sm text-[#44556b]">Nothing scheduled: nothing is approved or queued.</p>
        ) : (
          <ol className="grid gap-1 text-sm">
            {events.map((e, i) => (
              <li key={i} className="flex flex-wrap items-center gap-3">
                <span className="w-40 text-[#44556b]">{new Date(e.at).toLocaleString("en-IN", IST)}</span>
                <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${LANE[e.lane].cls}`}>{LANE[e.lane].name}</span>
                <span>{e.text}</span>
              </li>
            ))}
          </ol>
        )}
      </section>

      <section className="grid gap-3 rounded-xl border border-[#b9cbe6] bg-white p-5">
        <h2 className="text-lg font-semibold text-[#5b21b6]">1. AI content: explanations</h2>
        <p className="text-sm">Last written {when(c.lastWriteAt)} · next {when(c.nextWriteAt)}{c.approved.length === 0 ? " (nothing approved yet)" : ""}</p>
        <p className="text-sm"><span className="font-medium">Writing now:</span> {c.writing.length ? c.writing.map((t) => t.topic).join(", ") : "nothing"}</p>
        <p className="text-sm font-medium">Approved, waiting ({c.approved.length})</p>
        <ol className="list-decimal pl-5 text-sm">{c.approved.map((t) => <li key={t.id}>{t.topic} <span className="text-[#44556b]">({t.chapter})</span></li>)}</ol>
        <p className="text-sm font-medium">Recently written</p>
        <ul className="list-disc pl-5 text-sm">
          {c.recent.map((t) => <li key={t.id}>{t.topic} · {t.status === "failed" ? "failed" : t.status === "text_ok" ? "approved text" : "ready to review"}</li>)}
        </ul>
        <Link href="/edu/explain" className="text-sm underline">Open explanations</Link>
      </section>

      <section className="grid gap-3 rounded-xl border border-[#b9cbe6] bg-white p-5">
        <h2 className="text-lg font-semibold text-[#3730a3]">2. Video making: equations and explanations</h2>
        <p className="text-sm">Last started {when(v.lastRenderAt)} · next {when(v.nextRenderAt)}</p>
        <p className="text-sm"><span className="font-medium">Rendering now:</span> {v.rendering ? v.rendering.title : "nothing"}</p>
        <p className="text-sm font-medium">Waiting in queue ({v.queued.length})</p>
        <ol className="list-decimal pl-5 text-sm">{v.queued.map((x) => <li key={x.id}><Link href={x.href} className="underline">{x.title}</Link>{x.kind === "explanation" ? " (explanation)" : ""}</li>)}</ol>
        <p className="text-sm font-medium">Ready to review ({v.ready.length})</p>
        <ul className="list-disc pl-5 text-sm">{v.ready.map((x) => <li key={x.id}><Link href={x.href} className="underline">{x.title}</Link>{x.kind === "explanation" ? " (explanation)" : ""}</li>)}</ul>
        <Link href="/edu/equations" className="text-sm underline">Open equation videos</Link>
      </section>

      <section className="grid gap-3 rounded-xl border border-[#b9cbe6] bg-white p-5">
        <h2 className="text-lg font-semibold text-[#166534]">3. Upload</h2>
        <p className="text-sm">Last upload {when(v.lastUploadAt)} · next {when(v.nextUploadAt)}{v.connected ? "" : " · Edu YouTube NOT connected"}</p>
        <p className="text-sm font-medium">Approved, waiting for upload ({v.approved.length})</p>
        <ol className="list-decimal pl-5 text-sm">{v.approved.map((x) => <li key={x.id}><Link href={x.href} className="underline">{x.title}</Link>{x.kind === "explanation" ? " (explanation)" : ""}</li>)}</ol>
        <p className="text-sm font-medium">Uploaded ({v.uploaded.length})</p>
        <ul className="list-disc pl-5 text-sm">{v.uploaded.map((x) => <li key={x.id}>{x.title} · {when(x.youtube.at)}</li>)}</ul>
      </section>
    </div>
  );
}
