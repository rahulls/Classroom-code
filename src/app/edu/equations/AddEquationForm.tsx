"use client";

import { useActionState, useState } from "react";
import { useFormStatus } from "react-dom";
import { addEquationAction, type EquationResult } from "@/modules/edu/equation-actions";

const field = "w-full rounded-lg border border-[#b9cbe6] bg-white p-2 text-sm text-[#0b1026]";
const label = "text-xs font-medium uppercase tracking-wide text-[#44556b]";

function Submit() {
  const { pending } = useFormStatus();
  return (
    <button type="submit" disabled={pending} className="rounded-lg bg-[#13306b] px-4 py-2 font-medium text-white disabled:opacity-60">
      {pending ? "Checking the equation…" : "Check and add to the queue"}
    </button>
  );
}

/** Explicit y = f(x) over an x range, or parametric x(t), y(t) over a t range (for example Lissajous curves). */
export function AddEquationForm() {
  const [state, action] = useActionState(addEquationAction, {} as EquationResult);
  const [mode, setMode] = useState<"explicit" | "parametric">("explicit");
  return (
    <form action={action} className="grid gap-4 rounded-xl border border-[#b9cbe6] bg-white p-5 text-[#0b1026]">
      <label className="grid gap-1">
        <span className={label}>Kind of equation</span>
        <select name="mode" value={mode} onChange={(e) => setMode(e.target.value as "explicit" | "parametric")} className={field}>
          <option value="explicit">y = f(x): one equation in x</option>
          <option value="parametric">Parametric: x(t) and y(t), for example Lissajous curves</option>
        </select>
      </label>

      {mode === "explicit" ? (
        <>
          <label className="grid gap-1">
            <span className={label}>Equation in x (y = …)</span>
            <input name="expr" required placeholder="e.g. 2x^3 - 5x^2 + 2" className={field} />
            <span className="text-xs text-[#44556b]">Use x, numbers, + - * / ^ and brackets. Also sin(x), cos(x), tan(x), exp(x), log(x), sqrt(x), abs(x), pi, e.</span>
          </label>
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="grid gap-1">
              <span className={label}>x from</span>
              <input name="xMin" type="number" step="any" required defaultValue={-1.5} className={field} />
            </label>
            <label className="grid gap-1">
              <span className={label}>x to</span>
              <input name="xMax" type="number" step="any" required defaultValue={3} className={field} />
            </label>
          </div>
        </>
      ) : (
        <>
          <div className="grid gap-4">
            <label className="grid gap-1">
              <span className={label}>x(t) =</span>
              <input name="xExpr" required placeholder="e.g. sin(3t + 0.5)" className={field} />
            </label>
            <label className="grid gap-1">
              <span className={label}>y(t) =</span>
              <input name="yExpr" required placeholder="e.g. sin(2t)" className={field} />
            </label>
            <label className="grid gap-1">
              <span className={label}>Values for a, b, δ (optional)</span>
              <input name="params" placeholder="a = 3, b = 2, δ = 0.5" className={field} />
              <span className="text-xs text-[#44556b]">Write a, b or δ in the formulas and give their values here. Use t as the time variable.</span>
            </label>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="grid gap-1">
              <span className={label}>t from</span>
              <input name="tMin" type="number" step="any" required defaultValue={0} className={field} />
            </label>
            <label className="grid gap-1">
              <span className={label}>t to</span>
              <input name="tMax" type="number" step="any" required defaultValue={6.2831853} className={field} />
            </label>
          </div>
        </>
      )}

      <label className="grid gap-1">
        <span className={label}>Where it is used (shown in the 5-second welcome, optional)</span>
        <input name="usedIn" maxLength={300} placeholder="e.g. satellite orbits, sound waves, pendulum motion" className={field} />
      </label>
      <label className="grid gap-1">
        <span className={label}>Title on the video (optional)</span>
        <input name="title" maxLength={70} className={field} />
      </label>
      <div className="flex flex-wrap items-center gap-3">
        <Submit />
        {state.error && <span role="alert" className="text-sm text-[#b42318]">{state.error}</span>}
      </div>
    </form>
  );
}
