"use client";

import { useActionState, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { approveAction, retryAction, saveDraftAction, type ActionResult } from "@/modules/academy/actions";
import { STEP_KINDS, lightSvg, type Draft } from "@/modules/academy/schema";

type Row = { key: number; k: string; lb: string; m: string; n: string };

const field = "w-full rounded-lg border border-[#d3d9e4] bg-white p-2 text-sm";
const label = "grid gap-1";
const caption = "text-xs font-medium uppercase tracking-wide text-[#5a6478]";

/** Plain-text review of the AI's draft. Every field is editable. Save, re-run, or approve to open it in the player. */
export function ReviewForm({ id, draft, sourceText, hasImage }: { id: string; draft: Draft; sourceText: string; hasImage: boolean }) {
  const router = useRouter();
  const formRef = useRef<HTMLFormElement>(null);
  const nextKey = useRef(draft.steps.length);
  const [rows, setRows] = useState<Row[]>(() => draft.steps.map((s, i) => ({ key: i, k: s.k, lb: s.lb, m: s.m, n: s.n })));
  const [saved, saveForm] = useActionState(saveDraftAction.bind(null, id), {} as ActionResult);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const fig = draft.fig ? lightSvg(draft.fig).replace(/class="f"/g, 'class="f on"') : null;

  const update = (key: number, patch: Partial<Row>) => setRows((rs) => rs.map((r) => (r.key === key ? { ...r, ...patch } : r)));
  const move = (key: number, by: number) =>
    setRows((rs) => {
      const i = rs.findIndex((r) => r.key === key);
      const j = i + by;
      if (i < 0 || j < 0 || j >= rs.length) return rs;
      const copy = [...rs];
      const a = copy[i];
      const b = copy[j];
      if (!a || !b) return rs;
      copy[i] = b;
      copy[j] = a;
      return copy;
    });

  async function approve() {
    setErr(null);
    if (!formRef.current) return;
    setBusy(true);
    const res = await saveDraftAction(id, {} as ActionResult, new FormData(formRef.current));
    if (res.error) {
      setErr(res.error);
      setBusy(false);
      return;
    }
    const a = await approveAction(id);
    if (a.error) {
      setErr(a.error);
      setBusy(false);
    }
  }

  async function rerun() {
    setErr(null);
    setBusy(true);
    const r = await retryAction(id);
    setBusy(false);
    if (r.error) setErr(r.error);
    router.refresh();
  }

  return (
    <form ref={formRef} action={saveForm} className="grid gap-6">
      <input type="hidden" name="stepCount" value={rows.length} />

      <div className="grid gap-4 sm:grid-cols-3">
        <label className={`${label} sm:col-span-2`}>
          <span className={caption}>Title</span>
          <input name="title" defaultValue={draft.title} className={field} />
        </label>
        <label className={label}>
          <span className={caption}>Subject</span>
          <input name="subject" defaultValue={draft.subject} className={field} />
        </label>
        <label className={label}>
          <span className={caption}>Type</span>
          <input name="type" defaultValue={draft.type} className={field} />
        </label>
        <label className={`${label} sm:col-span-2`}>
          <span className={caption}>Tag (shown under the title)</span>
          <input name="tag" defaultValue={draft.tag} className={field} />
        </label>
      </div>

      <label className={label}>
        <span className={caption}>Problem statement</span>
        <textarea name="prob" rows={4} defaultValue={draft.prob} className={field} />
      </label>
      <label className={label}>
        <span className={caption}>Narration: reading the question</span>
        <textarea name="read" rows={2} defaultValue={draft.read} className={field} />
      </label>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className={label}>
          <span className={caption}>Given (one per line)</span>
          <textarea name="given" rows={4} defaultValue={draft.given.join("\n")} className={field} />
        </label>
        <label className={label}>
          <span className={caption}>To find (one per line)</span>
          <textarea name="find" rows={4} defaultValue={draft.find.join("\n")} className={field} />
        </label>
      </div>
      <label className={label}>
        <span className={caption}>Narration: given data</span>
        <textarea name="gnote" rows={2} defaultValue={draft.gnote} className={field} />
      </label>
      <label className={label}>
        <span className={caption}>Diagram (SVG, optional; leave empty for none)</span>
        <textarea name="fig" rows={5} defaultValue={draft.fig ?? ""} className={`${field} font-mono text-xs`} />
      </label>

      <div className="grid gap-3">
        <div className="flex items-center justify-between">
          <h3 className="text-base font-semibold text-[#0f2142]">Steps</h3>
          <button type="button" onClick={() => setRows((rs) => [...rs, { key: nextKey.current++, k: "step", lb: "", m: "", n: "" }])} className="rounded-lg border border-[#d3d9e4] px-3 py-1.5 text-sm">
            + Add step
          </button>
        </div>
        {rows.map((r, i) => (
          <fieldset key={r.key} className="grid gap-3 rounded-xl border border-[#d3d9e4] bg-white p-4">
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <span className="font-semibold">Step {i + 1}</span>
              <select name={`step_k_${i}`} value={r.k} onChange={(e) => update(r.key, { k: e.target.value })} className="rounded-lg border border-[#d3d9e4] p-1.5">
                {STEP_KINDS.map((k) => (
                  <option key={k}>{k}</option>
                ))}
              </select>
              <button type="button" onClick={() => move(r.key, -1)} className="rounded border border-[#d3d9e4] px-2 py-1" aria-label="Move up">
                ↑
              </button>
              <button type="button" onClick={() => move(r.key, 1)} className="rounded border border-[#d3d9e4] px-2 py-1" aria-label="Move down">
                ↓
              </button>
              <button type="button" onClick={() => setRows((rs) => rs.filter((x) => x.key !== r.key))} className="ml-auto rounded border border-[#fca5a5] px-2 py-1 text-[#b42318]">
                Remove
              </button>
            </div>
            <label className={label}>
              <span className={caption}>Label</span>
              <input name={`step_lb_${i}`} value={r.lb} onChange={(e) => update(r.key, { lb: e.target.value })} className={field} />
            </label>
            <label className={label}>
              <span className={caption}>Working (LaTeX: \( … \) or \[ … \])</span>
              <textarea name={`step_m_${i}`} rows={2} value={r.m} onChange={(e) => update(r.key, { m: e.target.value })} className={`${field} font-mono text-xs`} />
            </label>
            <label className={label}>
              <span className={caption}>What to say</span>
              <textarea name={`step_n_${i}`} rows={2} value={r.n} onChange={(e) => update(r.key, { n: e.target.value })} className={field} />
            </label>
          </fieldset>
        ))}
      </div>

      <div className="flex flex-wrap items-center gap-3 border-t border-[#d3d9e4] pt-4">
        <button type="submit" className="rounded-lg border border-[#0f2142] px-4 py-2 font-medium text-[#0f2142]">
          Save changes
        </button>
        <button type="button" disabled={busy} onClick={approve} className="rounded-lg bg-[#0f2142] px-4 py-2 font-medium text-white disabled:opacity-60">
          {busy ? "Working…" : "Approve and open in Solution Player"}
        </button>
        <button type="button" disabled={busy} onClick={rerun} className="rounded-lg border border-[#d3d9e4] px-4 py-2 text-sm disabled:opacity-60">
          Prepare again from the original
        </button>
        {saved.ok && <span className="text-sm text-[#166534]">Saved.</span>}
        {saved.error && <span role="alert" className="text-sm text-[#b42318]">{saved.error}</span>}
        {err && <span role="alert" className="text-sm text-[#b42318]">{err}</span>}
      </div>

      <div className="grid gap-4 rounded-xl border border-[#d3d9e4] bg-white p-4">
        <h3 className="text-base font-semibold text-[#0f2142]">Original</h3>
        {sourceText && <p className="whitespace-pre-wrap text-sm">{sourceText}</p>}
        {hasImage && (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={`/academy/files/${id}`} alt="Uploaded problem screenshot" className="max-h-96 rounded border border-[#d3d9e4] object-contain" />
        )}
        {fig && (
          <div>
            <p className={caption}>Diagram preview</p>
            <div className="mt-2 aspect-[440/205] w-full max-w-xl rounded border border-[#d3d9e4] p-2" dangerouslySetInnerHTML={{ __html: fig }} />
          </div>
        )}
      </div>
    </form>
  );
}
