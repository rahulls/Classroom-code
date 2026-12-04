"use client";

import { useActionState } from "react";
import { useFormStatus } from "react-dom";
import { submitAction, type ActionResult } from "@/modules/academy/actions";

const INITIAL: ActionResult = {};

function SubmitButton() {
  const { pending } = useFormStatus();
  return (
    <button type="submit" disabled={pending} className="rounded-lg bg-[#0f2142] px-5 py-2.5 font-medium text-white disabled:opacity-60">
      {pending ? "Reading the problem…" : "Read problem"}
    </button>
  );
}

/** Problem statement (typed or a screenshot) and the subject. The AI prepares the steps; the teacher reviews them next. */
export function SubmitForm() {
  const [state, formAction] = useActionState(submitAction, INITIAL);
  return (
    <form action={formAction} className="grid gap-4 rounded-xl border border-[#d3d9e4] bg-white p-5">
      <label className="grid gap-1">
        <span className="text-sm font-medium">Problem statement</span>
        <textarea name="text" rows={5} className="rounded-lg border border-[#d3d9e4] p-3 text-sm" placeholder="Type or paste the problem here…" />
      </label>
      <label className="grid gap-1">
        <span className="text-sm font-medium">or upload a screenshot (PNG, JPG or WEBP, up to 8 MB)</span>
        <input type="file" name="image" accept="image/png,image/jpeg,image/webp" className="text-sm" />
      </label>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="grid gap-1">
          <span className="text-sm font-medium">Subject</span>
          <select name="subject" defaultValue="Maths" className="rounded-lg border border-[#d3d9e4] p-2 text-sm">
            <option>Maths</option>
            <option>Physics</option>
            <option>Chemistry</option>
          </select>
        </label>
        <label className="grid gap-1">
          <span className="text-sm font-medium">Type (optional)</span>
          <input name="type" maxLength={60} placeholder="e.g. JEE Main, Class 10 Board" className="rounded-lg border border-[#d3d9e4] p-2 text-sm" />
        </label>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <SubmitButton />
        {state.error && <span role="alert" className="text-sm text-[#b42318]">{state.error}</span>}
      </div>
    </form>
  );
}
