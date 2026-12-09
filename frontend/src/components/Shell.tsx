"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useAuth } from "../lib/auth";
import { NAV } from "../lib/resources";

export default function Shell({ children }: { children: React.ReactNode }) {
  const { user, logout, demo } = useAuth();
  const pathname = usePathname();
  const router = useRouter();

  return (
    <div className="flex min-h-screen bg-slate-100">
      <aside className="hidden w-64 shrink-0 flex-col bg-[#020B1E] text-white md:flex">
        <div className="px-5 pb-4 pt-6">
          <p className="text-lg font-bold tracking-tight">Youth Agriculture</p>
          <p className="mt-0.5 text-xs text-sky-300">Three Twelve Technologies · staff back office</p>
        </div>
        <nav className="flex-1 overflow-y-auto px-3 pb-6" aria-label="Main navigation">
          {NAV.map((section) => (
            <div key={section.section} className="mt-5 first:mt-2">
              <p className="px-2 text-[11px] font-semibold uppercase tracking-wider text-sky-400/70">{section.section}</p>
              <ul className="mt-1 space-y-0.5">
                {section.items.map((item) => {
                  const active = pathname === item.href || (item.href !== "/" && pathname.startsWith(item.href));
                  return (
                    <li key={item.href}>
                      <Link href={item.href} aria-current={active ? "page" : undefined}
                        className={`block rounded-md px-2 py-1.5 text-sm ${active ? "bg-white/10 font-medium text-white" : "text-slate-300 hover:bg-white/5 hover:text-white"}`}>
                        {item.label}
                      </Link>
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
        </nav>
        <div className="border-t border-white/10 px-5 py-4 text-xs text-slate-400">
          <p>{user ? `${user.first_name} ${user.last_name}` : "Staff"} · {user?.job_title ?? "Project staff"}</p>
          <p className="mt-0.5">{user?.email}</p>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between gap-3 border-b border-slate-200 bg-white px-4 py-3 sm:px-6">
          <p className="text-sm font-medium text-slate-700 md:hidden">Youth Agriculture</p>
          <p className="hidden text-sm text-slate-500 md:block">3-year grant project · Kenya · Africa/Nairobi</p>
          <div className="flex items-center gap-2">
            {demo && <span className="rounded-full bg-amber-100 px-2 py-1 text-xs font-semibold text-amber-800">DEMO DATA — not live</span>}
            <span className="hidden rounded-full bg-emerald-100 px-2 py-1 text-xs font-medium text-emerald-800 sm:inline">Staff only — youths use the reporting app</span>
            <button type="button" onClick={() => { logout(); router.push("/login"); }}
              className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50">
              Sign out
            </button>
          </div>
        </header>
        <main className="flex-1 px-4 py-6 sm:px-6">{children}</main>
        <footer className="border-t border-slate-200 bg-white px-6 py-3 text-xs text-slate-400">
          Youth Agriculture Project · Django API at /api/v1 · UI hides nothing the API does not enforce — roles and scopes are checked server-side.
        </footer>
      </div>
    </div>
  );
}
