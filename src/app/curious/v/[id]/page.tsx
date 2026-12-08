import fs from "node:fs";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ActionForm, FormMessage, SubmitButton } from "@/components/form";
import { Badge } from "@/components/ui";
import { canvaConnection } from "@/modules/chaos/canva";
import { canvaToday } from "@/modules/chaos/usage";
import { youtubeConnection } from "@/modules/chaos/youtube";
import {
  backToFactsAction,
  makeVideoAction,
  redesignThumbAction,
  rejectAction,
  deleteAction,
  makePicturesAction,
  noPictureAction,
  removePictureAction,
  replaceCsvAction,
  replaceFactAction,
  rewriteAction,
  saveFactsAction,
  saveYoutubeAction,
  stopMakingAction,
  uploadAction,
  uploadPictureAction,
} from "@/modules/curious/actions";
import { checkDraft, estimateSeconds, FORMATS, type Draft } from "@/modules/curious/facts-csv";
import { checkMaking, getProgress, missingPictures, renderDir, videoFile } from "@/modules/curious/making";
import { checkUpload, getUpload, istLabel, nextDailySlot, publishMeta } from "@/modules/curious/publish";
import { PIC_SOURCE_LABEL, pictureJob, slotName } from "@/modules/curious/pictures";
import { getDraft, getItem, getSettings, noPicture, ownThumbFile, picture2File, pictureCredit, pictureFile, STATUS_LABEL, videoBgFile, type Item } from "@/modules/curious/store";
import { voiceLabel } from "@/modules/curious/voices";
import { ActButton, AutoRefresh, CommonsSlot, CopyButton, FactsEditor, PictureUpload } from "../../parts";
import { TONE } from "../../tone";

export const dynamic = "force-dynamic";
export const metadata = { title: "Video" };

const mtime = (f: string | null) => {
  try {
    return f ? Math.round(fs.statSync(f).mtimeMs) : 0;
  } catch {
    return 0;
  }
};
const secs = (s: number) => (s >= 60 ? `${Math.floor(s / 60)} min ${Math.round(s % 60)} s` : `${Math.round(s)} s`);

function Steps({ r }: { r: Item }) {
  const order = ["facts", "pictures", "making", "review", "uploaded"];
  const at = r.status === "writing" ? 0 : r.status === "uploading" ? 4 : r.status === "failed" ? order.indexOf(r.failedAt === "writing" ? "facts" : r.failedAt === "uploading" ? "review" : r.failedAt === "making" ? "making" : "facts") : order.indexOf(r.status);
  const names = ["1 Facts", "2 Pictures", "3 Video", "4 Watch & approve", "5 On YouTube"];
  return (
    <ol className="mb-5 flex flex-wrap gap-1 text-xs">
      {names.map((n, i) => (
        <li key={n} className={`rounded-full px-3 py-1 ${i < at ? "bg-ok/15 text-ok" : i === at ? "bg-[#0f2142] font-semibold text-[#e3b341]" : "bg-line/40 text-muted"}`}>
          {i < at ? "✓ " : ""}
          {n}
        </li>
      ))}
    </ol>
  );
}

const draftKey = (d: Draft) => {
  let h = 0;
  for (const c of JSON.stringify(d)) h = (Math.imul(h, 31) + c.charCodeAt(0)) | 0;
  return String(h);
};

type CanvaState = { connected: boolean; left: number };
const leftText = (n: number) => (Number.isFinite(n) ? `${n} left today` : "no daily limit");

/**
 * One picture slot's choices, in Rahul's order (8 Dec 2026): 1. Wikimedia (search it yourself, or
 * let Claude pick), 2. upload / paste, 3. Canva, then (for a fact) 4. no picture. The Canva and
 * Claude buttons hide while pictures are being made.
 */
