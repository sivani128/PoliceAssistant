"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { AppShell } from "@/components/app-shell";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError, api } from "@/lib/api";
import { INCIDENT_CATEGORIES, LANGUAGES } from "@/lib/languages";
import type { ComplaintDetail } from "@/lib/types";

export default function NewComplaintPage() {
  const router = useRouter();
  const [language, setLanguage] = useState("");   // no default: the officer must choose
  const [category, setCategory] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const create = async () => {
    setBusy(true);
    try {
      const c = await api.post<ComplaintDetail>("/complaints", { narration_language: language, incident_category: category || null });
      router.push(`/complaints/${c.id}/record`);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not create complaint");
      setBusy(false);
    }
  };

  return (
    <AppShell roles={["officer", "sho"]}>
      <Card className="mx-auto max-w-xl">
        <CardHeader>
          <CardTitle>New complaint</CardTitle>
          <CardDescription>Choose the language the statement should be written in (usually the complainant’s language).
            Speech in any other language is converted into it. You can change this later, before finalizing.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="space-y-1.5">
            <Label htmlFor="lang">Statement language *</Label>
            <Select id="lang" value={language} onChange={(e) => setLanguage(e.target.value)}>
              <option value="" disabled>Select a language…</option>
              {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.name} — {l.native}</option>)}
            </Select>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="cat">Type of matter (optional, chosen by you)</Label>
            <Select id="cat" value={category} onChange={(e) => setCategory(e.target.value)}>
              {INCIDENT_CATEGORIES.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
            </Select>
            <p className="text-xs text-muted-foreground">Used only for your own reference. The assistant does not classify complaints.</p>
          </div>
          {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
          <Button onClick={create} disabled={busy || !language} size="lg" className="w-full">Create and start recording</Button>
        </CardContent>
      </Card>
    </AppShell>
  );
}
