"use client";

import { useEffect, useRef, useState } from "react";
import { AlertTriangle, Languages, Loader2 } from "lucide-react";
import { api } from "@/lib/api";
import type { Block, Flag } from "@/lib/types";

export interface EnglishLine { text: string; flags: Flag[] }

/** English check copy of the statement paragraphs (by block id). Refreshes when a paragraph's text changes. */
export function useStatementEnglish(complaintId: string, blocks: Block[], language: string) {
  const [lines, setLines] = useState<Record<string, EnglishLine>>({});
  const [busy, setBusy] = useState(false);
  const live = blocks.filter((b) => b.status !== "removed");
  const key = live.map((b) => `${b.id}:${b.text}`).join("|");
  const seq = useRef(0);
  useEffect(() => {
    if (language === "en" || !live.length) { setLines({}); return; }
    const mine = ++seq.current;
    const t = setTimeout(async () => {
      setBusy(true);
      try {
        const r = await api.post<{ blocks: { id: string; text: string; flags: Flag[] }[] }>(`/complaints/${complaintId}/statement/english`, {});
        if (mine === seq.current) setLines(Object.fromEntries(r.blocks.map((b) => [b.id, { text: b.text, flags: b.flags }])));
      } catch { /* keep the previous copy; it refreshes with the next change */ }
      finally { if (mine === seq.current) setBusy(false); }
    }, 1500);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [complaintId, key, language]);
  return { lines, busy, enabled: language !== "en" };
}

/** The English line shown under one paragraph. */
export function EnglishCheck({ line, busy }: { line?: EnglishLine; busy?: boolean }) {
  if (!line && !busy) return null;
  return (
    <div className="mt-2 rounded-md border border-dashed bg-muted/40 px-3 py-2" data-testid="english-check">
      <div className="mb-0.5 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
        <Languages className="h-3.5 w-3.5" /> English check {busy && <Loader2 className="h-3 w-3 animate-spin" />}
      </div>
      {line && <p lang="en" className="text-sm leading-relaxed text-foreground/80">{line.text}</p>}
      {line?.flags.filter((f) => f.severity !== "info").map((f, i) => (
        <p key={i} className="mt-1 flex items-start gap-1 text-xs text-amber-700"><AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" />{f.message}</p>
      ))}
    </div>
  );
}
