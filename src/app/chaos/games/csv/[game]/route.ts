import fs from "node:fs";
import { requirePermission } from "@/core/auth/guard";
import { gameSeriesCsvPath, planCsv } from "@/modules/chaos/games-series";
import { GAME_NAMES, GAME_ORDER, type Game } from "@/modules/chaos/games-plan";

/** Download a game's series CSV (games/<game>/series.csv), as shown on /chaos/games. */
export async function GET(_req: Request, ctx: { params: Promise<{ game: string }> }) {
  await requirePermission("settings.manage");
  const { game } = await ctx.params;
  if (game === "plan") {
    return new Response(planCsv(), {
      headers: { "Content-Type": "text/csv; charset=utf-8", "Content-Disposition": 'attachment; filename="game-videos-plan.csv"', "Cache-Control": "no-store" },
    });
  }
  if (!(GAME_ORDER as readonly string[]).includes(game)) return new Response("No such game.", { status: 404 });
  const p = gameSeriesCsvPath(game as Game);
  if (!p) return new Response("This game has no series CSV yet.", { status: 404 });
  const name = `${GAME_NAMES[game as Game].toLowerCase().replace(/\s+/g, "-")}-series.csv`;
  return new Response(fs.readFileSync(p), {
    headers: { "Content-Type": "text/csv; charset=utf-8", "Content-Disposition": `attachment; filename="${name}"`, "Cache-Control": "no-store" },
  });
}
