import Link from "next/link";
import { notFound } from "next/navigation";
import { ActionForm, FormMessage, SubmitButton } from "@/components/form";
import { Badge } from "@/components/ui";
import { approveExplainTextAction, decideExplainVideoAction, improveExplainAction, remakeExplainVideoAction, undoExplainAction, writeExplainAction } from "@/modules/edu/actions";
import { EXPLAIN_VIDEO_STAGE, readVideoState, type ExplainVideoState } from "@/modules/edu/explain-video";
import { EXPLAIN_STATUS, getExplanation, getTopic, hasUndo, recoverWriting } from "@/modules/edu/explain";
import { ActButton, AutoRefresh } from "../../parts";
import { ExplainEditor } from "./editor";

export const metadata = { title: "Explanation" };
export const dynamic = "force-dynamic";

const ist = (s?: string) => (s ? new Date(s).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", dateStyle: "medium", timeStyle: "short" }) : "");

/** One explanation: read it, edit it, ask Claude to improve it, approve it. */
export default async function ExplainTopicPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  recoverWriting();
  const t = getTopic(id);
  if (!t) notFound();
  const e = getExplanation(id);
  const video = readVideoState(id);
  const making = !!video && ["board", "checking", "rendering"].includes(video.stage);

  return (
    <div className="space-y-4">
      <AutoRefresh when={t.status === "writing" || making} every={making ? 20 : 6} />
      <Link href="/edu/explain" className="text-sm text-accent hover:underline">
        ← All explanation topics
      </Link>
      <div>
        <div className="text-xs text-muted">
          Class {t.cls} {t.subject} · Chapter {t.chapterNo}: {t.chapter}
        </div>
        <h1 className="text-2xl font-bold text-[#13306b] dark:text-white">{t.topic}</h1>
        {t.formula && <div className="mt-1 font-mono text-sm text-[#1e40af] dark:text-blue-300">{t.formula}</div>}
        <div className="mt-2 flex flex-wrap items-center gap-2 text-sm">
          <Badge tone={t.status === "text_ok" ? "ok" : t.status === "failed" ? "bad" : "warn"}>{EXPLAIN_STATUS[t.status]}</Badge>
          {e?.writtenAt && <span className="text-xs text-muted">written {ist(e.writtenAt)}</span>}
          {e?.editedAt && <span className="text-xs text-muted">· changed {ist(e.editedAt)}</span>}
        </div>
        {t.error && <p className="mt-1 text-sm text-bad">{t.error}</p>}
      </div>

      {video && <VideoSection id={t.id} v={video} />}

      {!e ? (
        <section className="card text-sm">
          {t.status === "writing" ? (
            "Claude is writing this explanation (about a minute). This page updates by itself."
          ) : t.status === "approved" || t.status === "failed" ? (
            <ActButton action={writeExplainAction} fields={{ ids: [t.id] }} variant="primary">
              ✍️ Write the explanation
            </ActButton>
          ) : (
            "Approve this topic first (on the list)."
          )}
        </section>
      ) : (
        <>
          <section className="card space-y-3">
            <h2 className="font-semibold">Ask Claude to improve it</h2>
            <p className="text-sm text-muted">
              Say what to change, e.g. &quot;make step 3 simpler&quot;, &quot;add a worked example with 3 elements&quot;, &quot;the diagram should use a tree, not a
              table&quot;. Claude rewrites the explanation and keeps everything else, including your own edits. Undo brings the previous version back.
            </p>
            <ActionForm action={improveExplainAction} className="space-y-2">
              <input type="hidden" name="id" value={t.id} />
              <textarea name="request" rows={3} className="input w-full text-sm" placeholder="What should Claude improve?" />
              <div className="flex flex-wrap items-center gap-2">
                <SubmitButton>✨ Improve (about a minute)</SubmitButton>
                <FormMessage />
              </div>
            </ActionForm>
            <div className="flex flex-wrap items-center gap-2">
              {hasUndo(t.id) && (
                <ActButton action={undoExplainAction} fields={{ id: t.id }} confirm="Bring the previous version back (the current one becomes the 'previous')?">
                  ↶ Undo the last change
                </ActButton>
              )}
              {t.status === "written" ? (
                <ActButton action={approveExplainTextAction} fields={{ id: t.id, ok: "true" }} variant="primary">
                  ✓ Approve the explanation
                </ActButton>
              ) : (
                <ActButton action={approveExplainTextAction} fields={{ id: t.id, ok: "false" }}>
                  Take the approval back
                </ActButton>
              )}
            </div>
            <p className="text-xs text-muted">
              Approving the text is optional: the video is queued as soon as the explanation is written. Changes made here before its video is started are used;
              after that, press “Make the video again”.
            </p>
            {e.improvedWith && <p className="text-xs text-muted">Last improvement asked: “{e.improvedWith}”</p>}
            {e.check.length > 0 && (
              <div className="rounded border border-warn/40 bg-warn/5 p-2 text-sm">
                <b>To double-check:</b>
                <ul className="list-disc pl-5">
                  {e.check.map((c) => (
                    <li key={c}>{c}</li>
                  ))}
                </ul>
              </div>
            )}
          </section>
          <ExplainEditor key={`${e.editedAt ?? e.writtenAt}`} id={t.id} initial={e} />
        </>
      )}
    </div>
  );
}

