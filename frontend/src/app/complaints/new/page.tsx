"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Loader2, Mic } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { ComplainantForm } from "@/components/complainant-form";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { ApiError, api } from "@/lib/api";
import type { ComplaintDetail } from "@/lib/types";

/** Step 0: the complainant's basic details (all optional). No language to choose: it is detected from the
 * conversation, and the details are also filled in from what the complainant says. */
export default function NewComplaintPage() {
  const router = useRouter();
  const [c, setC] = useState<ComplaintDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    api.post<ComplaintDetail>("/complaints", {})
      .then(setC)
      .catch((e) => setError(e instanceof ApiError ? e.message : "Could not start a new complaint"));
  }, []);

  return (
    <AppShell roles={["officer", "sho"]}>
      <div className="mx-auto max-w-3xl space-y-4">
        <div className="flex items-end justify-between gap-3">
          <h1 className="text-2xl font-bold">New complaint</h1>
          {c && <span className="font-mono text-sm text-muted-foreground">{c.reference_no}</span>}
        </div>
        {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
        {!c && !error && <p className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="h-4 w-4 animate-spin" /> Starting…</p>}
        {c && (
          <>
            <ComplainantForm complaintId={c.id} initial={c.complainant} />
            <Button size="lg" variant="brand" className="w-full" onClick={() => router.push(`/complaints/${c.id}/record`)}>
              <Mic /> Start recording
            </Button>
          </>
        )}
      </div>
    </AppShell>
  );
}
