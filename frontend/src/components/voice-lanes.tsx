"use client";

import { cn } from "@/lib/utils";

export type Who = "officer" | "complainant" | "other";
export interface Utterance { id: string; text: string; who: Who | "pending"; sure: boolean }

const LANES: { who: Who; label: string; color: string }[] = [
  { who: "officer", label: "Officer", color: "bg-primary" },
  { who: "complainant", label: "Complainant", color: "bg-success" },
  { who: "other", label: "Someone else", color: "bg-brand" },
];

/** Who is speaking: one lane per voice, one block per utterance (worked out from what was said). */
export function VoiceLanes({ utterances, speaking }: { utterances: Utterance[]; speaking: boolean }) {
  const shown = utterances.slice(-24);
  const width = (u: Utterance) => Math.max(30, Math.min(130, u.text.length * 1.8));
  const others = utterances.filter((u) => u.who === "other").length;
  return (
    <div className="space-y-1.5 rounded-lg border bg-muted/20 p-2.5" data-testid="voice-lanes">
      {LANES.map((lane) => (
        <div key={lane.who} className="flex items-center gap-2">
          <span className={cn("w-24 shrink-0 text-xs font-medium",
                              lane.who === "other" && others ? "text-brand" : "text-muted-foreground")}>{lane.label}</span>
          <div className="flex h-5 flex-1 items-center gap-0.5 overflow-hidden">
            {shown.map((u) => (
              <div key={u.id} title={u.text} style={{ width: width(u) }}
                   className={cn("h-full shrink-0 rounded-sm transition-opacity",
                     u.who === lane.who ? cn(lane.color, u.sure ? "opacity-90" : "opacity-45") : "opacity-0",
                     u.who === "pending" && "opacity-0")} />
            ))}
            {speaking && <div className="h-full w-6 shrink-0 animate-pulse rounded-sm bg-muted-foreground/30" />}
          </div>
        </div>
      ))}
      {shown.some((u) => u.who === "pending") && <p className="text-[11px] text-muted-foreground">Working out who spoke…</p>}
      {others > 0 && <p className="text-xs font-medium text-brand">Someone else spoke {others} time{others > 1 ? "s" : ""}. Their words are checked before they enter the statement.</p>}
    </div>
  );
}
