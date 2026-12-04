"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { retryAction } from "@/modules/academy/actions";

export function RetryButton({ id }: { id: string }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  return (
    <div className="flex flex-wrap items-center gap-3">
      <button
        type="button"
        disabled={busy}
        onClick={async () => {
          setBusy(true);
          setErr(null);
          const r = await retryAction(id);
          setBusy(false);
          if (r.error) setErr(r.error);
          router.refresh();
        }}
        className="rounded-lg bg-[#0f2142] px-4 py-2 font-medium text-white disabled:opacity-60"
      >
        {busy ? "Preparing steps… this can take a minute" : "Try again"}
      </button>
      {err && <span role="alert" className="text-sm text-[#b42318]">{err}</span>}
    </div>
  );
}
