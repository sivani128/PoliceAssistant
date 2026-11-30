"use client";

import { useState } from "react";
import { Trash2 } from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, api } from "@/lib/api";
import type { ComplaintOutcome, ComplaintSummary } from "@/lib/types";
import { cn } from "@/lib/utils";

const OPTIONS: { value: ComplaintOutcome; title: string; hint: string }[] = [
  { value: "converted", title: "Converted", hint: "The complaint was converted to an FIR (registered in CCTNS / on paper)." },
  { value: "not_converted", title: "Not converted", hint: "The complaint was not converted to an FIR (withdrawn, resolved, duplicate, not proceeded with, etc.)." },
];

/** Officer deletes an entry and records why. The app records the officer's decision; it never makes it. */
export function DeleteComplaintDialog({ complaint, onDeleted }: { complaint: ComplaintSummary; onDeleted: () => void }) {
  const [open, setOpen] = useState(false);
  const [outcome, setOutcome] = useState<ComplaintOutcome | null>(null);
  const [note, setNote] = useState("");
  const [ref, setRef] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const finalized = complaint.status === "finalized" || complaint.status === "purged";

  const reset = () => { setOutcome(null); setNote(""); setRef(""); setErr(null); };

  const submit = async () => {
    if (!outcome) return;
    setBusy(true);
    setErr(null);
    try {
      await api.post(`/complaints/${complaint.id}/delete`, { outcome, note, confirm_reference_no: ref });
      setOpen(false);
      reset();
      onDeleted();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Could not delete");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={(o) => { setOpen(o); if (!o) reset(); }}>
      <DialogTrigger asChild>
        <Button size="sm" variant="ghost" className="text-destructive hover:text-destructive" aria-label={`Delete ${complaint.reference_no}`}>
          <Trash2 /> Delete
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Delete entry <span className="font-mono">{complaint.reference_no}</span>?</DialogTitle>
          <DialogDescription>
            The transcript, drafts, translations, complainant details{finalized ? " and the finalized text" : ""} will be permanently
            destroyed. Only the reference number, your reason, and who deleted it and when are kept for the record.
          </DialogDescription>
        </DialogHeader>

        <fieldset className="space-y-2">
          <legend className="mb-1 text-sm font-medium">Reason *</legend>
          {OPTIONS.map((o) => (
            <label key={o.value}
                   className={cn("flex cursor-pointer items-start gap-3 rounded-md border p-3 text-sm",
                     outcome === o.value ? "border-primary bg-primary/5 ring-1 ring-primary" : "hover:bg-muted")}>
              <input type="radio" name="outcome" value={o.value} checked={outcome === o.value}
                     onChange={() => setOutcome(o.value)} className="mt-1 accent-[hsl(var(--primary))]" />
              <span><span className="font-semibold">{o.title}</span><br /><span className="text-muted-foreground">{o.hint}</span></span>
            </label>
          ))}
        </fieldset>

        <div className="space-y-1.5">
          <Label htmlFor="del-note">Note (optional)</Label>
          <Textarea id="del-note" rows={2} maxLength={300} value={note} onChange={(e) => setNote(e.target.value)}
                    placeholder="e.g. FIR no., or why it was not converted. Avoid personal details." />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="del-ref">Type <span className="font-mono">{complaint.reference_no}</span> to confirm</Label>
          <Input id="del-ref" value={ref} onChange={(e) => setRef(e.target.value)} autoComplete="off" />
        </div>
        {!finalized && (
          <Alert variant="warning"><AlertDescription>This complaint was never finalized.</AlertDescription></Alert>
        )}
        {err && <Alert variant="destructive"><AlertDescription>{err}</AlertDescription></Alert>}

        <DialogFooter>
          <Button variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
          <Button variant="destructive" disabled={busy || !outcome || ref !== complaint.reference_no} onClick={submit}>
            Delete permanently
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
