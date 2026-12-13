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
import { INCIDENT_CATEGORIES, LANGUAGES, langName, langNative } from "@/lib/languages";
import { saveComplainantLanguage } from "@/lib/complainant-language";
import { SpeakButton, VoicePick, type VoicePickResult } from "@/components/voice-pick";
import type { ComplaintDetail } from "@/lib/types";

export default function NewComplaintPage() {
  const router = useRouter();
  const [language, setLanguage] = useState("");   // no default: the officer must choose
  const [category, setCategory] = useState("");
  const [complainantLanguage, setComplainantLanguage] = useState("");   // "" = detect automatically
  const [same, setSame] = useState(false);   // statement language = complainant's language

  const chooseComplainantLanguage = (code: string) => {
    setComplainantLanguage(code);
    if (!code) setSame(false);
    else if (same) setLanguage(code);
  };
  const toggleSame = (checked: boolean) => {
    setSame(checked && !!complainantLanguage);
    if (checked && complainantLanguage) setLanguage(complainantLanguage);
  };
  const chooseStatementLanguage = (code: string) => {
    setLanguage(code);
    if (code !== complainantLanguage) setSame(false);
  };
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [langHeard, setLangHeard] = useState<VoicePickResult | null>(null);
  const [stmtHeard, setStmtHeard] = useState<VoicePickResult | null>(null);
  const [matterHeard, setMatterHeard] = useState<VoicePickResult | null>(null);

  const onComplainantVoice = (r: VoicePickResult) => {
    setLangHeard(r);
    if (r.language) chooseComplainantLanguage(r.language);
  };
  const onStatementVoice = (r: VoicePickResult) => {
    setStmtHeard(r);
    if (r.language) chooseStatementLanguage(r.language);
  };
  const onMatterVoice = (r: VoicePickResult) => {
    setMatterHeard(r);
    if (r.category) setCategory(r.category);
  };
  const catLabel = (v: string) => INCIDENT_CATEGORIES.find((c) => c.value === v)?.label ?? v;

  const create = async () => {
    setBusy(true);
    try {
      const c = await api.post<ComplaintDetail>("/complaints", { narration_language: language, incident_category: category || null });
      saveComplainantLanguage(c.id, complainantLanguage);
      router.push(`/complaints/${c.id}/record`);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not create complaint");
      setBusy(false);
    }
  };

  return (
    <AppShell roles={["officer", "sho"]}>
      <Card className="mx-auto max-w-2xl overflow-hidden">
        <div className="h-1 bg-brand" />
        <CardHeader className="pb-3">
          <CardTitle className="text-2xl font-bold">New complaint</CardTitle>
          <CardDescription>Choose the complainant’s language and the language the statement should be written in.
            Speech in any other language is converted into the statement language. You can change it later, before finalizing.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-5">
          <div className="space-y-1.5 rounded-xl border bg-muted/30 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <Label htmlFor="clang" className="flex items-center gap-2 text-sm font-semibold"><Step n={1} /> Complainant’s language</Label>
              <VoicePick purpose="language" label="Complainant speaks" onResult={onComplainantVoice} />
            </div>
            <Select id="clang" value={complainantLanguage} onChange={(e) => chooseComplainantLanguage(e.target.value)}>
              <option value="">Not sure — detect automatically</option>
              {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.name} — {l.native}</option>)}
            </Select>
            <p className="text-xs text-muted-foreground">The language the complainant speaks, if it differs from the statement
              (for example a Punjabi-speaking complainant at a Tamil Nadu station). Every utterance is still detected
              automatically, so you can speak your own language; this is used when detection is unsure.</p>
            <p className="text-xs text-muted-foreground"><b>If the complainant cannot read:</b> tap <i>Complainant speaks</i> and ask
              them to say one sentence in their own language, for example their name and village. They can also just say the
              language’s name.</p>
            {langHeard && (
              <div className="rounded-md border bg-muted/30 p-2 text-sm">
                {langHeard.heard && <p className="text-xs text-muted-foreground">Heard: “{langHeard.heard}”</p>}
                {langHeard.language ? (
                  <div className="flex flex-wrap items-center gap-2">
                    <span>Selected: <b className="text-base" lang={langHeard.language}>{langNative(langHeard.language)}</b> ({langName(langHeard.language)}).
                      Ask the complainant to confirm.</span>
                    <SpeakButton text={langNative(langHeard.language)} lang={langHeard.language} />
                  </div>
                ) : <p>Could not tell the language. Try once more, or choose from the list.</p>}
              </div>
            )}
          </div>
          <div className="space-y-1.5 rounded-xl border bg-muted/30 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <Label htmlFor="lang" className="flex items-center gap-2 text-sm font-semibold"><Step n={2} /> Statement language *</Label>
              <VoicePick purpose="language" label="Say the language" onResult={onStatementVoice} />
            </div>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" className="h-4 w-4 accent-primary" checked={same} disabled={!complainantLanguage}
                     onChange={(e) => toggleSame(e.target.checked)} />
              Same as the complainant’s language
            </label>
            <Select id="lang" value={language} onChange={(e) => chooseStatementLanguage(e.target.value)}>
              <option value="" disabled>Select a language…</option>
              {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.name} — {l.native}</option>)}
            </Select>
            {stmtHeard && !stmtHeard.language && <p className="text-xs text-destructive">Could not tell which language. Say just its name, for example “Marathi”, or choose from the list.</p>}
          </div>
          <div className="space-y-1.5 rounded-xl border bg-muted/30 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <Label htmlFor="cat" className="flex items-center gap-2 text-sm font-semibold"><Step n={3} /> Type of matter <span className="font-normal text-muted-foreground">(optional, chosen by you)</span></Label>
              <VoicePick purpose="matter" label="Complainant says what happened" onResult={onMatterVoice}
                         language={complainantLanguage || language || undefined} />
            </div>
            <Select id="cat" value={category} onChange={(e) => setCategory(e.target.value)}>
              {INCIDENT_CATEGORIES.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
            </Select>
            <p className="text-xs text-muted-foreground">Used only for your own reference. The assistant does not classify complaints.
              Choose the complainant’s language first, then ask them to say a short sentence, for example
              “मेरी बाइक चोरी हो गई”.</p>
            {matterHeard && (
              <div className="rounded-md border bg-muted/30 p-2 text-sm">
                {matterHeard.heard && <p className="text-xs text-muted-foreground">Heard: “{matterHeard.heard}”</p>}
                {matterHeard.category ? (
                  <p>Suggested: <b>{catLabel(matterHeard.category)}</b>{matterHeard.clear ? "" : " (not certain)"}. Check it and change it if needed.</p>
                ) : <p>Could not suggest a type. Choose from the list.</p>}
              </div>
            )}
          </div>
          {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
          <Button onClick={create} disabled={busy || !language} size="lg" variant="brand" className="w-full">Create and start recording</Button>
        </CardContent>
      </Card>
    </AppShell>
  );
}

function Step({ n }: { n: number }) {
  return <span className="grid h-6 w-6 place-items-center rounded-full bg-primary text-[11px] font-bold text-primary-foreground">{n}</span>;
}
