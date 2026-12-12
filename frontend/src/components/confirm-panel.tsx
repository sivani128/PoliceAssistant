"use client";
import { MessageCircleQuestion } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { DraftContent } from "@/lib/types";

/** Details heard only in a question, or unclear — kept OUT of the statement until the complainant confirms. */
export function ConfirmPanel({ content, language, onHover }: {
  content: DraftContent; language: string; onHover?: (ids: string[] | null) => void;
}) {
  const items = content.needs_confirmation ?? [];
  if (!items.length) return null;
  return (
    <Card className="border-amber-400">
      <CardHeader className="pb-1">
        <CardTitle className="flex items-center gap-2 text-amber-700"><MessageCircleQuestion className="h-4 w-4" /> Confirm with the complainant</CardTitle>
        <CardDescription>Heard only in a question or unclear, so not written in the statement. Ask the complainant, then use “Add more details”.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-1.5">
        {items.map((n, i) => (
          <div key={i} onMouseEnter={() => onHover?.(n.segment_id ? [n.segment_id] : null)} onMouseLeave={() => onHover?.(null)}
               className="rounded-md border border-amber-300 bg-amber-50 px-2 py-1.5 text-sm">
            <p className="font-medium">{n.detail}</p>
            {n.quote && <p lang={language} className="text-xs text-muted-foreground">“{n.quote}”</p>}
          </div>
        ))}
      </CardContent>
    </Card>
  );
}
