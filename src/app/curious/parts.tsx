"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { ActionForm, FormMessage, SubmitButton } from "@/components/form";
import type { ActionState } from "@/core/action";
import type { Draft, Fact } from "@/modules/curious/facts-csv";

type Action = (prev: ActionState, fd: FormData) => Promise<ActionState>;

/** A one-click action: hidden fields + a button, with the result shown under it. */
export function ActButton({
  action,
  fields,
  children,
  variant = "default",
  confirm,
  className,
}: {
  action: Action;
  fields?: Record<string, string>;
  children: ReactNode;
  variant?: "primary" | "default" | "danger";
  confirm?: string;
  className?: string;
}) {
  return (
    <ActionForm action={action} confirm={confirm} className={`inline-flex flex-col gap-1 ${className ?? ""}`}>
      {Object.entries(fields ?? {}).map(([k, v]) => (
        <input key={k} type="hidden" name={k} value={v} />
      ))}
      <SubmitButton variant={variant}>{children}</SubmitButton>
      <FormMessage />
    </ActionForm>
  );
}

/** Refreshes the page every few seconds while something is running. */
export function AutoRefresh({ every = 5, when = true }: { every?: number; when?: boolean }) {
  const router = useRouter();
  useEffect(() => {
    if (!when) return;
    const t = setInterval(() => router.refresh(), every * 1000);
    return () => clearInterval(t);
  }, [router, every, when]);
  return null;
}

/** Copies a text (a picture prompt) to the clipboard. */
export function CopyButton({ text, label = "Copy" }: { text: string; label?: string }) {
  const [done, setDone] = useState(false);
  return (
    <button
      type="button"
      className="btn px-2 py-1 text-xs"
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(text);
        } catch {
          const ta = document.createElement("textarea");
          ta.value = text;
          document.body.appendChild(ta);
          ta.select();
          document.execCommand("copy");
          ta.remove();
        }
        setDone(true);
        setTimeout(() => setDone(false), 1500);
      }}
    >
      {done ? "✓ Copied" : label}
    </button>
  );
}

/** A picture slot: choose a file and it uploads at once. */
const PICTURE_TYPES: Record<string, string> = { "image/png": "png", "image/jpeg": "jpg", "image/webp": "webp" };

/**
 * Upload a picture: choose a file, or paste one (Paste button reads the clipboard; Ctrl+V also works
 * while the slot is clicked/focused). Sends straight away.
 */
export function PictureUpload({ action, id, n, has }: { action: Action; id: string; n: string; has: boolean }) {
  const input = useRef<HTMLInputElement>(null);
  const [hint, setHint] = useState("");
  const send = (blob: Blob) => {
    const ext = PICTURE_TYPES[blob.type];
    if (!ext) return setHint("That isn't a JPG, PNG or WebP picture.");
    const dt = new DataTransfer();
    dt.items.add(new File([blob], `pasted.${ext}`, { type: blob.type }));
    input.current!.files = dt.files;
    setHint("");
    input.current!.form?.requestSubmit();
  };
  const fromClipboard = async () => {
    try {
      for (const item of await navigator.clipboard.read()) {
        const type = item.types.find((t) => PICTURE_TYPES[t]);
        if (type) return send(await item.getType(type));
      }
      setHint("No picture on the clipboard: copy one first.");
    } catch {
      setHint("Press Ctrl+V now to paste.");
    }
  };
  return (
    <ActionForm action={action} className="flex flex-col gap-1">
      <div
        tabIndex={0}
        className="flex flex-col gap-1 rounded outline-none focus:ring-2 focus:ring-accent"
        onPaste={(e) => {
          const f = Array.from(e.clipboardData.files).find((x) => PICTURE_TYPES[x.type]);
          if (f) {
            e.preventDefault();
            send(f);
          } else setHint("No picture on the clipboard: copy one first.");
        }}
      >
        <input type="hidden" name="id" value={id} />
        <input type="hidden" name="n" value={n} />
        <label className="btn cursor-pointer text-center text-sm">
          {has ? "Replace picture" : "Upload picture"}
          <input
            ref={input}
            type="file"
            name="file"
            accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
            className="sr-only"
            onChange={(e) => e.currentTarget.form?.requestSubmit()}
          />
        </label>
        <button type="button" className="btn text-sm" onClick={fromClipboard} title="Paste a copied picture (or click here and press Ctrl+V)">
          Paste
        </button>
      </div>
      {hint && <p className="text-xs text-warn">{hint}</p>}
      <FormMessage />
    </ActionForm>
  );
}

