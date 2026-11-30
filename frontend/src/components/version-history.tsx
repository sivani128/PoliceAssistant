"use client";

import { useState } from "react";
import { History } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { PlaceholderText } from "@/components/placeholder-text";
import { api } from "@/lib/api";
import type { Draft, VersionSummary } from "@/lib/types";
import { fmtDateTime } from "@/lib/utils";

const SOURCE_LABEL: Record<string, string> = {
  ai_generated: "AI draft", ai_regenerated: "AI re-draft", officer_edit: "Officer edit", restore: "Restored",
};

export function VersionHistory({ complaintId, currentVersion, language, disabled, onRestored }: {
  complaintId: string; currentVersion: number; language: string; disabled?: boolean; onRestored: (d: Draft) => void;
}) {
  const [open, setOpen] = useState(false);
  const [versions, setVersions] = useState<VersionSummary[]>([]);
  const [preview, setPreview] = useState<Draft | null>(null);

  const load = async () => {
    setVersions(await api.get<VersionSummary[]>(`/complaints/${complaintId}/draft/versions`));
    setPreview(null);
  };
  const show = async (v: number) => setPreview(await api.get<Draft>(`/complaints/${complaintId}/draft/versions/${v}`));
  const restore = async (v: number) => {
    const d = await api.post<Draft>(`/complaints/${complaintId}/draft/restore/${v}`);
    onRestored(d);
    setOpen(false);
  };

  return (
    <Dialog open={open} onOpenChange={(o) => { setOpen(o); if (o) load(); }}>
      <DialogTrigger asChild><Button variant="outline" size="sm"><History /> History (v{currentVersion})</Button></DialogTrigger>
      <DialogContent className="max-w-3xl">
        <DialogHeader>
          <DialogTitle>Version history</DialogTitle>
          <DialogDescription>Every AI draft and every officer save is kept until the working draft is deleted.</DialogDescription>
        </DialogHeader>
        <div className="grid gap-4 md:grid-cols-[220px_1fr]">
          <ul className="max-h-[60vh] space-y-1 overflow-y-auto">
            {versions.map((v) => (
              <li key={v.version}>
                <button onClick={() => show(v.version)} className="w-full rounded-md border px-2 py-1.5 text-left text-sm hover:bg-muted">
                  <b>v{v.version}</b> · {SOURCE_LABEL[v.source] ?? v.source}
                  {v.version === currentVersion && " (current)"}
                  <div className="text-xs text-muted-foreground">{fmtDateTime(v.created_at)}</div>
                </button>
              </li>
            ))}
          </ul>
          <div className="max-h-[60vh] overflow-y-auto rounded-md border p-3">
            {!preview ? <p className="text-sm text-muted-foreground">Select a version to preview.</p> : (
              <div className="space-y-3">
                {preview.content.blocks.map((b) => (
                  <p key={b.id} lang={language} className={b.status === "removed" ? "narrative line-through opacity-50" : "narrative"}>
                    <PlaceholderText text={b.text} />
                  </p>
                ))}
                {preview.version !== currentVersion && (
                  <Button size="sm" disabled={disabled} onClick={() => restore(preview.version)}>Restore v{preview.version} as a new version</Button>
                )}
              </div>
            )}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
