"use client";

import { useEffect, useState } from "react";
import { Copy, Loader2, MessageCircle } from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError, api } from "@/lib/api";

type WaOut = { phone: string | null; phone_display: string | null; phone_on_record: string; text: string; long: boolean; url: string | null };

/** Send the finalized complaint to the complainant on WhatsApp (click-to-chat: the officer presses Send). */
export function WhatsAppDialog({ complaintId, phoneOnRecord }: { complaintId: string; phoneOnRecord?: string }) {
  const [open, setOpen] = useState(false);
  const [phone, setPhone] = useState(phoneOnRecord ?? "");
  const [preview, setPreview] = useState<WaOut | null>(null);
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!open) return;
    setErr(null); setConsent(false); setCopied(false);
    api.post<WaOut>(`/complaints/${complaintId}/export/whatsapp`, { send: false })
      .then((r) => { setPreview(r); if (!phone) setPhone(r.phone_on_record); })
      .catch((e) => setErr(e instanceof ApiError ? e.message : "Could not prepare the message"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, complaintId]);

  const send = async () => {
    setBusy(true); setErr(null);
    const win = window.open("", "_blank"); // opened now so the browser does not block it as a pop-up
    try {
      const r = await api.post<WaOut>(`/complaints/${complaintId}/export/whatsapp`, { phone, send: true });
      if (!r.url) throw new Error("Enter a valid mobile number");
      if (win) win.location.href = r.url; else window.location.href = r.url;
    } catch (e) {
      win?.close();
      setErr(e instanceof ApiError ? e.message : e instanceof Error ? e.message : "Failed");
    } finally { setBusy(false); }
  };

  const copy = async () => {
    if (!preview) return;
    try { await navigator.clipboard.writeText(preview.text); setCopied(true); } catch { setErr("Copy failed: select the text and copy it"); }
  };

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild><Button variant="outline"><MessageCircle /> Send to complainant on WhatsApp</Button></DialogTrigger>
      <DialogContent className="max-w-xl">
        <DialogHeader>
          <DialogTitle>Send a copy on WhatsApp</DialogTitle>
          <DialogDescription>
            Opens WhatsApp with the finalized complaint filled in. Check the number, then press Send in WhatsApp from
            the station&apos;s account. Only the original and verified translations are included.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <div className="space-y-1.5">
            <Label htmlFor="wa-phone">Complainant&apos;s WhatsApp number</Label>
            <Input id="wa-phone" inputMode="tel" maxLength={24} placeholder="10-digit mobile number" value={phone}
                   onChange={(e) => setPhone(e.target.value)} autoComplete="off" />
            {preview && !preview.phone_on_record && <p className="text-xs text-muted-foreground">No number was recorded for this complainant. Type it here.</p>}
          </div>
          <div className="space-y-1.5">
            <Label>Message</Label>
            {preview ? (
              <pre className="max-h-56 overflow-auto whitespace-pre-wrap rounded-lg border bg-muted/30 p-3 font-sans text-sm leading-relaxed">{preview.text}</pre>
            ) : !err && <p className="text-sm text-muted-foreground"><Loader2 className="inline h-4 w-4 animate-spin" /> Preparing…</p>}
            {preview?.long && <p className="text-xs text-muted-foreground">This is a long message. If WhatsApp does not show all of it, use Copy text and paste it into the chat.</p>}
          </div>
          <label className="flex items-start gap-2 text-sm">
            <Checkbox checked={consent} onCheckedChange={(v) => setConsent(v === true)} className="mt-0.5" />
            <span>The complainant agreed to receive this copy on WhatsApp at this number.</span>
          </label>
          {err && <Alert variant="destructive"><AlertDescription>{err}</AlertDescription></Alert>}
        </div>
        <DialogFooter className="gap-2">
          <Button variant="ghost" onClick={copy} disabled={!preview}><Copy /> {copied ? "Copied" : "Copy text"}</Button>
          <Button onClick={send} disabled={!consent || !phone.trim() || busy || !preview}>
            {busy ? <Loader2 className="animate-spin" /> : <MessageCircle />} Open WhatsApp
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
