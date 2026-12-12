"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { BadgeCheck, FileDown, FileJson, FileText, Languages, Loader2, Printer, Trash2 } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { ComplaintHeader } from "@/components/complaint-header";
import { FlagList } from "@/components/flag-list";
import { WhatsAppDialog } from "@/components/whatsapp-dialog";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, api, downloadFile } from "@/lib/api";
import { langName } from "@/lib/languages";
import type { ComplaintDetail, Translation } from "@/lib/types";
import { fmtDateTime } from "@/lib/utils";
import { useComplaint } from "@/lib/use-complaint";

function TranslationPanel({ c, lang, initial, onChange }: { c: ComplaintDetail; lang: string; initial?: Translation; onChange: () => void }) {
  const [t, setT] = useState<Translation | undefined>(initial);
  const [text, setText] = useState(initial?.text ?? "");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const isOwner = true; // server enforces ownership

  useEffect(() => { setT(initial); setText(initial?.text ?? ""); }, [initial]);

  const run = async (fn: () => Promise<Translation>) => {
    setBusy(true); setErr(null);
    try { const r = await fn(); setT(r); setText(r.text); onChange(); }
    catch (e) { setErr(e instanceof ApiError ? e.message : "Failed"); }
    finally { setBusy(false); }
  };
  const blocking = t?.flags.filter((f) => f.severity === "blocking" && !f.acknowledged) ?? [];

  if (!t) {
    return (
      <div className="space-y-2">
        <p className="text-sm text-muted-foreground">Generated from the finalized original. You must check and verify it before it is printed.</p>
        <Button disabled={busy} onClick={() => run(() => api.post<Translation>(`/complaints/${c.id}/translations/${lang}`))}>
          {busy ? <Loader2 className="animate-spin" /> : <Languages />} Generate {langName(lang)} translation
        </Button>
        {err && <Alert variant="destructive"><AlertDescription>{err}</AlertDescription></Alert>}
      </div>
    );
  }
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        {t.verified ? <Badge variant="success"><BadgeCheck className="h-3 w-3" /> Verified by officer {fmtDateTime(t.verified_at)}</Badge>
                    : <Badge variant="warning">Not verified — will not be printed</Badge>}
        {t.edited_by_officer && <Badge variant="outline">Edited by officer</Badge>}
      </div>
      <Textarea lang={lang} rows={12} className="narrative" value={text} onChange={(e) => setText(e.target.value)} disabled={busy || !isOwner} />
      <FlagList flags={t.flags} />
      {err && <Alert variant="destructive"><AlertDescription>{err}</AlertDescription></Alert>}
      <div className="flex flex-wrap gap-2">
        {text !== t.text && <Button variant="outline" disabled={busy} onClick={() => run(() => api.put<Translation>(`/complaints/${c.id}/translations/${lang}`, { text }))}>Save changes</Button>}
        {!t.verified && text === t.text && (
          <Button variant="success" disabled={busy} onClick={() => {
            if (blocking.length && !confirm(`${blocking.length} check(s) need attention. Confirm you compared the translation with the original and it is correct?`)) return;
            run(() => api.post<Translation>(`/complaints/${c.id}/translations/${lang}/verify`, { acknowledge_flags: blocking.length > 0 }));
          }}><BadgeCheck /> I have checked this translation against the original</Button>
        )}
        <Button variant="ghost" disabled={busy} onClick={() => confirm("Replace with a new machine translation?") && run(() => api.post<Translation>(`/complaints/${c.id}/translations/${lang}`))}>Re-generate</Button>
      </div>
    </div>
  );
}

