"use client";
import { useCallback, useEffect, useState } from "react";
import { ApiError, api } from "./api";
import type { ComplaintDetail } from "./types";

export function useComplaint(id: string) {
  const [complaint, setComplaint] = useState<ComplaintDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const reload = useCallback(async () => {
    try {
      setComplaint(await api.get<ComplaintDetail>(`/complaints/${id}`));
      setError(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not load complaint");
    }
  }, [id]);
  useEffect(() => { reload(); }, [reload]);
  return { complaint, setComplaint, error, reload };
}
