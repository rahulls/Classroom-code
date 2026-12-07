import fs from "node:fs";
import path from "node:path";
import Link from "next/link";
import { ActionForm, FormMessage, SubmitButton } from "@/components/form";
import { PageHeader } from "@/components/ui";
import { YT_CATEGORIES } from "@/modules/chaos/csv";
import { youtubeConnection } from "@/modules/chaos/youtube";
import { disconnectYoutubeAction, removeBackgroundAction, saveLogoAction, saveSettingsAction, uploadBackgroundAction } from "@/modules/curious/actions";
import { ActButton, BackgroundUpload } from "../parts";
import { sampleVideo } from "@/modules/curious/making";
import { istLabel, nextDailySlot } from "@/modules/curious/publish";
import { channelName, CURIOUS_HOME, getSettings, listBackgrounds, logoFile, LOOKS } from "@/modules/curious/store";
import { INSTRUCTIONS_FILE } from "@/modules/curious/writer";
import { sampleName, VOICES } from "@/modules/curious/voices";

export const metadata = { title: "Settings" };
export const dynamic = "force-dynamic";

export default async function CuriousSettingsPage({ searchParams }: { searchParams: Promise<{ yt?: string; msg?: string }> }) {
  const q = await searchParams;
  const s = getSettings();
  const yt = youtubeConnection("curious");
  const edu = youtubeConnection("edu");
  const logo = logoFile();
  const sample = sampleVideo();
  const backgrounds = listBackgrounds();
  return (
    <>
      <PageHeader title="Settings" />
      {q.yt === "connected" && <p className="card mb-5 max-w-2xl border-ok/40 text-sm text-ok">Connected to {yt.channelTitle}. Approved videos are uploaded there.</p>}
      {q.yt === "error" && <p className="card mb-5 max-w-2xl border-bad/40 text-sm text-bad">{q.msg || "Couldn't connect."}</p>}
      {q.yt === "noclient" && <p className="card mb-5 max-w-2xl border-bad/40 text-sm text-bad">The Google OAuth client isn&apos;t set up yet. Add it on Chaos Creators → YouTube first.</p>}

      <section className={`card mb-5 max-w-2xl space-y-3 ${yt.connected ? "" : "border-warn/40"}`}>
        <h2 className="font-semibold">YouTube channel</h2>
        {yt.connected ? (
          <>
            <p className="text-sm">
              Uploading to <b>{yt.channelTitle}</b>
              {yt.channelId && (
                <>
                  {" "}
                  ·{" "}
                  <a className="text-accent underline" href={`https://studio.youtube.com/channel/${yt.channelId}`} target="_blank" rel="noreferrer">
                    YouTube Studio
                  </a>
                </>
              )}
            </p>
            <div className="flex flex-wrap items-center gap-2">
              <a className="btn" href="/chaos/youtube/connect?channel=curious&back=/curious/settings">
                Connect a different channel
              </a>
              <ActionForm action={disconnectYoutubeAction} confirm="Disconnect? Videos can still be made; they wait until you connect again.">
                <SubmitButton variant="danger">Disconnect</SubmitButton>
              </ActionForm>
            </div>
          </>
        ) : (
          <>
            <p className="text-sm text-muted">
              {yt.problem ?? "Not connected: videos can be written, made and approved, but not uploaded."} On Google&apos;s page choose the account or brand account that owns The Academy of Curious Minds
              {edu.channelTitle ? ` (Edu videos already uploads to ${edu.channelTitle}; connecting the same channel here is fine)` : ""}.
            </p>
            {yt.clientId && yt.hasSecret ? (
              <a className="btn-primary inline-block" href="/chaos/youtube/connect?channel=curious&back=/curious/settings">
                Connect YouTube
              </a>
            ) : (
              <p className="text-sm">
                First add the Google OAuth client on{" "}
                <Link className="text-accent underline" href="/chaos/youtube">
                  Chaos Creators → YouTube
                </Link>
                .
              </p>
            )}
          </>
        )}
      </section>

      <section className="card mb-5 max-w-2xl space-y-3">
        <h2 className="font-semibold">Sample video</h2>
        {sample ? (
          <>
            <div className="flex flex-wrap items-start gap-4">
              <video src="/curious/sample/video?f=video" controls preload="metadata" poster={sample.thumb ? "/curious/sample/video?f=thumb" : undefined} className="h-[420px] rounded-lg border border-line bg-black" />
              {sample.thumb && (
                // eslint-disable-next-line @next/next/no-img-element
                <img src="/curious/sample/video?f=thumb" alt="Sample thumbnail" className="h-[420px] rounded-lg border border-line object-contain" />
              )}
            </div>
            <p className="text-sm text-muted">
              {sample.label}.{" "}
              {sample.starter
                ? "A 3-fact Short made while testing. The pictures are stand-ins (yours replace them), the rest is exactly what you'll get: "
                : "Your newest video. "}
              the logo badge opens the intro, sits in the top corner of every fact with the topic badge, and closes the ending.
            </p>
          </>
        ) : (
          <p className="text-sm text-muted">No sample yet: it appears here once your first video is made.</p>
        )}
      </section>

      <section className="card mb-5 max-w-2xl space-y-3">
        <h2 className="font-semibold">Channel logo</h2>
        <div className="flex items-center gap-4">
          {logo ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src="/curious/logo" alt="Channel logo" className="h-20 w-20 rounded-full border border-line bg-white object-cover" />
          ) : (
            <div className="flex h-20 w-20 items-center justify-center rounded-full border border-dashed border-line text-xs text-muted">none</div>
          )}
          <p className="text-sm text-muted">
            {logo ? (logo.own ? "Your logo for Curious Facts." : "The Edu videos logo (same channel). Upload another to use a different one here.") : "No logo: add one before making a video."} It sits in the corner of every video, the intro and ending, and the thumbnail. A round logo works best.
          </p>
        </div>
        <ActionForm action={saveLogoAction} className="flex flex-wrap items-center gap-2">
          <input type="file" name="file" accept=".png,.jpg,.jpeg,.webp" className="input max-w-xs text-sm" />
          <SubmitButton variant="default">Upload logo</SubmitButton>
          <FormMessage />
        </ActionForm>
        {logo?.own && (
          <ActionForm action={saveLogoAction}>
            <input type="hidden" name="remove" value="1" />
            <SubmitButton variant="default">Use the Edu videos logo again</SubmitButton>
          </ActionForm>
        )}
      </section>

      <section className="card mb-5 max-w-2xl space-y-3">
        <h2 className="font-semibold">Intro and ending backgrounds</h2>
        <p className="text-sm text-muted">
          With the look &ldquo;A different one each video&rdquo;, every video picks its intro and ending backgrounds at random from these, a blurred picture of one of its facts, and (long videos) the Chaos studio&apos;s looks. Portrait pictures
          (1080 × 1920) are used for Shorts, landscape ones (1920 × 1080) for long videos. No text in them; they are darkened a little so the white titles stay readable.
        </p>
        {backgrounds.length > 0 && (
          <div className="flex flex-wrap gap-3">
            {backgrounds.map((b) => (
              <div key={b} className="w-28 space-y-1">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={`/curious/bg?name=${encodeURIComponent(b)}`} alt={b} loading="lazy" className="h-36 w-28 rounded border border-line object-cover" />
                <ActButton action={removeBackgroundAction} fields={{ name: b }} className="w-full" confirm="Remove this background?">
                  Remove
                </ActButton>
              </div>
            ))}
          </div>
        )}
        <BackgroundUpload action={uploadBackgroundAction} />
      </section>

      <section className="card max-w-2xl">
        <h2 className="mb-3 font-semibold">Videos</h2>
        <ActionForm action={saveSettingsAction} className="space-y-4">
          <label className="block">
            <span className="label">Channel name</span>
            <input name="channelName" defaultValue={s.channelName} maxLength={80} placeholder={channelName()} className="input" />
            <span className="mt-1 block text-xs text-muted">Said in the ending and written in the descriptions. Empty: {channelName()}.</span>
          </label>
          <label className="block">
            <span className="label">Video style</span>
            <select name="style" defaultValue={s.style} className="input">
              <option value="hooked">Hooked: hook first, question then answer, teasers, comment prompts, 2-second ending</option>
              <option value="classic">Classic: logo intro, the facts, ending with comments and subscribe</option>
            </select>
            <span className="mt-1 block text-xs text-muted">Hooked keeps viewers watching: the most surprising fact is promised in the first second and only answered at the end.</span>
          </label>
          <label className="block">
            <span className="label">Second narrator (hooked style)</span>
            <select name="secondVoice" defaultValue={s.secondVoice} className="input">
              <option value="sometimes">Sometimes: about half the videos get a second voice of the other gender</option>
              <option value="always">Always</option>
              <option value="never">Never: one narrator</option>
            </select>
            <span className="mt-1 block text-xs text-muted">With two, one narrator asks the questions and the other answers (in Just facts videos they take turns, one fact each), so it sounds like two people talking. Picked from the voices ticked below.</span>
          </label>
          <fieldset>
            <span className="label">Narrator voices (used in turn, one per video)</span>
            <div className="space-y-1">
              {VOICES.map((v) => (
                <div key={v.id} className="flex flex-wrap items-center gap-x-3 gap-y-1">
                  <label className="flex min-w-[16rem] items-center gap-2 text-sm">
                    <input type="checkbox" name="voices[]" value={v.id} defaultChecked={s.voices.includes(v.id)} />
                    {v.name} ({v.gender}, {v.accent})
                  </label>
                  {fs.existsSync(path.join(CURIOUS_HOME, "voice-samples", sampleName(v.id))) && (
                    <audio controls preload="none" src={`/curious/voice-sample?id=${encodeURIComponent(v.id)}`} className="h-8" />
                  )}
                </div>
              ))}
            </div>
          </fieldset>
          <label className="block">
            <span className="label">Look of the intro and ending</span>
            <select name="look" defaultValue={s.look} className="input">
              {LOOKS.map((l) => (
                <option key={l.value} value={l.value}>
                  {l.label}
                </option>
              ))}
            </select>
            <span className="mt-1 block text-xs text-muted">&ldquo;A different one each video&rdquo; mixes your backgrounds (above), a blurred fact picture and the Chaos looks. A single look is used for long videos only (Shorts then get the plain purple). Each fact always shows its own picture, blurred, behind it.</span>
          </label>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="block">
              <span className="label">YouTube category</span>
              <select name="categoryId" defaultValue={s.categoryId} className="input">
                {YT_CATEGORIES.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="block">
              <span className="label">Upload form starts with</span>
              <select name="privacy" defaultValue={s.privacy} className="input">
                <option value="daily">Next daily slot (one video a day)</option>
                <option value="private">Private</option>
                <option value="unlisted">Unlisted</option>
                <option value="public">Public</option>
              </select>
            </label>
          </div>
          <label className="block">
            <span className="label">Daily time (India time)</span>
            <input type="time" name="dailyTime" defaultValue={s.dailyTime} required className="input max-w-[10rem]" />
            <span className="mt-1 block text-xs text-muted">
              Approved videos go public one a day at this time, in the order you approve them. Each is uploaded straight away as private, with YouTube set to publish it on its day, so the PC can be off. Next free slot: {istLabel(nextDailySlot())}.
            </span>
          </label>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" name="madeForKids" defaultChecked={s.madeForKids} />
            Made for kids (YouTube setting: turns off comments and notifications)
          </label>
          <label className="block">
            <span className="label">Wishes for Claude</span>
            <textarea name="writerNotes" defaultValue={s.writerNotes} rows={3} maxLength={1500} className="input text-sm" placeholder="e.g. more facts about India's science, fewer about space" />
            <span className="mt-1 block text-xs text-muted">Added to every request. The full instructions are in {INSTRUCTIONS_FILE}.</span>
          </label>
          <SubmitButton>Save settings</SubmitButton>
          <FormMessage />
        </ActionForm>
      </section>
    </>
  );
}
