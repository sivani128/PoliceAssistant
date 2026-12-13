# PoliceAssistant — AI-assisted police complaint drafting (MVP)

PoliceAssistant helps a police officer turn a citizen's spoken narration, in any of 11 Indian languages, into an
accurate written complaint. The officer stays in charge of every word. The assistant transcribes and
restructures what was said. It never adds facts, guesses missing details, uses legal terms or decides
anything.

```
Record → Transcript (original language) → AI draft + Fact Guard → Officer review → Read-back → Finalize
      → Hindi / English translation (officer-verified) → PDF · DOCX · Print · CCTNS-ready JSON · WhatsApp copy to the complainant → Delete working draft
```

The full design is in **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**: architecture, schema, API, screens,
wireframes, plan and roadmap. The reference DDL is in [docs/schema.sql](docs/schema.sql).

## Quick start — one command, no keys needed

```bash
git clone https://github.com/sivani128/PoliceAssistant.git
cd PoliceAssistant
docker compose up --build
```

Open **http://localhost:3000** and sign in as **officer1** / **ChangeMe!2026dev** (the sign-in page shows it and has a
"Fill in demo officer" button). Demo users are created automatically on start-up. No `.env` file is needed.

Without an AI key the app runs end to end in demo mode and shows **"AI key not set"**: recorded speech is not
transcribed (type what was said instead) and an offline stand-in prepares the statement. For real speech-to-text and
drafting in Indian languages:

```bash
cp .env.example .env        # then set GROQ_API_KEY (free at console.groq.com) — test data only
docker compose up --build
```

If the main speech-to-text model fails (outage or free-tier limit), the app switches automatically to a backup on the same Groq key: Whisper large-v3-turbo (`STT_FALLBACK_PROVIDER=groq-turbo`, the default). `openai` or `azure` can be used instead if their keys are set.

Language identification: Whisper's own language guess is weak on short Indian-language turns. With `SARVAM_API_KEY` set, Sarvam AI (built for 22 Indian languages) decides the language when the complainant speaks on the New Complaint page. Speech-to-text: with `SARVAM_API_KEY` set, Sarvam AI (built for Indian languages; writes each language in its own script, handles Odia and code-mixing) is the main speech-to-text, and Groq Whisper is the automatic backup (`SARVAM_PRIMARY_STT=false` puts Whisper first). Without the key, Whisper on Groq is used (Odia then cannot be transcribed). Once the language is known, every utterance is transcribed in it. Without the key, or if Sarvam fails or is unsure, the app checks Whisper's guess against the script and common words of what was heard.

Drafting has a backup too: if `openai/gpt-oss-120b` on Groq hits the free-tier limit or fails, the same key switches to `openai/gpt-oss-20b` (`GROQ_FALLBACK_MODELS`), then to `LLM_FALLBACK_PROVIDER` (openai / azure) if its key is set. If every option is busy, the officer sees a clear "wait a minute and try again" message; nothing is lost.

`LLM_PROVIDER` / `STT_PROVIDER` can also be `openai` or `azure` (recommended for real use: Indian region, zero data retention).

| Port | What |
|---|---|
| 3000 | The app (main screen) |
| 8000 | API (`/health`, `/api/docs`) — the browser calls it directly |

### In the browser (GitHub Codespaces)

Open the repo in a Codespace, run `docker compose up --build`, then open port 3000 from the PORTS tab. Make port 8000
**Public** (right-click → Port Visibility → Public) so the browser can reach the API.

### Public demo on Render (free)

`render.yaml` is a Render Blueprint: Dashboard → New → Blueprint → this repo → enter `GROQ_API_KEY`. After the first
deploy, set `API_URL` on **policeassistant-web** to the **policeassistant-api** URL plus `/api/v1`. See `docs/LIVE-LINK.md`.

### Without Docker

```bash
# backend (needs a local Postgres)
cd backend && python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
export DATABASE_URL=postgresql+psycopg://policeassistant:policeassistant@localhost:5432/policeassistant
alembic upgrade head && python -m scripts.seed && uvicorn app.main:app --reload
pytest                     # unit tests + full API lifecycle test (SQLite)

# frontend
cd frontend && npm install && npm run dev
```

WeasyPrint (PDF) needs Pango and the Noto fonts on the host (`apt install libpango-1.0-0 fonts-noto-core`).
The Docker image already includes them.

## How it works for the officer

