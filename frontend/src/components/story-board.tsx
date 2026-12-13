"use client";

import { useEffect, useRef, useState } from "react";
import { CalendarDays, Eye, Loader2, MapPin, Route, ShieldQuestion, Users } from "lucide-react";
import { api } from "@/lib/api";
import { DictateButton } from "@/components/dictate-button";
import type { MissingField, Person, Segment } from "@/lib/types";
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

// slot names in the statement language, shown next to the English name ("Where · कुठे")
const LOCAL: Record<string, Record<Slot["key"], string>> = {
  hi: { who: "कौन", what: "क्या", when: "कब", where: "कहाँ", how: "कैसे", witnesses: "गवाह" },
  mr: { who: "कोण", what: "काय", when: "कधी", where: "कुठे", how: "कसे", witnesses: "साक्षीदार" },
  bn: { who: "কে", what: "কী", when: "কখন", where: "কোথায়", how: "কীভাবে", witnesses: "সাক্ষী" },
  pa: { who: "ਕੌਣ", what: "ਕੀ", when: "ਕਦੋਂ", where: "ਕਿੱਥੇ", how: "ਕਿਵੇਂ", witnesses: "ਗਵਾਹ" },
  gu: { who: "કોણ", what: "શું", when: "ક્યારે", where: "ક્યાં", how: "કેવી રીતે", witnesses: "સાક્ષી" },
  or: { who: "କିଏ", what: "କ'ଣ", when: "କେବେ", where: "କେଉଁଠି", how: "କିପରି", witnesses: "ସାକ୍ଷୀ" },
  ta: { who: "யார்", what: "என்ன", when: "எப்போது", where: "எங்கே", how: "எப்படி", witnesses: "சாட்சிகள்" },
  te: { who: "ఎవరు", what: "ఏమిటి", when: "ఎప్పుడు", where: "ఎక్కడ", how: "ఎలా", witnesses: "సాక్షులు" },
  kn: { who: "ಯಾರು", what: "ಏನು", when: "ಯಾವಾಗ", where: "ಎಲ್ಲಿ", how: "ಹೇಗೆ", witnesses: "ಸಾಕ್ಷಿಗಳು" },
  ml: { who: "ആര്", what: "എന്ത്", when: "എപ്പോൾ", where: "എവിടെ", how: "എങ്ങനെ", witnesses: "സാക്ഷികൾ" },
};

// which missing details (by type of matter) each slot stands for: skipping a slot marks them "not known"
const SLOT_OF: Record<string, Slot["key"]> = {
  DATE: "when", TIME: "when", PLACE: "where", WITNESS: "witnesses", SUSPECT_IDENTITY: "who", PERSON_DESCRIPTION: "who",
};
const slotOf = (key: string): Slot["key"] => SLOT_OF[key] ?? "what";

/** Who / What / When / Where / How / Witnesses, filled from the conversation as it happens. Empty slots glow. */
const ROLE: Record<Person["role"], string> = {
  victim: "Victim", suspect: "Suspect", witness: "Witness", companion: "With complainant", family_member: "Family", other: "Other",
};

