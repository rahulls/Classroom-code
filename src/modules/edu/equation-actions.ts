"use server";

import { redirect } from "next/navigation";
import { requirePermission } from "@/core/auth/guard";
import { createEquation, decideEquation, deleteEquation, rerenderEquation, readEquation } from "./equations";

export type EquationResult = { ok?: boolean; error?: string };

/** "a=3, b=2, δ=0.5" -> { a: 3, b: 2, delta: 0.5 }. Names are letters (δ is delta); values are numbers. */
function parseParams(text: string): { ok: true; params: Record<string, number> } | { ok: false; error: string } {
  const params: Record<string, number> = {};
  for (const part of text.split(",").map((p) => p.trim()).filter(Boolean)) {
    const m = /^([A-Za-zδ]+)\s*=\s*(-?\d+(\.\d+)?)$/.exec(part);
    if (!m) return { ok: false, error: `Parameter "${part}": write it as name = number, for example a = 3.` };
    const raw = m[1] ?? "";
    const name = raw === "δ" ? "delta" : raw;
    params[name] = Number(m[2] ?? "0");
  }
  return { ok: true, params };
}

/** Add an equation. Explicit y = f(x) over an x range, or parametric x(t), y(t) over a t range (for example Lissajous). */
export async function addEquationAction(_prev: EquationResult, fd: FormData): Promise<EquationResult> {
  await requirePermission("settings.manage");
  const title = String(fd.get("title") ?? "");
  const usedIn = String(fd.get("usedIn") ?? "").slice(0, 300);
  if (String(fd.get("mode")) === "parametric") {
    const tMin = Number(fd.get("tMin"));
    const tMax = Number(fd.get("tMax"));
    if (!Number.isFinite(tMin) || !Number.isFinite(tMax)) return { error: "Give both ends of the t range as numbers." };
    const p = parseParams(String(fd.get("params") ?? ""));
    if (!p.ok) return { error: p.error };
    const r = await createEquation({
      mode: "parametric",
      xExpr: String(fd.get("xExpr") ?? ""),
      yExpr: String(fd.get("yExpr") ?? ""),
      params: p.params,
      tMin,
      tMax,
      title,
      usedIn,
    });
    if (!r.ok) return { error: r.error };
    redirect(`/edu/equations/${r.id}`);
  }
  const xMin = Number(fd.get("xMin"));
  const xMax = Number(fd.get("xMax"));
  if (!Number.isFinite(xMin) || !Number.isFinite(xMax)) return { error: "Give both ends of the x range as numbers." };
  if (Math.abs(xMin) > 1e6 || Math.abs(xMax) > 1e6) return { error: "Keep the range within plus or minus 1,000,000." };
  const r = await createEquation({ mode: "explicit", expr: String(fd.get("expr") ?? ""), xMin, xMax, title, usedIn });
  if (!r.ok) return { error: r.error };
  redirect(`/edu/equations/${r.id}`);
}

export async function rerenderEquationAction(id: string): Promise<EquationResult> {
  await requirePermission("settings.manage");
  const v = readEquation(id);
  if (!v) return { error: "Not found." };
  if (v.stage === "picture" || v.stage === "sound" || v.stage === "joining" || v.stage === "queued") return { error: "It is already rendering." };
  rerenderEquation(id);
  return { ok: true };
}

export async function decideEquationAction(id: string, decision: "approved" | "rejected"): Promise<EquationResult> {
  await requirePermission("settings.manage");
  if (!readEquation(id)) return { error: "Not found." };
  decideEquation(id, decision);
  return { ok: true };
}

export async function deleteEquationAction(id: string): Promise<EquationResult> {
  await requirePermission("settings.manage");
  try {
    deleteEquation(id);
  } catch (e) {
    return { error: (e as Error).message };
  }
  redirect("/edu/equations");
}
