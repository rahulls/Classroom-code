import { ActionForm, FormMessage, SubmitButton, TextField } from "@/components/form";
import { Badge, PageHeader } from "@/components/ui";
import { previewSceneAction, reviewSceneAction, sceneSuggestionAction, suggestSceneAction } from "@/modules/satisfy/actions";
import { GROUPS, SCENES, groupOf, type SceneInfo } from "@/modules/satisfy/catalog";
import { previewState, type PreviewState } from "@/modules/satisfy/making";
import { isUsable, sceneReviews, sceneSuggestions, type SceneSuggestion } from "@/modules/satisfy/scene-review";
import { getSettings } from "@/modules/satisfy/store";
import { ActButton, AutoRefresh } from "../parts";

export const metadata = { title: "Scenes" };
export const dynamic = "force-dynamic";

/** Ideas that need new engine work (not available to the planner yet). */
const LATER = [
  { title: "Marble elimination race", idea: "16–32 marbles (countries, IPL teams…) race through obstacle courses; the last one out each round is eliminated. Viewers pick a marble in the comments: the strongest format for long videos." },
  { title: "Clock of clocks", idea: "A wall of small clocks whose hands turn together to spell numbers and shapes." },
  { title: "Paint trails", idea: "Bouncing balls leave thick paint strokes until the canvas is a painting." },
];

function Preview({ sc, st }: { sc: SceneInfo; st: PreviewState }) {
  return (
    <>
      {st.state === "done" && (
        // eslint-disable-next-line jsx-a11y/media-has-caption
        <video controls preload="metadata" className="w-full rounded bg-black" src={`/satisfy/ideas/preview?type=${sc.type}&v=${st.at}`} />
      )}
      {st.state === "making" && <p className="text-xs text-muted">Making the preview… {Math.round(st.percent ?? 0)}%</p>}
      {st.state === "failed" && <p className="text-xs text-bad">The preview failed: {st.error}</p>}
    </>
  );
}

const when = (iso: string) => new Date(iso).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });

const fresh = (list: SceneSuggestion[]) => list.some((x) => x.status !== "open" && !x.seenAt);

/** The mark in a scene's title row: your suggestion is waiting, or it was applied (review again). */
function SuggestionMark({ list }: { list: SceneSuggestion[] }) {
  if (fresh(list)) return <Badge tone="ok">✓ Suggestion applied: review again</Badge>;
  if (list.some((x) => x.status === "open")) return <Badge tone="warn">⏳ Suggestion sent</Badge>;
  return null;
}

function SuggestionItem({ x }: { x: SceneSuggestion }) {
  return (
    <li className="rounded border border-line p-2">
      <div className="flex flex-wrap items-center gap-2">
        {x.status === "open" && <Badge tone="warn">⏳ Waiting for changes</Badge>}
        {x.status === "applied" && <Badge tone="ok">✓ Applied{x.doneAt ? ` ${when(x.doneAt)}` : ""}</Badge>}
        {x.status === "declined" && <Badge tone="bad">Not possible</Badge>}
        <span className="text-xs text-muted">sent {when(x.at)}</span>
        {x.status === "open" && (
          <ActButton action={sceneSuggestionAction} fields={{ type: x.type, op: "withdraw", id: x.id }}>
            Withdraw
          </ActButton>
        )}
      </div>
      <p className="mt-1">&ldquo;{x.text}&rdquo;</p>
      {x.reply && (
        <p className="mt-1 text-xs">
          <b>What changed:</b> {x.reply}
        </p>
      )}
    </li>
  );
}

function Suggestions({ sc, list }: { sc: SceneInfo; list: SceneSuggestion[] }) {
  const now = list.filter((x) => x.status === "open" || !x.seenAt);
  const old = list.filter((x) => x.status !== "open" && x.seenAt);
  return (
    <div className="space-y-2 border-t border-line pt-2">
      {now.length > 0 && (
        <ul className="space-y-1 text-sm">
          {now.map((x) => (
            <SuggestionItem key={x.id} x={x} />
          ))}
        </ul>
      )}
      {fresh(list) && (
        <ActButton action={sceneSuggestionAction} fields={{ type: sc.type, op: "seen" }}>
          Got it, reviewed
        </ActButton>
      )}
      {old.length > 0 && (
        <details className="text-sm">
          <summary className="cursor-pointer text-xs text-muted">Earlier suggestions ({old.length})</summary>
          <ul className="mt-1 space-y-1">
            {old.map((x) => (
              <SuggestionItem key={x.id} x={x} />
            ))}
          </ul>
        </details>
      )}
      <ActionForm action={suggestSceneAction} className="flex flex-wrap items-end gap-2">
        <input type="hidden" name="type" value={sc.type} />
        <div className="min-w-[14rem] flex-1">
          <TextField name="text" label="Suggestion" maxLength={600} placeholder="e.g. slower cuts, bigger sparks, more gold" />
        </div>
        <SubmitButton>Send suggestion</SubmitButton>
        <FormMessage />
      </ActionForm>
    </div>
  );
}

