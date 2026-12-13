"use client";

import { Clock, MapPin } from "lucide-react";
import { useState } from "react";
import { Select } from "@/components/ui/input";
import { ApiError, api } from "@/lib/api";
import { INCIDENT_CATEGORIES } from "@/lib/languages";
import type { ComplaintDetail } from "@/lib/types";

/** Server times without a zone are UTC. */
export function parseUtc(s: string): Date {
  return new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(s) ? s : s + "Z");
}

/** Where and when the complaint was registered. Set automatically when the complaint is started; not editable. */
export function RegistrationInfo({ c }: { c: Pick<ComplaintDetail, "registered_place" | "registered_at" | "created_at"> }) {
  const at = parseUtc(c.registered_at || c.created_at);
  return (
    <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-sm text-muted-foreground" aria-label="Registration">
      <span className="flex items-center gap-1.5"><MapPin className="h-4 w-4" /> {c.registered_place || "Police station"}</span>
      <span className="flex items-center gap-1.5"><Clock className="h-4 w-4" />
        {at.toLocaleString("en-IN", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" })}</span>
    </div>
  );
}

/** Type of matter: chosen by the officer. */
export function CategorySelect({ complaintId, value, disabled, onSaved }: {
  complaintId: string; value: string | null; disabled?: boolean; onSaved?: (c: ComplaintDetail) => void;
}) {
  const [v, setV] = useState(value ?? "");
  const [err, setErr] = useState<string | null>(null);
  const change = async (next: string) => {
    const before = v;
    setV(next);
    setErr(null);
    try {
      const saved = await api.patch<ComplaintDetail>(`/complaints/${complaintId}/registration`, { incident_category: next || null });
      onSaved?.(saved);
    } catch (e) {
      setV(before);
      setErr(e instanceof ApiError ? e.message : "Could not save");
    }
  };
  return (
    <div className="flex flex-wrap items-center gap-2">
      <label htmlFor="cat" className="text-sm font-medium">Type of matter</label>
      <Select id="cat" className="h-9 w-64" value={v} disabled={disabled} onChange={(e) => void change(e.target.value)}>
        {INCIDENT_CATEGORIES.map((x) => <option key={x.value} value={x.value}>{x.label}</option>)}
      </Select>
      {err && <span role="alert" className="text-xs text-destructive">{err}</span>}
    </div>
  );
}
