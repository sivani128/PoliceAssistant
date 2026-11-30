"use client";

import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { ShieldCheck } from "lucide-react";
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
    <Card className="w-full max-w-sm">
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-xl"><ShieldCheck className="h-6 w-6 text-primary" /> PoliceAssistant</CardTitle>
        <CardDescription>Complaint drafting assistant · authorised police personnel only</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} className="space-y-4">
          <div className="space-y-1.5"><Label htmlFor="u">Username</Label><Input id="u" autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} required /></div>
          <div className="space-y-1.5"><Label htmlFor="p">Password</Label><Input id="p" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required /></div>
          {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
          <Button type="submit" className="w-full" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</Button>
          <p className="text-xs text-muted-foreground">All actions are recorded in a tamper-evident audit log.</p>
        </form>
        {meta === null && (
          <Alert variant="destructive" className="mt-4">
            <AlertDescription>The server is not reachable yet. If it has just started, wait a minute and reload.</AlertDescription>
          </Alert>
        )}
        {meta?.demo_mode && meta.demo_password && (
          <div className="mt-4 rounded-md border border-dashed bg-muted/40 p-3 text-sm">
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
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-b from-primary/10 to-background p-4">
      <Suspense><LoginForm /></Suspense>
    </div>
  );
}