export function StoryBoard({ complaintId, segments, language, columns = 3, onHover, missing, onMissingChange, disabled, people, complainantName, onAnswered }: {
  complaintId: string; segments: Segment[]; language: string; columns?: 2 | 3;
  onHover?: (segmentIds: string[] | null) => void;
  missing?: MissingField[]; onMissingChange?: (m: MissingField[]) => void; disabled?: boolean;
  people?: Person[];          // after the statement: "Who" comes from its verified list of people (each with a quote)
  complainantName?: string;   // never shown under "Who"
  onAnswered?: (s: Segment) => void;   // mic in a tile: the answer joins the conversation
}) {
  const skipKey = `pa-skip-${complaintId}`;
  const [skipped, setSkipped] = useState<Set<string>>(new Set());
  useEffect(() => {
    try { setSkipped(new Set(JSON.parse(localStorage.getItem(skipKey) ?? "[]"))); } catch { setSkipped(new Set()); }
  }, [skipKey]);
  const setSkip = (k: Slot["key"], on: boolean) => {
    const next = new Set(skipped);
    if (on) next.add(k); else next.delete(k);
    setSkipped(next);
    try { localStorage.setItem(skipKey, JSON.stringify(Array.from(next))); } catch { /* per-device only */ }
    if (missing && onMissingChange && missing.some((m) => slotOf(m.key) === k)) {
      // skip the whole slot: every detail it stands for becomes "not known" (undo re-opens them)
      onMissingChange(missing.map((m) => (slotOf(m.key) !== k ? m
        : on && m.status === "open" ? { ...m, status: "not_applicable" }
        : !on && m.status === "not_applicable" ? { ...m, status: "open" } : m)));
    }
  };
  const skipDetails = (items: MissingField[]) => {
    if (!missing || !onMissingChange) return;
    const keys = new Set(items.map((m) => m.key));
    onMissingChange(missing.map((m) => (keys.has(m.key) ? { ...m, status: "not_applicable" } : m)));
  };
  const [slots, setSlots] = useState<Slot[] | null>(null);
  const [busy, setBusy] = useState(false);
  const inFlight = useRef(false);
  const fails = useRef(0);
  const again = useRef(false);
  const key = segments.map((s) => `${s.id}:${s.text.length}`).join("|");

  const refresh = async () => {
    if (inFlight.current) { again.current = true; return; }
    inFlight.current = true;
    setBusy(true);
    try {
      const r = await api.post<{ slots: Slot[] }>(`/complaints/${complaintId}/storyboard`, {});
      setSlots(r.slots);
      fails.current = 0;
    } catch {                                    // keep the last board and try again shortly (up to 3 times)
      if (fails.current++ < 3) setTimeout(() => { lastRun.current = Date.now(); void refresh(); }, 8000);
    }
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
  const me = (complainantName ?? "").trim().toLowerCase();
  const involved = (people ?? []).filter((p) => (p.name || p.relation_label || p.description)
    && !(me && p.name && (p.name.trim().toLowerCase() === me || me.includes(p.name.trim().toLowerCase()))));
  if (involved.length) {
    const value = involved.slice(0, 4).map((p) => {
      const who = [p.relation_label && p.relation_label !== "Unknown" ? p.relation_label.toLowerCase() : "", p.name].filter(Boolean).join(" ")
        || p.description;
      return `${ROLE[p.role] ?? "Other"}: ${who}`;
    }).join(" · ");
    const first = involved[0];
    byKey.set("who", { key: "who", value, quote: involved.map((p) => p.quote).join(" … "), segment_id: first.segment_id });
  }
  const said = segments.length > 0;
  const filled = ORDER.filter((k) => byKey.get(k)?.value).length;   // said in the conversation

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
          const local = LOCAL[language]?.[k];
          const has = !!s?.value;
          const mine = (missing ?? []).filter((m) => slotOf(m.key) === k);
          const openMine = mine.filter((m) => m.status === "open" && (m.importance ?? "essential") === "essential");
          const skip = !has && (skipped.has(k) || (mine.length > 0 && mine.every((m) => m.status !== "open")));
          const empty = !has && !skip && said;
          return (
            <div key={k} data-slot={k} data-filled={has ? "yes" : skip ? "skipped" : "no"} title={has ? `“${s!.quote}”` : undefined}
                 onMouseEnter={() => has && s!.segment_id && onHover?.([s!.segment_id])} onMouseLeave={() => onHover?.(null)}
                 className={cn("relative min-h-[74px] rounded-lg border p-2.5 transition-colors",
                   has ? "border-success/30 bg-success/5"
                       : skip ? "border-dashed bg-muted/40"
                       : said ? "story-glow border-destructive/50 bg-destructive/5" : "border-dashed bg-muted/30")}>
              <div className={cn("mb-1 flex flex-wrap items-center gap-x-1.5 pr-7 text-xs font-semibold uppercase tracking-wide",
                                 has ? "text-success" : empty ? "text-destructive" : "text-muted-foreground")}>
                <Icon className="h-3.5 w-3.5" />{label}
                {local && <span lang={language} className="normal-case tracking-normal">· {local}</span>}
                {onAnswered && (
                  <DictateButton compact complaintId={complaintId} disabled={disabled} onText={() => {}} className="absolute right-2 top-2"
                                 onSegment={(seg) => { onAnswered(seg); lastRun.current = 0; window.setTimeout(() => void refresh(), 400); }} />
                )}
              </div>
              {has ? (
                <>
                  <p className="text-sm leading-snug" lang={language}>{s!.value}</p>
                  {s!.date && (
                    <span className="mt-1 inline-flex items-center gap-1 rounded-md border bg-background px-1.5 py-0.5 text-xs font-medium">
                      <CalendarDays className="h-3 w-3" />{s!.date.weekday.slice(0, 3)} {s!.date.display}{s!.date.approximate ? " (approx.)" : ""}
                    </span>
                  )}
                  {openMine.length > 0 && (
                    <div className="mt-1.5 flex items-center justify-between gap-1 rounded-md bg-destructive/10 px-1.5 py-1 text-xs text-destructive">
                      <span>Also needed: {openMine.map((m) => m.label).join(", ")}</span>
                      <button type="button" disabled={disabled} onClick={() => skipDetails(openMine)}
                              className="rounded border bg-background px-1.5 py-0.5 text-[11px] text-muted-foreground hover:text-foreground">Skip</button>
                    </div>
                  )}
                </>
              ) : skip ? (
                <p className="text-sm text-muted-foreground">Skipped{" "}
                  <button type="button" disabled={disabled} className="text-xs underline" onClick={() => setSkip(k, false)}>Undo</button></p>
              ) : (
                <div className="flex items-end justify-between gap-1">
                  <p className={cn("text-sm", empty ? "text-destructive" : "text-muted-foreground")}>{said ? "Not said yet" : "—"}</p>
                  {said && (
                    <button type="button" disabled={disabled} onClick={() => setSkip(k, true)}
                            className="rounded border bg-background px-1.5 py-0.5 text-[11px] text-muted-foreground hover:text-foreground">Skip</button>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
