"use client";

import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Languages, Mic, ShieldCheck, ShieldHalf } from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError, api, setSession } from "@/lib/api";
import { useMeta } from "@/lib/meta";
import type { TokenOut } from "@/lib/types";

function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(params.get("expired") ? "Your session ended. Please sign in again." : null);
  const [busy, setBusy] = useState(false);
  const meta = useMeta();

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const t = await api.post<TokenOut>("/auth/login", { username, password });
      setSession(t);
      const next = params.get("next");
      router.replace(next && next.startsWith("/") ? next : t.user.role === "auditor" || t.user.role === "admin" ? "/audit" : "/complaints");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Sign-in failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card className="w-full max-w-md shadow-lift">
      <CardHeader className="pb-3">
        <CardTitle className="text-2xl font-bold">Sign in</CardTitle>
        <CardDescription>Authorised police personnel only</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} className="space-y-4">
          <div className="space-y-1.5"><Label htmlFor="u">Username</Label><Input id="u" autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} required /></div>
          <div className="space-y-1.5"><Label htmlFor="p">Password</Label><Input id="p" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required /></div>
          {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
          <Button type="submit" size="lg" className="w-full" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</Button>
          <p className="text-xs text-muted-foreground">All actions are recorded in a tamper-evident audit log.</p>
        </form>
        {meta === null && (
          <Alert variant="destructive" className="mt-4">
            <AlertDescription>The server is not reachable yet. If it has just started, wait a minute and reload.</AlertDescription>
          </Alert>
        )}
        {meta?.demo_mode && meta.demo_password && (
          <div className="mt-4 rounded-xl border border-dashed border-brand/50 bg-brand-soft p-3 text-sm">
            <p className="font-medium">Demo login (test data only)</p>
            <p className="mt-1 text-muted-foreground">
              Username <code>officer1</code> · password <code>{meta.demo_password}</code>
            </p>
            <Button type="button" variant="outline" size="sm" className="mt-2 w-full"
              onClick={() => { setUsername("officer1"); setPassword(meta.demo_password ?? ""); }}>
              Fill in demo officer
            </Button>
            <p className="mt-2 text-xs text-muted-foreground">Also: sho1 (station head), admin1, auditor1 — same password.</p>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

export default function LoginPage() {
  return (
    <div className="grid min-h-screen lg:grid-cols-[1.1fr_1fr]">
      <aside className="relative hidden overflow-hidden bg-primary p-12 text-primary-foreground lg:flex lg:flex-col lg:justify-between">
        <div className="absolute inset-x-0 top-0 h-1.5 bg-brand" />
        <div className="absolute -right-24 -top-24 h-80 w-80 rounded-full bg-brand/15 blur-2xl" aria-hidden />
        <div className="absolute -bottom-32 -left-20 h-96 w-96 rounded-full bg-primary-foreground/5 blur-2xl" aria-hidden />
        <div className="relative flex items-center gap-3">
          <span className="grid h-11 w-11 place-items-center rounded-xl bg-brand text-brand-foreground"><ShieldCheck className="h-6 w-6" /></span>
          <span className="text-xl font-bold tracking-tight">PoliceAssistant</span>
        </div>
        <div className="relative space-y-6">
          <h1 className="max-w-md text-4xl font-bold leading-tight">Their words, written down correctly.</h1>
          <p className="max-w-md text-primary-foreground/75">The complainant speaks in their own language. You get an accurate first-person complaint to check, read back and sign.</p>
          <ul className="space-y-3 text-sm">
            {[[Mic, "Speak in any Indian language — mixed is fine"], [Languages, "Written in the statement language you choose"],
              [ShieldHalf, "Never invents a fact — every sentence is checked"]].map(([Icon, text], i) => {
              const I = Icon as typeof Mic;
              return <li key={i} className="flex items-center gap-3"><span className="grid h-8 w-8 place-items-center rounded-lg bg-primary-foreground/10"><I className="h-4 w-4" /></span>{text as string}</li>;
            })}
          </ul>
        </div>
        <p className="relative text-xs text-primary-foreground/60">The officer stays in charge. The complainant signs the printed copy.</p>
      </aside>
      <main className="flex items-center justify-center bg-background p-6">
        <div className="w-full max-w-md">
          <div className="mb-6 flex items-center gap-3 lg:hidden">
            <span className="grid h-10 w-10 place-items-center rounded-xl bg-primary text-primary-foreground"><ShieldCheck className="h-5 w-5" /></span>
            <span className="text-xl font-bold">PoliceAssistant</span>
          </div>
          <Suspense><LoginForm /></Suspense>
        </div>
      </main>
    </div>
  );
}
