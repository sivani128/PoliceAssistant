"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { Check, Languages, Loader2, Sparkles } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { ComplaintHeader } from "@/components/complaint-header";
import { Recorder } from "@/components/recorder";
import { StoryBoard } from "@/components/story-board";
import { TranscriptPanel } from "@/components/transcript-panel";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ApiError, api } from "@/lib/api";
import { LANGUAGES, langName, langNative } from "@/lib/languages";
import { Select } from "@/components/ui/input";
import type { Draft, Segment } from "@/lib/types";
import { useComplaint } from "@/lib/use-complaint";

/** Step 1: listen. On Stop, the statement is prepared automatically (step 2). */
export default function RecordPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { complaint: c, error, reload } = useComplaint(id);
  const [segments, setSegments] = useState<Segment[]>([]);
  const [preparing, setPreparing] = useState(false);
  const [genError, setGenError] = useState<string | null>(null);

  useEffect(() => {
    if (!c) return;
    if (c.status === "finalized" || c.status === "purged" || c.status === "deleted") router.replace(`/complaints/${id}/finalize`);
    setSegments(c.segments);
  }, [c, id, router]);

  const prepareStatement = async () => {
    if (!c) return;
    setPreparing(true);
    setGenError(null);
    try {
      if (c.draft) {
        try { await api.post<Draft>(`/complaints/${id}/draft/incorporate`); }
        catch (e) { if (!(e instanceof ApiError && e.status === 422)) throw e; }   // nothing new to add
      } else {
        await api.post<Draft>(`/complaints/${id}/draft/generate`);
      }
      router.push(`/complaints/${id}/review`);
    } catch (e) {
      setGenError(e instanceof ApiError ? e.message : "Could not prepare the statement. Try the button again.");
      setPreparing(false);
    }
  };

  const [detected, setDetected] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  useEffect(() => { if (c) setDetected(c.language_auto ? c.detected_language ?? null : null); }, [c]);
  const upsert = (s: Segment) => {
    if (s.detected_language) setDetected(s.detected_language);
    setSegments((prev) => (prev.some((x) => x.id === s.id) ? prev.map((x) => (x.id === s.id ? s : x)) : [...prev, s]));
  };
  // the officer confirms (or changes) the language Sarvam/Whisper identified; everything heard is converted into it
  const confirmLanguage = async (lang: string) => {
    setConfirming(true);
    try { await api.patch(`/complaints/${id}/language`, { narration_language: lang }); setDetected(null); reload(); }
    catch (e) { setGenError(e instanceof ApiError ? e.message : "Could not set the language"); }
    finally { setConfirming(false); }
  };

  return (
    <AppShell roles={["officer", "sho"]}>
      {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
      {c && (
        <>
          <ComplaintHeader c={c} step="record" onLanguageChanged={reload} actions={
            c.draft ? <Button variant="outline" onClick={() => router.push(`/complaints/${id}/review`)}>Go to statement</Button> : null
          } />
          {c.stt_note && <Alert variant="warning" className="mb-4"><AlertDescription>{c.stt_note}</AlertDescription></Alert>}
          {c.language_auto && detected && (
            <div className="mb-4 flex flex-wrap items-center gap-3 rounded-xl border border-brand/40 bg-brand/5 px-4 py-2.5 text-sm" data-testid="language-detected">
              <Languages className="h-4 w-4 text-brand" />
              <span>Language detected: <b>{langName(detected)}</b> <span lang={detected}>— {langNative(detected)}</span></span>
              <Button size="sm" variant="brand" disabled={confirming} onClick={() => confirmLanguage(detected)}>
                {confirming ? <Loader2 className="animate-spin" /> : <Check />} Confirm
              </Button>
              <Select aria-label="Change language" className="h-8 w-44 text-xs" value="" disabled={confirming}
                      onChange={(e) => e.target.value && confirmLanguage(e.target.value)}>
                <option value="">Change…</option>
                {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.name} — {l.native}</option>)}
              </Select>
            </div>
          )}
          {preparing && (
            <div className="fixed inset-0 z-50 flex items-center justify-center bg-background/80 backdrop-blur-sm">
              <div className="flex items-center gap-3 rounded-lg border bg-card p-6 shadow-lg">
                <Loader2 className="h-6 w-6 animate-spin text-primary" />
                <div>
                  <p className="font-semibold">Preparing the statement…</p>
                  <p className="text-sm text-muted-foreground">Writing it in first person, filling the complainant details, checking every fact.</p>
                </div>
              </div>
            </div>
          )}
          <div className="grid gap-4 lg:grid-cols-2">
            <div className="space-y-4">
              <Recorder complaintId={id} language={c.narration_language} onSegment={upsert} onStopped={prepareStatement}
                        title="Listen to the complaint"
                        description={`Press Start and talk with the complainant as you normally would. When you press Stop, the statement is prepared automatically in ${langName(c.narration_language)}. Audio is not stored.`} />
            </div>
            <div className="space-y-4">
            <StoryBoard complaintId={id} segments={segments} language={c.narration_language} />
            <Card>
              <CardHeader>
                <CardTitle>What was heard</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <TranscriptPanel complaintId={id} segments={segments} language={c.narration_language}
                                 onChange={(list) => {
                                   const d = [...list].reverse().find((x) => x.detected_language)?.detected_language;
                                   if (d) setDetected(d);
                                   setSegments(list);
                                 }} />
                {genError && <Alert variant="destructive"><AlertDescription>{genError}</AlertDescription></Alert>}
                <Button size="lg" variant="outline" className="w-full" onClick={prepareStatement} disabled={preparing || segments.length === 0}>
                  <Sparkles /> {c.draft ? "Update the statement" : "Prepare the statement now"}
                </Button>
              </CardContent>
            </Card>
            </div>
          </div>
        </>
      )}
    </AppShell>
  );
}
