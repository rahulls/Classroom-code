"use client";

import { useState } from "react";
import type { CommonsPhoto } from "@/modules/media/wikimedia";

export type { CommonsPhoto };

/**
 * Step 1 wherever the app asks for a picture (Rahul, 8 Dec 2026): search Wikimedia Commons for a
 * free-licence photo and pick one. `onPick` saves it (with its credit line) and returns an error
 * message, or nothing when it worked. The search starts with `query` (the picture's title).
 */
export function WikimediaPicker({
  query,
  shape = "square",
  onPick,
  open: startOpen = false,
  label = "🔎 Search Wikimedia",
}: {
  query: string;
  shape?: "square" | "wide" | "tall";
  onPick: (p: CommonsPhoto) => Promise<string | void | null>;
  open?: boolean;
  label?: string;
}) {
  const [open, setOpen] = useState(startOpen);
  const [q, setQ] = useState(query);
  const [photos, setPhotos] = useState<CommonsPhoto[] | null>(null);
  const [busy, setBusy] = useState<"search" | string | null>(null);
  const [msg, setMsg] = useState("");

  const search = async (words = q) => {
    if (!words.trim()) return;
    setBusy("search");
    setMsg("");
    try {
      const r = await fetch(`/media/wikimedia?q=${encodeURIComponent(words.trim())}`);
      const j = (await r.json().catch(() => ({}))) as { photos?: CommonsPhoto[]; used?: string; error?: string };
      if (!r.ok) throw new Error(j.error || "The search didn't work.");
      if (j.used && j.photos?.length) setQ(j.used); // plainer words found them (the title was too artistic)
      // the picture's shape first: square-ish for stickers, wide or tall for backgrounds
      const fit = (p: CommonsPhoto) => {
        const a = p.width / p.height;
        return shape === "wide" ? -Math.abs(a - 16 / 9) : shape === "tall" ? -Math.abs(a - 9 / 16) : -Math.abs(a - 1);
      };
      const list = (j.photos ?? []).map((p, i) => ({ p, i })).sort((a, b) => fit(b.p) - fit(a.p) || a.i - b.i).map((x) => x.p);
      setPhotos(list);
      if (!list.length) setMsg("No free-licence photos for that. Try other words (the thing itself, in English).");
    } catch (e) {
      setMsg(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const pick = async (p: CommonsPhoto) => {
    setBusy(p.url);
    setMsg("");
    try {
      const err = await onPick(p);
      if (err) setMsg(err);
      else {
        setOpen(false);
        setPhotos(null);
      }
    } catch (e) {
      setMsg(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const button = (
    <button
      type="button"
      className="btn w-full text-xs"
      onClick={() => {
        setOpen(true);
        if (!photos) void search(query);
      }}
    >
      {label}
    </button>
  );
  if (!open) return button;

  // A pop-up over the page: the slots it is used in are often narrow columns or table cells
  return (
    <>
      {button}
      <div
        className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/50 p-4"
        role="dialog"
        aria-modal="true"
        aria-label="Search Wikimedia Commons"
        onKeyDown={(e) => e.key === "Escape" && setOpen(false)}
        onClick={(e) => e.target === e.currentTarget && setOpen(false)}
      >
        <div className="card mt-8 w-full max-w-4xl space-y-2 text-xs">
          <div className="flex items-center gap-2">
            <b className="text-sm">Wikimedia Commons</b>
            <span className="text-muted">free-licence photos (CC0, public domain, CC BY, CC BY-SA); the credit line goes into the YouTube description by itself</span>
            <button type="button" className="btn ml-auto text-xs" onClick={() => setOpen(false)}>
              Close
            </button>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <input
              value={q}
              autoFocus
              onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  void search();
                }
              }}
              className="input min-w-0 flex-1 text-sm"
              aria-label="Search words"
              placeholder="What the picture shows, in English, e.g. blue whale"
            />
            <button type="button" className="btn btn-primary text-sm" disabled={busy !== null} onClick={() => void search()}>
              {busy === "search" ? "Searching…" : "Search"}
            </button>
          </div>
          {msg && <p className="text-sm text-bad">{msg}</p>}
          {busy === "search" && !photos && <p className="text-muted">Searching Wikimedia Commons…</p>}
          {photos && photos.length > 0 && (
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
              {photos.map((p) => (
                <figure key={p.url} className="overflow-hidden rounded border border-line">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={p.preview} alt={p.title} loading="lazy" className="aspect-square w-full bg-line/30 object-cover" />
                  <figcaption className="space-y-1 p-1.5">
                    <div className="line-clamp-2 font-medium leading-tight" title={p.title}>
                      {p.title}
                    </div>
                    <div className="text-[10px] text-muted">
                      {p.license} · {p.width}×{p.height}{" "}
                      <a href={p.page} target="_blank" rel="noreferrer" className="text-accent hover:underline">
                        page
                      </a>
                    </div>
                    <button type="button" className="btn btn-primary w-full px-1 py-0.5 text-[11px]" disabled={busy !== null} onClick={() => void pick(p)}>
                      {busy === p.url ? "Saving…" : "Use this"}
                    </button>
                  </figcaption>
                </figure>
              ))}
            </div>
          )}
        </div>
      </div>
    </>
  );
}

/** The error text of a server action's result, or nothing when it worked. */
export const actionError = (r: { ok: boolean; error?: string; fieldErrors?: Record<string, string> } | undefined) =>
  !r ? "No answer. Try again." : r.ok ? null : (r.fieldErrors && Object.values(r.fieldErrors)[0]) || r.error || "Something went wrong.";

/** FormData for a "use this Commons photo" server action. */
export function photoFields(p: CommonsPhoto, extra: Record<string, string>) {
  const fd = new FormData();
  for (const [k, v] of Object.entries(extra)) fd.set(k, v);
  fd.set("url", p.url);
  fd.set("title", p.title);
  fd.set("artist", p.artist);
  fd.set("license", p.license);
  return fd;
}
