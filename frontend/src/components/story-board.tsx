"use client";

import { useEffect, useRef, useState } from "react";
import { CalendarDays, Eye, Loader2, MapPin, Route, ShieldQuestion, Users } from "lucide-react";
import { api } from "@/lib/api";
import type { Segment } from "@/lib/types";
import { cn } from "@/lib/utils";

interface Slot {
  key: "who" | "what" | "when" | "where" | "how" | "witnesses"; value: string; quote: string; segment_id: string | null;
  date?: { display: string; weekday: string; approximate: boolean };
}
const META: Record<Slot["key"], { label: string; icon: typeof Users }> = {
  who: { label: "Who", icon: Users }, what: { label: "What", icon: ShieldQuestion },
  when: { label: "When", icon: CalendarDays }, where: { label: "Where", icon: MapPin },
  how: { label: "How", icon: Route }, witnesses: { label: "Witnesses", icon: Eye },
};
const ORDER: Slot["key"][] = ["who", "what", "when", "where", "how", "witnesses"];

/** Who / What / When / Where / How / Witnesses, filled from the conversation as it happens. Empty slots glow. */
export function StoryBoard({ complaintId, segments, language, columns = 3, onHover }: {
  complaintId: string; segments: Segment[]; language: string; columns?: 2 | 3;
  onHover?: (segmentIds: string[] | null) => void;
}) {
  const [slots, setSlots] = useState<Slot[] | null>(null);
  const [busy, setBusy] = useState(false);
  const inFlight = useRef(false);
  const again = useRef(false);
  const key = segments.map((s) => `${s.id}:${s.text.length}`).join("|");

  const refresh = async () => {
    if (inFlight.current) { again.current = true; return; }
    inFlight.current = true;
    setBusy(true);
    try {
      const r = await api.post<{ slots: Slot[] }>(`/complaints/${complaintId}/storyboard`, {});
      setSlots(r.slots);
    } catch { /* keep the last board; it refreshes with the next words */ }
    finally {
      inFlight.current = false;
      setBusy(false);
      if (again.current) { again.current = false; void refresh(); }
    }
  };

  // refresh soon after new words, but at most every 30 s while recording (keeps AI cost and rate limits down)
  const lastRun = useRef(0);
  useEffect(() => {
    if (!segments.length) { setSlots(null); return; }
    const wait = Math.max(1200, 30000 - (Date.now() - lastRun.current));
    const t = setTimeout(() => { lastRun.current = Date.now(); void refresh(); }, wait);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [complaintId, key]);

  const byKey = new Map((slots ?? []).map((s) => [s.key, s]));
  const said = segments.length > 0;
  const filled = ORDER.filter((k) => byKey.get(k)?.value).length;

  return (
    <div className="rounded-xl border bg-card p-4 shadow-sm" data-testid="story-board">
      <div className="mb-3 flex items-center justify-between">
        <h3 className="font-semibold">Story so far</h3>
        <span className="flex items-center gap-2 text-xs text-muted-foreground">
          {busy && <Loader2 className="h-3.5 w-3.5 animate-spin" />}{filled}/6
        </span>
      </div>
      <div className={cn("grid gap-2", columns === 3 ? "grid-cols-2 sm:grid-cols-3" : "grid-cols-2")}>
        {ORDER.map((k) => {
          const s = byKey.get(k);
          const { label, icon: Icon } = META[k];
          const has = !!s?.value;
          return (
            <div key={k} data-slot={k} data-filled={has ? "yes" : "no"} title={has ? `“${s!.quote}”` : undefined}
                 onMouseEnter={() => has && s!.segment_id && onHover?.([s!.segment_id])} onMouseLeave={() => onHover?.(null)}
                 className={cn("min-h-[74px] rounded-lg border p-2.5 transition-colors",
                   has ? "border-success/30 bg-success/5"
                       : said ? "story-glow border-dashed border-amber-400 bg-amber-50/70" : "border-dashed bg-muted/30")}>
              <div className={cn("mb-1 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide",
                                 has ? "text-success" : said ? "text-amber-700" : "text-muted-foreground")}>
                <Icon className="h-3.5 w-3.5" />{label}
              </div>
              {has ? (
                <>
                  <p className="text-sm leading-snug" lang={language}>{s!.value}</p>
                  {s!.date && (
                    <span className="mt-1 inline-flex items-center gap-1 rounded-md border bg-background px-1.5 py-0.5 text-xs font-medium">
                      <CalendarDays className="h-3 w-3" />{s!.date.weekday.slice(0, 3)} {s!.date.display}{s!.date.approximate ? " (approx.)" : ""}
                    </span>
                  )}
                </>
              ) : (
                <p className="text-sm text-muted-foreground">{said ? "Not said yet" : "—"}</p>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