type Row = Fact & { key: number; from: number };
const counter = (v: string, max: number) => <span className={`text-[11px] ${v.length > max ? "text-bad" : "text-muted"}`}>{v.length}/{max}</span>;

/**
 * The facts of one video as an editable table (the CSV's data): change any text, add, remove or
 * reorder facts (pictures follow their fact), then Save, or Approve.
 */
export function FactsEditor({ id, draft, action, canApprove, maxFacts }: { id: string; draft: Draft; action: Action; canApprove: boolean; maxFacts: number }) {
  const [rows, setRows] = useState<Row[]>(() => draft.facts.map((f, i) => ({ ...f, key: i, from: i + 1 })));
  const [nextKey, setNextKey] = useState(draft.facts.length);
  const set = (k: number, field: keyof Fact, v: string) => setRows((rs) => rs.map((r) => (r.key === k ? { ...r, [field]: v } : r)));
  const move = (i: number, d: number) =>
    setRows((rs) => {
      const j = i + d;
      if (j < 0 || j >= rs.length) return rs;
      const out = [...rs];
      [out[i], out[j]] = [out[j]!, out[i]!];
      return out;
    });
  return (
    <ActionForm action={action} className="space-y-4">
      <input type="hidden" name="id" value={id} />
      <div className="card space-y-3">
        <h3 className="font-semibold">On screen</h3>
        <div className="grid gap-3 sm:grid-cols-3">
          <label className="block">
            <span className="label">Badge on every fact</span>
            <input name="badge" defaultValue={draft.badge} maxLength={22} className="input uppercase" />
          </label>
          <label className="block">
            <span className="label">Intro title line 1</span>
            <input name="titleLine1" defaultValue={draft.titleLine1} maxLength={18} className="input" />
          </label>
          <label className="block">
            <span className="label">Intro title line 2</span>
            <input name="titleLine2" defaultValue={draft.titleLine2} maxLength={18} className="input" />
          </label>
        </div>
      </div>

      <div className="space-y-3">
        {rows.map((r, i) => (
          <div key={r.key} className="card space-y-2">
            <input type="hidden" name="from[]" value={r.from} />
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded-full bg-[#0f2142] px-2.5 py-0.5 text-xs font-bold text-[#e3b341]">Fact {i + 1}</span>
              {r.from === 0 && <span className="text-xs text-muted">new</span>}
              <span className="ml-auto flex gap-1">
                <button type="button" className="btn px-2 py-0.5 text-xs" onClick={() => move(i, -1)} disabled={i === 0} aria-label="Move up">
                  ↑
                </button>
                <button type="button" className="btn px-2 py-0.5 text-xs" onClick={() => move(i, 1)} disabled={i === rows.length - 1} aria-label="Move down">
                  ↓
                </button>
                <button type="button" className="btn px-2 py-0.5 text-xs text-bad" onClick={() => setRows((rs) => rs.filter((x) => x.key !== r.key))} disabled={rows.length === 1}>
                  Remove
                </button>
              </span>
            </div>
            <label className="block">
              <span className="label flex justify-between">
                <span>
                  Headline<span className="text-bad"> *</span>
                </span>
                {counter(r.headline, 80)}
              </span>
              <input name="headline[]" value={r.headline} onChange={(e) => set(r.key, "headline", e.target.value)} maxLength={90} required className="input font-semibold" />
            </label>
            <label className="block">
              <span className="label flex justify-between">
                <span>Detail</span>
                {counter(r.detail, 220)}
              </span>
              <textarea name="detail[]" value={r.detail} onChange={(e) => set(r.key, "detail", e.target.value)} maxLength={220} rows={2} className="input" />
            </label>
            <details className="text-sm" open={!!r.narration}>
              <summary className="cursor-pointer text-muted">Narration (only when the spoken words should differ)</summary>
              <textarea name="narration[]" value={r.narration} onChange={(e) => set(r.key, "narration", e.target.value)} maxLength={400} rows={2} className="input mt-1" />
            </details>
            <div className="grid gap-2 sm:grid-cols-[1fr_2fr]">
              <label className="block">
                <span className="label">Picture title</span>
                <input name="imageTitle[]" value={r.imageTitle} onChange={(e) => set(r.key, "imageTitle", e.target.value)} maxLength={80} className="input" />
              </label>
              <label className="block">
                <span className="label">Picture prompt</span>
                <textarea name="imagePrompt[]" value={r.imagePrompt} onChange={(e) => set(r.key, "imagePrompt", e.target.value)} maxLength={900} rows={2} className="input text-sm" />
              </label>
            </div>
            <label className="block">
              <span className="label">Source (for checking, not shown in the video)</span>
              <input name="source[]" value={r.source} onChange={(e) => set(r.key, "source", e.target.value)} maxLength={300} className="input text-sm" />
            </label>
          </div>
        ))}
        {rows.length < maxFacts && (
          <button
            type="button"
            className="btn"
            onClick={() => {
              setRows((rs) => [...rs, { headline: "", detail: "", narration: "", imageTitle: "", imagePrompt: "", source: "", key: nextKey, from: 0 }]);
              setNextKey((k) => k + 1);
            }}
          >
            + Add a fact
          </button>
        )}
      </div>

      <div className="card space-y-3">
        <h3 className="font-semibold">YouTube</h3>
        <label className="block">
          <span className="label">
            Title<span className="text-bad"> *</span>
          </span>
          <input name="youtubeTitle" defaultValue={draft.youtubeTitle} maxLength={100} className="input" />
        </label>
        <label className="block">
          <span className="label">Description</span>
          <textarea name="youtubeDescription" defaultValue={draft.youtubeDescription} rows={7} maxLength={5000} className="input text-sm" />
        </label>
        <label className="block">
          <span className="label">Tags (comma separated)</span>
          <input name="youtubeTags" defaultValue={draft.youtubeTags.join(", ")} className="input text-sm" />
        </label>
        <div className="grid gap-2 sm:grid-cols-[1fr_2fr]">
          <label className="block">
            <span className="label">Thumbnail picture title</span>
            <input name="thumbTitle" defaultValue={draft.thumbTitle} maxLength={80} className="input" />
          </label>
          <label className="block">
            <span className="label">Thumbnail picture prompt</span>
            <textarea name="thumbPrompt" defaultValue={draft.thumbPrompt} maxLength={900} rows={2} className="input text-sm" />
          </label>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <button type="submit" name="intent" value="save" className="btn">
          Save changes
        </button>
        {canApprove && (
          <button type="submit" name="intent" value="approve" className="btn-primary">
            ✓ Approve facts
          </button>
        )}
      </div>
      <FormMessage />
    </ActionForm>
  );
}

/** Several backgrounds at once: each chosen (or pasted) picture is sent on its own, then the page refreshes. */
export function BackgroundUpload({ action }: { action: Action }) {
  const router = useRouter();
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const sendAll = async (files: File[]) => {
    const pics = files.filter((f) => PICTURE_TYPES[f.type]);
    if (!pics.length) return setMsg("Choose JPG, PNG or WebP pictures.");
    setBusy(true);
    const errors: string[] = [];
    for (const [i, f] of pics.entries()) {
      setMsg(`Uploading ${i + 1} of ${pics.length}…`);
      const fd = new FormData();
      fd.append("file", f.name.includes(".") ? f : new File([f], `background.${PICTURE_TYPES[f.type]}`, { type: f.type }));
      const r = await action(undefined, fd);
      if (r && "error" in r && r.error) errors.push(`${f.name}: ${r.error}`);
    }
    setBusy(false);
    setMsg(errors.length ? errors.join(" · ") : `${pics.length} background${pics.length > 1 ? "s" : ""} added.`);
    router.refresh();
  };
  return (
    <div
      tabIndex={0}
      className="space-y-1 rounded outline-none focus:ring-2 focus:ring-accent"
      onPaste={(e) => {
        const f = Array.from(e.clipboardData.files);
        if (f.length) {
          e.preventDefault();
          void sendAll(f);
        }
      }}
    >
      <div className="flex flex-wrap items-center gap-2">
        <label className={`btn cursor-pointer text-sm ${busy ? "pointer-events-none opacity-60" : ""}`}>
          Add backgrounds
          <input
            type="file"
            multiple
            accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp"
            className="sr-only"
            onChange={(e) => {
              void sendAll(Array.from(e.currentTarget.files ?? []));
              e.currentTarget.value = "";
            }}
          />
        </label>
        <button
          type="button"
          className="btn text-sm"
          disabled={busy}
          onClick={async () => {
            try {
              const files: File[] = [];
              for (const item of await navigator.clipboard.read()) {
                const type = item.types.find((t) => PICTURE_TYPES[t]);
                if (type) files.push(new File([await item.getType(type)], `pasted.${PICTURE_TYPES[type]}`, { type }));
              }
              if (files.length) void sendAll(files);
              else setMsg("No picture on the clipboard: copy one first.");
            } catch {
              setMsg("Press Ctrl+V now to paste.");
            }
          }}
        >
          Paste
        </button>
      </div>
      {msg && <p className="text-xs text-muted">{msg}</p>}
    </div>
  );
}
