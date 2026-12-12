"use client";

import { CheckCircle2, CircleAlert, CircleDashed, HelpCircle, ShieldCheck } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { DraftContent, MissingField } from "@/lib/types";
import { cn } from "@/lib/utils";

/**
 * Right-hand side of the Statement page:
 *  1. Ready for read-back? (what is still pending)
 *  2. Missing crucial information (red)  — never guessed; ask the complainant
 *  3. Crucial information identified (green) — with the complainant's exact words, verified against the transcript
 */
export function MissingInfoPanel({
  content, readiness, language, disabled, onMissingChange, onHover,
}: {
  content: DraftContent; readiness: string[]; language: string; disabled?: boolean;
  onMissingChange: (m: MissingField[]) => void; onHover?: (ids: string[] | null) => void;
}) {
  const active = content.blocks.filter((b) => b.status !== "removed");
  const approved = active.filter((b) => b.status === "approved").length;
  const setStatus = (key: string, status: MissingField["status"]) =>
    onMissingChange(content.missing_fields.map((m) => (m.key === key ? { ...m, status } : m)));
  const missingOpen = content.missing_fields.filter((m) => m.status === "open");
  const missingDone = content.missing_fields.filter((m) => m.status !== "open");
  const identified = (content.checklist ?? []).filter((c) => c.verified);

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader className="pb-1"><CardTitle>Ready for read-back?</CardTitle></CardHeader>
        <CardContent className="space-y-2 text-sm">
          <p>Approved paragraphs: <b>{approved}/{active.length}</b></p>
          {readiness.length === 0 ? (
            <p className="flex items-center gap-1.5 font-medium text-success"><CheckCircle2 className="h-4 w-4" /> All checks passed</p>
          ) : (
            <ul className="space-y-1">
              {readiness.map((r) => <li key={r} className="flex gap-1.5 text-xs"><CircleDashed className="mt-0.5 h-3.5 w-3.5 shrink-0 text-destructive" />{r}</li>)}
            </ul>
          )}
        </CardContent>
      </Card>

      <Card className={cn(missingOpen.length > 0 ? "border-destructive/60" : "")}>
        <CardHeader className="pb-1">
          <CardTitle className="flex items-center gap-2 text-destructive">
            <CircleAlert className="h-4 w-4" /> Missing crucial information
            {missingOpen.length > 0 && <Badge variant="destructive">{missingOpen.length}</Badge>}
          </CardTitle>
          <CardDescription>Never guessed. Ask the complainant, then use “Add more details”.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-2">
          {content.missing_fields.length === 0 && <p className="text-sm text-muted-foreground">Nothing missing.</p>}
          {missingOpen.map((m) => (
            <div key={m.key} className="rounded-md border border-destructive/40 bg-destructive/5 p-2 text-sm">
              <div className="font-semibold text-destructive">{m.label}</div>
              {m.note && <p className="text-xs text-muted-foreground">{m.note}</p>}
              {m.has_placeholder ? (
                <p className="mt-1 text-xs">Marked <b>UNKNOWN</b> in the statement. Fill it in there, or record the answer below.</p>
              ) : (
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  <Button size="sm" variant="outline" className="h-7 text-xs" disabled={disabled} onClick={() => setStatus(m.key, "resolved")}>Answered · added</Button>
                  <Button size="sm" variant="outline" className="h-7 text-xs" disabled={disabled} onClick={() => setStatus(m.key, "not_applicable")}>Not known / not applicable</Button>
                </div>
              )}
            </div>
          ))}
          {missingDone.map((m) => (
            <div key={m.key} className="flex items-center justify-between rounded-md bg-muted/40 px-2 py-1 text-xs">
              <span><CheckCircle2 className="mr-1 inline h-3.5 w-3.5 text-success" />{m.label} — {m.status === "resolved" ? "answered" : "not known / not applicable"}</span>
              <Button size="sm" variant="ghost" className="h-6 text-[11px]" disabled={disabled} onClick={() => setStatus(m.key, "open")}>Re-open</Button>
            </div>
          ))}
        </CardContent>
      </Card>

      <Card className="border-success/50">
        <CardHeader className="pb-1">
          <CardTitle className="flex items-center gap-2 text-success">
            <ShieldCheck className="h-4 w-4" /> Crucial information identified
            {identified.length > 0 && <Badge variant="success">{identified.length}</Badge>}
          </CardTitle>
          <CardDescription>In the complainant’s own words, checked against what was said.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-1.5">
          {identified.length === 0 && <p className="text-sm text-muted-foreground">None identified yet.</p>}
          {identified.map((c) => (
            <div key={c.key} onMouseEnter={() => onHover?.(c.segment_id ? [c.segment_id] : null)} onMouseLeave={() => onHover?.(null)}
                 className="rounded-md border border-success/40 bg-success/5 px-2 py-1.5 text-sm">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-success">
                {c.status === "complainant_does_not_know" ? <HelpCircle className="h-3.5 w-3.5" /> : <CheckCircle2 className="h-3.5 w-3.5" />}
                {c.label}{c.status === "complainant_does_not_know" && <span className="font-normal text-muted-foreground"> · not known to the complainant</span>}
              </div>
              <p lang={language}>“{c.quote}”</p>
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}
