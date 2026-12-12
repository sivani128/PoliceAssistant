"use client";
import { useRef, useState } from "react";
import { Check, Sparkles } from "lucide-react";
import { DictateButton } from "@/components/dictate-button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api } from "@/lib/api";
import type { Complainant } from "@/lib/types";
import { cn } from "@/lib/utils";

type Field = Exclude<keyof Complainant, "prefilled">;

/**
 * Complainant details. Fields the complainant mentioned in the conversation are filled in automatically
 * (only empty fields; her exact words are shown) and marked "from conversation" until the officer
 * confirms or edits them. Officer-entered values are never overwritten.
 */
export function ComplainantForm({ complaintId, initial, disabled, compact }: {
  complaintId: string; initial: Complainant; disabled?: boolean; compact?: boolean;
}) {
  const [c, setC] = useState<Complainant>(initial);
  const cRef = useRef(c);
  cRef.current = c;
  const [saved, setSaved] = useState<"idle" | "saving" | "saved" | "error">("idle");
  const prefilled = c.prefilled ?? {};
  const pendingCount = Object.keys(prefilled).length;

  const save = async (next: Complainant) => {
    setSaved("saving");
    try {
      await api.put(`/complaints/${complaintId}/complainant`, next);
      setSaved("saved");
    } catch {
      setSaved("error");
    }
  };
  // a prefilled mark stays only while the value is unchanged; editing or confirming removes it
  const clean = (next: Complainant): Complainant => {
    const p = { ...(next.prefilled ?? {}) };
    for (const k of Object.keys(p)) if ((next as unknown as Record<string, string>)[k] !== p[k].value) delete p[k];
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

  const field = (k: Field) => ({
    value: c[k],
    disabled,
    className: cn(prefilled[k] && "border-amber-500 bg-amber-50"),
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setC(clean({ ...c, [k]: e.target.value } as Complainant)),
    onBlur: () => save(c),
  });
  const label = (k: Field, text: string, id: string) => (
    <div className="flex items-center justify-between gap-1">
      <Label htmlFor={id}>{text}</Label>
      {prefilled[k] && (
        <span className="flex items-center gap-1 text-[11px] text-amber-700" title={`Said in the conversation: “${prefilled[k].quote}”`}>
          <Sparkles className="h-3 w-3" /> from conversation
          <button type="button" className="ml-1 rounded border border-amber-400 px-1 hover:bg-amber-100" onClick={() => confirm(k)} disabled={disabled}>
            <Check className="inline h-3 w-3" /> correct
          </button>
        </span>
      )}
    </div>
  );

  return (
    <Card>
      <CardHeader className={compact ? "pb-1" : undefined}>
        <CardTitle className="flex items-center gap-2">
          Complainant details
          {pendingCount > 0 && <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800">{pendingCount} filled from conversation — please check</span>}
        </CardTitle>
        <CardDescription>
          Filled automatically from the conversation, where possible. Type, or press Speak next to a field. Stored encrypted.
          {saved === "saving" && " · Saving…"}{saved === "saved" && " · Saved"}{saved === "error" && " · Could not save"}
          {pendingCount > 1 && <button type="button" className="ml-2 underline" onClick={confirmAll} disabled={disabled}>All correct</button>}
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-3 sm:grid-cols-6">
        <div className="space-y-1 sm:col-span-3">{label("name", "Name *", "cn")}<Input id="cn" {...field("name")} />{speak("name")}</div>
        <div className="space-y-1 sm:col-span-1">{label("relation", "Relation", "cr")}
          <Select id="cr" {...field("relation")}>
            <option value=""></option><option>S/o</option><option>D/o</option><option>W/o</option><option>C/o</option>
          </Select>
        </div>
        <div className="space-y-1 sm:col-span-2">{label("relative_name", "Father / husband / guardian", "crn")}<Input id="crn" {...field("relative_name")} />{speak("relative_name")}</div>
        <div className="space-y-1 sm:col-span-1">{label("age", "Age", "ca")}<Input id="ca" inputMode="numeric" {...field("age")} /></div>
        <div className="space-y-1 sm:col-span-1">{label("gender", "Gender", "cg")}<Input id="cg" {...field("gender")} /></div>
        <div className="space-y-1 sm:col-span-4">{label("phone", "Phone", "cp")}<Input id="cp" inputMode="tel" {...field("phone")} /></div>
        <div className="space-y-1 sm:col-span-6">{label("address", "Address", "cad")}<Input id="cad" {...field("address")} />{speak("address")}</div>
      </CardContent>
    </Card>
  );
}
