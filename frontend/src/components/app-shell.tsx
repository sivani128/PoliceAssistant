"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { LogOut, ShieldCheck } from "lucide-react";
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
  return (
    <div className="min-h-screen">
      <header className="no-print sticky top-0 z-40 border-b bg-primary text-primary-foreground">
        <div className="container flex h-14 items-center justify-between">
          <Link href={user.role === "auditor" || user.role === "admin" ? "/audit" : "/complaints"} className="flex items-center gap-2 font-semibold">
            <ShieldCheck className="h-5 w-5" /> PoliceAssistant
            <span className="hidden text-xs font-normal opacity-80 sm:inline">Complaint drafting assistant</span>
          </Link>
          <div className="flex items-center gap-3 text-sm">
            <span className="hidden md:inline">
              {user.rank} {user.full_name} · {user.station?.name ?? user.role.toUpperCase()}
            </span>
            <Button size="sm" variant="secondary" onClick={logout}><LogOut /> Sign out</Button>
          </div>
        </div>
      </header>
      <KeyNotice />
      <main className="container py-6">{children}</main>
    </div>
  );
}
