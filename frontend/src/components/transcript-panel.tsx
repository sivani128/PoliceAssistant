"use client";

import { useState } from "react";
import { AlertTriangle, Keyboard, Languages, Pencil, Trash2 } from "lucide-react";
import { FlagList } from "@/components/flag-list";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { LANGUAGES, langName } from "@/lib/languages";
import type { Segment } from "@/lib/types";
import { cn } from "@/lib/utils";

/** What was heard, one entry per recording, in the complaint's language. No speaker labels. */
export function TranscriptPanel({
  complaintId, segments, onChange, readOnly, highlight, alertIds, uncited, language, hideTyping,
}: {
  complaintId: string;
  segments: Segment[];
  onChange: (segments: Segment[]) => void;
  readOnly?: boolean;
  highlight?: Set<string>;
  alertIds?: Set<string>;
  uncited?: Set<string>;
  language: string;
  hideTyping?: boolean;
}) {
  const [editing, setEditing] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [showOriginal, setShowOriginal] = useState<Set<string>>(new Set());
  const [typed, setTyped] = useState("");
  const [typedLang, setTypedLang] = useState(language);
  const [busy, setBusy] = useState(false);

  const saveEdit = async (s: Segment) => {
    setBusy(true);
    try {
      const updated = await api.patch<Segment>(`/complaints/${complaintId}/segments/${s.id}`, { text: draft });
      onChange(segments.map((x) => (x.id === s.id ? updated : x)));
      setEditing(null);
    } finally { setBusy(false); }
  };

  const remove = async (s: Segment) => {
    if (!confirm(`Remove recording #${s.seq}?`)) return;
    await api.del(`/complaints/${complaintId}/segments/${s.id}`);
    onChange(segments.filter((x) => x.id !== s.id));
  };

  const addTyped = async () => {
    if (!typed.trim()) return;
    setBusy(true);
    try {
      const seg = await api.post<Segment>(`/complaints/${complaintId}/segments`, { text: typed, speaker: "conversation", language: typedLang });
      onChange([...segments, seg]);
      setTyped("");
    } finally { setBusy(false); }
  };

  const toggleOriginal = (id: string) => setShowOriginal((prev) => {
    const n = new Set(prev);
    if (n.has(id)) n.delete(id); else n.add(id);
    return n;
  });

  return (
    <div className="space-y-2">
      {segments.length === 0 && <p className="text-sm text-muted-foreground">Nothing recorded yet.</p>}
      <ol className="space-y-2">
        {segments.map((s) => {
          const converted = !!s.spoken_language && s.spoken_language !== language;
          return (
            <li key={s.id} id={`seg-${s.id}`}
                className={cn("rounded-lg border bg-card p-2.5 transition-colors",
                  highlight?.has(s.id) && "border-primary bg-primary/5 ring-1 ring-primary",
                  alertIds?.has(s.id) && "border-destructive ring-1 ring-destructive",
                  uncited?.has(s.id) && "border-warning")}>
              <div className="mb-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
                <span className="font-mono font-semibold">#{s.seq}</span>
                <span>{s.source === "typed" ? "typed" : "recording"}</span>
                {converted && (
                  <button type="button" onClick={() => toggleOriginal(s.id)} className="flex items-center gap-1 underline-offset-2 hover:underline">
                    <Languages className="h-3 w-3" />
                    {s.spoken_language === "mixed" ? "mixed languages" : `spoken in ${langName(s.spoken_language!)}`} → converted
                  </button>
                )}
                {s.confidence !== null && s.confidence < 0.6 && (
                  <span className="flex items-center gap-1 text-accent-foreground"><AlertTriangle className="h-3 w-3" /> unclear audio – check</span>
                )}
                {s.edited_by_officer && <span>· corrected by officer</span>}
                {uncited?.has(s.id) && <span className="font-semibold text-accent-foreground">· not used in statement</span>}
                {!readOnly && editing !== s.id && (
                  <span className="ml-auto flex gap-1">
                    <Button size="icon" variant="ghost" className="h-7 w-7" aria-label="Edit" onClick={() => { setEditing(s.id); setDraft(s.text); }}><Pencil /></Button>
                    <Button size="icon" variant="ghost" className="h-7 w-7" aria-label="Delete" onClick={() => remove(s)}><Trash2 /></Button>
                  </span>
                )}
              </div>
              {editing === s.id ? (
                <div className="space-y-2">
                  <Textarea lang={language} value={draft} maxLength={5000} onChange={(e) => setDraft(e.target.value)} rows={4} />
                  <div className="flex gap-2">
                    <Button size="sm" onClick={() => saveEdit(s)} disabled={busy}>Save correction</Button>
                    <Button size="sm" variant="ghost" onClick={() => setEditing(null)}>Cancel</Button>
                  </div>
                </div>
              ) : (
                <p lang={language} className="narrative whitespace-pre-wrap text-[0.95rem]">{s.text}</p>
              )}
              {converted && showOriginal.has(s.id) && (
                <p lang={s.spoken_language ?? undefined} className="mt-1.5 rounded bg-muted px-2 py-1 text-sm text-muted-foreground">
                  <span className="text-xs font-semibold">As spoken: </span>{s.original_text}
                </p>
              )}
              <FlagList flags={(s.flags ?? []).filter((f) => f.code !== "SPEAKER_UNSURE")} />
            </li>
          );
        })}
      </ol>
      {!readOnly && !hideTyping && (
        <div className="space-y-2 rounded-md border border-dashed p-2.5">
          <div className="flex flex-wrap items-center gap-2">
            <label className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground"><Keyboard className="h-3.5 w-3.5" /> Or type it</label>
            <Select className="h-9 w-44 text-xs" value={typedLang} onChange={(e) => setTypedLang(e.target.value)} aria-label="Typed in language">
              {LANGUAGES.map((l) => <option key={l.code} value={l.code}>Typed in {l.name}</option>)}
            </Select>
          </div>
          <Textarea lang={typedLang} value={typed} maxLength={5000} onChange={(e) => setTyped(e.target.value)} rows={2} />
          <Button size="sm" variant="outline" onClick={addTyped} disabled={busy || !typed.trim()}>Add</Button>
        </div>
      )}
    </div>
  );
}
