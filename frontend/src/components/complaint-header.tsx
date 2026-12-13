"use client";
import { useState } from "react";
import { Loader2 } from "lucide-react";
import { StatusBadge } from "@/components/status-badge";
import { Select } from "@/components/ui/input";
import { WorkflowSteps } from "@/components/workflow-steps";
import { CategorySelect, RegistrationInfo } from "@/components/registration-info";
import { ApiError, api } from "@/lib/api";
import { INCIDENT_CATEGORIES, LANGUAGES, langName, langNative } from "@/lib/languages";
import type { ComplaintDetail } from "@/lib/types";

const EDITABLE = ["recording", "review", "read_back"];

/** Reference, status, the statement language (changeable before finalization) and the workflow steps. */
export function ComplaintHeader({ c, step, actions, onLanguageChanged }: {
  c: ComplaintDetail; step: string; actions?: React.ReactNode; onLanguageChanged?: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const canChange = !!onLanguageChanged && EDITABLE.includes(c.status);

  const change = async (lang: string) => {
    if (lang === "auto" || (lang === c.narration_language && !c.language_auto)) return;
    const what = c.language_auto
      ? `Write the statement in ${langName(lang)}? Everything heard so far will be converted into it.`
      : c.draft
      ? `Write the statement in ${langName(lang)} instead of ${langName(c.narration_language)}? Everything heard will be converted and the statement re-created (earlier versions stay in History).`
      : `Write the statement in ${langName(lang)} instead of ${langName(c.narration_language)}?`;
    if (!confirm(what)) return;
    setBusy(true);
    try {
      await api.patch(`/complaints/${c.id}/language`, { narration_language: lang });
      onLanguageChanged?.();
    } catch (e) {
      alert(e instanceof ApiError ? e.message : "Could not change the language");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="no-print mb-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <div>
            <p className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">Complaint reference</p>
            <h1 className="font-mono text-2xl font-bold tracking-tight">{c.reference_no}</h1>
          </div>
          <StatusBadge status={c.status} />
          {canChange ? (
            <label className="flex items-center gap-2 text-sm">
              <span className="text-muted-foreground">Statement language:</span>
              <Select className="h-9 w-52" value={c.language_auto ? "auto" : c.narration_language} disabled={busy} onChange={(e) => change(e.target.value)}>
                {c.language_auto && <option value="auto">Detect from conversation</option>}
                {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.name} — {l.native}</option>)}
              </Select>
              {busy && <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" />}
            </label>
          ) : (
            <span className="text-sm text-muted-foreground">Statement language: {langName(c.narration_language)} ({langNative(c.narration_language)})</span>
          )}
        </div>
        <div className="flex flex-wrap gap-2">{actions}</div>
      </div>
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border bg-card px-4 py-2.5">
        {EDITABLE.includes(c.status)
          ? <CategorySelect key={c.incident_category ?? ""} complaintId={c.id} value={c.incident_category} />
          : <span className="text-sm"><span className="text-muted-foreground">Type of matter:</span>{" "}
              {INCIDENT_CATEGORIES.find((x) => x.value === (c.incident_category ?? ""))?.label ?? "Not selected"}</span>}
        <RegistrationInfo c={c} />
      </div>
      <WorkflowSteps id={c.id} status={c.status} current={step} />
    </div>
  );
}
