import { requirePermission } from "@/core/auth/guard";
import { SAMPLE_CSV } from "@/modules/curious/facts-csv";

/** A ready-to-fill Curious Facts CSV. */
export async function GET() {
  await requirePermission("settings.manage");
  return new Response("﻿" + SAMPLE_CSV, {
    headers: { "Content-Type": "text/csv; charset=utf-8", "Cache-Control": "private, no-store", "Content-Disposition": "attachment; filename=curious-facts-sample.csv" },
  });
}
