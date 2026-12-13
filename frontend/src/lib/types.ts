export type Role = "officer" | "sho" | "admin" | "auditor";
export type ComplaintStatus = "recording" | "review" | "read_back" | "finalized" | "purged" | "deleted";
export type ComplaintOutcome = "converted" | "not_converted";
export type Severity = "blocking" | "warning" | "info";
export type BlockStatus = "pending" | "approved" | "removed";
export type BlockOrigin = "ai" | "officer" | "officer_edited";

export interface Station { id: string; code: string; name: string; district: string; state: string }
export interface User {
  id: string; username: string; full_name: string; rank: string | null; badge_no: string | null;
  role: Role; station: Station | null;
}
export interface TokenOut { access_token: string; expires_in: number; user: User }

export interface Flag {
  code: string; severity: Severity; message: string; evidence: string | null; acknowledged: boolean;
}
export interface Block {
  id: string; text: string; source_segment_ids: string[]; origin: BlockOrigin; status: BlockStatus; flags: Flag[];
  addition?: boolean;     // proposed from "Add more details", not yet submitted into the statement
}
export interface MissingField {
  key: string; label: string; note: string; source: string;
  status: "open" | "resolved" | "not_applicable"; has_placeholder: boolean;
  question?: string;                       // a question the officer can ask (statement language)
  importance?: "essential" | "useful";     // by type of matter
}
export type Speaker = "complainant" | "officer" | "conversation";
export interface ChecklistItem {
  key: string; label: string; status: "stated" | "complainant_does_not_know" | "not_stated" | "not_applicable";
  quote: string; segment_id: string | null; verified: boolean; question?: string;
}
export interface ConsistencyAlert {
  id: string; segment_a: string; quote_a: string; segment_b: string; quote_b: string; topic: string;
  kind: "conflict" | "self_correction" | "other_person_differs"; explanation: string;
  status: "open" | "clarified" | "not_an_issue"; severity?: "major" | "minor"; ask?: string;
}
/** Incident date calculated by the app from the complainant's words and the recording date. */
export interface IncidentDate {
  quote: string; words: string; date: string; display: string; weekday: string; recorded_on: string;
  approximate: boolean; source: "rule" | "ai"; basis: string; segment_id: string | null;
}
export interface Person {
  name: string; role: "victim" | "suspect" | "witness" | "companion" | "family_member" | "other";
  relation_to_complainant: string; relation_type: string; relation_label: string; description: string;
  quote: string; segment_id: string | null;
}
export interface OtherSpeaker {
  id: string; who: "companion" | "family_member" | "bystander" | "unknown"; relation: string; summary: string;
  quote: string; segment_id: string | null; adds_new_fact: boolean; status: "open" | "confirmed" | "ignored";
}
export interface UnclearPart {
  quote: string; segment_id: string | null;
  reason: "overlapping_voices" | "argument" | "background_noise" | "cut_off" | "unclear_words";
}
export interface DraftContent {
  blocks: Block[]; missing_fields: MissingField[]; checklist: ChecklistItem[]; consistency_alerts: ConsistencyAlert[];
  needs_confirmation: { detail: string; quote: string; segment_id: string | null }[];
  complainant_suggestions: { field: string; value: string; quote: string; segment_id: string | null }[];
  pending_addition_turns?: string[];
  omitted_segments: { segment_id: string; reason: string }[];
  draft_flags: Flag[]; prompt_version: string | null;
  incident_date?: IncidentDate | null; people?: Person[]; other_speakers?: OtherSpeaker[];
  unclear_parts?: UnclearPart[]; category?: string;
}
export interface Draft {
  version: number; source: string; created_at: string; content: DraftContent; readiness: string[];
  model_info: Record<string, unknown> | null;
}
export interface Segment {
  id: string; seq: number; language: string; source: "speech" | "typed"; speaker: Speaker;
  spoken_language: string | null; flags: Flag[]; text: string; original_text: string;
  confidence: number | null; duration_ms: number | null; edited_by_officer: boolean; created_at: string;
  detected_language?: string | null;
}
export interface Complainant {
  name: string; relation: "" | "S/o" | "D/o" | "W/o" | "C/o"; relative_name: string; age: string;
  gender: string; address: string; phone: string;
  filing_for?: "" | "self" | "other"; victim_name?: string; victim_relation?: string; victim_age?: string;
  prefilled?: Record<string, { value: string; quote: string; segment_id: string | null }>;
}
export interface ComplaintSummary {
  id: string; reference_no: string; status: ComplaintStatus; narration_language: string;
  language_auto?: boolean;                 // true until the statement language is detected from the conversation
  detected_language?: string | null;       // auto mode: language identified so far, for the officer to confirm
  incident_category: string | null; created_at: string;
  updated_at: string; finalized_at: string | null;
  registered_place?: string | null; registered_at?: string | null;   // set when started; cannot be changed
  outcome: ComplaintOutcome | null; deleted_at: string | null;
}
export interface ComplaintDetail extends ComplaintSummary {
  complainant: Complainant; segments: Segment[]; draft: Draft | null; final_text: string | null;
  final_text_sha256: string | null; readback_confirmed_at: string | null; purged_at: string | null;
  stt_note: string | null;
}
export interface VersionSummary {
  version: number; source: string; author_id: string; created_at: string; model_info: Record<string, unknown> | null;
}
export interface Translation {
  language: string; text: string; flags: Flag[]; edited_by_officer: boolean; verified: boolean;
  verified_at: string | null; model_info: Record<string, unknown> | null;
}
export interface AuditEntry {
  id: number; ts: string; actor_id: string | null; actor_role: string | null; action: string;
  resource_type: string; resource_id: string | null; ip: string | null; details: Record<string, unknown>;
  entry_hash: string;
}
export interface ReadbackOut { text: string; language: string }
