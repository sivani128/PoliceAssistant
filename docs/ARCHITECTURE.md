# Complaint Drafting Assistant (codename: **PoliceAssistant**) — Architecture & Development Plan

> An officer-operated tool that turns a citizen's spoken narration into an editable written complaint draft.
> It is a **typing assistant**, not a decision system.

---

## 0. Non-negotiable product principles → how the design enforces them

| # | Principle | Enforcement in the system |
|---|-----------|---------------------------|
| 1 | Does not replace officers | Every AI output is a *proposal*. Nothing reaches the final document without an officer approving each block. |
| 2 | Does not replace CCTNS | Standalone store. Output is a JSON "bridge" document; no CCTNS calls in MVP. |
| 3 | No legal decisions | No offence classification, no section mapping, no "cognizable / non-cognizable" output. The drafting prompt forbids legal terms and a validator flags any legal term not spoken by the complainant. |
| 4 | Doesn't decide FIR registration | No FIR status field is ever set by the system. Printout carries a disclaimer. |
| 5 | Never invents facts | (a) Every draft block must cite transcript segment IDs. (b) A deterministic **Fact Guard** rejects/flags numbers, dates, vehicle numbers, amounts, and proper-noun-like tokens that don't appear in the cited source. (c) Missing info becomes a visible `[[UNKNOWN:…]]` placeholder — never a guess. (d) Uncited transcript segments are flagged so nothing is *silently dropped* either. |
| 6 | Only assists conversion | AI is called for exactly three jobs: transcription, drafting (restructuring), translation. |
| 7 | Officer is responsible | Finalization requires: all blocks approved, zero placeholders, read-back confirmed, officer attestation checkbox. Officer name + timestamp + SHA-256 of the final text recorded. |
| 8 | Physical signature only | Exports contain empty signature boxes. No e-sign. |
| 9 | Working drafts deletable | Two-step purge workflow; **crypto-shredding** of the working-data key so backups become unreadable too. |
| 10 | CCTNS-ready, not CCTNS-dependent | `cctns_bridge` JSON export + an `IntegrationAdapter` interface with a no-op implementation. |

---

## 1. System architecture

```
                          ┌───────────────────────────── Police station LAN / VPN ──────────────────────────────┐
                          │                                                                                       │
 ┌────────────┐  HTTPS/WSS│  ┌──────────────┐        ┌─────────────────────────────── API (FastAPI) ─────────┐   │
 │ Officer's  │──────────▶│  │ Ingress/TLS  │──────▶ │ Auth & RBAC │ Complaints │ Drafts │ Translate │ Export │   │
 │ browser    │           │  │ (nginx/k8s)  │        │─────────────┴────────────┴────────┴───────────┴────────│   │
 │ Next.js UI │◀──────────│  └──────────────┘        │ Services:                                              │   │
 │            │           │                          │  • SpeechService ─▶ STTProvider (Whisper | Azure |     │   │
 │ mic → PCM  │           │                          │                     Bhashini* | Mock)                  │   │
 │ VAD/pause  │           │                          │  • DraftingService ─▶ LLMProvider (OpenAI | Azure |    │   │
 │ detection  │           │                          │                     Mock) ─▶ FactGuard (deterministic) │   │
 └────────────┘           │                          │  • TranslationService ─▶ LLMProvider ─▶ FactGuard      │   │
                          │                          │  • ExportService (PDF/WeasyPrint, DOCX, CCTNS JSON)    │   │
                          │                          │  • PurgeService (crypto-shred)                         │   │
                          │                          │  • AuditService (hash-chained, append-only)            │   │
                          │                          │  • CryptoService (AES-256-GCM envelope encryption)     │   │
                          │                          └───────────────┬───────────────────────┬────────────────┘   │
                          │                                          │ TLS (sslmode=require) │ KEK               │
                          │                                  ┌───────▼───────┐       ┌───────▼────────┐          │
                          │                                  │ PostgreSQL 16 │       │ KMS / Vault /  │          │
                          │                                  │ (encrypted    │       │ k8s Secret     │          │
                          │                                  │  volume)      │       └────────────────┘          │
                          │                                  └───────────────┘                                   │
                          └───────────────────────────────────────────────────────────────────────────────────────┘
          * Bhashini / AI4Bharat adapters are roadmap items; the interface exists now.
```

### 1.1 Key architectural decisions

1. **Utterance-level streaming instead of raw audio streaming.**
   Whisper-class APIs are request/response, not true streams. The browser captures 16 kHz PCM via an `AudioWorklet`, runs energy-based **voice-activity / pause detection** (default 700 ms silence ⇒ utterance end, 25 s hard cap), wraps each utterance as WAV and sends it over a WebSocket. The server transcribes each utterance and streams back a `segment` event. Result: text appears a second or two after each pause, the officer sees progress live, and chunks are independently decodable (WebM fragments are not).