export default async function SatisfyIdeasPage() {
  const s = getSettings();
  const reviews = sceneReviews();
  const sugg = sceneSuggestions();
  const all = SCENES.map((sc) => ({ sc, st: previewState(sc.type), rv: reviews[sc.type], sg: sugg.filter((x) => x.type === sc.type) }));
  const openCount = sugg.filter((x) => x.status === "open").length;
  const making = all.some((x) => x.st.state === "making");
  const waiting = all.filter((x) => x.sc.isNew && !x.rv).sort((a, b) => Number(fresh(b.sg)) - Number(fresh(a.sg)));
  const inUse = all.filter((x) => isUsable(x.sc, reviews));
  const leftOut = all.filter((x) => x.sc.isNew && x.rv?.status === "rejected");
  return (
    <>
      <AutoRefresh every={5} when={making} />
      <PageHeader
        title="Scenes"
        subtitle={`What the engine can draw: ${inUse.length} scenes in use${waiting.length ? `, ${waiting.length} new ones waiting for you` : ""}. Every video is 7–9 of them, picked and tuned by Claude for that day's prompt. Previews are half size with random colours (no Canva, no Claude).`}
      />

      {openCount > 0 && (
        <p className="card mb-6 text-sm">
          <Badge tone="warn">⏳ {openCount} suggestion{openCount === 1 ? "" : "s"} waiting</Badge> Tell Claude &ldquo;apply my scene suggestions&rdquo;. Each one gets a ✓ and a fresh preview when it&apos;s done.
        </p>
      )}

      {waiting.length > 0 && (
        <section className="mb-8">
          <h2 className="mb-1 text-lg font-semibold">New scenes to review ({waiting.length})</h2>
          <p className="mb-3 text-sm text-muted">Watch each preview. Approve: Claude may use it from the next plan. Not this one: it&apos;s left out (you can change your mind below).</p>
          <div className="grid gap-4 md:grid-cols-2">
            {waiting.map(({ sc, st, sg }) => (
              <section key={sc.type} className="card space-y-2 border-accent/40">
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="font-semibold">{sc.title}</h3>
                  <Badge tone="accent">{groupOf(sc)}</Badge>
                  <SuggestionMark list={sg} />
                </div>
                <p className="text-sm">{sc.idea}</p>
                <p className="text-xs text-muted">
                  <b>Sound:</b> {sc.sound}
                </p>
                <Preview sc={sc} st={st} />
                <div className="flex flex-wrap items-start gap-2">
                  <ActButton action={reviewSceneAction} fields={{ type: sc.type, decision: "approved" }} variant="primary">
                    ✓ Approve
                  </ActButton>
                  {st.state !== "making" && (
                    <ActButton action={previewSceneAction} fields={{ type: sc.type }}>
                      {st.state === "done" ? "↻ Another preview" : "▶ Make a preview"}
                    </ActButton>
                  )}
                </div>
                <ActionForm action={reviewSceneAction} className="flex flex-wrap items-end gap-2">
                  <input type="hidden" name="type" value={sc.type} />
                  <input type="hidden" name="decision" value="rejected" />
                  <div className="min-w-[14rem] flex-1">
                    <TextField name="note" label="Why not" maxLength={300} placeholder="e.g. too slow, colours too dark" />
                  </div>
                  <SubmitButton variant="danger">Not this one</SubmitButton>
                  <FormMessage />
                </ActionForm>
                <Suggestions sc={sc} list={sg} />
              </section>
            ))}
          </div>
        </section>
      )}

      {GROUPS.map((g) => {
        const list = inUse.filter((x) => groupOf(x.sc) === g);
        if (!list.length) return null;
        return (
          <section key={g} className="mb-8">
            <h2 className="mb-3 text-lg font-semibold">
              {g} <span className="text-sm font-normal text-muted">({list.length})</span>
            </h2>
            <div className="grid gap-4 md:grid-cols-2">
              {list.map(({ sc, st, sg }) => {
                const on = !s.scenes.length || s.scenes.includes(sc.type);
                return (
                  <section key={sc.type} className={`card space-y-2 ${on ? "" : "opacity-60"}`}>
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="font-semibold">{sc.title}</h3>
                      {sc.isNew && <Badge tone="ok">New, approved</Badge>}
                      {!on && <span className="text-xs text-muted">(turned off in Settings)</span>}
                      <SuggestionMark list={sg} />
                    </div>
                    <p className="text-sm">{sc.idea}</p>
                    <p className="text-xs text-muted">
                      <b>Sound:</b> {sc.sound}
                    </p>
                    <Preview sc={sc} st={st} />
                    <div className="flex flex-wrap gap-2">
                      {st.state !== "making" && (
                        <ActButton action={previewSceneAction} fields={{ type: sc.type }}>
                          {st.state === "done" ? "↻ Another preview" : "▶ Make a preview"}
                        </ActButton>
                      )}
                      {sc.isNew && (
                        <ActButton action={reviewSceneAction} fields={{ type: sc.type, decision: "undo" }}>
                          Undo approval
                        </ActButton>
                      )}
                    </div>
                    <Suggestions sc={sc} list={sg} />
                  </section>
                );
              })}
            </div>
          </section>
        );
      })}

      {leftOut.length > 0 && (
        <section className="card mb-6">
          <h2 className="mb-2 font-semibold">Left out ({leftOut.length})</h2>
          <ul className="space-y-2 text-sm">
            {leftOut.map(({ sc, rv, sg }) => (
              <li key={sc.type} className="flex flex-wrap items-center gap-2">
                <b>{sc.title}</b>
                {rv?.note && <span className="text-muted">“{rv.note}”</span>}
                <SuggestionMark list={sg} />
                <ActButton action={reviewSceneAction} fields={{ type: sc.type, decision: "undo" }}>
                  Review again
                </ActButton>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="card mt-6">
        <h2 className="mb-2 font-semibold">Ideas for later</h2>
        <p className="mb-2 text-xs text-muted">These need new engine work; say the word and they can be added.</p>
        <ul className="space-y-1 text-sm">
          {LATER.map((l) => (
            <li key={l.title}>
              <b>{l.title}:</b> {l.idea}
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}
