import Link from "next/link";
import { requirePermission } from "@/core/auth/guard";
import { channelName, logoFile } from "@/modules/curious/store";

export const metadata = { title: { default: "Curious Facts", template: "%s · Curious Facts" } };

/** Curious Facts: amazing science facts for The Academy of Curious Minds (owner only). */
export default async function CuriousLayout({ children }: { children: React.ReactNode }) {
  await requirePermission("settings.manage");
  const logo = logoFile();
  return (
    <div className="min-h-screen bg-[#f3f6fb] dark:bg-bg">
      <header className="bg-gradient-to-r from-[#0b1730] via-[#0f2142] to-[#1d3a6e] text-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-3 px-4 py-3">
          <Link href="/curious" className="flex items-center gap-3">
            {logo ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img src="/curious/logo" alt="" className="h-11 w-11 rounded-full bg-white object-cover" />
            ) : (
              <span className="flex h-11 w-11 items-center justify-center rounded-full bg-white/10 text-xl">🔬</span>
            )}
            <span>
              <span className="block text-lg font-bold leading-tight text-[#e3b341]">Curious Facts</span>
              <span className="block text-xs text-white/70">Amazing science for {channelName()}</span>
            </span>
          </Link>
          <nav className="ml-auto flex flex-wrap items-center gap-2 text-sm">
            <Link href="/curious" className="rounded px-3 py-1.5 hover:bg-white/10">
              Videos
            </Link>
            <Link href="/curious/settings" className="rounded px-3 py-1.5 hover:bg-white/10">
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
