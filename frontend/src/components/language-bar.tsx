"use client";

import { useState } from "react";
import { Check, Languages, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/input";
import { ApiError, api } from "@/lib/api";
import { LANGUAGES, langName, langNative } from "@/lib/languages";

/** The language identified from the conversation, shown quietly at the top for the officer to confirm or change. */
export function LanguageBar({ complaintId, detected, onDone, onError }: {
  complaintId: string; detected: string; onDone: () => void; onError?: (msg: string) => void;
}) {
  const [busy, setBusy] = useState(false);
  const set = async (lang: string) => {
    setBusy(true);
    try { await api.patch(`/complaints/${complaintId}/language`, { narration_language: lang }); onDone(); }
    catch (e) { onError?.(e instanceof ApiError ? e.message : "Could not set the language"); }
    finally { setBusy(false); }
  };
  return (
    <div className="mb-4 flex flex-wrap items-center gap-3 rounded-xl border border-brand/40 bg-brand/5 px-4 py-2.5 text-sm" data-testid="language-detected">
      <Languages className="h-4 w-4 text-brand" />
      <span>Language detected: <b>{langName(detected)}</b> <span lang={detected}>— {langNative(detected)}</span></span>
      <Button size="sm" variant="brand" disabled={busy} onClick={() => set(detected)}>
        {busy ? <Loader2 className="animate-spin" /> : <Check />} Confirm
      </Button>
      <Select aria-label="Change language" className="h-8 w-44 text-xs" value="" disabled={busy}
              onChange={(e) => e.target.value && set(e.target.value)}>
        <option value="">Change…</option>
        {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.name} — {l.native}</option>)}
      </Select>
    </div>
  );
}