2. **Audio is not persisted by default** (`AUDIO_RETENTION=none`). It lives in memory for the duration of one transcription call. Reduces privacy exposure dramatically. Configurable to `encrypted` if a state policy requires retention.
3. **Provenance-first draft model.** A draft is a list of *blocks* (paragraphs). Each block stores `text`, `source_segment_ids`, `origin` (`ai` | `officer`), `status` (`pending` | `approved` | `removed`) and `flags`. This is what makes "never invent facts" checkable rather than aspirational.
4. **LLM output is untrusted.** It goes through a deterministic **Fact Guard** before the officer sees it. The guard never silently fixes anything; it attaches flags that the UI shows in red and that must be acknowledged.
5. **Envelope encryption with two data keys per complaint.**
   `final_dek` protects the final complaint; `working_dek` protects transcript + draft versions. Purge = delete working rows **and** destroy `working_dek` (crypto-shred), so even DB backups cannot reveal purged drafts.
6. **Hash-chained, append-only audit log.** Each entry stores `prev_hash` and `entry_hash = SHA256(prev_hash ‖ canonical_json(entry))`. A Postgres trigger blocks `UPDATE`/`DELETE`. Audit entries never contain narrative content — only IDs, actions, counts.
7. **Translations are generated from the officer-approved final text**, never from the raw transcript, and each translation must be verified by the officer before export. The same Fact Guard runs on translations (numbers/vehicle numbers must survive translation).
8. **PDF rendering via HTML + WeasyPrint (Pango/HarfBuzz)**, with Noto fonts. ReportLab-style PDF libraries do not shape Indic conjuncts correctly; this is a common, serious bug in Indian-language PDFs.
9. **Provider abstraction** (`LLMProvider`, `STTProvider`) chosen by env var. `mock` providers make the whole app runnable offline for demos and CI.

### 1.2 Language support notes

| Language | Code | Whisper | Notes |
|---|---|---|---|
| Hindi | hi | ✓ | |
| Bengali | bn | ✓ | |
| Marathi | mr | ✓ | |
| Tamil | ta | ✓ | |
| Telugu | te | ✓ | |
| Kannada | kn | ✓ | |
| Malayalam | ml | ✓ | |
| Punjabi | pa | ✓ | Gurmukhi output must be checked; Whisper sometimes emits Shahmukhi |
| Gujarati | gu | ✓ | |
| Odia | or | weak / not officially listed | Plan: Bhashini / IndicConformer adapter. MVP: allow officer to type or correct. |
| English | en | ✓ | |

Quality on accented, noisy, code-mixed (Hinglish etc.) speech varies — the officer-correctable transcript is part of the design, not an afterthought. Before go-live, run a field WER benchmark per language (see roadmap).

---

## 2. Complaint lifecycle (state machine)

```
 RECORDING ──▶ DRAFTING ──▶ REVIEW ──▶ READ_BACK ──▶ FINALIZED ──▶ PURGED
     ▲             │           │  ▲         │             │      (working data destroyed,
     └─ add more ──┘           │  └─ edits ─┘             │       final record retained)
        narration              │   (any edit after read-back resets to REVIEW)
                               └─ regenerate draft (new version, old kept)
```

Gate checks enforced **server-side**:

| Transition | Preconditions |
|---|---|
| → DRAFTING | ≥1 transcript segment |
| → READ_BACK | all non-removed blocks `approved`; 0 `[[UNKNOWN:…]]` placeholders; 0 unacknowledged `blocking` flags |
| → FINALIZED | read-back confirmed by officer (who confirms complainant heard and agreed) + officer attestation |
| → PURGED | status FINALIZED; purge reason; typed confirmation of complaint reference |

---

## 3. Database schema (PostgreSQL 16)

Authoritative DDL is generated from the SQLAlchemy models (`backend/app/models`) and checked into `docs/schema.sql`.
`*_enc` columns are `BYTEA` holding `nonce(12) ‖ AES-256-GCM ciphertext ‖ tag`.

