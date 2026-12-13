"use client";

import { AudioLines, CheckCircle2, MessagesSquare } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { OtherSpeaker, UnclearPart } from "@/lib/types";
import { cn } from "@/lib/utils";

const WHO: Record<OtherSpeaker["who"], string> = {
  companion: "Person with the complainant", family_member: "Family member", bystander: "Bystander", unknown: "Another voice",
};
const REASON: Record<UnclearPart["reason"], string> = {
  overlapping_voices: "Voices overlapping", argument: "Argument", background_noise: "Background noise",
  cut_off: "Cut off", unclear_words: "Unclear words",
};

/**
 * Several people in the room: words said by someone other than the complainant are kept OUT of the statement and
 * listed here. A new fact from them must be confirmed with the complainant (then recorded as their own words) or
 * marked as not used before read-back. Overlapping or garbled speech is listed so the officer can ask again.
 */
export function OtherVoicesPanel({ speakers, unclear, language, disabled, onStatus, onHover }: {
  speakers: OtherSpeaker[]; unclear: UnclearPart[]; language: string; disabled?: boolean;
  onStatus?: (id: string, status: OtherSpeaker["status"]) => void; onHover?: (ids: string[] | null) => void;
}) {
  if (!speakers.length && !unclear.length) return null;
  const open = speakers.filter((s) => s.status === "open" && s.adds_new_fact).length;
  return (
    <Card className={cn(open > 0 && "border-amber-400")}>
      <CardHeader className="pb-1">
        <CardTitle className="flex items-center gap-2"><MessagesSquare className="h-4 w-4" /> Other voices
          {open > 0 && <Badge variant="warning">{open} to confirm</Badge>}</CardTitle>
        <CardDescription>Said by someone other than the complainant, or hard to hear. Not written in the statement.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-1.5">
        {speakers.map((s) => (
          <div key={s.id} onMouseEnter={() => onHover?.(s.segment_id ? [s.segment_id] : null)} onMouseLeave={() => onHover?.(null)}
               className={cn("rounded-lg border px-2.5 py-1.5 text-sm",
                 s.status === "open" && s.adds_new_fact ? "border-amber-300 bg-amber-50/70" : "bg-muted/30")}>
            <div className="flex flex-wrap items-center gap-1.5 text-xs font-semibold">
              {WHO[s.who] ?? "Another voice"}{s.relation && <span lang={language} className="font-normal text-muted-foreground">({s.relation})</span>}
              {s.adds_new_fact && s.status === "open" && <Badge variant="warning" className="text-[10px]">new fact</Badge>}
              {s.status === "confirmed" && <Badge variant="success" className="text-[10px]"><CheckCircle2 className="h-3 w-3" /> confirmed by complainant</Badge>}
              {s.status === "ignored" && <Badge variant="secondary" className="text-[10px]">not used</Badge>}
            </div>
            {s.summary && <p className="text-xs text-muted-foreground">{s.summary}</p>}
            <p lang={language}>“{s.quote}”</p>
            {onStatus && (
              <div className="mt-1 flex flex-wrap gap-1.5">
                {s.status === "open" ? (
                  <>
                    <Button size="sm" variant="outline" className="h-7 text-xs" disabled={disabled} onClick={() => onStatus(s.id, "confirmed")}
                            title="Ask the complainant; if they agree, record their answer with “Add more details”">Complainant confirmed</Button>
                    <Button size="sm" variant="outline" className="h-7 text-xs" disabled={disabled} onClick={() => onStatus(s.id, "ignored")}>Not used</Button>
                  </>
                ) : (
                  <Button size="sm" variant="ghost" className="h-7 text-xs" disabled={disabled} onClick={() => onStatus(s.id, "open")}>Re-open</Button>
                )}
              </div>
            )}
          </div>
        ))}
        {unclear.map((u, i) => (
          <div key={`u${i}`} onMouseEnter={() => onHover?.(u.segment_id ? [u.segment_id] : null)} onMouseLeave={() => onHover?.(null)}
               className="flex items-start gap-1.5 rounded-lg border border-dashed px-2.5 py-1.5 text-sm">
            <AudioLines className="mt-0.5 h-3.5 w-3.5 shrink-0 text-muted-foreground" />
            <div><span className="text-xs font-semibold">{REASON[u.reason] ?? "Unclear"}:</span> <span lang={language}>“{u.quote}”</span>
              <p className="text-xs text-muted-foreground">Ask the complainant to say this part again.</p></div>
          </div>
        ))}
      </CardContent>
    </Card>
  );
}
