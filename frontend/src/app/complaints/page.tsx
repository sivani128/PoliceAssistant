"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { FilePlus2 } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { DeleteComplaintDialog } from "@/components/delete-complaint-dialog";
import { StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Select } from "@/components/ui/input";
import { api } from "@/lib/api";
import { langName } from "@/lib/languages";
import type { ComplaintStatus, ComplaintSummary } from "@/lib/types";
import { fmtDateTime } from "@/lib/utils";

const NEXT_STEP: Record<ComplaintStatus, string> = {
  recording: "record", review: "review", read_back: "readback", finalized: "finalize", purged: "finalize", deleted: "",
};
const OUTCOME_LABEL = { converted: "Converted to FIR", not_converted: "Not converted" } as const;

export default function ComplaintsPage() {
  const [items, setItems] = useState<ComplaintSummary[] | null>(null);
  const [status, setStatus] = useState("");
  const [refresh, setRefresh] = useState(0);

  useEffect(() => {   // allow /complaints?status=deleted links (read after mount to avoid hydration mismatch)
    const s = new URLSearchParams(window.location.search).get("status");
    if (s) setStatus(s);
  }, []);

  useEffect(() => {
    api.get<ComplaintSummary[]>(`/complaints${status ? `?status=${status}` : ""}`).then(setItems).catch(() => setItems([]));
  }, [status, refresh]);

  return (
    <AppShell roles={["officer", "sho"]}>
      <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Complaints</h1>
          <p className="text-sm text-muted-foreground">Record a conversation, check the statement, read it back and print it for signature.</p>
        </div>
        <div className="flex gap-2">
          <Select value={status} onChange={(e) => setStatus(e.target.value)} className="w-44" aria-label="Filter by status">
            <option value="">All statuses</option>
            <option value="recording">Recording</option>
            <option value="review">In review</option>
            <option value="read_back">Read-back</option>
            <option value="finalized">Finalized</option>
            <option value="purged">Draft deleted</option>
            <option value="deleted">Deleted entries</option>
          </Select>
          <Button asChild variant="brand"><Link href="/complaints/new"><FilePlus2 /> New complaint</Link></Button>
        </div>
      </div>
      <Card className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b bg-muted/60 text-left text-[11px] uppercase tracking-wider text-muted-foreground">
            <tr><th className="p-3">Reference</th><th className="p-3">Status</th><th className="p-3">Language</th><th className="p-3">Created</th><th className="p-3">{status === "deleted" ? "Deleted" : "Finalized"}</th><th /></tr>
          </thead>
          <tbody>
            {items === null && <tr><td className="p-4 text-muted-foreground" colSpan={6}>Loading…</td></tr>}
            {items?.length === 0 && (
              <tr><td className="p-10 text-center" colSpan={6}>
                <p className="font-semibold">No complaints yet</p>
                <p className="mt-1 text-sm text-muted-foreground">Start with “New complaint” when someone comes to the desk.</p>
              </td></tr>
            )}
            {items?.map((c) => (
              <tr key={c.id} className="border-b transition-colors last:border-0 hover:bg-accent/40">
                <td className="p-3 font-mono font-semibold">{c.reference_no}</td>
                <td className="p-3">
                  <StatusBadge status={c.status} />
                  {c.outcome && <div className="mt-1 text-xs text-muted-foreground">{OUTCOME_LABEL[c.outcome]}</div>}
                </td>
                <td className="p-3">{langName(c.narration_language)}</td>
                <td className="p-3">{fmtDateTime(c.created_at)}</td>
                <td className="p-3">{fmtDateTime(c.status === "deleted" ? c.deleted_at : c.finalized_at)}</td>
                <td className="p-3 text-right">
                  {c.status !== "deleted" && (
                    <div className="flex justify-end gap-1">
                      <Button asChild size="sm" variant="outline"><Link href={`/complaints/${c.id}/${NEXT_STEP[c.status]}`}>Open</Link></Button>
                      <DeleteComplaintDialog complaint={c} onDeleted={() => setRefresh((n) => n + 1)} />
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </AppShell>
  );
}