```
stations ─────────────┐
  id uuid PK          │
  code text UNIQUE    │   (state/district/PS code, future CCTNS mapping)
  name, district, state
                      │
users ────────────────┤
  id uuid PK          │
  station_id FK ──────┘
  username UNIQUE, full_name, rank, badge_no
  role enum(officer, sho, admin, auditor)
  password_hash (scrypt), is_active, created_at

complaints
  id uuid PK
  reference_no text UNIQUE            -- local ref e.g. PS042/2026/000123 (NOT an FIR number)
  station_id FK, officer_id FK
  status enum(recording, drafting, review, read_back, finalized, purged)
  narration_language text             -- ISO 639-1
  incident_category text NULL         -- chosen by officer, optional; used only for question hints (post-MVP)
  wrapped_working_dek bytea NULL      -- NULL after purge (crypto-shred)
  wrapped_final_dek bytea
  complainant_enc bytea               -- JSON: name, relative name, age, address, phone
  final_text_enc bytea NULL
  final_text_sha256 text NULL
  readback_confirmed_at, readback_confirmed_by FK
  finalized_at, finalized_by FK
  purged_at, purged_by FK, purge_reason text
  created_at, updated_at

transcript_segments                    -- working data
  id uuid PK, complaint_id FK CASCADE
  seq int, language text
  text_enc bytea                      -- original-language text
  original_text_enc bytea             -- raw STT output, kept for diff if officer corrects
  confidence real NULL, duration_ms int
  edited_by_officer bool, created_at
  UNIQUE(complaint_id, seq)

draft_versions                         -- working data, immutable snapshots
  id uuid PK, complaint_id FK CASCADE
  version int, source enum(ai_generated, ai_regenerated, officer_edit, restore)
  content_enc bytea                   -- JSON {blocks:[...], missing_fields:[...]}
  author_id FK, model_info jsonb NULL -- provider, model, prompt_version
  created_at
  UNIQUE(complaint_id, version)

translations                           -- final data
  id uuid PK, complaint_id FK CASCADE
  language text                       -- hi | en
  text_enc bytea, flags jsonb
  verified_by FK NULL, verified_at NULL
  model_info jsonb, created_at
  UNIQUE(complaint_id, language)

audit_log                              -- append-only (trigger), hash-chained
  id bigserial PK
  ts timestamptz, actor_id uuid NULL, actor_role text
  action text, resource_type text, resource_id text
  ip inet NULL, details jsonb          -- never narrative content
  prev_hash text, entry_hash text UNIQUE

suggestion_events  (POST-MVP; table created now, unused)
  id, complaint_id NULL, category, question_key, shown_at, accepted bool, officer_id_hash
```

Indexes: `complaints(station_id, status, created_at desc)`, `complaints(officer_id, created_at desc)`, `audit_log(resource_type, resource_id)`, `audit_log(ts)`.

---

## 4. API design (REST + one WebSocket), prefix `/api/v1`

