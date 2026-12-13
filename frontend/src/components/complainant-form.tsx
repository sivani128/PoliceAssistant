"use client";

import { ChevronDown, ChevronRight } from "lucide-react";
import { useRef, useState } from "react";
import { Check, User, Users } from "lucide-react";
import { DictateButton } from "@/components/dictate-button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError, api } from "@/lib/api";
import { RELATIONS } from "@/lib/languages";
import type { Complainant } from "@/lib/types";
import { cn } from "@/lib/utils";

type Field = Exclude<keyof Complainant, "prefilled">;

/**
 * Complainant details. Fields the complainant mentioned in the conversation are filled in automatically
 * (only empty fields; her exact words show on hover) and marked in amber with a small check until the officer
 * confirms or edits them. Officer-entered values are never overwritten.
 */
export function ComplainantForm({ complaintId, initial, disabled, compact, open = true, onToggle }: {
  complaintId: string; initial: Complainant; disabled?: boolean; compact?: boolean;
  open?: boolean; onToggle?: () => void;             // collapsible: one header, fields underneath when open
}) {
  const [c, setC] = useState<Complainant>(initial);
  const cRef = useRef(c);
  cRef.current = c;
  const [saved, setSaved] = useState<"idle" | "saving" | "saved" | "error">("idle");
  const [saveError, setSaveError] = useState<string | null>(null);
  const prefilled = c.prefilled ?? {};
  const pendingCount = Object.keys(prefilled).length;

  const save = async (next: Complainant) => {
    setSaved("saving");
    setSaveError(null);
    try {
      await api.put(`/complaints/${complaintId}/complainant`, next);
      setSaved("saved");
    } catch (e) {
      setSaved("error");
      setSaveError(e instanceof ApiError ? e.message : "Could not save");
    }
  };
  // a prefilled mark stays only while the value is unchanged; editing or confirming removes it
  const clean = (next: Complainant): Complainant => {
    const p = { ...(next.prefilled ?? {}) };
    for (const k of Object.keys(p)) if (((next as unknown as Record<string, string>)[k] ?? "") !== p[k].value) delete p[k];
    return { ...next, prefilled: p };
  };
  const confirm = (k: Field) => {
    const p = { ...prefilled };
    delete p[k];
    const next = { ...c, prefilled: p };
    setC(next);
    save(next);
  };
  // a spoken value replaces the field (as spoken, not translated) and is saved straight away
  const dictated = (k: Field) => (text: string) => {
    const next = clean({ ...cRef.current, [k]: text } as Complainant);
    setC(next);
    void save(next);
  };
  const speak = (k: Field) => (
    <DictateButton complaintId={complaintId} target="field" label="Speak" disabled={disabled} onText={dictated(k)} />
  );
  const confirmAll = () => { const next = { ...c, prefilled: {} }; setC(next); save(next); };

  const MAX: Partial<Record<Field, number>> = { name: 200, relative_name: 200, victim_name: 200, address: 600, phone: 24, gender: 32 };
  const field = (k: Field) => ({
    value: (c[k] as string | undefined) ?? "",
    ...(MAX[k] ? { maxLength: MAX[k] } : {}),
    disabled,
    className: cn(prefilled[k] && "border-amber-500 bg-amber-50 pr-10"),
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setC(clean({ ...c, [k]: e.target.value } as Complainant)),
    onBlur: () => save(c),
  });
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  const label = (_k: Field, text: string, id: string) => <Label htmlFor={id}>{text}</Label>;
  // filled from the conversation: amber field with a small check inside it; hover shows the words heard
  const tick = (k: Field, inSelect = false) => prefilled[k] && (
    <button type="button" disabled={disabled} onClick={() => confirm(k)} aria-label="Mark as correct"
            title={`Correct? Heard: “${prefilled[k].quote}”`}
            className={cn("absolute top-1/2 -translate-y-1/2 rounded-md border border-amber-400 bg-white p-1 text-amber-700 hover:bg-amber-100",
                          inSelect ? "right-8" : "right-1.5")}>
      <Check className="h-3.5 w-3.5" />
    </button>
  );
  const box = (k: Field, el: React.ReactNode, inSelect = false) => <div className="relative">{el}{tick(k, inSelect)}</div>;

  return (
    <Card>
      <CardHeader className={cn("flex-row items-center justify-between space-y-0", compact || !open ? "py-3" : undefined)}>
        <CardTitle className="flex items-center gap-2 text-base">
          {onToggle ? (
            <button type="button" onClick={onToggle} className="flex items-center gap-2" aria-expanded={open}>
              {open ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />} Complainant details
            </button>
          ) : "Complainant details"}
          {pendingCount > 0 && <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800">{pendingCount} to check</span>}
        </CardTitle>
        <div className="flex items-center gap-3 text-xs text-muted-foreground">
          {saved === "saving" && "Saving…"}{saved === "saved" && "Saved"}
          {pendingCount > 1 && open && <button type="button" className="underline" onClick={confirmAll} disabled={disabled}>All correct</button>}
        </div>
      </CardHeader>
      {open && <CardContent className="space-y-4">
        {saved === "error" && <p role="alert" className="rounded-md bg-destructive/10 px-3 py-2 text-sm text-destructive">Not saved — {saveError}</p>}
        <div className="grid gap-3 sm:grid-cols-6">
          <div className="space-y-1 sm:col-span-3">{label("name", "Complainant’s name *", "cn")}{box("name", <Input id="cn" {...field("name")} />)}{speak("name")}</div>
          <div className="space-y-1 sm:col-span-1">{label("age", "Age", "ca")}{box("age", <Input id="ca" inputMode="numeric" maxLength={3} placeholder="years" {...field("age")} />)}</div>
          <div className="space-y-1 sm:col-span-2">{label("gender", "Gender", "cg")}{box("gender", <Input id="cg" {...field("gender")} />)}</div>
          <div className="space-y-1 sm:col-span-3">{label("relation", "Son / daughter / wife of", "cr")}
            {box("relation", <Select id="cr" {...field("relation")}>
              <option value="">—</option>
              <option value="S/o">S/o — son of</option><option value="D/o">D/o — daughter of</option>
              <option value="W/o">W/o — wife of</option><option value="C/o">C/o — care of</option>
            </Select>, true)}
          </div>
          <div className="space-y-1 sm:col-span-3">{label("relative_name", "Name of father / husband / guardian", "crn")}{box("relative_name", <Input id="crn" {...field("relative_name")} />)}{speak("relative_name")}</div>
          <div className="space-y-1 sm:col-span-2">{label("phone", "Phone (WhatsApp)", "cp")}{box("phone", <Input id="cp" inputMode="tel" placeholder="10-digit mobile" {...field("phone")} />)}</div>
          <div className="space-y-1 sm:col-span-4">{label("address", "Address", "cad")}{box("address", <Input id="cad" {...field("address")} />)}{speak("address")}</div>
        </div>

        <fieldset className="rounded-lg border bg-muted/30 p-3">
          <legend className="px-1 text-sm font-semibold">Complaint is for</legend>
          <div className="flex flex-wrap items-center gap-2">
            {([["self", "The complainant", User], ["other", "Someone else", Users]] as const).map(([v, text, Icon]) => (
              <button key={v} type="button" disabled={disabled}
                      onClick={() => { const next = clean({ ...c, filing_for: c.filing_for === v ? "" : v }); setC(next); void save(next); }}
                      className={cn("inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-sm transition-colors",
                        c.filing_for === v ? "border-primary bg-primary text-primary-foreground" : "bg-background hover:bg-muted")}>
                <Icon className="h-4 w-4" /> {text}
              </button>
            ))}
            {prefilled.filing_for && (
              <button type="button" disabled={disabled} onClick={() => confirm("filing_for")} aria-label="Mark as correct"
                      title={`Correct? Heard: “${prefilled.filing_for.quote}”`}
                      className="rounded-md border border-amber-400 bg-amber-50 p-1 text-amber-700 hover:bg-amber-100">
                <Check className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
          {c.filing_for === "other" && (
            <div className="mt-3 grid gap-3 sm:grid-cols-6">
              <div className="space-y-1 sm:col-span-3">{label("victim_name", "Name of that person", "vn")}{box("victim_name", <Input id="vn" {...field("victim_name")} />)}{speak("victim_name")}</div>
              <div className="space-y-1 sm:col-span-2">{label("victim_relation", "Relation to complainant", "vr")}
                {box("victim_relation", <Select id="vr" {...field("victim_relation")} onBlur={undefined}
                        onChange={(e) => { const next = clean({ ...c, victim_relation: e.target.value }); setC(next); void save(next); }}>
                  <option value="">—</option>
                  {RELATIONS.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
                </Select>, true)}
              </div>
              <div className="space-y-1 sm:col-span-1">{label("victim_age", "Their age", "va")}{box("victim_age", <Input id="va" inputMode="numeric" maxLength={3} {...field("victim_age")} />)}</div>
            </div>
          )}
        </fieldset>
      </CardContent>}
    </Card>
  );
}
