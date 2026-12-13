"use client";

import { UserRound, Users } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { Person } from "@/lib/types";
import { cn } from "@/lib/utils";

const ROLE: Record<Person["role"], { label: string; cls: string }> = {
  victim: { label: "Affected person", cls: "bg-sky-100 text-sky-900" },
  suspect: { label: "Suspect", cls: "bg-rose-100 text-rose-900" },
  witness: { label: "Witness", cls: "bg-violet-100 text-violet-900" },
  companion: { label: "With the complainant", cls: "bg-slate-100 text-slate-800" },
  family_member: { label: "Family", cls: "bg-emerald-100 text-emerald-900" },
  other: { label: "Other", cls: "bg-muted text-foreground" },
};

/** Everyone the complainant mentioned, with their role and relation — each backed by the complainant's own words. */
export function PeoplePanel({ people, language, onHover }: {
  people: Person[]; language: string; onHover?: (ids: string[] | null) => void;
}) {
  if (!people.length) return null;
  return (
    <Card>
      <CardHeader className="pb-1">
        <CardTitle className="flex items-center gap-2"><Users className="h-4 w-4" /> People involved <Badge variant="secondary">{people.length}</Badge></CardTitle>
        <CardDescription>As the complainant described them. A relation is shown only when the words make it clear.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-1.5">
        {people.map((p, i) => (
          <div key={i} onMouseEnter={() => onHover?.(p.segment_id ? [p.segment_id] : null)} onMouseLeave={() => onHover?.(null)}
               className="rounded-lg border px-2.5 py-1.5 text-sm">
            <div className="flex flex-wrap items-center gap-1.5">
              <UserRound className="h-3.5 w-3.5 text-muted-foreground" />
              <span lang={language} className="font-semibold">{p.name || "Name not said"}</span>
              <span className={cn("rounded-full px-2 py-0.5 text-[10px] font-semibold", ROLE[p.role]?.cls)}>{ROLE[p.role]?.label ?? p.role}</span>
              {p.relation_type !== "unknown" && <Badge variant="outline" className="text-[10px]">{p.relation_label} of the complainant</Badge>}
            </div>
            {(p.relation_to_complainant || p.description) && (
              <p lang={language} className="text-xs text-muted-foreground">{[p.relation_to_complainant, p.description].filter(Boolean).join(" · ")}</p>
            )}
            <p lang={language} className="text-xs">“{p.quote}”</p>
          </div>
        ))}
      </CardContent>
    </Card>
  );
}
