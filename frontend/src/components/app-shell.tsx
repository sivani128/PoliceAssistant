"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { FileText, LogOut, ScrollText, ShieldCheck } from "lucide-react";
import { KeyNotice } from "@/components/key-notice";
import { Button } from "@/components/ui/button";
import { clearSession, getStoredUser, getToken, refreshToken } from "@/lib/api";
import type { Role, User } from "@/lib/types";

const IDLE_LOGOUT_MS = 10 * 60 * 1000;
const REFRESH_EVERY_MS = 10 * 60 * 1000;

export function AppShell({ children, roles }: { children: React.ReactNode; roles?: Role[] }) {
  const router = useRouter();
  const pathname = usePathname();
  const [user, setUser] = useState<User | null>(null);
  const lastActivity = useRef(Date.now());
  const rolesKey = roles?.join(",") ?? "";

  const logout = useCallback(() => {
    clearSession();
    router.replace("/login");
  }, [router]);

  useEffect(() => {
    const u = getStoredUser();
    if (!getToken() || !u) {
      router.replace(`/login?next=${encodeURIComponent(pathname)}`);
      return;
    }
    if (rolesKey && !rolesKey.split(",").includes(u.role)) {
      router.replace(u.role === "auditor" || u.role === "admin" ? "/audit" : "/complaints");
      return;
    }
    setUser(u);
  }, [router, pathname, rolesKey]);

  // Idle logout + sliding token refresh while the officer is active.
  useEffect(() => {
    const touch = () => { lastActivity.current = Date.now(); };
    const events = ["mousemove", "keydown", "pointerdown", "touchstart"];
    events.forEach((e) => window.addEventListener(e, touch, { passive: true }));
    const idle = setInterval(() => { if (Date.now() - lastActivity.current > IDLE_LOGOUT_MS) logout(); }, 15000);
    const refresh = setInterval(() => {
      if (Date.now() - lastActivity.current < REFRESH_EVERY_MS) refreshToken().catch(() => {});
    }, REFRESH_EVERY_MS);
    return () => {
      events.forEach((e) => window.removeEventListener(e, touch));
      clearInterval(idle);
      clearInterval(refresh);
    };
  }, [logout]);

  if (!user) return null;
  const home = user.role === "auditor" || user.role === "admin" ? "/audit" : "/complaints";
  const navCls = (active: boolean) =>
    `flex items-center gap-1.5 rounded-lg px-3 py-1.5 transition-colors ${active ? "bg-primary-foreground/15 font-medium" : "text-primary-foreground/80 hover:bg-primary-foreground/10"}`;
  return (
    <div className="min-h-screen">
      <header className="no-print sticky top-0 z-40 bg-primary text-primary-foreground shadow-lift">
        <div className="h-1 bg-brand" />
        <div className="container flex h-16 items-center justify-between gap-4">
          <Link href={home} className="flex items-center gap-3">
            <span className="grid h-9 w-9 place-items-center rounded-lg bg-brand text-brand-foreground shadow-sm"><ShieldCheck className="h-5 w-5" /></span>
            <span className="leading-tight">
              <span className="block text-base font-bold tracking-tight">PoliceAssistant</span>
              <span className="hidden text-[11px] text-primary-foreground/70 sm:block">Their words, written down correctly</span>
            </span>
          </Link>
          <nav className="hidden items-center gap-1 text-sm md:flex">
            {user.role !== "auditor" && user.role !== "admin" && (
              <Link href="/complaints" className={navCls(pathname.startsWith("/complaints"))}><FileText className="h-4 w-4" /> Complaints</Link>
            )}
            {(user.role === "auditor" || user.role === "admin") && (
              <Link href="/audit" className={navCls(pathname.startsWith("/audit"))}><ScrollText className="h-4 w-4" /> Audit log</Link>
            )}
          </nav>
          <div className="flex items-center gap-3 text-sm">
            <span className="hidden text-right leading-tight lg:block">
              <span className="block font-medium">{user.rank} {user.full_name}</span>
              <span className="block text-[11px] text-primary-foreground/70">{user.station?.name ?? user.role.toUpperCase()}</span>
            </span>
            <span className="grid h-9 w-9 place-items-center rounded-full bg-primary-foreground/15 text-sm font-semibold" aria-hidden>
              {initials(user.full_name)}
            </span>
            <Button size="sm" variant="ghost" className="text-primary-foreground hover:bg-primary-foreground/10" onClick={logout}><LogOut /> <span className="hidden sm:inline">Sign out</span></Button>
          </div>
        </div>
      </header>
      <KeyNotice />
      <main className="container py-6 lg:py-8">{children}</main>
    </div>
  );
}

function initials(name: string): string {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]?.toUpperCase() ?? "").join("") || "?";
}
