"use client";

import { useEffect, useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { decideEquationAction, deleteEquationAction, rerenderEquationAction } from "@/modules/edu/equation-actions";

/** Approve, reject, render again, delete. While the video is rendering the page refreshes itself. */
export function EquationActions({ id, working, hasVideo, decision }: { id: string; working: boolean; hasVideo: boolean; decision: string | null }) {
  const router = useRouter();
  const [pending, start] = useTransition();
  const [msg, setMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!working) return;
    const t = setInterval(() => router.refresh(), 8000);
    return () => clearInterval(t);
  }, [working, router]);

  const run = (fn: () => Promise<{ ok?: boolean; error?: string } | undefined>, done?: string) =>
    start(async () => {
      setMsg(null);
      const r = await fn();
      if (r?.error) setMsg(r.error);
      else if (done) setMsg(done);
      router.refresh();
    });

  const btn = "rounded-lg border border-[#b9cbe6] bg-white px-3 py-1.5 text-sm text-[#0b1026] disabled:opacity-60";
  return (
    <div className="flex flex-wrap items-center gap-2">
      {hasVideo && (
        <>
          <button type="button" disabled={pending} onClick={() => run(() => decideEquationAction(id, "approved"), "Approved.")} className={`${btn} border-[#15803d] text-[#15803d]`}>
            {decision === "approved" ? "Approved" : "Approve"}
          </button>
          <button type="button" disabled={pending} onClick={() => run(() => decideEquationAction(id, "rejected"), "Rejected.")} className={`${btn} border-[#b42318] text-[#b42318]`}>
            {decision === "rejected" ? "Rejected" : "Reject"}
          </button>
        </>
      )}
      <button type="button" disabled={pending || working} onClick={() => run(() => rerenderEquationAction(id), "Back in the queue.")} className={btn}>
        Queue again
      </button>
      <button
        type="button"
        disabled={pending || working}
        onClick={() => {
          if (confirm("Delete this equation and its video?")) run(() => deleteEquationAction(id));
        }}
        className={`${btn} text-[#b42318]`}
      >
        Delete
      </button>
      {msg && <span role="status" className="text-sm text-[#44556b]">{msg}</span>}
    </div>
  );
}
