"use client";

import { KeyRound } from "lucide-react";
import { useMeta } from "@/lib/meta";

/** Shown when no AI key is configured: the app still runs end to end with an offline stand-in. */
export function KeyNotice() {
  const meta = useMeta();
  if (!meta || (meta.llm_key_set && meta.stt_key_set)) return null;
  const missing = [!meta.stt_key_set && "speech-to-text", !meta.llm_key_set && "statement drafting"].filter(Boolean).join(" and ");
  return (
    <div role="status" className="no-print border-b border-amber-300 bg-amber-50 text-amber-900">
      <div className="container flex items-start gap-2 py-2 text-sm">
        <KeyRound className="mt-0.5 h-4 w-4 shrink-0" />
        <p>
          <strong>AI key not set</strong> — {missing} use an offline demo stand-in. Recorded speech is not transcribed:
          type what was said instead. To turn on real AI, put a free <code>GROQ_API_KEY</code> in <code>.env</code> and restart.
        </p>
      </div>
    </div>
  );
}
