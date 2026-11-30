"use client";

import { useCallback, useEffect, useState } from "react";
import { ShieldCheck } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import type { AuditEntry } from "@/lib/types";
import { fmtDateTime } from "@/lib/utils";

export default function AuditPage() {
  const [rows, setRows] = useState<AuditEntry[]>([]);
  const [resource, setResource] = useState("");
  const [action, setAction] = useState("");
  const [verify, setVerify] = useState<{ valid: boolean; checked: number; broken_at_id?: number } | null>(null);

  const load = useCallback(() => {
    const q = new URLSearchParams();
    if (resource) q.set("resource_id", resource);
    if (action) q.set("action", action);
    api.get<AuditEntry[]>(`/audit?${q}`).then(setRows).catch(() => setRows([]));
  }, [resource, action]);
  useEffect(() => { load(); }, [load]);

  return (
    <AppShell roles={["auditor", "admin"]}>
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Audit log</h1>
          <p className="text-sm text-muted-foreground">Append-only and hash-chained. Contains no complaint content.</p>
        </div>
        <Button variant="outline" onClick={() => api.get<typeof verify>("/audit/verify").then(setVerify)}><ShieldCheck /> Verify chain integrity</Button>
      </div>
      {verify && (
        <Alert variant={verify.valid ? "success" : "destructive"} className="mb-4">
          <AlertDescription>{verify.valid ? `Chain intact — ${verify.checked} entries verified.` : `Chain BROKEN at entry #${verify.broken_at_id}. Escalate immediately.`}</AlertDescription>
        </Alert>
      )}
      <div className="mb-3 flex flex-wrap gap-2">
        <Input className="w-80" placeholder="Complaint / resource ID" value={resource} onChange={(e) => setResource(e.target.value)} />
        <Input className="w-64" placeholder="Action (e.g. complaint.export)" value={action} onChange={(e) => setAction(e.target.value)} />
      </div>
      <Card className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead className="border-b bg-muted/50 text-left uppercase text-muted-foreground">
            <tr><th className="p-2">#</th><th className="p-2">Time</th><th className="p-2">Actor</th><th className="p-2">Action</th><th className="p-2">Resource</th><th className="p-2">Details</th><th className="p-2">IP</th><th className="p-2">Hash</th></tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id} className="border-b align-top last:border-0">
                <td className="p-2">{r.id}</td>
                <td className="whitespace-nowrap p-2">{fmtDateTime(r.ts)}</td>
                <td className="p-2 font-mono">{r.actor_role ?? "—"}<br />{r.actor_id?.slice(0, 8)}</td>
                <td className="p-2 font-semibold">{r.action}</td>
                <td className="p-2 font-mono">{r.resource_type}<br />{r.resource_id?.slice(0, 8)}</td>
                <td className="max-w-md p-2 font-mono text-[11px]">{JSON.stringify(r.details)}</td>
                <td className="p-2">{r.ip}</td>
                <td className="p-2 font-mono">{r.entry_hash.slice(0, 10)}…</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </AppShell>
  );
}
