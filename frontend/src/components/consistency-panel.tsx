"use client";

import { AlertTriangle, CheckCircle2, Loader2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { ConsistencyAlert, Segment } from "@/lib/types";
import { cn } from "@/lib/utils";

/**
 * Shows where the complainant's own statements differ. Both quotes are verified against the
 * transcript on the server. The officer asks her to clarify; the app never decides who is right.
 */
export function ConsistencyPanel({
  alerts, segments, language, checking, disabled, onStatus, onHover,
}: {
  alerts: ConsistencyAlert[]; segments: Segment[]; language: string; checking?: boolean; disabled?: boolean;
  onStatus?: (id: string, status: ConsistencyAlert["status"]) => void; onHover?: (ids: string[] | null) => void;
}) {
  const seq = new Map(segments.map((s) => [s.id, s.seq]));
  const open = alerts.filter((a) => a.status === "open");
  return (
    <Card className={cn(open.length > 0 && "border-destructive/50")}>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          Differing statements {open.length > 0 && <Badge variant="destructive">{open.length}</Badge>}
          {checking && <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" />}
        </CardTitle>
        <CardDescription>Checked after each complainant turn. Ask the complainant to clarify — do not assume either version is right.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-2">
        {alerts.length === 0 && !checking && (
          <p className="flex items-center gap-1.5 text-sm text-muted-foreground"><CheckCircle2 className="h-4 w-4 text-success" /> No differences found so far.</p>
        )}
        {alerts.map((a) => (
          <div key={a.id} onMouseEnter={() => onHover?.([a.segment_a, a.segment_b])} onMouseLeave={() => onHover?.(null)}
               className={cn("rounded-md border p-2 text-sm", a.status === "open" ? "border-destructive/40 bg-destructive/5" : "bg-muted/40")}>
            <div className="mb-1 flex flex-wrap items-center gap-1.5">
              {a.status === "open" ? <AlertTriangle className="h-4 w-4 text-destructive" /> : <CheckCircle2 className="h-4 w-4 text-success" />}
              <span className="font-semibold capitalize">{a.topic}</span>
              {a.kind === "self_correction" && <Badge variant="outline">corrected own statement</Badge>}
              {a.status === "clarified" && <Badge variant="success">clarified</Badge>}
              {a.status === "not_an_issue" && <Badge variant="secondary">not an issue</Badge>}
            </div>
            {a.explanation && <p className="text-xs text-muted-foreground">{a.explanation}</p>}
            <ul className="mt-1 space-y-0.5 text-[0.9rem]" lang={language}>
              <li><span className="font-mono text-xs">#{seq.get(a.segment_a) ?? "?"}</span> “{a.quote_a}”</li>
              <li><span className="font-mono text-xs">#{seq.get(a.segment_b) ?? "?"}</span> “{a.quote_b}”</li>
            </ul>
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
        ))}
      </CardContent>
    </Card>
  );
}