function PurgeDialog({ c, onDone }: { c: ComplaintDetail; onDone: () => void }) {
  const [reason, setReason] = useState("Complaint finalized and printed; working draft no longer required");
  const [ref, setRef] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const submit = async () => {
    try {
      await api.post(`/complaints/${c.id}/purge`, { reason, confirm_reference_no: ref });
      setOpen(false);
      onDone();
    } catch (e) { setErr(e instanceof ApiError ? e.message : "Failed"); }
  };
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild><Button variant="destructive"><Trash2 /> Delete working draft</Button></DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Delete working draft?</DialogTitle>
          <DialogDescription>
            This permanently deletes the transcript and all draft versions, and destroys their encryption key so that
            backups cannot be read either. The finalized complaint, translations and audit log are kept. This cannot be undone.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <div className="space-y-1.5"><Label htmlFor="r">Reason</Label><Input id="r" value={reason} onChange={(e) => setReason(e.target.value)} /></div>
          <div className="space-y-1.5"><Label htmlFor="cr">Type the reference number <span className="font-mono">{c.reference_no}</span> to confirm</Label>
            <Input id="cr" value={ref} onChange={(e) => setRef(e.target.value)} autoComplete="off" /></div>
          {err && <Alert variant="destructive"><AlertDescription>{err}</AlertDescription></Alert>}
        </div>
        <DialogFooter>
          <Button variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
          <Button variant="destructive" disabled={ref !== c.reference_no || reason.trim().length < 5} onClick={submit}>Delete permanently</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export default function FinalizePage() {
  const { id } = useParams<{ id: string }>();
  const { complaint: c, reload } = useComplaint(id);
  const [translations, setTranslations] = useState<Translation[]>([]);
  const [exportErr, setExportErr] = useState<string | null>(null);

  const loadT = useCallback(() => api.get<Translation[]>(`/complaints/${id}/translations`).then(setTranslations).catch(() => {}), [id]);
  useEffect(() => { loadT(); }, [loadT]);

  if (!c) return <AppShell roles={["officer", "sho"]}><p className="text-muted-foreground">Loading…</p></AppShell>;
  if (c.status === "deleted") {
    return <AppShell roles={["officer", "sho"]}><ComplaintHeader c={c} step="finalize" />
      <Alert><AlertDescription>This entry was deleted on {fmtDateTime(c.deleted_at)} ({c.outcome === "converted" ? "converted to FIR" : "not converted"}). Its content no longer exists.</AlertDescription></Alert></AppShell>;
  }
  if (c.status !== "finalized" && c.status !== "purged") {
    return <AppShell roles={["officer", "sho"]}><ComplaintHeader c={c} step="finalize" />
      <Alert variant="warning"><AlertDescription>This complaint is not finalized yet. <Link className="underline" href={`/complaints/${id}/readback`}>Go to read-back</Link>.</AlertDescription></Alert></AppShell>;
  }
  const targets = (["hi", "en"] as const).filter((l) => l !== c.narration_language);
  const fileBase = `complaint_${c.reference_no.replace(/\//g, "-")}`;
  const dl = (fmt: string, ext: string) => downloadFile(`/complaints/${id}/export/${fmt}`, `${fileBase}.${ext}`).catch((e) => setExportErr(e.message));

  return (
    <AppShell roles={["officer", "sho"]}>
      <ComplaintHeader c={c} step="finalize" />
      <div className="grid gap-4 lg:grid-cols-[1fr_340px]">
        <Card>
          <CardHeader>
            <CardTitle>Complaint text</CardTitle>
            <CardDescription>Finalized {fmtDateTime(c.finalized_at)} · SHA-256 <span className="font-mono">{c.final_text_sha256?.slice(0, 16)}…</span></CardDescription>
          </CardHeader>
          <CardContent>
            <Tabs defaultValue="orig">
              <TabsList>
                <TabsTrigger value="orig">{langName(c.narration_language)} (original)</TabsTrigger>
                {targets.map((l) => {
                  const t = translations.find((x) => x.language === l);
                  return <TabsTrigger key={l} value={l}>{langName(l)} {t?.verified ? "✓" : ""}</TabsTrigger>;
                })}
              </TabsList>
              <TabsContent value="orig">
                <div lang={c.narration_language} className="narrative space-y-3 rounded-md border bg-muted/30 p-4">
                  {(c.final_text ?? "").split("\n\n").map((p, i) => <p key={i}>{p}</p>)}
                </div>
                <p className="mt-2 text-xs text-muted-foreground">Locked. The original cannot be edited after finalization.</p>
              </TabsContent>
              {targets.map((l) => (
                <TabsContent key={l} value={l}>
                  <TranslationPanel c={c} lang={l} initial={translations.find((x) => x.language === l)} onChange={loadT} />
                </TabsContent>
              ))}
            </Tabs>
          </CardContent>
        </Card>
        <div className="space-y-4">
          <Card>
            <CardHeader><CardTitle>Export</CardTitle><CardDescription>Includes the original and verified translations only.</CardDescription></CardHeader>
            <CardContent className="grid gap-2">
              <Button variant="outline" onClick={() => dl("pdf", "pdf")}><FileDown /> PDF</Button>
              <Button variant="outline" onClick={() => dl("docx", "docx")}><FileText /> Word (DOCX)</Button>
              <Button variant="outline" asChild><Link href={`/complaints/${id}/print`}><Printer /> Print</Link></Button>
              <Button variant="outline" onClick={() => dl("json", "json")}><FileJson /> CCTNS-ready JSON</Button>
              <WhatsAppDialog complaintId={id} phoneOnRecord={c.complainant?.phone} />
              {exportErr && <Alert variant="destructive"><AlertDescription>{exportErr}</AlertDescription></Alert>}
              <p className="text-xs text-muted-foreground">The complainant signs the printed copy. There is no digital signature in this version.</p>
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Working draft</CardTitle></CardHeader>
            <CardContent className="space-y-2 text-sm">
              {c.status === "purged" ? (
                <p className="text-muted-foreground">Transcript and draft versions were deleted on {fmtDateTime(c.purged_at)}.</p>
              ) : (
                <>
                  <p className="text-muted-foreground">Transcript and {c.draft?.version ?? 0} draft version(s) are still stored (encrypted).</p>
                  <PurgeDialog c={c} onDone={reload} />
                </>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </AppShell>
  );
}
