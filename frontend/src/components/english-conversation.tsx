"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, Loader2, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ApiError, api } from "@/lib/api";
import type { Flag, Segment } from "@/lib/types";

interface Turn { id: string; text: string; flags: Flag[] }

/** English reading copy of the conversation. Made on request, never saved; the statement is unchanged. */
export function EnglishConversation({ complaintId, segments }: { complaintId: string; segments: Segment[] }) {
  const [turns, setTurns] = useState<Turn[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const key = segments.map((s) => `${s.id}:${s.text}`).join("|");

  const load = async () => {
    setBusy(true);
    setError(null);
    try {
      const r = await api.post<{ turns: Turn[] }>(`/complaints/${complaintId}/conversation/english`, {});
      setTurns(r.turns);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not translate into English");
    } finally {
      setBusy(false);
    }
  };

  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { if (segments.length) void load(); else setTurns([]); }, [complaintId, key]);

  const shown = new Set(segments.map((s) => s.id));
  const list = (turns ?? []).filter((t) => shown.has(t.id));

  return (
    <div className="space-y-2" data-testid="english-conversation">
      <div className="flex items-center justify-between gap-2">
        <span className="rounded bg-muted px-2 py-0.5 text-xs text-muted-foreground">Reference only</span>
        <Button type="button" size="sm" variant="ghost" onClick={load} disabled={busy}>
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-4 w-4" />}
        </Button>
      </div>
      {error && <p className="text-sm text-destructive">{error}</p>}
      {busy && turns === null && <p className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="h-4 w-4 animate-spin" /> Translating…</p>}
      {list.map((t, i) => (
        <div key={t.id} className="rounded-lg border p-3 text-sm">
          <div className="mb-1 text-xs font-medium text-muted-foreground">#{i + 1}</div>
          <p className="whitespace-pre-wrap" lang="en">{t.text}</p>
          {t.flags.filter((f) => f.severity !== "info").map((f, j) => (
            <p key={j} className="mt-1 flex items-start gap-1 text-xs text-amber-700"><AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" />{f.message}</p>
          ))}
        </div>
      ))}
    </div>
  );
}
