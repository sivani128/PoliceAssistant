"use client";
import Link from "next/link";
import { Check } from "lucide-react";
import { cn } from "@/lib/utils";
import type { ComplaintStatus } from "@/lib/types";

const STEPS = [
  { key: "record", label: "Record", hint: "Conversation" },
  { key: "review", label: "Statement", hint: "Check & add details" },
  { key: "readback", label: "Read back", hint: "Complainant confirms" },
  { key: "finalize", label: "Translate & export", hint: "Print · sign · share" },
] as const;

const REACHABLE: Record<ComplaintStatus, string[]> = {
  recording: ["record", "review"],
  review: ["record", "review", "readback"],
  read_back: ["record", "review", "readback"],
  finalized: ["finalize"],
  purged: ["finalize"],
  deleted: [],
};

/** Progress through the four steps; earlier steps show a tick, reachable steps are links. */
export function WorkflowSteps({ id, status, current }: { id: string; status: ComplaintStatus; current: string }) {
  const idx = STEPS.findIndex((s) => s.key === current);
  const finished = status === "finalized" || status === "purged";
  return (
    <nav className="no-print" aria-label="Workflow">
      <ol className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {STEPS.map((s, i) => {
          const ok = REACHABLE[status].includes(s.key);
          const done = finished ? i < 3 : i < idx;
          const active = s.key === current;
          const inner = (
            <div className={cn("flex items-center gap-2.5 rounded-xl border px-3 py-2 transition-colors",
              active ? "border-primary bg-primary text-primary-foreground shadow-card"
                : ok ? "bg-card hover:border-primary/40" : "bg-muted/40 text-muted-foreground/70")}>
              <span className={cn("grid h-7 w-7 shrink-0 place-items-center rounded-full text-xs font-bold",
                active ? "bg-brand text-brand-foreground" : done ? "bg-success text-success-foreground" : "bg-muted text-muted-foreground")}>
                {done && !active ? <Check className="h-4 w-4" /> : i + 1}
              </span>
              <span className="min-w-0 leading-tight">
                <span className="block truncate text-sm font-semibold">{s.label}</span>
                <span className={cn("block truncate text-[11px]", active ? "text-primary-foreground/75" : "text-muted-foreground")}>{s.hint}</span>
              </span>
            </div>
          );
          return <li key={s.key}>{ok && !active ? <Link href={`/complaints/${id}/${s.key}`}>{inner}</Link> : inner}</li>;
        })}
      </ol>
    </nav>
  );
}
