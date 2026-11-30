import { Fragment } from "react";
import { placeholderLabel } from "@/lib/utils";

/** Renders text with [[UNKNOWN:KEY]] placeholders as highlighted chips. */
export function PlaceholderText({ text }: { text: string }) {
  const parts = text.split(/(\[\[UNKNOWN:[A-Z_]+\]\])/g);
  return (
    <>
      {parts.map((p, i) => {
        const m = p.match(/^\[\[UNKNOWN:([A-Z_]+)\]\]$/);
        return m ? (
          <mark key={i} className="mx-0.5 rounded border border-destructive/50 bg-destructive/10 px-1.5 py-0.5 text-xs font-bold uppercase tracking-wide text-destructive">
            {placeholderLabel(m[1])}
          </mark>
        ) : (
          <Fragment key={i}>{p}</Fragment>
        );
      })}
    </>
  );
}
