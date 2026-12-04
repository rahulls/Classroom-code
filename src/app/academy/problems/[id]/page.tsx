import { notFound } from "next/navigation";
import { readStored, validId } from "@/modules/academy/store";
import { cleanDraft } from "@/modules/academy/schema";
import { ConfirmForm } from "./ConfirmForm";
import { ReviewForm } from "./ReviewForm";
import { RetryButton } from "./RetryButton";

export const metadata = { title: "Review problem" };

export default async function ReviewPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!validId(id)) notFound();
  const rec = readStored(id);
  if (!rec) notFound();

  if (rec.status === "processing") {
    return <p className="text-sm text-[#5a6478]">The steps are still being prepared. Refresh in a minute.</p>;
  }
  if (rec.status === "confirm") {
    return (
      <section className="grid gap-4">
        <h1 className="text-xl font-semibold text-[#0f2142]">Check the problem statement</h1>
        <ConfirmForm id={id} statement={rec.sourceText} subject={rec.subject} type={rec.type} hasImage={!!rec.source} />
      </section>
    );
  }
  if (!rec.draft) {
    return (
      <section className="grid max-w-xl gap-4">
        <h1 className="text-xl font-semibold text-[#0f2142]">The steps could not be prepared</h1>
        <p className="text-sm text-[#b42318]">{rec.error ?? "Unknown error."}</p>
        {rec.sourceText && <p className="whitespace-pre-wrap rounded-lg border border-[#d3d9e4] bg-white p-3 text-sm">{rec.sourceText}</p>}
        {rec.source && (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={`/academy/files/${id}`} alt="Uploaded problem screenshot" className="max-h-80 rounded border border-[#d3d9e4] object-contain" />
        )}
        <RetryButton id={id} />
      </section>
    );
  }

  return (
    <section className="grid gap-4">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-xl font-semibold text-[#0f2142]">Review: {rec.draft.title}</h1>
        <span className="text-sm text-[#5a6478]">
          {rec.status === "approved" ? "Approved" : "Not yet approved"} · {rec.draft.subject}
          {rec.draft.type ? ` · ${rec.draft.type}` : ""}
        </span>
      </div>
      <ReviewForm id={id} draft={cleanDraft(rec.draft)} sourceText={rec.sourceText} hasImage={!!rec.source} />
    </section>
  );
}