| Method | Path | Role | Purpose |
|---|---|---|---|
| POST | `/auth/login` | public | username+password → JWT (15 min) |
| GET | `/auth/me` | any | current user |
| GET | `/complaints` | officer/sho | list (officer: own; SHO: station) |
| POST | `/complaints` | officer | create `{narration_language, incident_category?}` |
| GET | `/complaints/{id}` | owner/sho | full working view |
| PUT | `/complaints/{id}/complainant` | owner | complainant details (encrypted) |
| WS | `/complaints/{id}/transcribe?token=` | owner | binary WAV utterances in → `segment` events out |
| POST | `/complaints/{id}/segments` | owner | upload one utterance (non-WS fallback) or typed text |
| PATCH | `/complaints/{id}/segments/{sid}` | owner | officer corrects transcript text |
| DELETE | `/complaints/{id}/segments/{sid}` | owner | remove segment (e.g. officer's own speech) |
| POST | `/complaints/{id}/draft/generate` | owner | AI draft → new version (FactGuard applied) |
| GET | `/complaints/{id}/draft/versions` | owner/sho | version list |
| GET | `/complaints/{id}/draft/versions/{v}` | owner/sho | one version |
| PUT | `/complaints/{id}/draft` | owner | save officer edits (new version; server re-runs FactGuard) |
| POST | `/complaints/{id}/draft/restore/{v}` | owner | restore older version as new version |
| POST | `/complaints/{id}/readback/start` | owner | gate check → READ_BACK |
| POST | `/complaints/{id}/finalize` | owner | `{readback_confirmed, attestation}` → FINALIZED |
| POST | `/complaints/{id}/translations/{lang}` | owner | generate hi / en from final text |
| PUT | `/complaints/{id}/translations/{lang}` | owner | officer edits translation |
| POST | `/complaints/{id}/translations/{lang}/verify` | owner | officer verifies |
| GET | `/complaints/{id}/export/pdf` | owner/sho | PDF (original + verified translations) |
| GET | `/complaints/{id}/export/docx` | owner/sho | DOCX |
| GET | `/complaints/{id}/export/json` | owner/sho | CCTNS-bridge JSON |
| POST | `/complaints/{id}/purge` | owner/sho | `{reason, confirm_reference_no}` → PURGED |
| GET | `/audit` | auditor/admin | query audit log |
| GET | `/audit/verify` | auditor/admin | verify hash chain integrity |
| POST | `/admin/users` | admin | create user |
| GET | `/health`, `/ready` | public | probes |

WebSocket protocol:

```
client → server : binary frame = WAV (PCM16 mono 16 kHz) of one utterance
client → server : text {"type":"end"}
server → client : {"type":"segment","segment":{id,seq,text,confidence}}
server → client : {"type":"error","message":"..."}
server → client : {"type":"ack","seq":n}
```

Draft content JSON (stored encrypted in `draft_versions.content_enc`):

```json
{
  "blocks": [
    {
      "id": "b1",
      "text": "मेरी मोटरसाइकिल दोपहर के भोजन के बाद किसी समय चोरी हो गई, ऐसा मेरा मानना है। सही समय मुझे ज्ञात नहीं है, परंतु शायद लगभग 3 बजे का हो सकता है।",
      "source_segment_ids": ["seg-uuid-1"],
      "origin": "ai",
      "status": "pending",
      "flags": [{"code": "UNCERTAINTY_KEPT", "severity": "info", "message": "..."}]
    }
  ],
  "missing_fields": [
    {"key": "DATE", "label": "Date of incident", "status": "open", "note": "Complainant said 'after lunch' only"}
  ],
  "uncited_segment_ids": [],
  "prompt_version": "draft-v1"
}
```

---

## 5. AI pipeline

### 5.1 Drafting
1. Input: ordered transcript segments `[{id, text}]`, narration language.
2. Prompt (temperature 0, JSON schema output) — rules:
   * first person, chronological, same language as narration
   * **only restructure**; do not add facts, names, numbers, places, times, motives, or legal terms
   * preserve hedges ("I think", "maybe", "around", "शायद", "कदाचित"…) — render them explicitly
   * where the narration refers to something unspecified that a complaint normally needs, insert `[[UNKNOWN:DATE]]`, `[[UNKNOWN:TIME]]`, `[[UNKNOWN:AMOUNT]]`, `[[UNKNOWN:SUSPECT_IDENTITY]]`, `[[UNKNOWN:VEHICLE_NUMBER]]`, `[[UNKNOWN:PLACE]]`, `[[UNKNOWN:PROPERTY_DESCRIPTION]]`
   * every block lists `source_segment_ids`
   * list segments not used, with reason (`repetition`, `officer_speech`, `irrelevant_chatter`)
3. **Fact Guard** (`app/services/ai/fact_guard.py`, pure Python, unit-tested) per block:
   * `NO_SOURCE` (blocking): block cites no valid segment
   * `UNSUPPORTED_NUMBER` (blocking): any digit sequence (all Indic digit systems normalised) not present in cited sources
   * `UNSUPPORTED_VEHICLE_NO` (blocking): Indian registration pattern not in source
   * `LEGAL_TERM` (blocking): `section`, `IPC`, `BNS`, `धारा`, `cognizable`, … not spoken by complainant
   * `UNCERTAINTY_DROPPED` (blocking): source has a hedge word, block has none
   * `NEW_LATIN_NAME` (warning): capitalised Latin tokens absent from source
   * `UNCITED_SEGMENT` (warning, draft-level): narration not represented anywhere
   * `UNKNOWN_PLACEHOLDER` (blocking until resolved)
   "Blocking" means the officer must edit or explicitly acknowledge before read-back. Officer-typed text is tagged `origin=officer` and is not fact-checked against the transcript (the officer is the source), but still checked for placeholders.
4. Missing-info panel = union of (LLM-reported `missing_fields`) ∪ (placeholders in text) ∪ (rule checklist: date, time, place, complainant details form).

### 5.2 Translation
* Source = finalized original text. Target = `hi`, `en` (skipped if equal to original).
* Prompt: faithful, register-neutral, no additions, keep hedges, keep numbers/names verbatim (names transliterated, not translated).
* Fact Guard (translation mode): every number & vehicle number in the source must appear in the translation; hedge presence must be preserved.
* Officer edits and verifies; unverified translations are watermarked "UNVERIFIED MACHINE TRANSLATION" in exports (and excluded from PDF by default).

### 5.3 Model governance
* `prompt_version`, provider, model name, and latency stored in `model_info` on every AI output.
* Zero data retention / no-training agreements required with the LLM vendor; Azure OpenAI in an India region is the recommended production provider for data residency.
* PII minimisation: values the officer types into the complainant form are **never** sent to the LLM. Identity details the complainant speaks are part of the narration already sent for drafting; they are extracted from it (v0.4) and kept out of the statement paragraphs.

---

## 6. Security

| Control | Implementation |
|---|---|
| AuthN | Username + scrypt password hash (stdlib). JWT HS256/RS256, 15-min access. Roadmap: state SSO / SAML, hardware tokens. |
| RBAC | `officer` (own complaints), `sho` (station's complaints, purge), `admin` (users; **no** content access), `auditor` (audit log only; **no** content access). Enforced by FastAPI dependencies + row-level ownership checks. |
| Audit | Every read of complaint content, every AI call, edit, export, finalization, purge, login success/failure. Hash-chained; `GET /audit/verify`. Postgres trigger forbids update/delete. |
| Encryption at rest | (1) Encrypted volumes (LUKS / cloud disk encryption). (2) App-level AES-256-GCM envelope encryption; KEK from `KEK_BASE64` env (k8s Secret) → swap for KMS/HSM/Vault Transit via `KeyProvider` interface. |
| Encryption in transit | TLS 1.2+ at ingress, HSTS, `wss://`; DB `sslmode=require`; LLM/STT over HTTPS. |
| Draft deletion | Two-step purge with reason + typed reference number; deletes transcript & versions; nulls `wrapped_working_dek` (crypto-shred); audit entry with counts only. |
| Browser | No complaint text in localStorage; strict CSP; `Cache-Control: no-store` on content APIs; auto-logout on idle (10 min). |
| Network | k8s NetworkPolicy: only ingress → frontend/backend, backend → postgres & egress to AI endpoints. |
| Compliance | Designed for DPDP Act 2023 principles (purpose limitation, minimisation, erasure of working data). State police IT policy & CERT-In guidelines to be reviewed before pilot. |

---

## 7. Frontend screens

1. **Login**
2. **Complaints list** — status chips, "New complaint", filter by status
3. **New complaint / Record** — language picker, complainant form, big Start/Pause/Stop, live level meter, pause indicator, live transcript segments (editable), "Generate draft"
4. **Review** — 3 columns on desktop (transcript | draft blocks | missing info & flags), version history drawer, per-block Approve / Edit / Remove, add officer block, regenerate
5. **Read-back** — large-type final text in original language, optional browser TTS where a voice exists, "Complainant has heard and agrees" checkbox, attestation, Finalize
6. **Finalize & Export** — original (locked) + Hindi + English tabs; generate / edit / verify translations; PDF / DOCX / Print / JSON; Purge working draft
7. **Print view** — A4 print stylesheet with signature boxes
8. **Audit (auditor)** — log table + chain-verify button

---

## 8. Wireframes

**Record**
```
┌──────────────────────────────────────────────────────────────────────────┐
│ PoliceAssistant  ▸ PS042/2026/000123      Language: [ Marathi ▾ ]   SI R. Patil ⏻ │
├──────────────────────────────────────────────────────────────────────────┤
│  Complainant  Name [__________] Relative [__________] Age [__]            │
│               Address [______________________________] Phone [________]   │
├──────────────────────────────────────────────────────────────────────────┤
│        ( ● Start recording )   ( ❚❚ Pause )   ( ■ Stop )                  │
│        ▁▂▅▇▅▂▁  listening…        ⏸ pause detected – sending utterance   │
├──────────────────────────────────────────────────────────────────────────┤
│  Live transcript (original language)                                      │
│  #1  काल दुपारी जेवणानंतर माझी गाडी…                          [✎] [🗑]    │
│  #2  मला वाटतं तीन वाजले असतील…                                [✎] [🗑]    │
│  #3  … (transcribing)                                                     │
│  [ + Type a segment ]                                  [ Generate draft ▶ ]│
└──────────────────────────────────────────────────────────────────────────┘
```

**Review**
```
┌─────────────────────┬──────────────────────────────────┬───────────────────────┐
│ TRANSCRIPT          │ DRAFT COMPLAINT   v3 ▾  [History] │ MISSING INFORMATION   │
│ #1 काल दुपारी…  ◀──┼─ ¶1 मी … [[UNKNOWN:DATE]] …       │ ⚠ UNKNOWN DATE        │
│ #2 मला वाटतं…   ◀──┼─    cites #1 #2   ⓘ uncertainty   │   [Insert answer]      │
│ #3 …               │     [✓ Approve] [✎ Edit] [✕]       │   [Not known to me]    │
│                     │ ─ ¶2 … ✓ approved                  │ ⚠ UNKNOWN VEHICLE NO. │
│ ⚠ #4 not used in    │ ─ ¶3 ⛔ UNSUPPORTED_NUMBER "5000"  │ FLAGS                  │
│   draft             │     [✎ Edit] [Acknowledge]         │ ⛔ 1 blocking          │
│                     │ [ + Add officer paragraph ]        │                       │
│                     │ [↻ Regenerate]      [Read back ▶]  │ Approved 1/3          │
└─────────────────────┴──────────────────────────────────┴───────────────────────┘
```

**Finalize & Export**
```
┌──────────────────────────────────────────────────────────────────────────┐
│ PS042/2026/000123  ● FINALIZED  sha256: 9f2c…  by SI R. Patil 01:42       │
│ [ Marathi (original) ] [ Hindi ] [ English ]                              │
│ ┌──────────────────────────────────────────────────────────────────────┐ │
│ │ Hindi translation   ⚠ unverified        [Generate] [Edit] [✓ Verify] │ │
│ │ ...                                                                  │ │
│ └──────────────────────────────────────────────────────────────────────┘ │
│ Export: [PDF] [DOCX] [Print] [CCTNS JSON]                                 │
│ Danger zone: [ Delete working draft (transcript & versions) ]            │
└──────────────────────────────────────────────────────────────────────────┘
```

---

## 9. Folder structure

```
policeassistant/
├── docs/ARCHITECTURE.md, schema.sql
├── docker-compose.yml, .env.example, README.md
├── k8s/                        namespace, secrets.example, configmap, postgres, backend, frontend, ingress, networkpolicy
├── backend/
│   ├── Dockerfile, requirements.txt, pyproject.toml, alembic.ini
│   ├── alembic/                env.py, versions/0001_initial.py
│   ├── app/
│   │   ├── main.py
│   │   ├── core/               config.py, security.py, crypto.py, rbac.py, errors.py
│   │   ├── db/                 base.py, session.py
│   │   ├── models/             station, user, complaint, transcript, draft, translation, audit
│   │   ├── schemas/            Pydantic request/response models
│   │   ├── api/v1/             auth, complaints, transcription (WS), drafts, translations, exports, purge, audit, admin
│   │   ├── services/
│   │   │   ├── ai/             llm_base, openai_provider, azure_provider, mock_provider, prompts, fact_guard, drafting, translation
│   │   │   ├── speech/         stt_base, whisper_provider, mock_provider, wav
│   │   │   ├── export/         pdf, docx_export, cctns, templates/complaint.html
│   │   │   ├── audit.py, complaint_service.py, purge.py, lexicon.py
│   │   └── integrations/       cctns_adapter.py (interface + NoOp)
│   ├── scripts/seed.py
│   └── tests/                  test_fact_guard, test_crypto, test_docx, test_lifecycle_rules
└── frontend/
    ├── Dockerfile, package.json, next.config.mjs, tailwind.config.ts, tsconfig.json, components.json
    ├── public/worklets/pcm-recorder.js
    └── src/
        ├── app/                login, complaints (list), complaints/new, complaints/[id]/{record,review,readback,finalize,print}, audit
        ├── components/ui/      shadcn primitives
        ├── components/         recorder, transcript-panel, draft-editor, missing-info-panel, flag-badge, version-history, status-badge, app-shell
        └── lib/                api.ts, auth.ts, types.ts, vad.ts, wav.ts, placeholders.ts, languages.ts, utils.ts
```

---

## 10. MVP implementation plan (10 weeks, 1 pod: 2 BE, 2 FE, 1 ML, 1 QA, 0.5 PM/UX)

| Week | Milestone | Exit criteria |
|---|---|---|
| 1 | Foundations | Repo, CI, Docker compose, DB models, auth/RBAC, audit chain, crypto service |
| 2 | Speech capture | Worklet recorder, VAD, WS endpoint, mock + Whisper providers, transcript editing |
| 3 | Drafting v1 | Prompt v1, JSON schema output, Fact Guard v1 + golden tests |
| 4 | Review UI | 3-pane review, block approve/edit/remove, placeholders, version history & restore |
| 5 | Read-back & finalize | Gate checks, attestation, final hash, TTS where available |
| 6 | Translation | hi/en generation, translation Fact Guard, verify flow |
| 7 | Exports | WeasyPrint PDF (all scripts), DOCX, print CSS, CCTNS-bridge JSON |
| 8 | Purge & security hardening | Crypto-shred purge, CSP, idle logout, NetworkPolicy, pen-test prep |
| 9 | Language QA | WER benchmark per language (30 recorded mock complaints each, consented actors), drafting faithfulness review by native speakers |
| 10 | Pilot readiness | 2-station pilot playbook, officer training video, rollback plan |

**Evaluation gates before pilot**
* Fact Guard: 0 unsupported numbers reaching an approved block in the golden set.
* Faithfulness: native-speaker reviewers rate ≥ 95 % of AI blocks "no added/changed facts".
* Time-to-draft: median officer time for a standard complaint reduced ≥ 40 % vs manual typing (stopwatch study).

---

## 11. Development roadmap

| Phase | Scope |
|---|---|
| **MVP (Q1)** | Everything in this document. |
| **v1.1** | Bhashini/IndicConformer STT adapter (Odia, better rural accents), speaker diarisation (officer vs complainant), offline-first PWA for weak connectivity, SSO. |
| **v1.2 — Question Recommendation Engine** | See §12.1. |
| **v1.3** | CCTNS adapter (after state/NCRB spec access), e-Sakshya / evidence links, state-language UI localisation. |
| **v2 — Learning Engine** | See §12.2. |
| **v2.x** | On-prem LLM option (open-weights Indic models on state data-centre GPUs) for full data residency. |

---

## 12. Post-MVP intelligence (designed now, built later)

### 12.1 Question Recommendation Engine

```
 officer selects category (optional) ─┐
                                      ▼
 transcript + draft ─▶ Slot Extractor ─▶ filled/unfilled slots ─▶ Rule Engine ─▶ ranked questions ─▶ UI side panel
                                                                       ▲                         (officer clicks "asked"
                                       Knowledge Packs (versioned YAML)│                          / "not relevant")
                                       • category → required slots     │
                                       • source: SOP / BNSS procedure  │
                                         reference, reviewed by legal  │
                                         cell, signed & versioned      │
```

* **Knowledge packs are curated, not generated.** Each question carries `source_ref` (e.g. state SOP clause) and `reviewed_by`. The LLM may only do *slot detection* ("has the vehicle registration number been stated?"), never invent questions or legal requirements.
* Example packs:
  * `vehicle_theft`: registration_no, chassis_no, engine_no, make_model_colour, last_seen_place, last_seen_time, key_status, insurance
  * `cyber_fraud`: transaction_id, upi_id_or_account_of_recipient, amount, date_time, platform, phone_numbers_involved, bank_contacted, 1930_helpline_reported
* Questions are **recommendations only** — displayed, never spoken or auto-asked; answers are entered as new narration segments, so provenance stays intact.
* Interface already defined: `QuestionRecommender.recommend(category, slots) -> list[Question]` (`NoOpRecommender` in MVP). `suggestion_events` table already created.

### 12.2 Learning Engine (privacy-safe)

* Logs only: `category`, `question_key`, `shown`, `officer_marked_asked`, `answer_added_to_draft (bool)`, pseudonymous `officer_id_hash` (HMAC with rotating salt). **No narration text, no complainant data.**
* Aggregation job computes usefulness = P(answer added | asked) per question per category per state; k-anonymity threshold (≥ 20 events) before any stat is shown.
* Output: "Suggest promoting question X to the pack" proposals into a review queue for the SOP/legal cell. **No automatic changes to packs; no auto-asking.**
* Detecting "missing question" candidates: frequent officer-typed blocks in a category → clustered *offline on officer-approved, de-identified* summaries only with explicit governance sign-off.

---

## 13. Risks & mitigations

| Risk | Mitigation |
|---|---|
| STT errors in noisy stations | Editable transcript, per-segment re-record, directional USB mic in hardware kit |
| LLM subtly changes meaning | Provenance, Fact Guard, block-level approval, native-speaker faithfulness audits |
| Over-trust by officers ("automation bias") | Blocks start `pending`; flags in red; read-back mandatory; training |
| Data leaving the country / vendor retention | Azure OpenAI India region + ZDR, or on-prem model; complainant identity never sent to LLM |
| Legal admissibility questions | Physical signature on printed copy; officer attestation; immutable final hash; no AI claims on the document beyond disclosure line |
| Purge misuse to hide records | Purge removes *working* data only; final record and audit entries are retained; SHO visibility |

---

## 14. v0.2 changes (after first field test)

| Change | Design |
|---|---|
| **Conversation mode** | Recorder has *Complainant speaking* / *Officer speaking* buttons. Each turn is one transcript entry with `speaker`. Used in Record and in Review ("Ask follow-up questions"). Pauses inside a turn are still detected and appended to the same entry. |
| **Any-language turns** | Per speaker: language *auto-detect* (default for the officer) or fixed (default for the complainant: the complaint language). A turn spoken or typed in another language is converted into the complaint language; the words as spoken are kept (`original_text`, `spoken_language`) and the conversion is Fact-Guard checked (numbers, vehicle numbers, uncertainty). A failed conversion is a blocking `NOT_CONVERTED` flag. |
| **Officer questions are not facts** | The draft prompt treats officer turns as questions. A detail from a question may be written only if the complainant confirmed it, citing both turns; such paragraphs get a `FROM_OFFICER_QUESTION` warning (leading-question check). Uncited officer turns are not reported as missing narration. |
| **Evidence-backed checklist** | The AI fills a checklist (DATE, TIME, PLACE, SUSPECT_IDENTITY, …) with `stated` / `complainant_does_not_know` / `not_stated` / `not_applicable` **plus the complainant's exact quote**. The server verifies each quote against her turns (`fact_guard.quote_in`). Relative/approximate details ("कल", "5 से 5:30", "Indira Nagar, Hush Puppies store") count as stated. Only `not_stated` or unverifiable items become Missing information. A placeholder for a stated item gets `PLACEHOLDER_BUT_STATED`. |
| **Differing statements** | After each complainant turn (and at drafting) the AI proposes places where her own statements differ. Each alert must quote both statements from complainant turns; both quotes are verified, otherwise the alert is discarded. Officer marks *clarified* / *not an issue*; open alerts block read-back. Wording is neutral; the app never decides which version is true. |
| **Add answers to draft** | `POST /draft/incorporate` writes paragraphs only for turns not yet in the draft; existing paragraphs are untouched. Read-back is disabled while new turns are not incorporated. |
| **Delete entry with outcome** | `POST /complaints/{id}/delete` with `converted` / `not_converted` (+ note). Destroys all content and both keys; keeps a tombstone (reference, outcome, who, when, final-text hash). |
| **Free demo provider** | `groq` provider (OpenAI-compatible) for STT and LLM — test data only. |

New endpoints: `POST /complaints/{id}/consistency`, `POST /complaints/{id}/draft/incorporate`, `POST /complaints/{id}/delete`.
Migrations: `0002_complaint_deletion`, `0003_conversation_turns` (both idempotent).

---

## 15. v0.3 — hands-free recording and 3-step flow

**Flow:** 1 · Record (Start → conversation → Stop) → 2 · Statement (created automatically on Stop, all checks applied)
→ 3 · *Add more details* on the same page (record → review → **Submit**; repeatable; existing paragraphs untouched)
→ Read back → Translate & export.

**Automatic speaker detection**
* Officer enrols once (15 s, explicit consent). Only an encrypted 256-dim voiceprint is stored (`officer_voiceprints`,
  per-user DEK wrapped by the KEK); deletable by the officer (`DELETE /me/voiceprint`). No audio is kept.
* Model: WeSpeaker ResNet34-LM (VoxCeleb, CC BY 4.0, 26.5 MB) on ONNX Runtime CPU; Kaldi-compatible 80-bin fbank
  implemented in numpy (`services/speech/fbank.py`).
* Each utterance is embedded and compared (cosine) with the officer voiceprint; within a recording the complainant's
  voice is learned from confident utterances (memory only) and used for two-way comparison. A change of voice starts
  a new transcript entry. Short (< 1.2 s) or close decisions get `SPEAKER_UNSURE`; one-tap "switch speaker"
  (`PATCH /segments/{id}/speaker`). Thresholds are configurable (`SPEAKER_THRESHOLD`, `SPEAKER_MARGIN`,
  `SPEAKER_MIN_SECONDS`); the officer-similarity score is logged in the audit trail (no voice data) for tuning.
* Manual speaker buttons remain as fallback/override; if the model or voiceprint is missing the recorder falls back.

**Statement page right-hand side:** Ready-for-read-back checklist · **Missing crucial information** (red; never guessed)
· **Crucial information identified** (green; complainant's verified exact words) · Differing statements.

---

## 16. v0.4 — no speaker selection; complainant details prefilled

* **Single listening flow.** The officer presses Start, talks with the complainant, presses Stop. No speaker buttons,
  labels or voice setup. Each recording is one transcript entry with `speaker = "conversation"`. On Stop the statement
  is prepared automatically; "Add more details" works the same way and is merged on **Submit**.
* **Questions vs facts without labels.** The drafting prompt (draft-v3) recognises questions by their wording and
  writes only what the complainant stated or clearly confirmed. Anything heard only in a question, or ambiguous, goes to
  `needs_confirmation` and is shown on the right as **Confirm with the complainant** — never into the statement.
  Fact Guard, checklist quote verification and consistency checks treat "conversation" turns as possible statements.
* **Complainant details prefilled.** The AI returns `complainant_details` (name, relation, relative name, age, address,
  phone) each with her exact words. The server keeps a value only if the quote is in the transcript and the value is
  copied from the quote (relation only with a verified relative name; gender, age and relation are never inferred).
  Only **empty** form fields are filled; officer entries are never overwritten. Prefilled fields are highlighted
  "from conversation" with the quote until the officer marks them correct or edits them. Personal details are kept out
  of the statement paragraphs.
* Automatic speaker detection (v0.3) remains in the backend but is unused by the UI; its model is no longer downloaded
  in the Docker build.

**v0.4.1 — no questions in the complaint**
* *Add more details*: on Stop, the extra recording is converted at once (`POST /draft/incorporate?as_addition=true`)
  into proposed statement sentences with questions left out (`addition: true`, `pending_addition_turns`). The officer
  sees only those sentences under "To be added to the statement" and **Submits** (they join the statement) or
  **Discards** (proposal and its recording deleted). Raw speech, with questions, is behind "Show what was heard".
  Proposed sentences never appear in read-back or exports until submitted; pending additions block read-back.
* Fact Guard `QUESTION_IN_STATEMENT`: any statement sentence ending in "?" is blocking; a sentence starting with a
  question word (per-language list in `lexicon.QUESTION_STARTERS`) without end punctuation is a warning. Text in
  quotation marks is ignored (a complainant may report a question someone asked her).

