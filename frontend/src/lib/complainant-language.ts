"use client";

import { useEffect, useState } from "react";

/**
 * The complainant's language, as chosen by the officer when creating the complaint. Kept in this browser only
 * (no complaint content). Used as a hint when automatic language detection is unsure; "" means "detect".
 */
const key = (complaintId: string) => `policeassistant.complainantLanguage.${complaintId}`;

export function saveComplainantLanguage(complaintId: string, code: string) {
  try {
    if (code) window.localStorage.setItem(key(complaintId), code);
    else window.localStorage.removeItem(key(complaintId));
  } catch {
    /* storage unavailable: the hint is optional */
  }
}

export function useComplainantLanguage(complaintId: string): [string, (code: string) => void] {
  const [code, setCode] = useState("");
  useEffect(() => {
    try {
      setCode(window.localStorage.getItem(key(complaintId)) ?? "");
    } catch {
      setCode("");
    }
  }, [complaintId]);
  const update = (next: string) => {
    setCode(next);
    saveComplainantLanguage(complaintId, next);
  };
  return [code, update];
}
