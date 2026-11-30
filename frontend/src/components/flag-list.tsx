"use client";
import { AlertOctagon, AlertTriangle, Check, Info } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import type { Flag } from "@/lib/types";

const ICON = { blocking: AlertOctagon, warning: AlertTriangle, info: Info };
const TONE = {
  blocking: "border-destructive/40 bg-destructive/5 text-destructive",
  warning: "border-warning/50 bg-accent text-accent-foreground",
  info: "border-border bg-muted text-muted-foreground",
};

export function FlagList({ flags, onAcknowledge, disabled }: { flags: Flag[]; onAcknowledge?: (f: Flag) => void; disabled?: boolean }) {
  const visible = flags.filter((f) => f.code !== "UNKNOWN_PLACEHOLDER");
  if (!visible.length) return null;
  return (
    <ul className="mt-2 space-y-1.5">
      {visible.map((f, i) => {
        const Icon = f.acknowledged ? Check : ICON[f.severity];
        return (
          <li key={`${f.code}-${f.evidence}-${i}`} className={cn("flex items-start gap-2 rounded-md border px-2.5 py-1.5 text-xs", f.acknowledged ? TONE.info : TONE[f.severity])}>
            <Icon className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            <span className="flex-1">
              <span className="font-semibold">{f.code.replace(/_/g, " ")}</span> — {f.message}
              {f.acknowledged && <span className="ml-1 italic">(checked by officer)</span>}
            </span>
            {onAcknowledge && f.severity !== "info" && !f.acknowledged && (
              <Button size="sm" variant="outline" className="h-6 px-2 text-[11px]" disabled={disabled} onClick={() => onAcknowledge(f)}>
                I have checked this
              </Button>
            )}
          </li>
        );
      })}
    </ul>
  );
}