/** The explanation's video (explain-video.ts): where it is in the video queue, then Rahul's review. */
function VideoSection({ id, v }: { id: string; v: ExplainVideoState }) {
  const tone = v.stage === "done" ? (v.decision === "approved" ? "ok" : v.decision === "rejected" ? "neutral" : "warn") : v.stage === "failed" ? "bad" : "accent";
  return (
    <section className="card space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="font-semibold">Video</h2>
        <Badge tone={tone}>
          {v.stage === "done" && v.decision ? (v.decision === "approved" ? "Video approved: goes to YouTube (private) at a coming upload slot" : "Video rejected") : EXPLAIN_VIDEO_STAGE[v.stage]}
        </Badge>
        {v.stage === "queued" && (
          <Link href="/edu/schedule" className="text-xs text-accent hover:underline">
            queued {ist(v.queuedAt)}: made at the next video slot (Schedule)
          </Link>
        )}
        {v.seconds != null && <span className="text-xs text-muted">{Math.floor(v.seconds / 60)}:{String(Math.round(v.seconds % 60)).padStart(2, "0")} min</span>}
      </div>
      {v.stage === "board" || v.stage === "checking" || v.stage === "rendering" ? (
        <p className="text-sm text-muted">
          Claude draws the diagram from your explanation, the layout is checked (overlaps, margins{v.fixes ? `; fix ${v.fixes}` : ""}), then the video is made. This takes 15 to 40 minutes; this page updates by itself.
        </p>
      ) : null}
      {v.error && <pre className="max-h-48 overflow-auto whitespace-pre-wrap rounded bg-bad/5 p-2 text-xs text-bad">{v.error}</pre>}
      {v.stage === "done" && (
        <video controls preload="metadata" className="w-full max-w-4xl rounded-lg border border-line" src={`/edu/explain/${id}/video?v=${encodeURIComponent(v.updated)}`} />
      )}
      {v.problems && v.problems.length > 0 && v.stage === "done" && (
        <details className="text-xs text-warn">
          <summary>{v.problems.length} layout warning(s) left: check these parts of the diagram</summary>
          <ul className="list-disc pl-5">
            {v.problems.slice(0, 20).map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        </details>
      )}
      {v.notes && <p className="text-xs text-muted">Claude&apos;s note on the diagram: {v.notes}</p>}
      <div className="flex flex-wrap items-center gap-2">
        {v.stage === "done" && v.decision !== "approved" && (
          <ActButton action={decideExplainVideoAction} fields={{ id, ok: "true" }} variant="primary">
            ✓ Approve the video
          </ActButton>
        )}
        {v.stage === "done" && v.decision !== "rejected" && (
          <ActButton action={decideExplainVideoAction} fields={{ id, ok: "false" }}>
            Reject
          </ActButton>
        )}
        {(v.stage === "done" || v.stage === "failed") && (
          <ActButton action={remakeExplainVideoAction} fields={{ id }} confirm="Put it back in the video queue? Claude draws the diagram again from the explanation as it is now.">
            ↻ Make the video again
          </ActButton>
        )}
      </div>
    </section>
  );
}