function SlotChoices({ id, slot, query, shape = "square", canva, claude = true, busy, has }: { id: string; slot: string; query: string; shape?: "square" | "wide" | "tall"; canva: CanvaState | null; claude?: boolean; busy: boolean; has: boolean }) {
  return (
    <>
      <CommonsSlot id={id} n={slot} query={query} shape={shape} />
      {claude && !busy && (
        <ActButton action={makePicturesAction} fields={{ id, slots: slot, source: "claude" }} className="w-full" confirm="Let Claude search Wikimedia Commons and pick a free-licence photo for this picture?">
          Claude picks one
        </ActButton>
      )}
      <PictureUpload action={uploadPictureAction} id={id} n={slot} has={has} />
      {canva?.connected && !busy && (
        <ActButton
          action={makePicturesAction}
          fields={{ id, slots: slot, source: "canva" }}
          className="w-full"
          confirm={`Make this picture with Canva from its prompt? It uses 1 Canva AI action (${leftText(canva.left)}).`}
        >
          Canva
        </ActButton>
      )}
    </>
  );
}

export default async function CuriousVideoPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  checkMaking();
  checkUpload(id);
  const r = getItem(id);
  if (!r) notFound();
  const d = getDraft(id);
  const s = getSettings();
  const file = (f: string, extra = "") => `/curious/v/${id}/file?f=${f}${extra}`;
  const running = ["writing", "making", "uploading"].includes(r.status);
  const issues = d ? checkDraft(d) : [];
  const missing = d ? missingPictures(id, d) : [];
  const factsLocked = r.status !== "facts" && !(r.status === "failed" && r.failedAt === "writing");
  const picturesOpen = !!r.factsApprovedAt && ["pictures", "review", "failed"].includes(r.status);
  const hasVideo = fs.existsSync(videoFile(id));
  const engineThumb = `${renderDir(id)}/thumbnail.jpg`;
  const ownThumb = ownThumbFile(id);
  const upload = getUpload(id);
  const meta = publishMeta(id);
  const yt = youtubeConnection("curious");
  const hooked = s.style === "hooked";
  const videoBg = videoBgFile(id);
  const canva: CanvaState = { connected: canvaConnection().connected, left: canvaToday().left };
  const picJob = pictureJob(id);
  const picsBusy = !!picJob && !picJob.finishedAt;
  // A finished job's result stays on the page for a few hours
  const picJobShown = picJob && (picsBusy || Date.now() - Date.parse(picJob.finishedAt!) < 6 * 3600_000) ? picJob : null;
  const allPrompts = d
    ? [
        ...d.facts.flatMap((f, i) => [`Fact ${i + 1}: ${f.imageTitle}\n${f.imagePrompt}`, ...(f.image2Prompt ? [`Fact ${i + 1}, second picture: ${f.image2Title}\n${f.image2Prompt}`] : [])]),
        ...(d.bgPrompt ? [`Background: ${d.bgTitle}\n${d.bgPrompt}`] : []),
        ...(d.thumbPrompt ? [`Thumbnail: ${d.thumbTitle}\n${d.thumbPrompt}`] : []),
      ].join("\n\n")
    : "";

  return (
    <>
      <AutoRefresh when={running || picsBusy} every={r.status === "writing" ? 4 : picsBusy && !running ? 10 : 5} />
      <div className="mb-2 text-sm">
        <Link href="/curious" className="text-accent hover:underline">
          ← All videos
        </Link>
      </div>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <h1 className="text-xl font-semibold">
          #{r.number} {d?.youtubeTitle || r.title || (r.topic ? `About ${r.topic}` : "New video")}
        </h1>
        <Badge tone={TONE[r.status]}>{STATUS_LABEL[r.status]}</Badge>
      </div>
      <p className="mb-3 text-sm text-muted">
        {FORMATS[r.format].label} · {d?.facts.length ?? r.count} {(r.category ?? "Science").toLowerCase()} fact{(d?.facts.length ?? r.count) > 1 ? "s" : ""}
        {d ? ` · about ${secs(estimateSeconds(d, s.style))}` : ""} · {hooked ? (d?.play === "factfake" ? "hooked style, Fact or Fake" : d?.play === "facts" ? "hooked style, just facts" : "hooked style") : "classic style"} · voice {voiceLabel(r.voice)}
        {hooked && r.voice2 ? ` asks, ${voiceLabel(r.voice2)} answers` : ""}
        {r.topic ? ` · topic: ${r.topic}` : ""}
        {r.fromCsv ? ` · from ${r.fromCsv}` : ""}
      </p>
      <Steps r={r} />

      {r.status === "writing" && (
        <div className="card mb-5 text-sm">
          <span className="spinner mr-2" aria-hidden /> Claude is writing the facts, the picture prompts and the YouTube lines. This takes about a minute; the page updates by itself.
        </div>
      )}

      {r.status === "failed" && (
        <div className="card mb-5 space-y-3 border-bad/40">
          <p className="text-sm text-bad">{r.error ?? "Something failed."}</p>
          {r.failedAt === "writing" && <ActButton action={rewriteAction} fields={{ id }} variant="primary">Try again</ActButton>}
          {r.failedAt === "making" && <ActButton action={makeVideoAction} fields={{ id, anyway: "on" }} variant="primary">Make the video again</ActButton>}
          {r.failedAt === "making" && fs.existsSync(`${renderDir(id)}/engine.log`) && <p className="text-xs text-muted">Details: {renderDir(id)}\engine.log</p>}
        </div>
      )}

      {r.status === "rejected" && (
        <div className="card mb-5 space-y-2 text-sm">
          <p>Rejected{r.rejectReason ? `: ${r.rejectReason}` : "."}</p>
          <ActButton action={deleteAction} fields={{ id }} variant="danger" confirm="Delete this video and its pictures for good?">
            Delete it
          </ActButton>
        </div>
      )}

      {/* ---------------------------------- 1. facts ---------------------------------- */}
      {d && r.status !== "rejected" && (
        <section className="mb-8">
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-semibold">1. Facts</h2>
            {r.factsApprovedAt && <Badge tone="ok">✓ approved</Badge>}
            <span className="ml-auto flex flex-wrap gap-2 text-sm">
              <a className="btn" href={file("csv", "&download=1")}>
                ⬇ Download CSV
              </a>
            </span>
          </div>
          {!factsLocked ? (
            <>
              <p className="mb-3 text-sm text-muted">
                Check every fact is true (use the source), and that it sounds amazing. Change any text below, or ask Claude for changes. Approve when it&apos;s right: then you get the picture prompts.
              </p>
              {issues.length > 0 && (
                <ul className="card mb-3 space-y-1 text-sm">
                  {issues.map((x, i) => (
                    <li key={i} className={x.level === "error" ? "text-bad" : "text-warn"}>
                      {x.level === "error" ? "✗" : "⚠"} {x.message}
                    </li>
                  ))}
                </ul>
              )}
              <div className="mb-4 grid gap-3 md:grid-cols-3">
                <ActionForm action={rewriteAction} className="card space-y-2">
                  <input type="hidden" name="id" value={id} />
                  <span className="label">Ask Claude to change the facts</span>
                  <textarea name="note" rows={2} maxLength={1500} className="input text-sm" placeholder="e.g. make fact 2 more surprising, more about animals" />
                  <SubmitButton variant="default">Rewrite with Claude</SubmitButton>
                  <FormMessage />
                </ActionForm>
                <ActionForm action={replaceFactAction} className="card space-y-2">
                  <input type="hidden" name="id" value={id} />
                  <span className="label">A different fact from Claude</span>
                  <div className="flex gap-2">
                    <select name="n" className="input w-28">
                      {d.facts.map((_, i) => (
                        <option key={i} value={i + 1}>
                          Fact {i + 1}
                        </option>
                      ))}
                    </select>
                    <input name="note" maxLength={500} className="input text-sm" placeholder="why (optional)" />
                  </div>
                  <SubmitButton variant="default">Replace it</SubmitButton>
                  <FormMessage />
                </ActionForm>
                <ActionForm action={replaceCsvAction} className="card space-y-2">
                  <input type="hidden" name="id" value={id} />
                  <span className="label">Edited the CSV? Upload it</span>
                  <input type="file" name="file" accept=".csv,text/csv" className="input text-sm" />
                  <SubmitButton variant="default">Replace from CSV</SubmitButton>
                  <FormMessage />
                </ActionForm>
              </div>
              <FactsEditor key={draftKey(d)} id={id} draft={d} action={saveFactsAction} canApprove={r.status === "facts"} maxFacts={FORMATS[r.format].max} hooked={hooked} />
            </>
          ) : (
            <details className="card">
              <summary className="cursor-pointer text-sm">
                {d.facts.length} fact{d.facts.length > 1 ? "s" : ""}: {d.facts.map((f) => f.headline).join(" · ")}
              </summary>
              <div className="mt-4 space-y-3">
                {["pictures", "review", "failed"].includes(r.status) && (
                  <ActButton action={backToFactsAction} fields={{ id }} confirm="Go back to the facts? You approve them again afterwards; pictures are kept.">
                    Change the facts
                  </ActButton>
                )}
                <ol className="list-decimal space-y-2 pl-5 text-sm">
                  {d.facts.map((f, i) => (
                    <li key={i}>
                      <b>{f.headline}</b> {f.detail}
                      {f.source && <div className="text-xs text-muted">Source: {f.source}</div>}
                    </li>
                  ))}
                </ol>
              </div>
            </details>
          )}
        </section>
      )}

      {/* ---------------------------------- 2. pictures ---------------------------------- */}
      {d && picturesOpen && (
        <section className="mb-8">
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-semibold">2. Pictures</h2>
            <Badge tone={missing.length ? "warn" : "ok"}>
              {d.facts.length - missing.length}/{d.facts.length} ready
            </Badge>
            <span className="ml-auto flex flex-wrap items-start gap-2">
              {missing.length > 0 && !picsBusy && (
                <ActButton
                  action={makePicturesAction}
                  fields={{ id, slots: "missing", source: "claude" }}
                  confirm={`Let Claude search Wikimedia Commons and pick free-licence photos for the ${missing.length} missing picture${missing.length > 1 ? "s" : ""}?`}
                >
                  Missing ones: Wikimedia (Claude picks)
                </ActButton>
              )}
              {missing.length > 0 && !picsBusy && canva.connected && (
                <ActButton
                  action={makePicturesAction}
                  fields={{ id, slots: "missing", source: "canva" }}
                  confirm={`Make the ${missing.length} missing picture${missing.length > 1 ? "s" : ""} with Canva? ${missing.length} Canva AI action${missing.length > 1 ? "s" : ""} (${leftText(canva.left)}). Canva allows about one every 5 minutes, so this takes about ${missing.length * 5} minutes.`}
                >
                  Missing ones with Canva
                </ActButton>
              )}
              <CopyButton text={allPrompts} label="Copy all prompts" />
            </span>
          </div>
          <p className="mb-3 text-sm text-muted">
            For each picture, in this order: <b>1. Wikimedia</b>: search Wikimedia Commons and pick a free-licence photo yourself, or let Claude pick one (credits go into the YouTube description by
            themselves). <b>2. Upload</b> one you made from its prompt (square, at least 1024 × 1024, no text; JPG, PNG or WebP, or copy it and press Paste). <b>3. Canva</b> draws it from the prompt
            {canva.connected ? ` (1 Canva AI action each, ${leftText(canva.left)})` : " (connect Canva in Chaos Creators first)"}. <b>4. No picture</b>: the fact shows a &quot;?&quot; badge instead. Each
            picture is shown with the fact and, blurred, behind it. A second picture (optional) appears as a second sticker next to the first.
          </p>
          {picJobShown && (
            <div className={`card mb-3 text-sm ${picJobShown.failed.length && !picsBusy ? "border-warn" : ""}`}>
              {picsBusy ? (
                <>
                  <b>Making pictures with {PIC_SOURCE_LABEL[picJobShown.source]}:</b> {picJobShown.done.length} of {picJobShown.slots.length} done
                  {picJobShown.current ? `, now ${slotName(picJobShown.current)}` : ""}
                  {picJobShown.note ? `. ${picJobShown.note}.` : "."} This page updates by itself.
                </>
              ) : (
                <>
                  <b>{PIC_SOURCE_LABEL[picJobShown.source]}:</b> {picJobShown.done.length} of {picJobShown.slots.length} picture{picJobShown.slots.length > 1 ? "s" : ""} made.
                </>
              )}
              {picJobShown.failed.length > 0 && (
                <ul className="mt-1 list-disc pl-5 text-xs text-warn">
                  {picJobShown.failed.map((f) => (
                    <li key={f.slot}>
                      {slotName(f.slot)}: {f.error}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
          <div className="grid gap-3 md:grid-cols-2">
            {d.facts.map((f, i) => {
              const pic = pictureFile(id, i + 1);
              const none = !pic && noPicture(id, i + 1);
              return (
                <div key={i} className="card flex gap-3">
                  <div className="w-32 shrink-0 space-y-2">
                    {pic ? (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img src={file("pic", `&n=${i + 1}&t=${mtime(pic)}`)} alt={f.imageTitle} className="aspect-square w-32 rounded-lg object-cover" />
                    ) : (
                      <div className={`flex aspect-square w-32 items-center justify-center rounded-lg border border-dashed p-2 text-center text-xs ${none ? "border-line text-muted" : "border-warn text-warn"}`}>
                        {none ? "No picture (on purpose): “?” badge" : "No picture yet"}
                      </div>
                    )}
                    <SlotChoices id={id} slot={String(i + 1)} query={f.imageTitle || f.headline} canva={canva} busy={picsBusy} has={!!pic} />
                    {pic ? (
                      <ActButton action={removePictureAction} fields={{ id, n: String(i + 1) }} className="w-full" confirm="Remove this picture?">
                        Remove
                      </ActButton>
                    ) : (
                      <ActButton action={noPictureAction} fields={{ id, n: String(i + 1), on: none ? "false" : "true" }} className="w-full">
                        {none ? "Needs a picture" : "No picture"}
                      </ActButton>
                    )}
                    {pic && pictureCredit(id, i + 1) && <p className="text-[11px] leading-tight text-muted">{pictureCredit(id, i + 1)}</p>}
                  </div>
                  <div className="min-w-0 flex-1 space-y-1 text-sm">
                    <div className="text-xs font-bold text-[#0f2142] dark:text-[#e3b341]">FACT {i + 1}</div>
                    <div className="font-medium">{f.headline}</div>
                    <div className="pt-1 text-xs text-muted">Picture title</div>
                    <div className="flex items-start gap-2">
                      <span className="flex-1 font-semibold">{f.imageTitle || "—"}</span>
                      {f.imageTitle && <CopyButton text={f.imageTitle} />}
                    </div>
                    <div className="pt-1 text-xs text-muted">Prompt</div>
                    <p className="whitespace-pre-wrap rounded bg-line/30 p-2 text-xs">{f.imagePrompt || "No prompt: write one in the facts."}</p>
                    {f.imagePrompt && <CopyButton text={f.imagePrompt} label="Copy prompt" />}
                    {(() => {
                      const pic2 = picture2File(id, i + 1);
                      return (
                        <details className="mt-2 rounded border border-dashed border-line p-2" open={!!(f.image2Prompt || pic2)}>
                          <summary className="cursor-pointer text-xs text-muted">Second picture (optional: shown as a second sticker){pic2 ? " ✓" : ""}</summary>
                          <div className="mt-2 flex gap-3">
                            <div className="w-24 shrink-0 space-y-2">
                              {pic2 ? (
                                // eslint-disable-next-line @next/next/no-img-element
                                <img src={file("pic", `&n=${i + 1}b&t=${mtime(pic2)}`)} alt={f.image2Title || "Second picture"} className="aspect-square w-24 rounded-lg object-cover" />
                              ) : (
                                <div className="flex aspect-square w-24 items-center justify-center rounded-lg border border-dashed border-line text-xs text-muted">None</div>
                              )}
                              <SlotChoices
                                id={id}
                                slot={`${i + 1}b`}
                                query={f.image2Title || f.imageTitle || f.headline}
                                canva={f.image2Prompt || f.image2Title ? canva : null}
                                claude={!!(f.image2Prompt || f.image2Title)}
                                busy={picsBusy}
                                has={!!pic2}
                              />
                              {pic2 && pictureCredit(id, `${i + 1}b`) && <p className="text-[11px] leading-tight text-muted">{pictureCredit(id, `${i + 1}b`)}</p>}
                              {pic2 && (
                                <ActButton action={removePictureAction} fields={{ id, n: `${i + 1}b` }} className="w-full">
                                  Remove
                                </ActButton>
                              )}
                            </div>
                            <div className="min-w-0 flex-1 space-y-1">
                              {f.image2Prompt ? (
                                <>
                                  <div className="font-semibold">{f.image2Title || "—"}</div>
                                  <p className="whitespace-pre-wrap rounded bg-line/30 p-2 text-xs">{f.image2Prompt}</p>
                                  <CopyButton text={f.image2Prompt} label="Copy prompt" />
                                </>
                              ) : (
                                <p className="text-xs text-muted">Claude didn&apos;t suggest one for this fact. Any picture that fits works.</p>
                              )}
                            </div>
                          </div>
                        </details>
                      );
                    })()}
                  </div>
                </div>
              );
            })}
            <div className="card flex gap-3 border-dashed">
              <div className="w-32 shrink-0 space-y-2">
                {videoBg ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={file("bg", `&t=${mtime(videoBg)}`)} alt="Background" className="w-32 rounded-lg object-cover" />
                ) : (
                  <div className="flex aspect-square w-32 items-center justify-center rounded-lg border border-dashed border-line p-2 text-center text-xs text-muted">No background (Settings&apos; look is used)</div>
                )}
                <SlotChoices
                  id={id}
                  slot="bg"
                  query={d.bgTitle || d.facts[0]?.imageTitle || ""}
                  shape={r.format === "short" ? "tall" : "wide"}
                  canva={d.bgPrompt ? canva : null}
                  claude={false}
                  busy={picsBusy}
                  has={!!videoBg}
                />
                {videoBg && (
                  <ActButton action={removePictureAction} fields={{ id, n: "bg" }} className="w-full">
                    Remove
                  </ActButton>
                )}
              </div>
              <div className="min-w-0 flex-1 space-y-1 text-sm">
                <div className="text-xs font-bold text-[#0f2142] dark:text-[#e3b341]">BACKGROUND (optional, behind the hook and the ending)</div>
                <p className="text-xs text-muted">{r.format === "short" ? "Portrait, 1080 × 1920" : "Landscape, 1920 × 1080"}, no text. Each fact still shows its own picture, blurred, behind it.</p>
                <div className="flex items-start gap-2">
                  <span className="flex-1 font-semibold">{d.bgTitle || "—"}</span>
                  {d.bgTitle && <CopyButton text={d.bgTitle} />}
                </div>
                <p className="whitespace-pre-wrap rounded bg-line/30 p-2 text-xs">{d.bgPrompt || "No prompt."}</p>
                {d.bgPrompt && <CopyButton text={d.bgPrompt} label="Copy prompt" />}
              </div>
            </div>
            <div className="card flex gap-3 border-dashed">
              <div className="w-32 shrink-0 space-y-2">
                {ownThumb ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={file("ownthumb", `&t=${mtime(ownThumb)}`)} alt="Thumbnail" className="w-32 rounded-lg object-cover" />
                ) : (
                  <div className="flex aspect-square w-32 items-center justify-center rounded-lg border border-dashed border-line p-2 text-center text-xs text-muted">No own thumbnail (the video maker designs one)</div>
                )}
                <PictureUpload action={uploadPictureAction} id={id} n="thumb" has={!!ownThumb} />
                {ownThumb && (
                  <ActButton action={removePictureAction} fields={{ id, n: "thumb" }} className="w-full">
                    Remove
                  </ActButton>
                )}
              </div>
              <div className="min-w-0 flex-1 space-y-1 text-sm">
                <div className="text-xs font-bold text-[#0f2142] dark:text-[#e3b341]">THUMBNAIL (optional, finished picture with text)</div>
                <div className="flex items-start gap-2">
                  <span className="flex-1 font-semibold">{d.thumbTitle || "—"}</span>
                  {d.thumbTitle && <CopyButton text={d.thumbTitle} />}
                </div>
                <p className="whitespace-pre-wrap rounded bg-line/30 p-2 text-xs">{d.thumbPrompt || "No prompt."}</p>
                {d.thumbPrompt && <CopyButton text={d.thumbPrompt} label="Copy prompt" />}
              </div>
            </div>
          </div>
          {r.status === "pictures" && (
            <div className="mt-4 flex flex-wrap items-start gap-3">
              <ActButton action={makeVideoAction} fields={{ id }} variant="primary">
                🎬 Make the video
              </ActButton>
              {missing.length > 0 && (
                <ActButton action={makeVideoAction} fields={{ id, anyway: "on" }} confirm={`Fact ${missing.join(", ")} will show a "?" badge instead of a picture. Make it anyway?`}>
                  Make it without them
                </ActButton>
              )}
            </div>
          )}
        </section>
      )}

      {/* ---------------------------------- 3. making ---------------------------------- */}
      {r.status === "making" && (
        <section className="card mb-8 space-y-3">
          <h2 className="text-lg font-semibold">3. Making the video</h2>
          {(() => {
            const p = getProgress(id);
            const pct = Math.round(p?.percent ?? 0);
            return (
              <>
                <div className="h-3 overflow-hidden rounded-full bg-line/50">
                  <div className="h-full bg-[#e3b341] transition-all" style={{ width: `${pct}%` }} />
                </div>
                <p className="text-sm text-muted">
                  {pct}% · {p?.message ?? "Starting…"}
                  {p?.elapsed ? ` · ${secs(p.elapsed)}` : ""}
                </p>
              </>
            );
          })()}
          <ActButton action={stopMakingAction} fields={{ id }} confirm="Stop making this video?">
            Stop
          </ActButton>
        </section>
      )}

      {/* ---------------------------------- 4. review ---------------------------------- */}
      {hasVideo && d && ["review", "failed", "uploading", "uploaded"].includes(r.status) && (
        <section className="mb-8">
          <h2 className="mb-3 text-lg font-semibold">{r.status === "uploaded" ? "The video" : "4. Watch and approve"}</h2>
          <div className={`grid gap-5 ${r.format === "short" ? "md:grid-cols-[340px_1fr]" : "lg:grid-cols-[1.4fr_1fr]"}`}>
            <div className="space-y-2">
              <video controls preload="metadata" src={file("video", `&t=${mtime(videoFile(id))}`)} className={`w-full rounded-lg bg-black ${r.format === "short" ? "aspect-[9/16]" : "aspect-video"}`} />
              <div className="flex flex-wrap gap-2 text-sm">
                <a className="btn" href={file("video", "&download=1")}>
                  ⬇ Download video
                </a>
                {r.status === "review" && (
                  <ActButton action={makeVideoAction} fields={{ id, anyway: "on" }} confirm="Make the video again (e.g. after changing pictures or facts)?">
                    Make it again
                  </ActButton>
                )}
              </div>
            </div>
            <div className="space-y-4">
              <div className="card space-y-2">
                <div className="flex items-center gap-2">
                  <h3 className="font-semibold">Thumbnail</h3>
                  <span className="text-xs text-muted">{ownThumb ? "your own (from step 2)" : "designed by the video maker"}</span>
                </div>
                {(ownThumb || fs.existsSync(engineThumb)) && (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={file("thumb", `&t=${mtime(ownThumb ?? engineThumb)}`)} alt="Thumbnail" className={`rounded-lg ${r.format === "short" ? "max-h-72" : "w-full"}`} />
                )}
                {!ownThumb && r.status === "review" && (
                  <ActButton action={redesignThumbAction} fields={{ id }}>
                    New design
                  </ActButton>
                )}
              </div>
              {r.status !== "uploaded" && r.status !== "uploading" && (
                <ActionForm action={saveYoutubeAction} className="card space-y-2">
                  <input type="hidden" name="id" value={id} />
                  <h3 className="font-semibold">YouTube</h3>
                  <label className="block">
                    <span className="label">
                      Title<span className="text-bad"> *</span>
                    </span>
                    <input name="youtubeTitle" defaultValue={d.youtubeTitle} maxLength={100} className="input" />
                  </label>
                  <label className="block">
                    <span className="label">Description</span>
                    <textarea name="youtubeDescription" defaultValue={d.youtubeDescription} rows={6} maxLength={5000} className="input text-sm" />
                  </label>
                  <label className="block">
                    <span className="label">Tags</span>
                    <input name="youtubeTags" defaultValue={d.youtubeTags.join(", ")} className="input text-sm" />
                  </label>
                  <SubmitButton variant="default">Save</SubmitButton>
                  <FormMessage />
                  {meta && meta.title !== d.youtubeTitle && <p className="text-xs text-muted">Uploaded as: {meta.title}</p>}
                </ActionForm>
              )}
              {(r.status === "review" || (r.status === "failed" && r.failedAt === "uploading")) && (
                <ActionForm action={uploadAction} className="card space-y-2 border-ok/40">
                  <input type="hidden" name="id" value={id} />
                  <h3 className="font-semibold">Approve and upload</h3>
                  {!yt.connected ? (
                    <p className="text-sm text-warn">
                      Connect the channel first:{" "}
                      <Link className="text-accent underline" href="/curious/settings">
                        Settings
                      </Link>
                    </p>
                  ) : (
                    <p className="text-sm text-muted">To {yt.channelTitle}</p>
                  )}
                  <label className="block">
                    <span className="label">Visibility</span>
                    <select name="privacy" defaultValue={s.privacy} className="input">
                      <option value="daily">Next daily slot: public {istLabel(nextDailySlot(id))}</option>
                      <option value="private">Private (you publish it in YouTube Studio)</option>
                      <option value="unlisted">Unlisted</option>
                      <option value="public">Public now</option>
                      <option value="scheduled">Scheduled (public at the time below)</option>
                    </select>
                  </label>
                  <label className="block">
                    <span className="label">Publish time, India time (only for Scheduled)</span>
                    <input type="datetime-local" name="publishAt" className="input" />
                  </label>
                  <SubmitButton>✓ Approve and upload</SubmitButton>
                  <FormMessage />
                </ActionForm>
              )}
              {r.status === "uploading" && (
                <div className="card text-sm">
                  <span className="spinner mr-2" aria-hidden />
                  Uploading… {upload?.total ? `${Math.round((100 * upload.sent) / upload.total)}%` : ""}
                </div>
              )}
              {r.status === "uploaded" && r.youtube && (
                <div className="card space-y-2 text-sm">
                  <p className="text-ok">
                    ✓ On {r.youtube.channelTitle ?? "YouTube"} ({r.youtube.publishAt ? `scheduled: public ${new Date(r.youtube.publishAt).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", dateStyle: "medium", timeStyle: "short" })}` : r.youtube.privacy})
                  </p>
                  {r.youtube.thumbnail === "failed" && <p className="text-warn">The thumbnail wasn&apos;t accepted: {r.youtube.thumbnailError}</p>}
                  <div className="flex flex-wrap gap-2">
                    <a className="btn" href={`https://studio.youtube.com/video/${r.youtube.videoId}/edit`} target="_blank" rel="noreferrer">
                      YouTube Studio
                    </a>
                    <a className="btn" href={`https://youtu.be/${r.youtube.videoId}`} target="_blank" rel="noreferrer">
                      Watch
                    </a>
                  </div>
                </div>
              )}
            </div>
          </div>
        </section>
      )}

      {!["rejected", "uploaded", "uploading"].includes(r.status) && (
        <details className="mt-6 text-sm">
          <summary className="cursor-pointer text-muted">Reject this video</summary>
          <ActionForm action={rejectAction} className="mt-2 flex max-w-xl flex-wrap items-start gap-2">
            <input type="hidden" name="id" value={id} />
            <input name="reason" maxLength={500} placeholder="Why (optional)" className="input flex-1" />
            <SubmitButton variant="danger">Reject</SubmitButton>
            <FormMessage />
          </ActionForm>
        </details>
      )}
    </>
  );
}
