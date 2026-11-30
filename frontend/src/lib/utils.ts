import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function fmtDateTime(iso: string | null | undefined) {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kolkata" });
}

export const PLACEHOLDER_RE = /\[\[UNKNOWN:([A-Z_]+)\]\]/g;

export function hasPlaceholder(text: string) {
  return new RegExp(PLACEHOLDER_RE.source).test(text);
}

export function placeholderLabel(key: string) {
  return "UNKNOWN " + key.replace(/_/g, " ");
}
