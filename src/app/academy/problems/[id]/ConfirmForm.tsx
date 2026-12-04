"use client";

import { useActionState } from "react";
import { useFormStatus } from "react-dom";
import { confirmAction, type ActionResult } from "@/modules/academy/actions";

const field = "w-full rounded-lg border border-[#d3d9e4] bg-white p-3 text-sm";

function ConfirmButton() {
  const { pending } = useFormStatus();
  return (
    <button type="submit" disabled={pending} className="rounded-lg bg-[#0f2142] px-5 py-2.5 font-medium text-white disabled:opacity-60">
      {pending ? "Preparing steps… this can take a minute" : "Confirm and prepare steps"}
    </button>
  );
}

/**
 * Step 1 of 2: the teacher checks how the problem was read. Nothing is sent to the solver until this is confirmed.
 * Numbers and symbols must match the original exactly.
 */
export function ConfirmForm({ id, statement, subject, type, hasImage }: { id: string; statement: string; subject: string; type: string; hasImage: boolean }) {
  const [state, formAction] = useActionState(confirmAction.bind(null, id), {} as ActionResult);
  return (
    <form action={formAction} className="grid max-w-3xl gap-5">
      <div className="rounded-lg border border-[#fde68a] bg-[#fffbeb] p-3 text-sm text-[#92400e]">
        This is how the problem was read. Check every number and symbol against the original, correct anything wrong, then confirm.
        Nothing is solved until you confirm.
      </div>
      <label className="grid gap-1">
        <span className="text-xs font-medium uppercase tracking-wide text-[#5a6478]">Problem statement</span>
        <textarea name="statement" rows={6} defaultValue={statement} className={field} />
      </label>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="grid gap-1">
          <span className="text-xs font-medium uppercase tracking-wide text-[#5a6478]">Subject</span>
          <input name="subject" defaultValue={subject} className={field} />
        </label>
        <label className="grid gap-1">
          <span className="text-xs font-medium uppercase tracking-wide text-[#5a6478]">Type</span>
          <input name="type" defaultValue={type} className={field} />
        </label>
      </div>
      {hasImage && (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={`/academy/files/${id}`} alt="Uploaded problem screenshot" className="max-h-80 rounded border border-[#d3d9e4] object-contain" />
      )}
      <div className="flex flex-wrap items-center gap-3">
        <ConfirmButton />
        {state.error && <span role="alert" className="text-sm text-[#b42318]">{state.error}</span>}
      </div>
    </form>
  );
}
