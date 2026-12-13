"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { Minus, Plus, Square, Volume2 } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { ComplaintHeader } from "@/components/complaint-header";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { ApiError, api } from "@/lib/api";
import { langBcp47, langName } from "@/lib/languages";
import type { ComplaintDetail, ReadbackOut } from "@/lib/types";
import { useComplaint } from "@/lib/use-complaint";
import { EnglishCheck, useStatementEnglish } from "@/components/statement-english";

export default function ReadbackPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { complaint: c, reload } = useComplaint(id);
  const [text, setText] = useState<string | null>(null);
  const [problems, setProblems] = useState<{ msg: string; list: string[] } | null>(null);
  const [heard, setHeard] = useState(false);
  const [attest, setAttest] = useState(false);
  const [size, setSize] = useState(1.25);
  const [speaking, setSpeaking] = useState(false);
  const [voice, setVoice] = useState<SpeechSynthesisVoice | null>(null);
  const [busy, setBusy] = useState(false);
  const started = useRef(false);
  const liveBlocks = (c?.draft?.content.blocks ?? []).filter((b) => b.status !== "removed");
  const english = useStatementEnglish(id, liveBlocks, c?.narration_language ?? "en");

  useEffect(() => {
    if (!c || started.current) return;
    if (c.status === "finalized" || c.status === "purged" || c.status === "deleted") { router.replace(`/complaints/${id}/finalize`); return; }
    started.current = true;
    if (c.status === "read_back" && c.draft) {
      setText(c.draft.content.blocks.filter((b) => b.status !== "removed").map((b) => b.text).join("\n\n"));
      return;
    }
    api.post<ReadbackOut>(`/complaints/${id}/readback/start`)
      .then((r) => { setText(r.text); reload(); })
      .catch((e) => setProblems({ msg: e instanceof ApiError ? e.message : "Not ready", list: e instanceof ApiError ? e.problemList : [] }));
  }, [c, id, router, reload]);

  // Text-to-speech, where the device has a voice for this language. Otherwise the officer reads aloud.
  useEffect(() => {
    if (!c || typeof window === "undefined" || !("speechSynthesis" in window)) return;
    const pick = () => {
      const want = langBcp47(c.narration_language).toLowerCase();
      const vs = window.speechSynthesis.getVoices();
      setVoice(vs.find((v) => v.lang.toLowerCase() === want) ?? vs.find((v) => v.lang.toLowerCase().startsWith(want.slice(0, 2))) ?? null);
    };
    pick();
    window.speechSynthesis.onvoiceschanged = pick;
    return () => { window.speechSynthesis.cancel(); };
  }, [c]);

  const speak = () => {
    if (!text || !voice) return;
    const u = new SpeechSynthesisUtterance(text);
    u.voice = voice;
    u.lang = voice.lang;
    u.rate = 0.9;
    u.onend = () => setSpeaking(false);
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(u);
    setSpeaking(true);
  };

  const finalize = async () => {
    setBusy(true);
    try {
      await api.post<ComplaintDetail>(`/complaints/${id}/finalize`, { readback_confirmed: heard, attestation: attest });
      router.push(`/complaints/${id}/finalize`);
    } catch (e) {
      setProblems({ msg: e instanceof ApiError ? e.message : "Could not finalize", list: e instanceof ApiError ? e.problemList : [] });
      setBusy(false);
    }
  };

  return (
    <AppShell roles={["officer", "sho"]}>
      {c && <ComplaintHeader c={c} step="readback" />}
      {problems && (
        <Alert variant="destructive" className="mb-4">
          <AlertTitle>{problems.msg}</AlertTitle>
          <AlertDescription>
            <ul className="list-disc pl-5">{problems.list.map((p) => <li key={p}>{p}</li>)}</ul>
            <Link href={`/complaints/${id}/review`} className="mt-2 inline-block underline">Back to review</Link>
          </AlertDescription>
        </Alert>
      )}
      {c && text && (
        <div className="grid gap-4 lg:grid-cols-[1fr_360px]">
          <Card>
            <CardHeader className="flex-row items-center justify-between space-y-0">
              <CardTitle>Read this to the complainant in {langName(c.narration_language)}</CardTitle>
              <div className="flex items-center gap-1">
                <Button size="icon" variant="outline" onClick={() => setSize((s) => Math.max(1, s - 0.125))} aria-label="Smaller text"><Minus /></Button>
                <Button size="icon" variant="outline" onClick={() => setSize((s) => Math.min(2, s + 0.125))} aria-label="Larger text"><Plus /></Button>
              </div>
            </CardHeader>
            <CardContent>
              <div lang={c.narration_language} className="narrative space-y-4" style={{ fontSize: `${size}rem` }}>
                {text.split("\n\n").map((p, i, all) => (
                  <div key={i}>
                    <p>{p}</p>
                    {all.length === liveBlocks.length && (
                      <div style={{ fontSize: "1rem" }}><EnglishCheck line={english.lines[liveBlocks[i].id]} busy={english.busy} /></div>
                    )}
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
          <div className="space-y-4">
            <Card>
              <CardHeader><CardTitle>Read aloud</CardTitle></CardHeader>
              <CardContent className="space-y-2 text-sm">
                {voice ? (
                  speaking
                    ? <Button variant="outline" onClick={() => { window.speechSynthesis.cancel(); setSpeaking(false); }}><Square /> Stop</Button>
                    : <Button variant="outline" onClick={speak}><Volume2 /> Play with device voice</Button>
                ) : (
                  <p className="text-muted-foreground">No {langName(c.narration_language)} voice is installed on this device. Please read the text aloud yourself.</p>
                )}
                <p className="text-xs text-muted-foreground">If the complainant wants any change, go back to Review. The complaint must then be read back again.</p>
                <Button asChild variant="ghost" size="sm"><Link href={`/complaints/${id}/review`}>Make a correction</Link></Button>
              </CardContent>
            </Card>
            <Card>
              <CardHeader><CardTitle>Confirm</CardTitle></CardHeader>
              <CardContent className="space-y-4 text-sm">
                <label className="flex items-start gap-3">
                  <Checkbox checked={heard} onCheckedChange={(v) => setHeard(v === true)} />
                  <span>The complaint was read over to the complainant in {langName(c.narration_language)}, and the complainant stated that it is correctly recorded.</span>
                </label>
                <label className="flex items-start gap-3">
                  <Checkbox checked={attest} onCheckedChange={(v) => setAttest(v === true)} />
                  <span>I have personally reviewed every paragraph. The text contains only what the complainant stated. I take responsibility for this record.</span>
                </label>
                <Button className="w-full" size="lg" disabled={!heard || !attest || busy} onClick={finalize}>Finalize complaint</Button>
                <p className="text-xs text-muted-foreground">After finalizing, the original text is locked. The complainant signs the printed copy.</p>
              </CardContent>
            </Card>
          </div>
        </div>
      )}
    </AppShell>
  );
}
