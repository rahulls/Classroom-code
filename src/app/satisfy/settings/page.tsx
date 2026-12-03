import Link from "next/link";
import { ActionForm, CheckboxField, FormMessage, SelectField, SubmitButton, TextAreaField, TextField } from "@/components/form";
import { PageHeader } from "@/components/ui";
import { youtubeConnection } from "@/modules/chaos/youtube";
import { disconnectYoutubeAction, saveSettingsAction } from "@/modules/satisfy/actions";
import { GROUPS, SCENES, groupOf } from "@/modules/satisfy/catalog";
import { isUsable, sceneReviews } from "@/modules/satisfy/scene-review";
import { getSettings } from "@/modules/satisfy/store";

export const metadata = { title: "Settings" };
export const dynamic = "force-dynamic";

export default async function SatisfySettingsPage({ searchParams }: { searchParams: Promise<{ yt?: string; msg?: string }> }) {
  const q = await searchParams;
  const s = getSettings();
  const reviews = sceneReviews();
  const usable = SCENES.filter((sc) => isUsable(sc, reviews));
  const yt = youtubeConnection("satisfy");
  const chaos = youtubeConnection("chaos");
  const edu = youtubeConnection("edu");
  const others = [chaos.channelTitle, edu.channelTitle].filter(Boolean).join(" or ");
  return (
    <>
      <PageHeader title="Settings" />
      {q.yt === "connected" && <p className="card mb-5 max-w-2xl border-ok/40 text-sm text-ok">Connected to {yt.channelTitle}. Approved videos are uploaded there and scheduled.</p>}
      {q.yt === "error" && <p className="card mb-5 max-w-2xl border-bad/40 text-sm text-bad">{q.msg || "Couldn't connect."}</p>}
      {q.yt === "noclient" && <p className="card mb-5 max-w-2xl border-bad/40 text-sm text-bad">The Google OAuth client isn't set up yet. Add it on Chaos Creators → YouTube first.</p>}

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
              <a className="btn" href="/chaos/youtube/connect?channel=satisfy&back=/satisfy/settings">
                Connect a different channel
              </a>
              <ActionForm action={disconnectYoutubeAction} confirm="Disconnect the Satisfying channel? Videos then wait as ready until you connect again.">
                <SubmitButton variant="danger">Disconnect</SubmitButton>
              </ActionForm>
            </div>
          </>
        ) : (
          <>
            <p className="text-sm text-muted">
              {yt.problem ?? "Not connected: videos are still planned, made and approved, and wait as “ready” until you connect."} On Google&apos;s page choose the account or brand account that owns the new channel
              {others ? `, not ${others}` : ""}. This doesn&apos;t change the other channels&apos; connections.
            </p>
            {yt.clientId && yt.hasSecret ? (
              <a className="btn-primary inline-block" href="/chaos/youtube/connect?channel=satisfy&back=/satisfy/settings">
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
        <p className="text-xs text-muted">
          New channels: verify the channel with your phone (youtube.com/verify) so YouTube accepts custom thumbnails, and turn on uploads longer than 15 minutes if you ever want longer videos.
        </p>
      </section>

      <section className="card max-w-3xl">
        <h2 className="mb-3 font-semibold">Videos and schedule</h2>
        <ActionForm action={saveSettingsAction} className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <TextField name="publishTime" label="Publish time" required defaultValue={s.publishTime} placeholder="18:00" hint="India time, one video per day. Each is uploaded as soon as it's approved and made, then YouTube makes it public at this time." />
            <TextField name="makeEveryHours" label="Hours between videos" type="number" required defaultValue={String(s.makeEveryHours ?? 6)} hint="A new video starts being made at most this often (each takes about 25 min of full CPU). 0 = one after another." />
            <TextField name="minutes" label="Video length" required defaultValue={String(s.minutes)} hint="In minutes. About 8.5 = 8 or 9 scenes." />
            <TextField name="keepAhead" label="Videos ahead" type="number" min={1} max={10} required defaultValue={String(s.keepAhead)} hint="Planned, being made or scheduled for the coming days. More = more prompts to approve at once." />
            <SelectField
              name="fps"
              label="Frames per second"
              required
              defaultValue={String(s.fps)}
              options={[
                { value: "60", label: "60 (smoothest; about 20–25 min to make)" },
                { value: "30", label: "30 (about half the making time)" },
              ]}
            />
            <TextField name="reviewFirst" label="Watch first" type="number" min={0} max={30} required defaultValue={String(s.reviewFirst)} hint="How many of the first finished videos wait for you to watch them. After that, approved prompts + titles are enough." />
            <TextField name="keepDays" label="Keep local copies" type="number" min={0} max={365} required defaultValue={String(s.keepDays)} hint="Days after a video went live before its local MP4 is deleted (each is 300–600 MB). 0 = keep them all." />
            <TextField name="channelName" label="Channel name" maxLength={60} defaultValue={s.channelName} placeholder={yt.channelTitle ?? ""} hint="Used by Claude in the descriptions. Empty = the connected channel's name." />
            <SelectField
              name="categoryId"
              label="YouTube category"
              required
              defaultValue={s.categoryId}
              options={[
                { value: "24", label: "Entertainment" },
                { value: "28", label: "Science & Technology" },
                { value: "27", label: "Education" },
                { value: "22", label: "People & Blogs" },
                { value: "1", label: "Film & Animation" },
                { value: "10", label: "Music" },
              ]}
            />
          </div>
          <CheckboxField name="watchAll" label="Watch every video before it goes up" defaultChecked={s.watchAll} hint="Every finished video waits for you to watch and approve it before the upload. Off: only the first videos (Watch first) wait." />
          <CheckboxField name="canvaThumbnail" label="Canva makes the thumbnail" defaultChecked={s.canvaThumbnail} hint="1 Canva AI action per video (about ₹3), counted on the Chaos usage page. Off: a frame of the video with the thumbnail words." />
          <CheckboxField name="madeForKids" label="Mark the videos “made for kids”" defaultChecked={s.madeForKids} hint="YouTube's choice for content aimed at children: comments and personalised ads are turned off. Leave off for a general audience." />
          <fieldset>
            <legend className="label">Scenes Claude may use</legend>
            {GROUPS.map((g) => {
              const list = usable.filter((sc) => groupOf(sc) === g);
              if (!list.length) return null;
              return (
                <div key={g} className="mb-2">
                  <div className="mb-1 text-xs font-semibold text-muted">{g}</div>
                  <div className="grid gap-1 sm:grid-cols-2">
                    {list.map((sc) => (
                      <label key={sc.type} className="flex items-center gap-2 text-sm">
                        <input type="checkbox" name="scenes[]" value={sc.type} defaultChecked={!s.scenes.length || s.scenes.includes(sc.type)} />
                        {sc.title}
                      </label>
                    ))}
                  </div>
                </div>
              );
            })}
            <span className="mt-1 block text-xs text-muted">At least 3. Only approved scenes are listed: new ones are reviewed on the Scenes page. All ticked = new approvals are added by themselves.</span>
          </fieldset>
          <TextAreaField name="plannerNotes" label="Wishes for Claude" rows={3} defaultValue={s.plannerNotes} hint="e.g. “mostly dark palettes”, “always end with the colour battle”, “titles in the style of …”." />
          <div className="flex items-center gap-2">
            <SubmitButton>Save</SubmitButton>
            <FormMessage />
          </div>
        </ActionForm>
      </section>
    </>
  );
}
