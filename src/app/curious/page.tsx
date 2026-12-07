import Link from "next/link";
import { ActionForm, FormMessage, SubmitButton } from "@/components/form";
import { Badge, Empty, PageHeader } from "@/components/ui";
import { claudeKeyStatus } from "@/modules/chaos/generate";
import { youtubeConnection } from "@/modules/chaos/youtube";
import { newVideoAction, uploadCsvAction } from "@/modules/curious/actions";
import { checkMaking, getProgress } from "@/modules/curious/making";
import { checkUpload, getUpload } from "@/modules/curious/publish";
import { getDraft, listEvents, listItems, logoFile, STATUS_LABEL, type Item } from "@/modules/curious/store";
import { AutoRefresh, CategorySelect, NewVideoFields } from "./parts";
import { TONE } from "./tone";

export const metadata = { title: "Videos" };
export const dynamic = "force-dynamic";


function nextStep(r: Item) {
  if (r.status === "writing") return "Claude is writing the facts (about a minute)";
  if (r.status === "facts") return "Read and approve the facts";
  if (r.status === "pictures") {
    const n = getDraft(r.id)?.facts.length ?? r.count;
    return `Make ${n} picture${n > 1 ? "s" : ""} and upload them, then make the video`;
  }
  if (r.status === "making") {
    const p = getProgress(r.id);
    return p ? `${Math.round(p.percent)}% · ${p.message}` : "Starting…";
  }
  if (r.status === "review") return "Watch the video and upload it";
  if (r.status === "uploading") {
    const u = getUpload(r.id);
    return u?.total ? `${Math.round((100 * u.sent) / u.total)}% uploaded` : "Starting…";
  }
  if (r.status === "uploaded") return r.youtube?.publishAt ? `Goes public ${new Date(r.youtube.publishAt).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", dateStyle: "medium", timeStyle: "short" })}` : `On YouTube (${r.youtube?.privacy ?? "private"})`;
  if (r.status === "failed") return r.error ?? "Failed";
  return r.rejectReason ?? "";
}

