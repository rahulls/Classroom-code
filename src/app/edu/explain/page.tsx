import Link from "next/link";
import { ActionForm, FormMessage, SubmitButton } from "@/components/form";
import { Badge, Empty } from "@/components/ui";
import { decideExplainAction, importExplainCsvAction, writeExplainAction } from "@/modules/edu/actions";
import { EXPLAIN_STATUS, listTopics, recoverWriting, type ExplainStatus, type ExplainTopic } from "@/modules/edu/explain";
import { ActButton, AutoRefresh, CsvPicker } from "../parts";

export const metadata = { title: "Explanations" };
export const dynamic = "force-dynamic";

const TONE: Record<ExplainStatus, "neutral" | "ok" | "warn" | "bad" | "accent"> = {
  review: "warn",
  approved: "accent",
  rejected: "neutral",
  writing: "accent",
  written: "warn",
  text_ok: "ok",
  failed: "bad",
};

/** Explanation videos: the syllabus topics, Rahul's review, then Claude's explanation text. */
export default async function ExplainPage() {
  recoverWriting();
  const rows = listTopics();
  const writing = rows.some((t) => t.status === "writing");
  const count = (s: ExplainStatus) => rows.filter((t) => t.status === s).length;
  const chapters = [...new Map(rows.map((t) => [`${t.cls}|${t.subject}|${t.chapterNo}`, t])).values()];
  const approvedIds = rows.filter((t) => t.status === "approved" || t.status === "failed").map((t) => t.id);

  return (
    <div className="space-y-5">
      <AutoRefresh when={writing} every={6} />
      <div>
        <h1 className="text-2xl font-bold text-[#13306b] dark:text-white">Explanation videos</h1>
        <p className="mt-1 max-w-3xl text-sm text-muted">
          Whiteboard videos that explain one formula or idea of the syllabus, like the sound waves video. 1. Approve the topics you want. 2. Claude writes each
          approved topic&apos;s explanation: the question, then every step with what is written on the board, what the narrator says and what the diagram shows.
          3. Its video is then queued straight away and made on a schedule (one every 6 hours). Reading, editing or improving the text is optional: changes made before its video is started are used. 4. You review the finished video before it is uploaded.
        </p>
      </div>

      <div className="flex flex-wrap gap-2 text-sm">
        {(["review", "approved", "written", "text_ok", "rejected"] as ExplainStatus[]).map((s) => (
          <Badge key={s} tone={TONE[s]}>
            {EXPLAIN_STATUS[s]}: {count(s)}
          </Badge>
        ))}
        {count("writing") > 0 && <Badge tone="accent">Writing now: {count("writing")}</Badge>}
        {count("failed") > 0 && <Badge tone="bad">Failed: {count("failed")}</Badge>}
      </div>

      <section className="card space-y-3">
        <h2 className="font-semibold">Topics CSV</h2>
        <p className="text-sm text-muted">
          The suggested list for Class 11 Maths is in <code>src\Edu videos\csv\explanation-topics-class11-maths.csv</code>. You can tick topics here, or write
          yes / no in its <b>approve</b> column (in Excel) and upload it again: topics already here keep their progress.
        </p>
        <ActionForm action={importExplainCsvAction} className="space-y-2">
          <CsvPicker />
          <SubmitButton>Add topics</SubmitButton>
          <FormMessage />
        </ActionForm>
      </section>

      {approvedIds.length > 0 && (
        <section className="card flex flex-wrap items-center gap-3">
          <span className="text-sm">
            <b>{approvedIds.length}</b> approved topic{approvedIds.length === 1 ? "" : "s"} without an explanation yet.
          </span>
          <ActButton
            action={writeExplainAction}
            fields={{ ids: approvedIds }}
            variant="primary"
            confirm={`Let Claude write ${approvedIds.length} explanation${approvedIds.length === 1 ? "" : "s"}? One at a time, about a minute each (a few cents each on your Claude account).`}
          >
            ✍️ Write all approved
          </ActButton>
        </section>
      )}

      {rows.length === 0 ? (
        <Empty>No topics yet: add the CSV above.</Empty>
      ) : (
        chapters.map((c) => {
          const list = rows.filter((t) => t.cls === c.cls && t.subject === c.subject && t.chapterNo === c.chapterNo);
          const toDecide = list.filter((t) => ["review", "approved", "rejected"].includes(t.status)).map((t) => t.id);
          return (
            <section key={`${c.cls}${c.subject}${c.chapterNo}`} className="card space-y-2">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="font-semibold">
                  Class {c.cls} {c.subject} · Chapter {c.chapterNo}: {c.chapter}
                </h2>
                <span className="ml-auto flex flex-wrap gap-2">
                  {toDecide.length > 0 && (
                    <>
                      <ActButton action={decideExplainAction} fields={{ ids: toDecide, ok: "true" }}>
                        Approve the chapter
                      </ActButton>
                      <ActButton action={decideExplainAction} fields={{ ids: toDecide, ok: "false" }}>
                        Reject the chapter
                      </ActButton>
                    </>
                  )}
                </span>
              </div>
              <ul className="divide-y divide-line">
                {list.map((t) => (
                  <TopicRow key={t.id} t={t} />
                ))}
              </ul>
            </section>
          );
        })
      )}
    </div>
  );
}

function TopicRow({ t }: { t: ExplainTopic }) {
  const decidable = ["review", "approved", "rejected"].includes(t.status);
  return (
    <li className={`flex flex-wrap items-start gap-3 py-2.5 ${t.status === "rejected" ? "opacity-50" : ""}`}>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-medium">{t.topic}</span>
          <Badge tone={TONE[t.status]}>{EXPLAIN_STATUS[t.status]}</Badge>
          {t.priority === "high" && <Badge tone="accent">high priority</Badge>}
          {t.kind && <span className="text-xs text-muted">{t.kind}</span>}
        </div>
        {t.formula && <div className="mt-0.5 font-mono text-xs text-[#1e40af] dark:text-blue-300">{t.formula}</div>}
        <div className="mt-0.5 text-xs text-muted">
          {t.why}
          {t.idea && <> · Board: {t.idea}</>}
        </div>
        {t.note && <div className="mt-0.5 text-xs text-warn">{t.note}</div>}
        {t.error && <div className="mt-0.5 text-xs text-bad">{t.error}</div>}
      </div>
      <div className="flex flex-wrap items-start gap-2">
        {decidable && t.status !== "approved" && (
          <ActButton action={decideExplainAction} fields={{ ids: [t.id], ok: "true" }}>
            Approve
          </ActButton>
        )}
        {decidable && t.status !== "rejected" && (
          <ActButton action={decideExplainAction} fields={{ ids: [t.id], ok: "false" }}>
            Reject
          </ActButton>
        )}
        {(t.status === "approved" || t.status === "failed") && (
          <ActButton action={writeExplainAction} fields={{ ids: [t.id] }} variant="primary" confirm="Let Claude write this explanation (about a minute)?">
            Write explanation
          </ActButton>
        )}
        {(t.status === "written" || t.status === "text_ok") && (
          <Link href={`/edu/explain/${t.id}`} className="btn btn-primary text-sm">
            {t.status === "written" ? "Review explanation" : "Open"}
          </Link>
        )}
      </div>
    </li>
  );
}
