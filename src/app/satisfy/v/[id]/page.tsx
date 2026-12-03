import fs from "node:fs";
import path from "node:path";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ActionForm, CheckboxField, FormMessage, SubmitButton, TextAreaField, TextField } from "@/components/form";
import { Badge } from "@/components/ui";
import {
  approvePromptAction,
  approveVideoAction,
  canvaThumbAction,
  changePromptAction,
  frameThumbAction,
  rejectAction,
  remakeAction,
  resendThumbAction,
  retryAction,
  saveMetaAction,
} from "@/modules/satisfy/actions";
import { PALETTES, planSeconds, sceneInfo } from "@/modules/satisfy/catalog";
import { frameFile, makeProgress, makeResult, previewDir, thumbFile, videoFile } from "@/modules/satisfy/making";
import { getDraft } from "@/modules/satisfy/planner";
import { getSatUpload } from "@/modules/satisfy/publish";
import { STATUS_LABEL, getItem, isId, isLive } from "@/modules/satisfy/store";
import { mmss, when } from "../../fmt";
import { ActButton, AutoRefresh } from "../../parts";

export const metadata = { title: "Video" };
export const dynamic = "force-dynamic";

function paramText(params: Record<string, unknown>) {
  const e = Object.entries(params);
  if (!e.length) return "default settings";
  return e.map(([k, v]) => `${k.replace(/_/g, " ")} ${Array.isArray(v) ? v.join("/") : typeof v === "number" ? Math.round(v * 10) / 10 : String(v)}`).join(" · ");
}

const sampleFile = (type: string) => {
  try {
    return path.join(previewDir(type), "sample.jpg");
  } catch {
    return "";
  }
};
const hasSample = (type: string) => !!sampleFile(type) && fs.existsSync(sampleFile(type));
const sampleVersion = (type: string) => Math.round(fs.statSync(sampleFile(type)).mtimeMs);

