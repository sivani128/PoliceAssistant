"use client";

import { AlertTriangle, ArrowLeftRight, CheckCircle2, Loader2, MessageSquareText } from "lucide-react";
import { SpeakButton } from "@/components/voice-pick";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { ConsistencyAlert, Segment } from "@/lib/types";
import { cn } from "@/lib/utils";

const TOPIC: Record<string, string> = {
  time: "Time", date: "Date", place: "Place", amount: "Amount", people: "People", property: "Property",
  vehicle: "Vehicle", phone: "Phone number", relationship: "Relationship", sequence: "Order of events", other: "Other",
};

/**
 * Where the complainant's own statements differ (or someone with them says something different). Both quotes are
 * verified against the transcript on the server. Major differences first, each with a neutral question to ask.
 * The officer asks the complainant to clarify; the app never decides who is right.
 */
export function ConsistencyPanel({
  alerts, segments, language, checking, disabled, onStatus, onHover,
}: {
  alerts: ConsistencyAlert[]; segments: Segment[]; language: string; checking?: boolean; disabled?: boolean;
  onStatus?: (id: string, status: ConsistencyAlert["status"]) => void; onHover?: (ids: string[] | null) => void;
}) {
  const seq = new Map(segments.map((s) => [s.id, s.seq]));
  const open = alerts.filter((a) => a.status === "open");
  const rank = (a: ConsistencyAlert) => (a.status === "open" ? 0 : 2) + ((a.severity ?? "major") === "major" ? 0 : 1);
  const sorted = [...alerts].sort((a, b) => rank(a) - rank(b));
  return (
    <Card className={cn(open.length > 0 && "border-destructive/50")}>
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center gap-2">
          <ArrowLeftRight className="h-4 w-4" /> Differing statements {open.length > 0 && <Badge variant="destructive">{open.length}</Badge>}
          {checking && <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" />}
        </CardTitle>
        <CardDescription>Ask the complainant to clarify — do not assume either version is right.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-2">
        {alerts.length === 0 && !checking && (
          <p className="flex items-center gap-1.5 text-sm text-muted-foreground"><CheckCircle2 className="h-4 w-4 text-success" /> No differences found so far.</p>
        )}
        {sorted.map((a) => {
          const major = (a.severity ?? "major") === "major";
          return (
            <div key={a.id} onMouseEnter={() => onHover?.([a.segment_a, a.segment_b])} onMouseLeave={() => onHover?.(null)}
                 className={cn("rounded-lg border p-2.5 text-sm",
                   a.status !== "open" ? "bg-muted/40" : major ? "border-destructive/40 bg-destructive/5" : "border-amber-300 bg-amber-50/70")}>
              <div className="mb-1 flex flex-wrap items-center gap-1.5">
                {a.status === "open" ? <AlertTriangle className={cn("h-4 w-4", major ? "text-destructive" : "text-amber-600")} />
                                     : <CheckCircle2 className="h-4 w-4 text-success" />}
                <span className="font-semibold">{TOPIC[a.topic] ?? a.topic}</span>
                {a.status === "open" && <Badge variant={major ? "destructive" : "outline"} className="text-[10px]">{major ? "key fact" : "minor"}</Badge>}
                {a.kind === "self_correction" && <Badge variant="outline">corrected own statement</Badge>}
                {a.kind === "other_person_differs" && <Badge variant="warning">another person differs</Badge>}
                {a.status === "clarified" && <Badge variant="success">clarified</Badge>}
                {a.status === "not_an_issue" && <Badge variant="secondary">not an issue</Badge>}
              </div>
              {a.explanation && <p className="text-xs text-muted-foreground">{a.explanation}</p>}
              <div className="mt-1.5 grid gap-1 text-[0.9rem]" lang={language}>
                <p className="rounded-md bg-background/80 px-2 py-1"><span className="mr-1 font-mono text-[10px] text-muted-foreground">#{seq.get(a.segment_a) ?? "?"}</span>“{a.quote_a}”</p>
                <p className="rounded-md bg-background/80 px-2 py-1"><span className="mr-1 font-mono text-[10px] text-muted-foreground">#{seq.get(a.segment_b) ?? "?"}</span>“{a.quote_b}”
                  {a.kind === "other_person_differs" && <span className="ml-1 text-[10px] text-muted-foreground">(said by someone else)</span>}</p>
              </div>
              {a.ask && a.status === "open" && (
                <div className="mt-1.5 flex items-start gap-1.5 rounded-md border border-dashed px-2 py-1">
                  <MessageSquareText className="mt-0.5 h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                  <p lang={language} className="flex-1"><span className="text-xs text-muted-foreground">Ask: </span>{a.ask}</p>
                  <SpeakButton text={a.ask} lang={language} compact />
                </div>
              )}
              {onStatus && (
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  {a.status === "open" ? (
                    <>
                      <Button size="sm" variant="outline" className="h-7 text-xs" disabled={disabled} onClick={() => onStatus(a.id, "clarified")}>Asked · clarified</Button>
                      <Button size="sm" variant="outline" className="h-7 text-xs" disabled={disabled} onClick={() => onStatus(a.id, "not_an_issue")}>Not an issue</Button>
                    </>
                  ) : (
                    <Button size="sm" variant="ghost" className="h-7 text-xs" disabled={disabled} onClick={() => onStatus(a.id, "open")}>Re-open</Button>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </CardContent>
    </Card>
  );
}
