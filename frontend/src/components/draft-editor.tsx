"use client";

import { useState } from "react";
import { ArrowDown, ArrowUp, Check, CircleSlash, Pencil, Plus, RotateCcw, Undo2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { DictateButton, appendText } from "@/components/dictate-button";
import { FlagList } from "@/components/flag-list";
import { PlaceholderText } from "@/components/placeholder-text";
import { EnglishCheck, type EnglishLine } from "@/components/statement-english";
import { NOT_KNOWN_PHRASE } from "@/lib/languages";
import type { Block, Flag, Segment } from "@/lib/types";
import { cn, placeholderLabel } from "@/lib/utils";

export function blockProblems(b: Block): string[] {
  const p: string[] = [];
  const placeholders = Array.from(b.text.matchAll(/\[\[UNKNOWN:([A-Z_]+)\]\]/g)).map((m) => m[1]);
  if (placeholders.length) p.push(`Fill in or mark not known: ${placeholders.map(placeholderLabel).join(", ")}`);
  if (b.flags.some((f) => f.severity === "blocking" && !f.acknowledged && f.code !== "UNKNOWN_PLACEHOLDER")) {
    p.push("Resolve or confirm the red checks");
  }
  return p;
}

const ORIGIN_LABEL: Record<Block["origin"], string> = { ai: "AI draft", officer_edited: "Edited by officer", officer: "Added by officer" };

function BlockCard({
  block, index, total, segSeq, language, disabled, onChange, onMove, onHover, complaintId, english, englishBusy,
}: {
  block: Block; index: number; total: number; segSeq: Map<string, number>; language: string; disabled?: boolean;
  complaintId?: string; english?: EnglishLine; englishBusy?: boolean;
  onChange: (b: Block) => void; onMove: (dir: -1 | 1) => void; onHover: (ids: string[] | null) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(block.text);
  const [fill, setFill] = useState<{ key: string; value: string } | null>(null);
  const problems = blockProblems(block);
  const removed = block.status === "removed";
  const placeholders = Array.from(new Set(Array.from(block.text.matchAll(/\[\[UNKNOWN:([A-Z_]+)\]\]/g)).map((m) => m[1])));

  const replacePlaceholder = (key: string, value: string) => {
    if (!value.trim()) return;
    onChange({ ...block, text: block.text.split(`[[UNKNOWN:${key}]]`).join(value.trim()), status: "pending" });
    setFill(null);
  };
  const acknowledge = (f: Flag) =>
    onChange({ ...block, flags: block.flags.map((x) => (x.code === f.code && x.evidence === f.evidence ? { ...x, acknowledged: true } : x)) });

  return (
    <div
      onMouseEnter={() => onHover(block.source_segment_ids)}
      onMouseLeave={() => onHover(null)}
      className={cn("rounded-lg border bg-card p-3 shadow-sm",
        block.status === "approved" && "border-success/60 bg-success/[0.03]",
        removed && "opacity-50",
        problems.length > 0 && !removed && "border-l-4 border-l-destructive")}
    >
      <div className="mb-2 flex flex-wrap items-center gap-1.5 text-xs">
        <span className="font-semibold">¶ {index + 1}</span>
        <Badge variant="outline">{ORIGIN_LABEL[block.origin]}</Badge>
        {block.status === "approved" && <Badge variant="success"><Check className="h-3 w-3" /> Approved</Badge>}
        {removed && <Badge variant="secondary">Removed</Badge>}
        {block.source_segment_ids.length > 0 && (
          <span className="text-muted-foreground">
            from {block.source_segment_ids.map((id) => `#${segSeq.get(id) ?? "?"}`).join(" ")}
          </span>
        )}
        <span className="ml-auto flex gap-0.5">
          <Button size="icon" variant="ghost" className="h-7 w-7" disabled={disabled || index === 0} onClick={() => onMove(-1)} aria-label="Move up"><ArrowUp /></Button>
          <Button size="icon" variant="ghost" className="h-7 w-7" disabled={disabled || index === total - 1} onClick={() => onMove(1)} aria-label="Move down"><ArrowDown /></Button>
        </span>
      </div>

      {editing ? (
        <div className="space-y-2">
          <Textarea lang={language} value={text} maxLength={10000} onChange={(e) => setText(e.target.value)} rows={Math.max(3, Math.ceil(text.length / 80))} className="narrative" />
          {complaintId && (
            <DictateButton complaintId={complaintId} disabled={disabled} label="Speak the correction"
                           onText={(t) => setText((v) => appendText(v, t))} />
          )}
          <p className="text-xs text-muted-foreground">Only write what the complainant said. Keep [[UNKNOWN:…]] markers until you have the answer. Type or speak in any language, including English: it is converted into the statement language.</p>
          <div className="flex gap-2">
            <Button size="sm" disabled={disabled} onClick={() => { onChange({ ...block, text, status: "pending" }); setEditing(false); }}>Save paragraph</Button>
            <Button size="sm" variant="ghost" onClick={() => { setText(block.text); setEditing(false); }}>Cancel</Button>
          </div>
        </div>
      ) : (
        <>
          <p lang={language} className={cn("narrative whitespace-pre-wrap", removed && "line-through")}><PlaceholderText text={block.text} /></p>
          {!removed && <EnglishCheck line={english} busy={englishBusy && !english} />}
        </>
      )}

      {!removed && !editing && placeholders.length > 0 && (
        <div className="mt-2 space-y-1.5 rounded-md bg-destructive/5 p-2">
          {placeholders.map((key) => (
            <div key={key} className="flex flex-wrap items-center gap-2 text-xs">
              <span className="font-semibold text-destructive">{placeholderLabel(key)}</span>
              {fill?.key === key ? (
                <>
                  <Input lang={language} autoFocus className="h-8 w-64" placeholder="Complainant's answer, in their words"
                         value={fill.value} onChange={(e) => setFill({ key, value: e.target.value })}
                         onKeyDown={(e) => e.key === "Enter" && replacePlaceholder(key, fill.value)} />
                  {complaintId && (
                    <DictateButton complaintId={complaintId} disabled={disabled} label="Speak"
                                   onText={(t) => setFill((f) => (f ? { ...f, value: appendText(f.value, t) } : f))} />
                  )}
                  <Button size="sm" disabled={disabled} onClick={() => replacePlaceholder(key, fill.value)}>Insert</Button>
                  <Button size="sm" variant="ghost" onClick={() => setFill(null)}>Cancel</Button>
                </>
              ) : (
                <>
                  <Button size="sm" variant="outline" className="h-7" disabled={disabled} onClick={() => setFill({ key, value: "" })}>Enter answer</Button>
                  <Button size="sm" variant="outline" className="h-7" disabled={disabled}
                          onClick={() => replacePlaceholder(key, NOT_KNOWN_PHRASE[language] ?? "not known")}>
                    Complainant does not know
                  </Button>
                </>
              )}
            </div>
          ))}
        </div>
      )}

      <FlagList flags={block.flags} disabled={disabled || removed} onAcknowledge={acknowledge} />

      {!editing && (
        <div className="mt-3 flex flex-wrap gap-2">
          {removed ? (
            <Button size="sm" variant="outline" disabled={disabled} onClick={() => onChange({ ...block, status: "pending" })}><RotateCcw /> Restore</Button>
          ) : (
            <>
              {block.status === "approved" ? (
                <Button size="sm" variant="outline" disabled={disabled} onClick={() => onChange({ ...block, status: "pending" })}><Undo2 /> Un-approve</Button>
              ) : (
                <Button size="sm" variant="success" disabled={disabled || problems.length > 0} title={problems.join("; ")}
                        onClick={() => onChange({ ...block, status: "approved" })}><Check /> Approve</Button>
              )}
              <Button size="sm" variant="outline" disabled={disabled} onClick={() => { setText(block.text); setEditing(true); }}><Pencil /> Edit</Button>
              <Button size="sm" variant="ghost" disabled={disabled} onClick={() => onChange({ ...block, status: "removed" })}><CircleSlash /> Remove</Button>
            </>
          )}
        </div>
      )}
      {!removed && problems.length > 0 && block.status !== "approved" && (
        <p className="mt-2 text-xs text-destructive">Before approving: {problems.join(" · ")}</p>
      )}
    </div>
  );
}

export function DraftEditor({
  blocks, segments, language, disabled, onChange, onHover, hideAdd, complaintId, english, englishBusy,
}: {
  blocks: Block[]; segments: Segment[]; language: string; disabled?: boolean;
  onChange: (blocks: Block[]) => void; onHover: (ids: string[] | null) => void; hideAdd?: boolean;
  complaintId?: string;
  english?: Record<string, EnglishLine>; englishBusy?: boolean;   // English check copy under each paragraph
}) {
  const [newText, setNewText] = useState("");
  const segSeq = new Map(segments.map((s) => [s.id, s.seq]));

  const update = (i: number, b: Block) => onChange(blocks.map((x, j) => (j === i ? b : x)));
  const move = (i: number, dir: -1 | 1) => {
    const next = [...blocks];
    [next[i], next[i + dir]] = [next[i + dir], next[i]];
    onChange(next);
  };
  const add = () => {
    if (!newText.trim()) return;
    onChange([...blocks, { id: `o${Date.now()}`, text: newText.trim(), source_segment_ids: [], origin: "officer", status: "pending", flags: [] }]);
    setNewText("");
  };

  return (
    <div className="space-y-3">
      {blocks.map((b, i) => (
        <BlockCard key={`${b.id}-${b.text.length}-${b.status}`} block={b} index={i} total={blocks.length} segSeq={segSeq}
                   language={language} disabled={disabled} onChange={(nb) => update(i, nb)} onMove={(d) => move(i, d)} onHover={onHover}
                   complaintId={complaintId} english={english?.[b.id]} englishBusy={englishBusy} />
      ))}
      {!hideAdd && <div className="space-y-2 rounded-lg border border-dashed p-3">
        <p className="text-xs font-medium text-muted-foreground">Add a paragraph yourself, by voice or typing (only what the complainant said)</p>
        <Textarea lang={language} value={newText} maxLength={10000} onChange={(e) => setNewText(e.target.value)} rows={2}
          placeholder="Speak or type in any language — it is converted into the statement language" />
        <div className="flex flex-wrap items-start gap-2">
          {complaintId && (
            <DictateButton complaintId={complaintId} disabled={disabled} onText={(t) => setNewText((v) => appendText(v, t))} />
          )}
          <Button size="sm" variant="outline" onClick={add} disabled={disabled || !newText.trim()}><Plus /> Add paragraph</Button>
        </div>
      </div>}
    </div>
  );
}
