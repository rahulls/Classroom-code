import Link from "next/link";
import { queueSnapshot, type QueueSnapshot } from "@/modules/edu/equation-queue";
import { listEquations, type EquationView, type Stage } from "@/modules/edu/equations";
import { AddEquationForm } from "./AddEquationForm";

export const metadata = { title: "Equations" };
export const dynamic = "force-dynamic";

const LABEL: Record<Stage, { text: string; cls: string }> = {
  queued: { text: "In queue", cls: "bg-[#e0e7ff] text-[#3730a3]" },
  checking: { text: "Checking", cls: "bg-[#e0e7ff] text-[#3730a3]" },
  picture: { text: "Rendering", cls: "bg-[#e0e7ff] text-[#3730a3]" },
  sound: { text: "Rendering", cls: "bg-[#e0e7ff] text-[#3730a3]" },
  joining: { text: "Rendering", cls: "bg-[#e0e7ff] text-[#3730a3]" },
  done: { text: "Ready to review", cls: "bg-[#fef3c7] text-[#92400e]" },
  failed: { text: "Failed", cls: "bg-[#fee2e2] text-[#991b1b]" },
  stopped: { text: "Stopped", cls: "bg-[#fee2e2] text-[#991b1b]" },
};

const IST = { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" } as const;
const when = (iso: string | null) => (iso ? new Date(iso).toLocaleString("en-IN", IST) : "—");

function decisionText(v: EquationView) {
  if (v.decision === "approved") return v.hasVideo ? "Approved, waiting for upload" : "Approved";
  if (v.decision === "rejected") return "Rejected";
  return null;
}

function Queue({ q }: { q: QueueSnapshot }) {
  return (
    <section className="grid gap-4 rounded-xl border border-[#b9cbe6] bg-white p-5">
      <h2 className="text-lg font-semibold text-[#13306b]">Queue</h2>
      <div className="grid gap-1 text-sm">
        <p>
          <span className="font-medium">Video made every {q.renderEveryHours} hours.</span> Last started {when(q.lastRenderAt)}, next {when(q.nextRenderAt)}.
        </p>
        <p>
          <span className="font-medium">Video uploaded every {q.uploadEveryHours} hours</span> (private, Edu channel{q.connected ? "" : ": NOT CONNECTED"}). Last {when(q.lastUploadAt)}, next {when(q.nextUploadAt)}.
        </p>
      </div>

      <div className="grid gap-3 text-sm">
        <div>
          <h3 className="font-medium">Rendering now</h3>
          {q.rendering ? <p>{q.rendering.title} ({LABEL[q.rendering.stage].text.toLowerCase()})</p> : <p className="text-[#44556b]">Nothing.</p>}
        </div>
        <div>
          <h3 className="font-medium">Waiting to be made ({q.queued.length})</h3>
          {q.queued.length === 0 ? (
            <p className="text-[#44556b]">Nothing waiting.</p>
          ) : (
            <ol className="list-decimal pl-5">
              {q.queued.map((v) => (
                <li key={v.id}><Link href={v.href} className="underline">{v.title}</Link>{v.kind === "explanation" && " (explanation)"} · added {when(v.created)}</li>
              ))}
            </ol>
          )}
        </div>
        <div>
          <h3 className="font-medium">Ready to review ({q.ready.length})</h3>
          {q.ready.length === 0 ? <p className="text-[#44556b]">Nothing to review.</p> : (
            <ul className="list-disc pl-5">
              {q.ready.map((v) => <li key={v.id}><Link href={v.href} className="underline">{v.title}</Link>{v.kind === "explanation" && " (explanation)"}</li>)}
            </ul>
          )}
        </div>
        <div>
          <h3 className="font-medium">Approved, waiting for upload ({q.approved.length})</h3>
          {q.approved.length === 0 ? <p className="text-[#44556b]">Nothing waiting.</p> : (
            <ul className="list-disc pl-5">
              {q.approved.map((v) => <li key={v.id}><Link href={v.href} className="underline">{v.title}</Link>{v.kind === "explanation" && " (explanation)"}</li>)}
            </ul>
          )}
        </div>
        <div>
          <h3 className="font-medium">Uploaded ({q.uploaded.length})</h3>
          {q.uploaded.length === 0 ? <p className="text-[#44556b]">None yet.</p> : (
            <ul className="list-disc pl-5">
              {q.uploaded.map((v) => (
                <li key={v.id}>{v.title} · private · {when(v.youtube.at)} · <a className="underline" href={`https://www.youtube.com/watch?v=${v.youtube.videoId}`} target="_blank" rel="noreferrer">{v.youtube.videoId}</a></li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </section>
  );
}

export default function EquationsPage() {
  const items = listEquations();
  const q = queueSnapshot();
  return (
    <div className="grid gap-8 rounded-2xl bg-white p-6 text-[#0b1026] shadow-sm">
      <section>
        <h1 className="text-xl font-semibold text-[#13306b]">Equation videos</h1>
        <p className="mt-1 text-sm text-[#44556b]">
          Add an equation and its x range. It joins the queue: one video is made every 6 hours, and one approved video is uploaded (private) every 18 hours.
        </p>
        <div className="mt-5">
          <AddEquationForm />
        </div>
      </section>
      <Queue q={q} />
      <section>
        <h2 className="text-lg font-semibold text-[#13306b]">All equations</h2>
        {items.length === 0 ? (
          <p className="mt-3 text-sm text-[#44556b]">No equations yet.</p>
        ) : (
          <ul className="mt-3 grid gap-2">
            {items.map((v) => {
              const st = LABEL[v.stage];
              const dec = decisionText(v);
              return (
                <li key={v.id} className="flex flex-wrap items-center gap-3 rounded-lg border border-[#b9cbe6] bg-white px-4 py-3">
                  <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${st.cls}`}>{st.text}</span>
                  <span className="min-w-0 flex-1 truncate text-sm">{v.title}</span>
                  <span className="text-xs text-[#44556b]">{v.mode === "parametric" ? "t" : "x"} from {v.xMin} to {v.xMax}{dec ? ` · ${dec}` : ""}</span>
                  <Link href={`/edu/equations/${v.id}`} className="text-sm font-medium text-[#13306b] underline">Open</Link>
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </div>
  );
}
