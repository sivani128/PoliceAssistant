"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { Printer } from "lucide-react";
import { AppShell } from "@/components/app-shell";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { langName } from "@/lib/languages";
import type { Translation } from "@/lib/types";
import { fmtDateTime } from "@/lib/utils";
import { useComplaint } from "@/lib/use-complaint";

const DISCLAIMER_EN = "This is a written record of the complaint as narrated orally by the complainant, prepared by the officer with typing assistance from software and reviewed by the officer. It is not a First Information Report (FIR) unless registered as such by the officer in charge.";
const DISCLAIMER_HI = "यह शिकायतकर्ता द्वारा मौखिक रूप से दी गई शिकायत का लिखित रूप है, जिसे अधिकारी ने सॉफ़्टवेयर की टाइपिंग सहायता से तैयार किया है और जाँचा है। यह तब तक प्रथम सूचना रिपोर्ट (FIR) नहीं है जब तक प्रभारी अधिकारी द्वारा इसे दर्ज न किया जाए।";

export default function PrintPage() {
  const { id } = useParams<{ id: string }>();
  const { complaint: c } = useComplaint(id);
  const [translations, setTranslations] = useState<Translation[]>([]);
  useEffect(() => { api.get<Translation[]>(`/complaints/${id}/translations`).then(setTranslations).catch(() => {}); }, [id]);
  if (!c || !c.final_text) return <AppShell roles={["officer", "sho"]}><p>Loading…</p></AppShell>;

  const sections = [
    { lang: c.narration_language, label: `Original (${langName(c.narration_language)})`, text: c.final_text, original: true },
    ...translations.filter((t) => t.verified).map((t) => ({ lang: t.language, label: `${langName(t.language)} translation`, text: t.text, original: false })),
  ];
  const p = c.complainant;
  return (
    <AppShell roles={["officer", "sho"]}>
      <div className="no-print mb-4 flex items-center justify-between">
        <p className="text-sm text-muted-foreground">Unverified translations are not included.</p>
        <Button onClick={() => window.print()}><Printer /> Print</Button>
      </div>
      <div className="mx-auto max-w-[210mm] space-y-8">
        {sections.map((s) => (
          <section key={s.lang} className="print-page rounded-md border bg-white p-10 text-[11.5pt] leading-relaxed text-black print:border-0 print:p-0">
            <h1 className="text-lg font-bold">Complaint / शिकायत</h1>
            <table className="my-3 w-full border-collapse text-[10pt]">
              <tbody>
                {[["Reference No. (not an FIR No.)", c.reference_no],
                  ["Registered at", `${c.registered_place || "Police station"}, ${fmtDateTime(c.registered_at || c.created_at)}`],
                  ["Complainant", [p.name, p.age && `, Age ${p.age}`, p.gender && `, ${p.gender}`].filter(Boolean).join(" ")],
                  ["Address", p.address], ["Phone", p.phone], ["Narrated in", langName(c.narration_language)],
                  ["This copy", s.label], ["Finalised on", fmtDateTime(c.finalized_at)]].map(([k, v]) => (
                  <tr key={k}><td className="w-1/3 border border-gray-500 bg-gray-100 px-2 py-1">{k}</td><td className="border border-gray-500 px-2 py-1">{v}</td></tr>
                ))}
              </tbody>
            </table>
            <h2 className="border-b-2 border-black pb-1 font-semibold">{s.label}</h2>
            <div lang={s.lang} className="narrative mt-3 space-y-3 text-justify">{s.text.split("\n\n").map((para, i) => <p key={i}>{para}</p>)}</div>
            {s.original && <p className="mt-4 text-[10pt]">Read over to the complainant in {langName(c.narration_language)} on {fmtDateTime(c.readback_confirmed_at)}, who stated it is correctly recorded.</p>}
            <div className="mt-16 grid grid-cols-2 gap-10 text-[9.5pt]">
              <div className="border-t border-black pt-1">Signature / thumb impression of complainant<br />शिकायतकर्ता के हस्ताक्षर / अंगूठा निशान<br /><br />Date:</div>
              <div className="border-t border-black pt-1">Signature of officer<br /><br /><br />Date:</div>
            </div>
            <p className="mt-8 border-t border-dashed pt-2 text-[8.5pt] text-gray-700">{DISCLAIMER_EN}<br />{DISCLAIMER_HI}<br />SHA-256: {c.final_text_sha256}</p>
          </section>
        ))}
      </div>
    </AppShell>
  );
}
