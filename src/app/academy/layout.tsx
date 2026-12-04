import Link from "next/link";
import { requireUser } from "@/core/auth/guard";

// Rahul Shah Academy: a separate area with its own address (/academy). It has no links to the classroom menu.
// Teacher sign-in is the same as the classroom's (requireUser), so the pages are not public.
export default async function AcademyLayout({ children }: { children: React.ReactNode }) {
  await requireUser();
  return (
    <div className="min-h-screen bg-[#eef1f6] text-[#121826]">
      <header className="bg-[#0f2142] text-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
          <Link href="/academy" className="flex items-center gap-2 text-lg font-semibold">
            <span className="grid h-8 w-8 place-items-center rounded-full border border-[#e3b341] text-xs font-bold text-[#e3b341]">RS</span>
            Rahul Shah Academy
          </Link>
          <nav className="flex flex-wrap items-center gap-4 text-sm">
            <Link href="/academy" className="hover:underline">
              Tools
            </Link>
            <Link href="/academy/solution-player" className="hover:underline">
              Solution Player
            </Link>
            <Link href="/" className="ml-auto rounded border border-[#e3b341] px-3 py-1 text-[#e3b341] hover:bg-[#16305c]" title="Back to the classroom">
              ← Classroom
            </Link>
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-6">{children}</main>
    </div>
  );
}
