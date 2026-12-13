"use client";

import { CalendarDays, CheckCircle2, CircleAlert, CircleDashed, HelpCircle, MessageSquareText, ShieldCheck } from "lucide-react";
import { SpeakButton } from "@/components/voice-pick";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { DraftContent, MissingField } from "@/lib/types";
import { cn } from "@/lib/utils";

/**
 * Right-hand side of the Statement page:
 *  1. Ready for read-back? (what is still pending)
 *  2. Missing crucial information (red) — essential first for this type of matter, each with a question to ask.
 *     Never guessed.
 *  3. Crucial information identified (green) — the complainant's exact words, checked against the transcript.
 *     The incident date is also shown as a calendar date calculated from those words.
 */
export function MissingInfoPanel({
  content, readiness, language, disabled, onMissingChange, onHover,
}: {
  content: DraftContent; readiness: string[]; language: string; disabled?: boolean;
  onMissingChange: (m: MissingField[]) => void; onHover?: (ids: string[] | null) => void;
}) {
  const active = content.blocks.filter((b) => b.status !== "removed" && !b.addition);
  const approved = active.filter((b) => b.status === "approved").length;
  const setStatus = (key: string, status: MissingField["status"]) =>
    onMissingChange(content.missing_fields.map((m) => (m.key === key ? { ...m, status } : m)));
  const missingOpen = content.missing_fields.filter((m) => m.status === "open");
  const essentialOpen = missingOpen.filter((m) => (m.importance ?? "essential") === "essential");
  const usefulOpen = missingOpen.filter((m) => m.importance === "useful");
  const missingDone = content.missing_fields.filter((m) => m.status !== "open");
  const identified = (content.checklist ?? []).filter((c) => c.verified);
  const when = content.incident_date;
  const pct = active.length ? Math.round((approved / active.length) * 100) : 0;

  const missingCard = (m: MissingField) => (
    <div key={m.key} className={cn("rounded-lg border p-2.5 text-sm",
      (m.importance ?? "essential") === "essential" ? "border-destructive/40 bg-destructive/5" : "border-amber-300 bg-amber-50/70")}>
      <div className="flex items-start justify-between gap-2">
        <div className={cn("font-semibold", (m.importance ?? "essential") === "essential" ? "text-destructive" : "text-amber-800")}>{m.label}</div>
        {m.importance === "useful" && <Badge variant="outline" className="shrink-0 text-[10px]">useful</Badge>}
      </div>
      {m.question ? (
        <div className="mt-1 flex items-start gap-1.5 rounded-md bg-background/80 px-2 py-1.5">
          <MessageSquareText className="mt-0.5 h-3.5 w-3.5 shrink-0 text-muted-foreground" />
          <p lang={language} className="flex-1 text-[0.9rem]"><span className="text-xs text-muted-foreground">Ask: </span>{m.question}</p>
          <SpeakButton text={m.question} lang={language} compact />
        </div>
      ) : m.note && <p className="text-xs text-muted-foreground">{m.note}</p>}
      {m.has_placeholder ? (
        <p className="mt-1 text-xs">Marked <b>UNKNOWN</b> in the statement. Fill it in there, or record the answer below.</p>
      ) : (
        <div className="mt-1.5 flex flex-wrap gap-1.5">
          <Button size="sm" variant="outline" className="h-7 text-xs" disabled={disabled} onClick={() => setStatus(m.key, "resolved")}>Answered · added</Button>
          <Button size="sm" variant="outline" className="h-7 text-xs" disabled={disabled} onClick={() => setStatus(m.key, "not_applicable")}>Not known / not applicable</Button>
        </div>
      )}
    </div>
  );

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader className="pb-1"><CardTitle>Ready for read-back?</CardTitle></CardHeader>
        <CardContent className="space-y-2 text-sm">
          <div className="flex items-center gap-2">
            <div className="h-2 flex-1 overflow-hidden rounded-full bg-muted">
              <div className="h-full rounded-full bg-success transition-all" style={{ width: `${pct}%` }} />
            </div>
            <span className="text-xs text-muted-foreground">{approved}/{active.length} approved</span>
          </div>
          {readiness.length === 0 ? (
            <p className="flex items-center gap-1.5 font-medium text-success"><CheckCircle2 className="h-4 w-4" /> All checks passed</p>
          ) : (
            <ul className="space-y-1">
              {readiness.map((r) => <li key={r} className="flex gap-1.5 text-xs"><CircleDashed className="mt-0.5 h-3.5 w-3.5 shrink-0 text-destructive" />{r}</li>)}
            </ul>
          )}
        </CardContent>
      </Card>

      <Card className={cn(essentialOpen.length > 0 && "border-destructive/60")}>
        <CardHeader className="pb-1">
          <CardTitle className="flex items-center gap-2 text-destructive">
            <CircleAlert className="h-4 w-4" /> Missing crucial information
            {missingOpen.length > 0 && <Badge variant="destructive">{missingOpen.length}</Badge>}
          </CardTitle>
          <CardDescription>Never guessed. Ask the complainant, then use “Add more details”. Most important first.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-2">
          {content.missing_fields.length === 0 && <p className="text-sm text-muted-foreground">Nothing missing.</p>}
          {essentialOpen.map(missingCard)}
          {usefulOpen.length > 0 && essentialOpen.length > 0 && <p className="pt-1 text-xs font-medium text-muted-foreground">Also useful</p>}
          {usefulOpen.map(missingCard)}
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
                 className="rounded-lg border border-success/40 bg-success/5 px-2.5 py-1.5 text-sm">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-success">
                {c.status === "complainant_does_not_know" ? <HelpCircle className="h-3.5 w-3.5" /> : <CheckCircle2 className="h-3.5 w-3.5" />}
                {c.label}{c.status === "complainant_does_not_know" && <span className="font-normal text-muted-foreground"> · not known to the complainant</span>}
              </div>
              <p lang={language}>“{c.quote}”</p>
              {c.key === "DATE" && when && (
                <p className="mt-1 flex items-center gap-1.5 rounded-md bg-background px-2 py-1 text-xs">
                  <CalendarDays className="h-3.5 w-3.5 text-primary" />
                  <span><b>{when.approximate ? "About " : ""}{when.display}</b> ({when.weekday}) — calculated from {when.basis}. Confirm with the complainant.</span>
                </p>
              )}
            </div>
          ))}
          {when && !identified.some((c) => c.key === "DATE") && (
            <p className="flex items-center gap-1.5 rounded-lg border border-success/40 bg-success/5 px-2.5 py-1.5 text-xs">
              <CalendarDays className="h-3.5 w-3.5 text-primary" />
              <span>Date of incident: <b>{when.approximate ? "about " : ""}{when.display}</b> ({when.weekday}), calculated from {when.basis}.</span>
            </p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
