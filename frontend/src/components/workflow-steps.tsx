"use client";
import Link from "next/link";
import { cn } from "@/lib/utils";
import type { ComplaintStatus } from "@/lib/types";

const STEPS = [
  { key: "record", label: "1 · Record" },
  { key: "review", label: "2 · Statement" },
  { key: "readback", label: "3 · Read back" },
  { key: "finalize", label: "4 · Translate & export" },
] as const;

const REACHABLE: Record<ComplaintStatus, string[]> = {
  recording: ["record", "review"],
  review: ["record", "review", "readback"],
  read_back: ["record", "review", "readback"],
  finalized: ["finalize"],
  purged: ["finalize"],
  deleted: [],
};

export function WorkflowSteps({ id, status, current }: { id: string; status: ComplaintStatus; current: string }) {
  return (
    <nav className="no-print flex flex-wrap gap-1 text-sm" aria-label="Workflow">
      {STEPS.map((s) => {
        const ok = REACHABLE[status].includes(s.key);
        const cls = cn("rounded-md px-3 py-1.5", current === s.key ? "bg-primary text-primary-foreground" : ok ? "bg-muted hover:bg-secondary" : "bg-muted/50 text-muted-foreground/60");
        return ok ? <Link key={s.key} href={`/complaints/${id}/${s.key}`} className={cls}>{s.label}</Link> : <span key={s.key} className={cls}>{s.label}</span>;
      })}
    </nav>
  );
}
