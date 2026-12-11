import Link from "next/link";
import { notFound } from "next/navigation";
import { readEquation, type Stage } from "@/modules/edu/equations";
import { EquationActions } from "./EquationActions";

export const metadata = { title: "Review equation" };
export const dynamic = "force-dynamic";

const WORKING: Stage[] = ["queued", "checking", "picture", "sound", "joining"];
const STEP: Record<string, string> = {
  queued: "Waiting to start",
  checking: "Checking the equation",
  picture: "Drawing the picture (this is the slow part)",
  sound: "Making the sound",
  joining: "Joining picture and sound",
  done: "Finished",
  failed: "Failed",
  stopped: "Stopped: no progress for an hour",
};

export default async function EquationPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const v = readEquation(id);
  if (!v) notFound();
  const working = WORKING.includes(v.stage);
  return (
    <section className="grid max-w-4xl gap-5 rounded-2xl bg-white p-6 text-[#0b1026] shadow-sm">
      <div className="flex flex-wrap items-center gap-3">
        <Link href="/edu/equations" className="text-sm text-[#13306b] underline">← All equations</Link>
      </div>
      <div>
        <h1 className="text-xl font-semibold text-[#13306b]">{v.title}</h1>
        <p className="mt-1 font-mono text-sm">{v.mode === "parametric" ? v.expr : "y = " + v.expr}</p>
        <p className="text-sm text-[#44556b]">{v.mode === "parametric" ? "t" : "x"} from {v.xMin} to {v.xMax}{v.crossings !== null ? ` · ${v.crossings} axis crossing${v.crossings === 1 ? "" : "s"}` : ""}</p>
      </div>

      <div className="rounded-lg border border-[#b9cbe6] bg-white p-4 text-sm">
        <span className="font-medium">Status: </span>
        {STEP[v.stage] ?? v.stage}
        {working && <span className="ml-2 text-[#44556b]">(refreshes itself)</span>}
        {v.error && <p role="alert" className="mt-2 whitespace-pre-wrap text-[#b42318]">{v.error}</p>}
      </div>

      {v.hasVideo && (
        <video controls src={`/edu/equations/${v.id}/video`} className="w-full rounded-lg border border-[#b9cbe6] bg-black" />
      )}

      <EquationActions id={v.id} working={working} hasVideo={v.hasVideo} decision={v.decision} />
    </section>
  );
}
