-- PoliceAssistant — PostgreSQL 16 schema (reference DDL; Alembic migration 0001 is authoritative)
-- *_enc columns hold AES-256-GCM blobs: nonce(12) || ciphertext || tag(16)

CREATE TYPE user_role        AS ENUM ('officer', 'sho', 'admin', 'auditor');
CREATE TYPE complaint_status AS ENUM ('recording', 'review', 'read_back', 'finalized', 'purged');
CREATE TYPE draft_source     AS ENUM ('ai_generated', 'ai_regenerated', 'officer_edit', 'restore');

CREATE TABLE stations (
  id        uuid PRIMARY KEY,
  code      varchar(32)  NOT NULL UNIQUE,         -- future CCTNS PS code mapping
  name      varchar(200) NOT NULL,
  district  varchar(100) NOT NULL,
  state     varchar(100) NOT NULL
);

CREATE TABLE users (
  id            uuid PRIMARY KEY,
  station_id    uuid REFERENCES stations(id),
  username      varchar(64)  NOT NULL UNIQUE,
  full_name     varchar(200) NOT NULL,
  rank          varchar(64),
  badge_no      varchar(64),
  role          user_role    NOT NULL,
  password_hash varchar(255) NOT NULL,              -- scrypt
  is_active     boolean      NOT NULL DEFAULT true,
  created_at    timestamptz  NOT NULL
);

CREATE TABLE reference_counters (
  station_id uuid REFERENCES stations(id),
  year       integer NOT NULL,
  last_value integer NOT NULL DEFAULT 0,
  PRIMARY KEY (station_id, year)
);

CREATE TABLE complaints (
  id                    uuid PRIMARY KEY,
  reference_no          varchar(64) NOT NULL UNIQUE,   -- local reference, NOT an FIR number
  station_id            uuid NOT NULL REFERENCES stations(id),
  officer_id            uuid NOT NULL REFERENCES users(id),
  status                complaint_status NOT NULL DEFAULT 'recording',
  narration_language    varchar(8) NOT NULL,
  incident_category     varchar(64),                   -- officer-chosen, optional
  wrapped_working_dek   bytea,                         -- NULL after purge (crypto-shredded)
  wrapped_final_dek     bytea NOT NULL,
  complainant_enc       bytea,
  final_text_enc        bytea,
  final_text_sha256     varchar(64),
  readback_confirmed_at timestamptz,
  readback_confirmed_by uuid REFERENCES users(id),
  finalized_at          timestamptz,
  finalized_by          uuid REFERENCES users(id),
  purged_at             timestamptz,
  purged_by             uuid REFERENCES users(id),
  purge_reason          text,
  created_at            timestamptz NOT NULL,
  updated_at            timestamptz NOT NULL
);
CREATE INDEX ix_complaints_station_status ON complaints (station_id, status, created_at);
CREATE INDEX ix_complaints_officer        ON complaints (officer_id, created_at);

CREATE TABLE transcript_segments (              -- WORKING DATA (deleted on purge)
  id                 uuid PRIMARY KEY,
  complaint_id       uuid NOT NULL REFERENCES complaints(id) ON DELETE CASCADE,
  seq                integer NOT NULL,
  language           varchar(8) NOT NULL,
  text_enc           bytea NOT NULL,             -- current (possibly officer-corrected) text
  original_text_enc  bytea NOT NULL,             -- raw STT output
  source             varchar(16) NOT NULL DEFAULT 'speech',  -- speech | typed
  confidence         real,
  duration_ms        integer,
  edited_by_officer  boolean NOT NULL DEFAULT false,
  created_at         timestamptz NOT NULL,
  updated_at         timestamptz NOT NULL,
  UNIQUE (complaint_id, seq)
);

CREATE TABLE draft_versions (                   -- WORKING DATA (deleted on purge), immutable snapshots
  id           uuid PRIMARY KEY,
  complaint_id uuid NOT NULL REFERENCES complaints(id) ON DELETE CASCADE,
  version      integer NOT NULL,
  source       draft_source NOT NULL,
  content_enc  bytea NOT NULL,                   -- {blocks, missing_fields, omitted_segments, draft_flags}
  author_id    uuid NOT NULL REFERENCES users(id),
  model_info   jsonb,                            -- provider, model, prompt_version, latency
  created_at   timestamptz NOT NULL,
  UNIQUE (complaint_id, version)
);

CREATE TABLE translations (                     -- FINAL DATA
  id                uuid PRIMARY KEY,
  complaint_id      uuid NOT NULL REFERENCES complaints(id) ON DELETE CASCADE,
  language          varchar(8) NOT NULL,         -- hi | en
  text_enc          bytea NOT NULL,
  flags             jsonb NOT NULL DEFAULT '[]',
  edited_by_officer boolean NOT NULL DEFAULT false,
  verified_by       uuid REFERENCES users(id),
  verified_at       timestamptz,
  model_info        jsonb,
  created_at        timestamptz NOT NULL,
  updated_at        timestamptz NOT NULL,
  UNIQUE (complaint_id, language)
);

CREATE TABLE audit_log (                        -- append-only, hash-chained, never holds narrative content
  id            bigserial PRIMARY KEY,
  ts            timestamptz NOT NULL,
  actor_id      uuid,
  actor_role    varchar(16),
  action        varchar(64) NOT NULL,
  resource_type varchar(32) NOT NULL,
  resource_id   varchar(64),
  ip            varchar(45),
  details       jsonb NOT NULL DEFAULT '{}',
  prev_hash     varchar(64) NOT NULL,
  entry_hash    varchar(64) NOT NULL UNIQUE      -- sha256(prev_hash || canonical_json(entry))
);
CREATE INDEX ix_audit_resource ON audit_log (resource_type, resource_id);
CREATE INDEX ix_audit_ts       ON audit_log (ts);

CREATE OR REPLACE FUNCTION audit_log_block_mutation() RETURNS trigger AS $$
BEGIN RAISE EXCEPTION 'audit_log is append-only'; END; $$ LANGUAGE plpgsql;
CREATE TRIGGER audit_log_no_update   BEFORE UPDATE OR DELETE ON audit_log FOR EACH ROW EXECUTE FUNCTION audit_log_block_mutation();
CREATE TRIGGER audit_log_no_truncate BEFORE TRUNCATE ON audit_log FOR EACH STATEMENT EXECUTE FUNCTION audit_log_block_mutation();

CREATE TABLE suggestion_events (                -- POST-MVP question-recommendation telemetry; no PII, no narrative
  id                   uuid PRIMARY KEY,
  category             varchar(64) NOT NULL,
  question_key         varchar(64) NOT NULL,
  pack_version         varchar(32) NOT NULL,
  shown_at             timestamptz NOT NULL,
  officer_marked_asked boolean NOT NULL DEFAULT false,
  answer_added         boolean NOT NULL DEFAULT false,
  officer_id_hash      varchar(64) NOT NULL       -- HMAC(officer_id, rotating salt)
);
