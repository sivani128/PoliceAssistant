"use client";

import type { TokenOut, User } from "./types";

/**
 * Where the API is. In order:
 *  1. API_URL set on the frontend container at run time (hosted deployments), injected by the root layout;
 *  2. NEXT_PUBLIC_API_URL baked in at build time;
 *  3. worked out from the page address: Codespaces "…-3000.app.github.dev" → "…-8000…", otherwise same host, port 8000.
 * So `docker compose up` works on localhost, on another machine and in Codespaces without any settings.
 */
declare global {
  interface Window { __POLICEASSISTANT_API_URL__?: string }
}

let resolved: string | null = null;

export function apiUrl(): string {
  if (resolved) return resolved;
  const strip = (u: string) => u.replace(/\/+$/, "");
  if (typeof window === "undefined") return strip(process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1");
  const runtime = window.__POLICEASSISTANT_API_URL__;
  const built = process.env.NEXT_PUBLIC_API_URL;
  if (runtime) resolved = strip(runtime);
  else if (built) resolved = strip(built);
  else {
    const { protocol, hostname } = window.location;
    if (/-3000\./.test(hostname)) resolved = `${protocol}//${hostname.replace(/-3000\./, "-8000.")}/api/v1`;
    else resolved = `${protocol}//${hostname}:8000/api/v1`;
  }
  return resolved;
}

export function wsUrl(): string {
  return apiUrl().replace(/^http/, "ws");
}

// Token lives in memory + sessionStorage (cleared when the tab closes).
// Complaint content is NEVER written to browser storage.
const TOKEN_KEY = "policeassistant.token";
const USER_KEY = "policeassistant.user";
let token: string | null = null;

export function getToken(): string | null {
  if (token) return token;
  if (typeof window !== "undefined") token = sessionStorage.getItem(TOKEN_KEY);
  return token;
}

export function getStoredUser(): User | null {
  if (typeof window === "undefined") return null;
  const raw = sessionStorage.getItem(USER_KEY);
  return raw ? (JSON.parse(raw) as User) : null;
}

export function setSession(t: TokenOut) {
  token = t.access_token;
  sessionStorage.setItem(TOKEN_KEY, t.access_token);
  sessionStorage.setItem(USER_KEY, JSON.stringify(t.user));
}

export function clearSession() {
  token = null;
  sessionStorage.removeItem(TOKEN_KEY);
  sessionStorage.removeItem(USER_KEY);
}

export class ApiError extends Error {
  status: number;
  problems: unknown;
  constructor(status: number, message: string, problems?: unknown) {
    super(message);
    this.status = status;
    this.problems = problems;
  }
  get problemList(): string[] {
    if (Array.isArray(this.problems)) {
      return this.problems.map((p) => (typeof p === "string" ? p : (p as { message?: string }).message ?? JSON.stringify(p)));
    }
    return [];
  }
}

async function request<T>(method: string, path: string, body?: unknown, init?: RequestInit): Promise<T> {
  const headers: Record<string, string> = {};
  const t = getToken();
  if (t) headers.Authorization = `Bearer ${t}`;
  if (body !== undefined && !(body instanceof FormData)) headers["Content-Type"] = "application/json";
  const res = await fetch(`${apiUrl()}${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
    cache: "no-store",
    ...init,
  });
  if (res.status === 401) {
    clearSession();
    if (typeof window !== "undefined" && !window.location.pathname.startsWith("/login")) {
      window.location.href = "/login?expired=1";
    }
  }
  if (!res.ok) {
    let detail = res.statusText;
    let problems: unknown;
    try {
      const j = await res.json();
      detail = typeof j.detail === "string" ? j.detail : readableValidation(j.detail);
      problems = j.problems;
    } catch {
      /* not json */
    }
    throw new ApiError(res.status, detail, problems);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

const FIELD_NAMES: Record<string, string> = {
  age: "Age", victim_age: "Age of the person", phone: "Phone", name: "Name", address: "Address",
  victim_relation: "Relation", narration_language: "Statement language", incident_category: "Type of matter",
};

/** FastAPI validation errors as one readable sentence, e.g. "Age: must be a number from 0 to 120". */
function readableValidation(detail: unknown): string {
  if (!Array.isArray(detail)) return JSON.stringify(detail);
  return detail.map((d: { loc?: unknown[]; msg?: string }) => {
    const field = String((d.loc ?? []).slice(-1)[0] ?? "");
    const msg = String(d.msg ?? "is not valid").replace(/^Value error, /, "");
    return `${FIELD_NAMES[field] ?? field.replace(/_/g, " ")}: ${msg}`;
  }).join(" · ");
}

export const api = {
  get: <T>(p: string) => request<T>("GET", p),
  post: <T>(p: string, b?: unknown) => request<T>("POST", p, b ?? {}),
  put: <T>(p: string, b: unknown) => request<T>("PUT", p, b),
  patch: <T>(p: string, b: unknown) => request<T>("PATCH", p, b),
  del: <T>(p: string) => request<T>("DELETE", p),
};

export async function downloadFile(path: string, filename: string) {
  const res = await fetch(`${apiUrl()}${path}`, { headers: { Authorization: `Bearer ${getToken()}` }, cache: "no-store" });
  if (!res.ok) throw new ApiError(res.status, (await res.json().catch(() => ({ detail: res.statusText }))).detail);
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export async function refreshToken() {
  const t = await request<TokenOut>("POST", "/auth/refresh", {});
  setSession(t);
}