export default async function CuriousHome() {
  checkMaking();
  const all = listItems().sort((a, b) => b.number - a.number);
  for (const r of all) if (r.status === "uploading") checkUpload(r.id);
  const items = listItems().sort((a, b) => b.number - a.number);
  const active = items.filter((r) => r.status !== "rejected");
  const rejected = items.filter((r) => r.status === "rejected");
  const running = items.some((r) => ["writing", "making", "uploading"].includes(r.status));
  const yt = youtubeConnection("curious");
  const key = claudeKeyStatus();
  const logo = logoFile();
  const events = listEvents(8);

  return (
    <>
      <AutoRefresh when={running} />
      <PageHeader title="Curious facts videos" subtitle="Amazing facts (science, or any category; not syllabus): Shorts with 1 to 3 facts, long videos with 4 to 25. You approve the facts, make the pictures, then approve the video." />

      {(!yt.connected || !key.ok || !logo) && (
        <div className="card mb-5 space-y-1 border-warn/40 text-sm">
          {!yt.connected && (
            <p>
              ⚠ YouTube isn&apos;t connected yet: videos can still be written and made.{" "}
              <Link className="text-accent underline" href="/curious/settings">
                Connect the channel
              </Link>
            </p>
          )}
          {!key.ok && <p>⚠ No Claude API key: add it on Chaos Creators (Make facts with Claude), or upload a CSV instead.</p>}
          {!logo && (
            <p>
              ⚠ No channel logo:{" "}
              <Link className="text-accent underline" href="/curious/settings">
                add it in Settings
              </Link>{" "}
              before making a video.
            </p>
          )}
        </div>
      )}

      <div className="mb-6 grid gap-4 md:grid-cols-2">
        <section className="card space-y-3">
          <h2 className="font-semibold">New video with Claude</h2>
          <ActionForm action={newVideoAction} className="space-y-3" confirm="Ask Claude to write the facts now?">
            <NewVideoFields />
            <label className="block">
              <span className="label">Topic</span>
              <input name="topic" maxLength={200} placeholder="e.g. black holes, the Mughals, animals with superpowers (empty: Claude picks)" className="input" />
            </label>
            <label className="block">
              <span className="label">Background picture</span>
              <input type="file" name="background" accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp" className="input text-sm" />
              <span className="mt-1 block text-xs text-muted">Behind the hook and the ending of this video (portrait for a Short, landscape for a long video, no text). You can also add or change it later, in step 2.</span>
            </label>
            <SubmitButton>✨ Write the facts</SubmitButton>
            <FormMessage />
          </ActionForm>
        </section>
        <section className="card space-y-3">
          <h2 className="font-semibold">New video from a CSV</h2>
          <ActionForm action={uploadCsvAction} className="space-y-3">
            <label className="block">
              <span className="label">
                CSV file<span className="text-bad"> *</span>
              </span>
              <input type="file" name="file" accept=".csv,text/csv" className="input" />
            </label>
            <label className="block">
              <span className="label">Kind (when the file doesn&apos;t say)</span>
              <select name="format" defaultValue="short" className="input">
                <option value="short">Short</option>
                <option value="long">Long video</option>
              </select>
            </label>
            <label className="block">
              <span className="label">Category</span>
              <CategorySelect />
            </label>
            <div className="flex flex-wrap items-center gap-3">
              <SubmitButton>Upload CSV</SubmitButton>
              <a className="text-sm text-accent underline" href="/curious/sample">
                Sample CSV
              </a>
            </div>
            <FormMessage />
          </ActionForm>
        </section>
      </div>

      <h2 className="mb-2 font-semibold">Videos</h2>
      {active.length ? (
        <div className="card overflow-x-auto p-0">
          <table className="w-full text-sm">
            <thead className="border-b border-line text-left text-xs text-muted">
              <tr>
                <th className="px-3 py-2">#</th>
                <th className="px-3 py-2">Video</th>
                <th className="px-3 py-2">Status</th>
                <th className="px-3 py-2">Next</th>
              </tr>
            </thead>
            <tbody>
              {active.map((r) => (
                <tr key={r.id} className="border-b border-line last:border-0">
                  <td className="px-3 py-2 text-muted">{r.number}</td>
                  <td className="px-3 py-2">
                    <Link href={`/curious/v/${r.id}`} className="font-medium text-accent hover:underline">
                      {r.title || (r.topic ? `About ${r.topic}` : "New video")}
                    </Link>
                    <div className="text-xs text-muted">
                      {r.format === "short" ? "Short" : "Long"} · {r.count} {(r.category ?? "Science").toLowerCase()} fact{r.count > 1 ? "s" : ""}
                      {r.fromCsv ? ` · from ${r.fromCsv}` : ""}
                    </div>
                  </td>
                  <td className="px-3 py-2">
                    <Badge tone={TONE[r.status]}>{STATUS_LABEL[r.status]}</Badge>
                  </td>
                  <td className="px-3 py-2 text-xs">
                    {r.status === "uploaded" && r.youtube ? (
                      <a className="text-accent underline" href={`https://studio.youtube.com/video/${r.youtube.videoId}/edit`} target="_blank" rel="noreferrer">
                        {nextStep(r)}
                      </a>
                    ) : (
                      <span className={r.status === "failed" ? "text-bad" : ""}>{nextStep(r)}</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty>No videos yet. Start one above.</Empty>
      )}

      {rejected.length > 0 && (
        <details className="mt-4 text-sm">
          <summary className="cursor-pointer text-muted">Rejected ({rejected.length})</summary>
          <ul className="mt-2 space-y-1">
            {rejected.map((r) => (
              <li key={r.id}>
                <Link href={`/curious/v/${r.id}`} className="text-accent hover:underline">
                  #{r.number} {r.title || r.topic || "video"}
                </Link>
                {r.rejectReason ? <span className="text-muted"> · {r.rejectReason}</span> : null}
              </li>
            ))}
          </ul>
        </details>
      )}

      {events.length > 0 && (
        <details className="mt-6 text-sm">
          <summary className="cursor-pointer text-muted">Recent activity</summary>
          <ul className="mt-2 space-y-1">
            {events.map((e, i) => (
              <li key={i} className={e.kind === "error" ? "text-bad" : e.kind === "alert" ? "text-warn" : ""}>
                <span className="text-xs text-muted">{new Date(e.at).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", dateStyle: "short", timeStyle: "short" })}</span> {e.text}
              </li>
            ))}
          </ul>
        </details>
      )}
    </>
  );
}
