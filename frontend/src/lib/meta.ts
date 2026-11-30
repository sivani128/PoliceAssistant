"use client";

import { useEffect, useState } from "react";
import { apiUrl } from "./api";

/** Public, content-free server status: demo login hint and whether AI keys are set. */
export interface Meta {
  demo_mode: boolean;
  llm: string;
  stt: string;
  llm_key_set: boolean;
  stt_key_set: boolean;
  demo_users: string[];
  demo_password: string | null;
}

let cache: Promise<Meta | null> | null = null;

export function fetchMeta(): Promise<Meta | null> {
  if (!cache) {
    cache = fetch(`${apiUrl()}/meta`, { cache: "no-store" })
      .then((r) => (r.ok ? (r.json() as Promise<Meta>) : null))
      .catch(() => null);
    cache.then((m) => { if (!m) cache = null; }); // retry next time if the API was not up yet
  }
  return cache;
}

/** undefined = loading, null = API not reachable */
export function useMeta(): Meta | null | undefined {
  const [meta, setMeta] = useState<Meta | null | undefined>(undefined);
  useEffect(() => {
    let alive = true;
    fetchMeta().then((m) => { if (alive) setMeta(m); });
    return () => { alive = false; };
  }, []);
  return meta;
}
