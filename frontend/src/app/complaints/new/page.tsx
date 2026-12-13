"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, Loader2 } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { ComplainantForm } from "@/components/complainant-form";
import { LanguageBar } from "@/components/language-bar";
import { Recorder, type RecorderControl } from "@/components/recorder";
import { RegistrationInfo } from "@/components/registration-info";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { ApiError, api } from "@/lib/api";
import type { Complainant, ComplaintDetail, Segment } from "@/lib/types";

/** Step 1: basic details. The officer records the questions and answers here (or types); the details fill in from
 * what the complainant says. No language to choose: it is detected and shown at the top to confirm. */
export default function NewComplaintPage() {
  const router = useRouter();
  const [c, setC] = useState<ComplaintDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [detected, setDetected] = useState<string | null>(null);
  const [filling, setFilling] = useState(false);
  const started = useRef(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    api.post<ComplaintDetail>("/complaints", {})
      .then(setC)
      .catch((e) => setError(e instanceof ApiError ? e.message : "Could not start a new complaint"));
  }, []);

  const fillFromConversation = async () => {
    if (!c) return;
    setFilling(true);
    try {
      const r = await api.post<{ complainant: Complainant; filled: string[] }>(`/complaints/${c.id}/complainant/from-conversation`, {});
      if (r.filled.length) setC((prev) => (prev ? { ...prev, complainant: r.complainant } : prev));
    } catch { /* keep what is there; the officer can type */ }
    finally { setFilling(false); }
  };
  const onSegment = (s: Segment) => {
    if (s.detected_language) setDetected(s.detected_language);
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(fillFromConversation, 2500);    // fill as the answers come in
  };
  // gender guessed from the complainant's voice: only into an empty field, marked for the officer to confirm
  const cRef = useRef(c);
  cRef.current = c;
  const onVoiceGender = async (g: string) => {
    const cur = cRef.current;
    if (!cur || (cur.complainant.gender ?? "").trim()) return;
    const next = { ...cur.complainant, gender: g,
                   prefilled: { ...(cur.complainant.prefilled ?? {}), gender: { value: g, quote: "", segment_id: "voice" } } };
    try {
      await api.put(`/complaints/${cur.id}/complainant`, next);
      setC((prev) => (prev ? { ...prev, complainant: next } : prev));
    } catch { /* the officer can type it */ }
  };
  // Next while still recording: stop first, wait for the last words and the details, then go on
  const recorder = useRef<RecorderControl | null>(null);
  const [leaving, setLeaving] = useState(false);
  const leavingRef = useRef(false);
  const goNext = () => { if (c) router.push(`/complaints/${c.id}/record`); };
  const next = () => {
    if (!recorder.current?.isActive()) return goNext();
    leavingRef.current = true;
    setLeaving(true);
    recorder.current.stop();
    setTimeout(() => { if (leavingRef.current) goNext(); }, 20000);   // never get stuck here
  };
  const onStopped = async () => {
    if (timer.current) clearTimeout(timer.current);
    await fillFromConversation();
    if (leavingRef.current) { leavingRef.current = false; goNext(); }
  };
  const reload = async () => { if (c) setC(await api.get<ComplaintDetail>(`/complaints/${c.id}`)); };

  return (
    <AppShell roles={["officer", "sho"]}>
      <div className="mx-auto max-w-3xl space-y-4">
        <div className="flex items-end justify-between gap-3">
          <h1 className="text-2xl font-bold">New complaint</h1>
          {c && <span className="font-mono text-sm text-muted-foreground">{c.reference_no}</span>}
        </div>
        {c && <RegistrationInfo c={c} />}
        {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
        {!c && !error && <p className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="h-4 w-4 animate-spin" /> Starting…</p>}
        {c && (
          <>
            {c.language_auto && detected && (
              <LanguageBar complaintId={c.id} detected={detected} onDone={() => { setDetected(null); void reload(); }} onError={setError} />
            )}
            <Recorder complaintId={c.id} language={c.narration_language} onSegment={onSegment}
                      onStopped={() => void onStopped()} control={recorder}
                      onVoiceGender={onVoiceGender} title="Ask for the basic details" />
            {filling && <p className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="h-4 w-4 animate-spin" /> Filling in the details…</p>}
            <ComplainantForm key={JSON.stringify(c.complainant)} complaintId={c.id} initial={c.complainant} />
            <Button size="lg" variant="brand" className="w-full" onClick={next} disabled={leaving}>
              {leaving ? <><Loader2 className="animate-spin" /> Stopping the recording and saving the details…</> : <>Next: what happened <ArrowRight /></>}
            </Button>
          </>
        )}
      </div>
    </AppShell>
  );
}