export default async function SatisfyItemPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!isId(id)) notFound();
  const r = getItem(id);
  if (!r) notFound();
  const d = getDraft(id);
  const result = makeResult(id);
  const progress = r.status === "making" ? makeProgress(id) : null;
  const upload = r.status === "uploading" ? getSatUpload(id) : null;
  const hasVideo = fs.existsSync(videoFile(id));
  const hasThumb = fs.existsSync(thumbFile(id));
  const frames = result ? result.scenes.map((_, i) => i + 1).filter((n) => fs.existsSync(frameFile(id, n))) : [];
  const metaEditable = ["prompt_review", "approved", "making", "review", "ready", "failed"].includes(r.status);
  const busy = ["planning", "making", "uploading"].includes(r.status);
  const v = fs.existsSync(thumbFile(id)) ? fs.statSync(thumbFile(id)).mtimeMs : 0;

  return (
    <>
      <AutoRefresh every={busy ? 8 : 60} when={busy} />
      <div className="mb-4 text-sm">
        <Link href="/satisfy" className="text-accent hover:underline">
          ← Dashboard
        </Link>
      </div>
      <div className="mb-5 flex flex-wrap items-start gap-3">
        <div className="min-w-0 flex-1">
          <h1 className="text-2xl font-bold">
            #{r.number} {d?.title ?? (r.status === "planning" ? "Being planned…" : "No plan yet")}
          </h1>
          <div className="mt-1 flex flex-wrap items-center gap-2 text-sm text-muted">
            <Badge tone={isLive(r) ? "ok" : r.status === "failed" ? "bad" : ["prompt_review", "review"].includes(r.status) ? "warn" : "accent"}>{isLive(r) ? "Live" : STATUS_LABEL[r.status]}</Badge>
            {d && <span>{mmss(planSeconds(d))} long · {d.scenes.length} scenes</span>}
            {r.publishAt && <span>· {isLive(r) ? "public since" : "goes public"} {when(r.publishAt)}</span>}
            {r.youtube?.videoId && (
              <a className="text-accent underline" href={`https://studio.youtube.com/video/${r.youtube.videoId}/edit`} target="_blank" rel="noreferrer">
                YouTube Studio
              </a>
            )}
          </div>
          {progress && (
            <div className="mt-2 max-w-xl">
              <div className="h-2 overflow-hidden rounded bg-black/10">
                <div className="h-2 bg-accent" style={{ width: `${Math.max(2, progress.percent)}%` }} />
              </div>
              <div className="mt-1 text-xs text-muted">{progress.message}</div>
            </div>
          )}
          {upload?.total ? <div className="mt-1 text-xs text-muted">{Math.round((100 * upload.sent) / upload.total)}% uploaded</div> : null}
          {r.status === "planning" && <div className="mt-1 text-xs text-muted">Claude is writing the prompt (about a minute)…</div>}
        </div>
      </div>

      {r.error && (
        <div className="card mb-4 border-bad/40 text-sm">
          <div className="font-medium text-bad">Something went wrong</div>
          <div className="mt-1 break-words">{r.error}</div>
          {r.status === "failed" && (
            <div className="mt-2 flex flex-wrap gap-2">
              <ActButton action={retryAction} fields={{ id }} variant="primary">
                Try again
              </ActButton>
            </div>
          )}
        </div>
      )}
      {(r.notices?.length ?? 0) > 0 && (
        <div className="card mb-4 border-warn/40 text-sm">
          <ul className="list-disc space-y-1 pl-5">
            {r.notices!.map((n, i) => (
              <li key={i}>{n}</li>
            ))}
          </ul>
        </div>
      )}

      {d && (
        <section className={`card mb-5 space-y-3 ${r.status === "prompt_review" ? "border-warn/50" : ""}`}>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="font-semibold">1. The prompt</h2>
            {r.promptApprovedAt ? <span className="text-xs text-ok">✓ approved {when(r.promptApprovedAt)}</span> : <span className="text-xs text-warn">waiting for you</span>}
          </div>
          <p className="whitespace-pre-line text-sm">{d.prompt}</p>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-xs text-muted">
                <tr>
                  <th className="py-1 pr-3">#</th>
                  <th className="py-1 pr-3">Looks like</th>
                  <th className="py-1 pr-3">Scene</th>
                  <th className="py-1 pr-3">Length</th>
                  <th className="py-1 pr-3">Colours</th>
                  <th className="py-1">Settings</th>
                </tr>
              </thead>
              <tbody>
                {d.scenes.map((s, i) => {
                  const pal = PALETTES.find((p) => p.name === s.palette);
                  return (
                    <tr key={i} className="border-t border-black/5 align-top">
                      <td className="py-1.5 pr-3 text-muted">{i + 1}</td>
                      <td className="py-1.5 pr-3">
                        {hasSample(s.type) ? (
                          <a href={`/satisfy/ideas/preview?type=${s.type}`} target="_blank" rel="noreferrer" title="Play the preview">
                            {/* eslint-disable-next-line @next/next/no-img-element */}
                            <img src={`/satisfy/ideas/preview?type=${s.type}&img=1&v=${sampleVersion(s.type)}`} alt={sceneInfo(s.type)?.title ?? s.type} className="h-[72px] w-32 rounded object-cover" loading="lazy" />
                          </a>
                        ) : (
                          <span className="text-xs text-muted">no preview yet</span>
                        )}
                      </td>
                      <td className="py-1.5 pr-3">
                        <div className="font-medium">{s.title}</div>
                        <div className="text-xs text-muted">{sceneInfo(s.type)?.title}</div>
                      </td>
                      <td className="py-1.5 pr-3">{mmss(s.seconds)}</td>
                      <td className="py-1.5 pr-3">
                        <div className="flex items-center gap-0.5 rounded p-1" style={{ background: pal?.bg }} title={`${pal?.label} · key of ${s.key}`}>
                          {pal?.colors.map((c) => <span key={c} className="inline-block h-3 w-3 rounded-full" style={{ background: c }} />)}
                        </div>
                        <div className="text-xs text-muted">
                          {pal?.label}, key {s.key}
                        </div>
                      </td>
                      <td className="py-1.5 text-xs text-muted">{paramText(s.params)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {r.status === "prompt_review" && (
            <div className="space-y-3 border-t border-black/5 pt-3">
              <div className="flex flex-wrap gap-2">
                <ActButton action={approvePromptAction} fields={{ id }} variant="primary">
                  ✓ Approve the prompt
                </ActButton>
              </div>
              <ActionForm action={changePromptAction} className="max-w-2xl space-y-2">
                <input type="hidden" name="id" value={id} />
                <TextAreaField name="note" label="Changes" rows={2} hint="e.g. “start with the colour battle”, “no pastel”, “more chaotic”, “a calmer title”." />
                <div className="flex items-center gap-2">
                  <SubmitButton>Rewrite the prompt</SubmitButton>
                  <FormMessage />
                </div>
              </ActionForm>
            </div>
          )}
          {r.status === "approved" && <p className="text-xs text-muted">It is made as soon as the engine is free (Chaos Creators and Edu videos go first).</p>}
        </section>
      )}

      {d && (
        <section className={`card mb-5 space-y-3 ${r.status === "review" && !r.metaApprovedAt ? "border-warn/50" : ""}`}>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="font-semibold">2. Title and description</h2>
            {r.metaApprovedAt ? <span className="text-xs text-ok">✓ approved {when(r.metaApprovedAt)}</span> : <span className="text-xs text-warn">needs your approval before the upload</span>}
          </div>
          {metaEditable ? (
            <ActionForm action={saveMetaAction} className="max-w-3xl space-y-3">
              <input type="hidden" name="id" value={id} />
              <TextField name="title" label="YouTube title" required maxLength={100} defaultValue={d.title} hint={`${d.title.length}/100 characters`} />
              <TextAreaField name="description" label="Description" required rows={8} defaultValue={d.description} hint="Chapters (one per scene) are added at the end by themselves." />
              <TextField name="tags" label="Tags" defaultValue={d.tags.join(", ")} hint="Separated by commas." />
              <CheckboxField name="approve" label="Approve the title, description and tags" defaultChecked />
              <div className="flex items-center gap-2">
                <SubmitButton variant={r.metaApprovedAt ? "default" : "primary"}>Save</SubmitButton>
                <FormMessage />
              </div>
            </ActionForm>
          ) : (
            <div className="space-y-2 text-sm">
              <div className="font-medium">{d.title}</div>
              <p className="whitespace-pre-line text-muted">{d.description}</p>
              <p className="text-xs text-muted">Tags: {d.tags.join(", ")}</p>
              {r.youtube && <p className="text-xs text-muted">Already on YouTube: change it in YouTube Studio.</p>}
            </div>
          )}
        </section>
      )}

      {(hasVideo || result || hasThumb) && (
        <section className={`card mb-5 space-y-3 ${r.status === "review" && r.needsVideoReview && !r.videoApprovedAt ? "border-warn/50" : ""}`}>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="font-semibold">3. The video</h2>
            {r.videoApprovedAt ? (
              <span className="text-xs text-ok">✓ watched and approved {when(r.videoApprovedAt)}</span>
            ) : r.needsVideoReview ? (
              <span className="text-xs text-warn">one of the first videos: watch it before it goes up</span>
            ) : r.madeAt ? (
              <span className="text-xs text-muted">made {when(r.madeAt)}</span>
            ) : null}
          </div>
          {hasVideo ? (
            // eslint-disable-next-line jsx-a11y/media-has-caption
            <video controls preload="metadata" className="w-full max-w-4xl rounded bg-black" src={`/satisfy/v/${id}/file?f=video`} poster={hasThumb ? `/satisfy/v/${id}/file?f=thumb&v=${v}` : undefined} />
          ) : r.videoDeletedAt ? (
            <p className="text-sm text-muted">The local copy was deleted {when(r.videoDeletedAt)} (it is on YouTube).</p>
          ) : null}
          {result && (
            <p className="text-xs text-muted">
              {mmss(result.duration)} · {result.fps} fps · {result.sounds.toLocaleString("en-IN")} sounds · rendered in {Math.round(result.render_seconds / 60)} min
            </p>
          )}
          <div className="flex flex-wrap gap-2">
            {r.status === "review" && r.needsVideoReview && !r.videoApprovedAt && (
              <ActButton action={approveVideoAction} fields={{ id }} variant="primary">
                ✓ Approve the video
              </ActButton>
            )}
            {["review", "ready", "failed"].includes(r.status) && r.failedAt !== "planning" && (
              <ActButton action={remakeAction} fields={{ id }} confirm="Make this video again? The current one is replaced.">
                ↻ Make it again
              </ActButton>
            )}
          </div>
          {frames.length > 0 && (
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {frames.map((n) => (
                // eslint-disable-next-line @next/next/no-img-element
                <img key={n} src={`/satisfy/v/${id}/file?f=frame&n=${n}`} alt={`Scene ${n}`} className="w-full rounded" loading="lazy" />
              ))}
            </div>
          )}
        </section>
      )}

      {hasThumb && (
        <section className="card mb-5 space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="font-semibold">Thumbnail</h2>
            <span className="text-xs text-muted">{r.thumbSource === "canva" ? "made by Canva" : "a frame of the video"}</span>
            {r.youtube?.thumbnail === "failed" && <span className="text-xs text-bad">YouTube refused it: {r.youtube.thumbnailError}</span>}
          </div>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={`/satisfy/v/${id}/file?f=thumb&v=${v}`} alt="Thumbnail" className="w-full max-w-md rounded" />
          <div className="flex flex-wrap gap-2">
            {["review", "ready", "failed"].includes(r.status) && (
              <>
                {r.thumbSource === "canva" && (
                  <ActButton action={frameThumbAction} fields={{ id }}>
                    Use a frame of the video
                  </ActButton>
                )}
                <ActButton action={canvaThumbAction} fields={{ id }} confirm="Ask Canva for a new thumbnail? It uses 1 Canva AI action (about ₹3).">
                  Ask Canva again
                </ActButton>
              </>
            )}
            {r.youtube?.videoId && r.youtube.thumbnail === "failed" && (
              <ActButton action={resendThumbAction} fields={{ id }}>
                Send the thumbnail again
              </ActButton>
            )}
          </div>
        </section>
      )}

      {["prompt_review", "approved", "review", "ready", "failed"].includes(r.status) && (
        <section className="card max-w-2xl">
          <h2 className="mb-2 font-semibold">Reject</h2>
          <ActionForm action={rejectAction} confirm="Reject this video? A new prompt is planned in its place." className="space-y-2">
            <input type="hidden" name="id" value={id} />
            <TextField name="reason" label="Reason" maxLength={500} hint="Claude reads it when planning the next videos." />
            <div className="flex items-center gap-2">
              <SubmitButton variant="danger">Reject</SubmitButton>
              <FormMessage />
            </div>
          </ActionForm>
        </section>
      )}
      {r.rejectReason && <p className="text-sm text-muted">Rejected: {r.rejectReason}</p>}
    </>
  );
}
