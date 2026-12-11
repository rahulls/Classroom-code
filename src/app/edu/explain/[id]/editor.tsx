"use client";

import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import type { ActionState } from "@/core/action";
import type { Explanation, ExplainStep } from "@/modules/edu/explain";
import { saveExplainAction } from "@/modules/edu/actions";

const area = "input w-full font-mono text-sm leading-snug";
const rows = (s: string, min = 2) => Math.max(min, s.split("\n").length + Math.floor(s.length / 90));

/** Edit every part of an explanation; Save sends it all back (checked on the server). */
export function ExplainEditor({ id, initial }: { id: string; initial: Explanation }) {
  const router = useRouter();
  const [e, setE] = useState<Explanation>(initial);
  const [dirty, setDirty] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [pending, start] = useTransition();

  const set = <K extends keyof Explanation>(k: K, v: Explanation[K]) => {
    setE((x) => ({ ...x, [k]: v }));
    setDirty(true);
  };
  const setStep = (i: number, patch: Partial<ExplainStep>) => set("steps", e.steps.map((s, k) => (k === i ? { ...s, ...patch } : s)));
  const move = (i: number, d: -1 | 1) => {
    const j = i + d;
    if (j < 0 || j >= e.steps.length) return;
    const next = [...e.steps];
    [next[i], next[j]] = [next[j]!, next[i]!];
    set("steps", next);
  };

  const save = () =>
    start(async () => {
      const fd = new FormData();
      fd.set("id", id);
      fd.set("json", JSON.stringify({ ...e, writtenAt: undefined, editedAt: undefined, improvedWith: undefined }));
      const r: ActionState = await saveExplainAction(undefined as unknown as ActionState, fd);
      setMsg(r?.ok ? { ok: true, text: r.message ?? "Saved." } : { ok: false, text: r?.ok === false ? r.error : "Something went wrong." });
      if (r?.ok) {
        setDirty(false);
        router.refresh();
      }
    });

  const field = (label: string, k: "title" | "kicker" | "question" | "intro_say" | "question_say" | "recap_board" | "recap_say" | "outro_say" | "aside_heading" | "youtube_title" | "youtube_description", hint?: string) => (
    <label className="block">
      <span className="label">{label}</span>
      <textarea className={area} rows={rows(String(e[k] ?? ""), k.endsWith("_say") || k === "youtube_description" ? 3 : 1)} value={String(e[k] ?? "")} onChange={(ev) => set(k, ev.target.value)} />
      {hint && <span className="mt-0.5 block text-xs text-muted">{hint}</span>}
    </label>
  );

  return (
    <div className="space-y-4">
      <div className="sticky top-0 z-10 flex flex-wrap items-center gap-3 rounded-lg border border-line bg-white/95 p-2 backdrop-blur dark:bg-bg/95">
        <button type="button" className="btn btn-primary" disabled={pending || !dirty} onClick={save}>
          {pending ? "Saving…" : dirty ? "💾 Save changes" : "Saved"}
        </button>
        {msg && <span className={`text-sm ${msg.ok ? "text-ok" : "text-bad"}`}>{msg.text}</span>}
        {dirty && <span className="text-xs text-warn">You have unsaved changes.</span>}
      </div>

      <section className="card space-y-3">
        <h2 className="font-semibold">Intro and question</h2>
        <div className="grid gap-3 md:grid-cols-2">
          {field("Title (on the intro slide and the board)", "title")}
          {field("Kicker (under the channel name)", "kicker")}
        </div>
        {field("Question (green, top of the board)", "question")}
        {field("Narrator: welcome", "intro_say")}
        {field("Narrator: reading the question", "question_say")}
      </section>

      <section className="card space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="font-semibold">Steps</h2>
          <span className="text-xs text-muted">
            Board: what is written (one line per row, at most 40 characters; ^&#123;…&#125; = superscript, [red]…[/] = colour). Narrator: what is said. Diagram: what
            the diagram shows or changes.
          </span>
        </div>
        {field("Heading of the side panel (aside steps)", "aside_heading", "Empty when there are no aside steps.")}
        <ol className="space-y-3">
          {e.steps.map((s, i) => (
            <li key={i} className={`rounded-lg border p-3 ${s.where === "aside" ? "border-dashed border-line bg-line/20" : "border-line"}`}>
              <div className="mb-2 flex flex-wrap items-center gap-2 text-sm">
                <b>Step {i + 1}</b>
                <select className="input w-auto py-0.5 text-xs" value={s.where} onChange={(ev) => setStep(i, { where: ev.target.value as ExplainStep["where"] })}>
                  <option value="proof">Proof (left)</option>
                  <option value="aside">Side panel (bottom right)</option>
                </select>
                <span className="ml-auto flex gap-1">
                  <button type="button" className="btn px-2 py-0.5 text-xs" onClick={() => move(i, -1)} disabled={i === 0}>
                    ↑
                  </button>
                  <button type="button" className="btn px-2 py-0.5 text-xs" onClick={() => move(i, 1)} disabled={i === e.steps.length - 1}>
                    ↓
                  </button>
                  <button
                    type="button"
                    className="btn px-2 py-0.5 text-xs text-bad"
                    disabled={e.steps.length <= 2}
                    onClick={() => set("steps", e.steps.filter((_, k) => k !== i))}
                  >
                    Remove
                  </button>
                </span>
              </div>
              <div className="grid gap-2 lg:grid-cols-3">
                <label className="block">
                  <span className="label">Board</span>
                  <textarea className={`${area} text-[#1e40af] dark:text-blue-300`} rows={rows(s.board, 3)} value={s.board} onChange={(ev) => setStep(i, { board: ev.target.value })} />
                  {s.board.split("\n").some((l) => l.replace(/\[[^\]]*\]|\^\{|\}/g, "").length > 40) && <span className="text-xs text-warn">A line is over 40 characters: it may not fit the board.</span>}
                </label>
                <label className="block">
                  <span className="label">Narrator</span>
                  <textarea className={area} rows={rows(s.say, 4)} value={s.say} onChange={(ev) => setStep(i, { say: ev.target.value })} />
                </label>
                <label className="block">
                  <span className="label">Diagram</span>
                  <textarea className={area} rows={rows(s.diagram, 4)} value={s.diagram} onChange={(ev) => setStep(i, { diagram: ev.target.value })} />
                </label>
              </div>
            </li>
          ))}
        </ol>
        <button type="button" className="btn text-sm" disabled={e.steps.length >= 12} onClick={() => set("steps", [...e.steps, { where: "proof", board: "", say: "", diagram: "" }])}>
          + Add a step
        </button>
      </section>

      <section className="card space-y-3">
        <h2 className="font-semibold">Recap and goodbye</h2>
        {field("Recap line (boxed on the board)", "recap_board")}
        {field("Narrator: recap", "recap_say")}
        {field("Narrator: goodbye", "outro_say")}
      </section>

      <section className="card space-y-3">
        <h2 className="font-semibold">YouTube</h2>
        {field("Title", "youtube_title")}
        {field("Description", "youtube_description")}
        <label className="block">
          <span className="label">Tags (comma separated)</span>
          <input className="input w-full text-sm" value={e.tags.join(", ")} onChange={(ev) => set("tags", ev.target.value.split(",").map((x) => x.trim()).filter(Boolean))} />
        </label>
      </section>
    </div>
  );
}
