import Link from "next/link";
import { listStored } from "@/modules/academy/store";
import type { ProblemStatus } from "@/modules/academy/schema";
import { SubmitForm } from "./SubmitForm";

export const metadata = { title: "Rahul Shah Academy" };

const STATUS: Record<ProblemStatus, { label: string; cls: string }> = {
  confirm: { label: "Check statement", cls: "bg-[#fef3c7] text-[#92400e]" },
  processing: { label: "Preparing", cls: "bg-[#e0e7ff] text-[#3730a3]" },
  review: { label: "Ready to review", cls: "bg-[#fef3c7] text-[#92400e]" },
  approved: { label: "Approved", cls: "bg-[#dcfce7] text-[#166534]" },
  failed: { label: "Failed", cls: "bg-[#fee2e2] text-[#991b1b]" },
};

export default function AcademyHome() {
  const items = listStored();
  return (
    <div className="grid gap-8">
      <section>
        <h1 className="text-2xl font-semibold text-[#0f2142]">Prepare a solution</h1>
        <p className="mt-1 text-sm text-[#5a6478]">Type a problem or upload a screenshot. The steps are prepared for you to review, then they open in the Solution Player.</p>
        <div className="mt-5">
          <SubmitForm />
        </div>
      </section>

      <section>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-lg font-semibold text-[#0f2142]">Problems</h2>
          <Link href="/academy/solution-player" className="text-sm font-medium text-[#0f2142] underline">
            Open the Solution Player →
          </Link>
        </div>
        {items.length === 0 ? (
          <p className="mt-3 text-sm text-[#5a6478]">No problems yet.</p>
        ) : (
          <ul className="mt-3 grid gap-2">
            {items.map((r) => {
              const st = STATUS[r.status];
              const title = r.draft?.title ?? (r.sourceText ? r.sourceText.slice(0, 80) : (r.source?.name ?? "Screenshot"));
              const href = r.status === "approved" ? `/academy/solution-player/${r.id}` : `/academy/problems/${r.id}`;
              return (
                <li key={r.id} className="flex flex-wrap items-center gap-3 rounded-lg border border-[#d3d9e4] bg-white px-4 py-3">
                  <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${st.cls}`}>{st.label}</span>
                  <span className="min-w-0 flex-1 truncate text-sm">{title}</span>
                  <span className="text-xs text-[#5a6478]">{r.subject}{r.type ? ` · ${r.type}` : ""}</span>
                  <Link href={href} className="text-sm font-medium text-[#0f2142] underline">
                    {r.status === "approved" ? "Play" : "Review"}
                  </Link>
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </div>
  );
}
