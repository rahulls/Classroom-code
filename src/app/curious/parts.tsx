"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { ActionForm, FormMessage, SubmitButton } from "@/components/form";
import { actionError, photoFields, WikimediaPicker } from "@/components/wikimedia-picker";
import type { ActionState } from "@/core/action";
import { commonsPictureAction } from "@/modules/curious/actions";
import { CATEGORIES, DEFAULT_CATEGORY, emptyFact, explainWords, FORMATS, LIMITS, PLAYS, teaseOf, type Draft, type Fact, type Format, type Play } from "@/modules/curious/facts-csv";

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
export function FactsEditor({ id, draft, action, canApprove, maxFacts, hooked }: { id: string; draft: Draft; action: Action; canApprove: boolean; maxFacts: number; hooked: boolean }) {
  const [rows, setRows] = useState<Row[]>(() => draft.facts.map((f, i) => ({ ...f, key: i, from: i + 1 })));
  const [play, setPlay] = useState<Play>(draft.play);
  const factfake = play === "factfake";
  // "Just facts": no question is asked (the field stays, hidden, in case the play is changed back)
  const straight = play === "facts";
  // A Short with 1 or 2 facts explains each in detail (about a minute), its detail shown step by step
  const explain = draft.format === "short" && rows.length > 0 && rows.length <= 2;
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
      <div className={`card space-y-3 ${hooked ? "" : "opacity-80"}`}>
        <h3 className="font-semibold">The hook (first seconds{hooked ? "" : ": hooked style only"})</h3>
        <p className="text-xs text-muted">On the very first frame: big text about the last (most surprising) fact, the line under it, and what is said over it.</p>
        <div className="grid gap-3 sm:grid-cols-[1fr_1.4fr]">
          <label className="block">
            <span className="label">Hook text</span>
            <input name="hookText" defaultValue={draft.hookText} maxLength={LIMITS.hookText} placeholder="Your body GLOWS?!" className="input font-semibold" />
          </label>
          <label className="block">
            <span className="label">Line under it</span>
            <input name="hookSub" defaultValue={draft.hookSub} maxLength={LIMITS.hookSub} placeholder="3 body facts that sound fake" className="input" />
          </label>
        </div>
        <label className="block">
          <span className="label">Said over it (about 4 seconds)</span>
          <input name="hookVoice" defaultValue={draft.hookVoice} maxLength={LIMITS.hookVoice} placeholder="Wait… your body glows in the dark?! Here are 3 body facts that sound fake." className="input" />
        </label>
        <div className="grid gap-3 sm:grid-cols-[1fr_1.4fr]">
          <label className="block">
            <span className="label">Play</span>
            <select name="play" value={play} onChange={(e) => setPlay(e.target.value as Play)} className="input">
              {(Object.keys(PLAYS) as Play[]).map((p) => (
                <option key={p} value={p}>
                  {PLAYS[p]}
                </option>
              ))}
            </select>
          </label>
          <label className="block">
            <span className="label">Ending question (a true fact of medium difficulty)</span>
            <input name="endQuestion" defaultValue={draft.endQuestion} maxLength={LIMITS.endQuestion} placeholder="The Sun is a star" className="input" />
            <span className="mt-1 block text-xs text-muted">The ending asks: &ldquo;True or false? … Tell me in the comments!&rdquo;</span>
          </label>
        </div>
      </div>

      <div className="card space-y-3">
        <h3 className="font-semibold">On screen</h3>
        <div className="grid gap-3 sm:grid-cols-3">
          <label className="block">
            <span className="label">Badge on every fact</span>
            <input name="badge" defaultValue={draft.badge} maxLength={22} className="input uppercase" />
          </label>
          <label className="block">
            <span className="label">Intro title line 1{hooked ? " (classic style)" : ""}</span>
            <input name="titleLine1" defaultValue={draft.titleLine1} maxLength={18} className="input" />
          </label>
          <label className="block">
            <span className="label">Intro title line 2{hooked ? " (classic style)" : ""}</span>
            <input name="titleLine2" defaultValue={draft.titleLine2} maxLength={18} className="input" />
          </label>
        </div>
        <div className="grid gap-2 sm:grid-cols-[1fr_2fr]">
          <label className="block">
            <span className="label">Background picture title</span>
            <input name="bgTitle" defaultValue={draft.bgTitle} maxLength={80} className="input" />
          </label>
          <label className="block">
            <span className="label">Background picture prompt (behind the hook and the ending)</span>
            <textarea name="bgPrompt" defaultValue={draft.bgPrompt} maxLength={900} rows={2} className="input text-sm" />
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
            <div className={`grid gap-2 ${factfake ? "sm:grid-cols-[1fr_9rem]" : ""} ${straight ? "hidden" : ""}`}>
              <label className="block">
                <span className="label flex justify-between">
                  <span>{factfake ? "Claim (FACT or FAKE?)" : `Question${hooked ? " (asked first, then a second to guess)" : " (hooked style)"}`}</span>
                  {counter(r.question, 70)}
                </span>
                <input
                  name="question[]"
                  value={r.question}
                  onChange={(e) => set(r.key, "question", e.target.value)}
                  maxLength={LIMITS.question}
                  placeholder={factfake ? "Goldfish only remember things for 3 seconds" : "Does your body glow in the dark?"}
                  className="input"
                />
              </label>
              <label className={factfake ? "block" : "hidden"}>
                <span className="label">The truth</span>
                <select name="verdict[]" value={r.verdict} onChange={(e) => set(r.key, "verdict", e.target.value)} className="input">
                  <option value="">—</option>
                  <option value="fact">FACT (true)</option>
                  <option value="fake">FAKE (false)</option>
                </select>
              </label>
            </div>
            <label className="block">
              <span className="label flex justify-between">
                <span>
                  Headline ({straight ? "the fact" : "the answer"}, shown big)<span className="text-bad"> *</span>
                </span>
                {counter(r.headline, 80)}
              </span>
              <input name="headline[]" value={r.headline} onChange={(e) => set(r.key, "headline", e.target.value)} maxLength={90} required className="input font-semibold" />
            </label>
            <label className="block">
              <span className="label flex justify-between">
                <span>Detail{explain ? " (2 to 4 short sentences, shown one after another)" : ""}</span>
                {counter(r.detail, explain ? 360 : 220)}
              </span>
              <textarea name="detail[]" value={r.detail} onChange={(e) => set(r.key, "detail", e.target.value)} maxLength={LIMITS.detail} rows={explain ? 3 : 2} className="input" />
            </label>
            <label className="block">
              <span className="label flex justify-between">
                <span>{straight ? "Spoken" : "Spoken answer"} (empty: headline + detail are read)</span>
                {explain ? <span className="text-[11px] text-muted">{r.narration.split(/\s+/).filter(Boolean).length} words, aim for {explainWords(rows.length, play)}</span> : counter(r.narration, 400)}
              </span>
              <textarea name="narration[]" value={r.narration} onChange={(e) => set(r.key, "narration", e.target.value)} maxLength={LIMITS.narration} rows={explain ? 5 : 2} className="input" />
            </label>
            <div className="grid gap-2 sm:grid-cols-2">
              <label className="block">
                <span className="label">Teaser before the next fact</span>
                <input
                  name="tease[]"
                  value={r.tease}
                  onChange={(e) => set(r.key, "tease", e.target.value)}
                  maxLength={LIMITS.tease}
                  disabled={i === rows.length - 1}
                  placeholder={i === rows.length - 1 ? "(last fact: none)" : teaseOf({ tease: "" }, i, rows.length)}
                  className="input text-sm"
                />
                {i === rows.length - 1 && <input type="hidden" name="tease[]" value="" />}
              </label>
              <label className="block">
                <span className="label">Ask for comments after it (optional)</span>
                <input name="comment[]" value={r.comment} onChange={(e) => set(r.key, "comment", e.target.value)} maxLength={LIMITS.comment} placeholder="Did you know this? Comment YES or NO!" className="input text-sm" />
              </label>
            </div>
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
            <details className="text-sm" open={!!(r.image2Title || r.image2Prompt)}>
              <summary className="cursor-pointer text-muted">Second picture (optional: two stickers on screen)</summary>
              <div className="mt-1 grid gap-2 sm:grid-cols-[1fr_2fr]">
                <input name="image2Title[]" value={r.image2Title} onChange={(e) => set(r.key, "image2Title", e.target.value)} maxLength={80} placeholder="Title" className="input" />
                <textarea name="image2Prompt[]" value={r.image2Prompt} onChange={(e) => set(r.key, "image2Prompt", e.target.value)} maxLength={900} rows={2} placeholder="Prompt" className="input text-sm" />
              </div>
            </details>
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
              setRows((rs) => [...rs, { ...emptyFact(), key: nextKey, from: 0 }]);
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

/** The category list (Science first): what Claude is asked to write about. */
export function CategorySelect({ name = "category" }: { name?: string }) {
  return (
    <select name={name} defaultValue={DEFAULT_CATEGORY} className="input">
      {CATEGORIES.map((c) => (
        <option key={c} value={c}>
          {c}
        </option>
      ))}
    </select>
  );
}

/**
 * Format, number of facts and category for a new video: the number follows the format
 * (a Short takes 1 to 3 facts, a long video 4 to 25).
 */
export function NewVideoFields() {
  const [format, setFormat] = useState<Format>("short");
  const [count, setCount] = useState(String(FORMATS.short.defaultCount));
  const f = FORMATS[format];
  return (
    <>
      <div className="grid gap-3 sm:grid-cols-[1.4fr_1fr]">
        <label className="block">
          <span className="label">
            Format<span className="text-bad"> *</span>
          </span>
          <select
            name="format"
            value={format}
            onChange={(e) => {
              const next = e.target.value as Format;
              setFormat(next);
              setCount(String(FORMATS[next].defaultCount));
            }}
            className="input"
          >
            <option value="short">{FORMATS.short.label}</option>
            <option value="long">{FORMATS.long.label}</option>
          </select>
        </label>
        <label className="block">
          <span className="label">
            Number of facts<span className="text-bad"> *</span>
          </span>
          <input name="count" type="number" min={f.min} max={f.max} value={count} onChange={(e) => setCount(e.target.value)} required className="input" />
        </label>
      </div>
      {format === "short" && Number(count) <= 2 ? <p className="text-xs text-muted">With 1 or 2 facts, each fact is explained in detail, step by step, so the Short still lasts about a minute.</p> : null}
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="block">
          <span className="label">
            Category<span className="text-bad"> *</span>
          </span>
          <CategorySelect />
        </label>
        <label className="block">
          <span className="label">
            Play<span className="text-bad"> *</span>
          </span>
          <select name="play" defaultValue="mix" className="input">
            <option value="mix">Mix: about 1 in 3 videos is Fact or Fake</option>
            <option value="qa">{PLAYS.qa}</option>
            <option value="factfake">{PLAYS.factfake}</option>
            <option value="facts">{PLAYS.facts}</option>
          </select>
        </label>
      </div>
    </>
  );
}

/** Step 1 of a picture slot: a free-licence photo from Wikimedia Commons (Rahul, 8 Dec 2026). */
export function CommonsSlot({ id, n, query, shape = "square" }: { id: string; n: string; query: string; shape?: "square" | "wide" | "tall" }) {
  const router = useRouter();
  return (
    <WikimediaPicker
      query={query}
      shape={shape}
      label="🔎 Wikimedia"
      onPick={async (p) => {
        const err = actionError(await commonsPictureAction(undefined as unknown as ActionState, photoFields(p, { id, n })));
        if (!err) router.refresh();
        return err;
      }}
    />
  );
}
