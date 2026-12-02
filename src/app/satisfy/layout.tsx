import Link from "next/link";
import { requirePermission } from "@/core/auth/guard";

export const metadata = { title: { default: "Satisfying videos", template: "%s · Satisfying videos" } };

/** Satisfying videos: a daily physics-animation video for its own YouTube channel (owner only). */
export default async function SatisfyLayout({ children }: { children: React.ReactNode }) {
  await requirePermission("settings.manage");
  return (
    <div className="min-h-screen bg-[#f3f6fb] dark:bg-bg">
      <header className="bg-gradient-to-r from-[#0b0b1a] via-[#2a0f4a] to-[#0b5f6b] text-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-3 px-4 py-3">
          <Link href="/satisfy" className="flex items-center gap-3">
            <span className="flex h-11 w-11 items-center justify-center rounded-full bg-white/10 text-xl">🫧</span>
            <span>
              <span className="block text-lg font-bold leading-tight">Satisfying videos</span>
              <span className="block text-xs text-white/70">A physics animation a day</span>
            </span>
          </Link>
          <nav className="ml-auto flex flex-wrap items-center gap-2 text-sm">
            <Link href="/satisfy" className="rounded px-3 py-1.5 hover:bg-white/10">
              Dashboard
            </Link>
            <Link href="/satisfy/ideas" className="rounded px-3 py-1.5 hover:bg-white/10">
              Scenes
            </Link>
            <Link href="/satisfy/settings" className="rounded px-3 py-1.5 hover:bg-white/10">
              Settings
            </Link>
            <Link href="/chaos" className="rounded px-3 py-1.5 hover:bg-white/10">
              Chaos Creators
            </Link>
            <Link href="/today" className="rounded border border-white/30 px-3 py-1.5 hover:bg-white/10">
              ← RSC Classroom
            </Link>
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-6">{children}</main>
    </div>
  );
}