1. **Record** — choose the statement language, press Start, let the complainant talk (any language, mixed is fine), press Stop. No speaker selection.
   For a complainant who cannot read, the New complaint page has voice buttons: the complainant says one sentence (or just the language's name) and their language is selected; they say what happened and a type of matter is suggested for the officer to confirm. The chosen language can be played aloud to confirm.
2. **Statement** — a first-person statement in the chosen language is prepared automatically. Complainant details are prefilled from the conversation for the officer to confirm. The right-hand panel shows **missing crucial information (red)**, **crucial information identified (green)**, points to confirm, and **differing statements** (where the complainant contradicted herself).
3. **Add more details** — record again as many times as needed. Only the complainant's answers become sentences; the officer's questions never enter the complaint. Submit or discard each addition.
4. Read back, sign physically, export PDF / DOCX / CCTNS-ready JSON, send the complainant a copy on WhatsApp (opens WhatsApp with the message filled in; the officer presses Send, with the complainant's consent), then delete the working draft.

## What the statement page shows

- **Date of incident, calculated by code.** “कल”, “परसों”, “2 दिन पहले”, “last Monday”, “10 तारीख” (in any supported
  language) become a calendar date counted from the day the words were recorded (India time). The words stay as
  said, the date is added in brackets — `कल (12-12-2026)` — and flagged *Date calculated: confirm with the
  complainant*. Future or impossible dates are never written.
- **Complaint is for** the complainant or **someone else** (e.g. “my son is missing”), with that person's name,
  relation and age — filled from the conversation, shown on the PDF, Word and CCTNS exports.
- **People involved** — victim, suspect, witness, family — with their relation to the complainant, each backed by
  the complainant's own words.
- **Missing crucial information** — essential details for the type of matter first, each with a question the
  officer can read out or play aloud. Only essential gaps hold up read-back.
- **Differing statements** — key-fact differences first, with a neutral question to clarify; also when someone who
  came with the complainant says something different.
- **Other voices** — words said by someone else in the room, an argument, or overlapping / garbled speech are kept
  out of the statement and listed; a new fact from another person must be confirmed with the complainant or marked
  “not used” before read-back.

## Testing

```
cd backend && pytest -q                         # 80 unit + end-to-end tests (SQLite, offline AI)
python tests/blackbox_api.py                    # 66 black-box checks against a running API (http://127.0.0.1:8000)
cd ../frontend && python tests/e2e_ui.py        # 22 browser checks: a whole complaint in Chrome (needs Playwright)
```
The black-box suites cover sign-in, permissions, every validation rule (age, phone, relation, languages, lengths,
file uploads), the full flow to finalize, exports, WhatsApp, voice help, deletion and the audit log.

## What enforces "never invent facts"

| Layer | Where |
|---|---|
| Prompt rules (same language, first person, chronology, keep hedges, no legal terms, `[[UNKNOWN:KEY]]` placeholders, cite segments) | `backend/app/services/ai/prompts.py` |
| **Fact Guard**: deterministic checks on every AI paragraph and translation (unsupported numbers, vehicle numbers, legal terms, dropped uncertainty, new names, uncited narration) | `backend/app/services/ai/fact_guard.py` |
| Server-side gates: approve only clean paragraphs, no placeholders, every missing item addressed, read-back and attestation before finalizing | `backend/app/services/complaint_service.py`, `drafting.readiness()` |
| Officer UI: per-paragraph approve / edit / remove, red flags with "I have checked this", source highlighting | `frontend/src/components/draft-editor.tsx` |
| Language lists (hedges, legal terms, "not known to me") for native-speaker review | `backend/app/services/lexicon.py` |

## Security summary

* RBAC: `officer` (own complaints), `sho` (station view and purge), `admin` (users only), `auditor` (audit log only). Admins and auditors can never read complaint content.
* AES-256-GCM envelope encryption with per-complaint keys. On purge, the working-data key is destroyed (crypto-shredding), so backups cannot be read either.
* Hash-chained, append-only audit log (DB trigger) with `GET /api/v1/audit/verify`. It never stores narrative content.
* Audio is processed in memory and never stored. Complainant identity details are never sent to the AI service.
* TLS at ingress, `sslmode=require` to Postgres, strict CSP, `no-store`, 10-minute idle logout, NetworkPolicies, non-root read-only containers.

## Repository layout

```
backend/    FastAPI · SQLAlchemy · Alembic · providers (Groq / OpenAI / Azure / mock) · Fact Guard · exports · tests
frontend/   Next.js 14 (App Router) · TypeScript · Tailwind · shadcn/ui · AudioWorklet recorder + pause detection
k8s/        namespace, secrets example, config, postgres (pilot), migrate job, backend, frontend, ingress, network policies
docs/       ARCHITECTURE.md, schema.sql
```

## Before any pilot (not optional)

1. Native-speaker review of `lexicon.py`, the prompts, and the export disclaimers for each language.
2. A field benchmark of speech-recognition accuracy per language. Odia needs a Bhashini / IndicConformer adapter.
3. Faithfulness evaluation on a golden set of recorded mock complaints (see ARCHITECTURE §10).
4. Review by the state police legal cell and IT security (CERT-In guidelines, DPDP Act 2023 obligations).
5. Swap `LocalKeyProvider` for a KMS / HSM key provider, and replace the in-process login throttle with Redis.
