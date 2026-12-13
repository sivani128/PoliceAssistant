from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


# DEMO ONLY. Public values so the prototype starts without a .env file. Never use them for real complaints.
DEV_JWT_SECRET = "policeassistant-demo-only-jwt-secret-change-me-0123456789"
DEV_KEK_BASE64 = "c2FoYXlhay1kZW1vLW9ubHkta2V5LTMyYnl0ZXMhISE="


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: Literal["dev", "test", "staging", "prod"] = "dev"
    database_url: str = "postgresql+psycopg://policeassistant:policeassistant@localhost:5432/policeassistant"

    # Auth
    # Dev/demo defaults let the app start with no .env file. They are refused when APP_ENV=prod.
    jwt_secret: str = Field(DEV_JWT_SECRET, min_length=32)
    jwt_algorithm: str = "HS256"
    jwt_ttl_minutes: int = 15
    login_max_failures: int = 5
    login_lockout_minutes: int = 5

    # Encryption: base64 of 32 random bytes. In production supply via KMS-backed secret.
    kek_base64: str = DEV_KEK_BASE64

    # Demo: create the demo station and users on start-up, and show the demo login on the sign-in page
    demo_mode: bool = True

    # AI providers
    llm_provider: Literal["openai", "azure", "groq", "mock"] = "mock"
    stt_provider: Literal["openai", "azure", "groq", "groq-turbo", "wispr", "mock"] = "mock"
    # Backup speech-to-text, used automatically when the main one fails (only if its key is set)
    stt_fallback_provider: Literal["groq-turbo", "wispr", "openai", "azure", "groq", "none"] = "groq-turbo"
    # Language identification (optional): Sarvam AI detects which Indian language is spoken, then Whisper
    # transcribes in that language. Key from dashboard.sarvam.ai. Without it, Whisper's own guess is used.
    sarvam_api_key: str | None = None
    sarvam_stt_url: str = "https://api.sarvam.ai/speech-to-text"
    sarvam_min_probability: float = 0.5
    # Sarvam (built for Indian languages) is the main speech-to-text when its key is set; Groq Whisper is the backup
    sarvam_primary_stt: bool = True
    wispr_api_key: str | None = None
    wispr_api_url: str = "https://platform-api.wisprflow.ai/api/v1/dash/api"
    openai_api_key: str | None = None
    openai_model: str = "gpt-4.1"
    openai_whisper_model: str = "whisper-1"
    azure_openai_endpoint: str | None = None
    azure_openai_api_key: str | None = None
    azure_openai_api_version: str = "2024-10-21"
    azure_openai_chat_deployment: str | None = None
    azure_openai_whisper_deployment: str | None = None
    # Groq: OpenAI-compatible API with a free tier (demo / development only — not for real complaint data)
    groq_api_key: str | None = None
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_model: str = "openai/gpt-oss-120b"
    groq_whisper_model: str = "whisper-large-v3"
    groq_whisper_fallback_model: str = "whisper-large-v3-turbo"  # backup speech model, same key
    llm_timeout_seconds: int = 60
    # Drafting backup: if the main model fails (free-tier limit used up, outage), try these Groq models on the
    # same key (comma-separated; empty = none), then LLM_FALLBACK_PROVIDER if its key is set.
    groq_fallback_models: str = "openai/gpt-oss-20b"
    llm_fallback_provider: Literal["openai", "azure", "groq", "none"] = "none"
    llm_retry_max_wait_seconds: int = 40
    groq_draft_effort: Literal["low", "medium", "high"] = "low"   # medium = more careful, needs a paid plan

    # Automatic speaker detection (officer voiceprint). Disabled if the model file is absent.
    speaker_model_path: str = "/models/voxceleb_resnet34_LM.onnx"
    speaker_threshold: float = 0.45       # cosine similarity to the officer's voiceprint
    speaker_margin: float = 0.10          # scores this close to the decision point are marked "unsure"
    speaker_min_seconds: float = 1.2      # shorter utterances are always marked "unsure"

    # Speech
    audio_retention: Literal["none"] = "none"  # audio is never persisted in the MVP
    max_utterance_seconds: int = 30
    max_utterance_bytes: int = 2_000_000

    # HTTP
    cors_origins: list[str] = ["http://localhost:3000"]
    # Extra allowed origins as a regex, e.g. ".*" for a local demo or "https://.*\\.onrender\\.com" when hosted
    cors_origin_regex: str | None = None

    @field_validator("stt_fallback_provider", "stt_provider", mode="before")
    @classmethod
    def _retired_providers(cls, v):
        # Bhashini was removed as a backup; old .env / Render settings that still say "bhashini" keep working.
        if isinstance(v, str) and v.strip().lower() == "bhashini":
            return "groq-turbo"
        return v

    @field_validator("database_url")
    @classmethod
    def _sqlalchemy_url(cls, v: str) -> str:
        # Hosting platforms hand out postgres:// or postgresql:// URLs; SQLAlchemy needs the psycopg driver name.
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v[len(prefix):]
        return v

    @model_validator(mode="after")
    def _no_dev_secrets_in_prod(self):
        if self.app_env == "prod":
            if self.jwt_secret == DEV_JWT_SECRET or self.kek_base64 == DEV_KEK_BASE64:
                raise ValueError("Set JWT_SECRET and KEK_BASE64: the built-in demo values are not allowed in prod")
            if self.demo_mode:
                raise ValueError("DEMO_MODE must be false in prod")
        return self

    def has_stt_key(self, p: str) -> bool:
        return self._has_key(p)

    def _has_key(self, p: str) -> bool:
        return {"groq": bool(self.groq_api_key), "openai": bool(self.openai_api_key),
                "wispr": bool(self.wispr_api_key),
                "groq-turbo": bool(self.groq_api_key),
                "azure": bool(self.azure_openai_api_key and self.azure_openai_endpoint)}.get(p, False)

    def provider_status(self) -> dict:
        """Which AI services are really configured. A provider without its key falls back to the offline mock.

        Speech-to-text uses the backup provider (STT_FALLBACK_PROVIDER) when the main one has no key, and
        automatically when the main one fails."""
        has_key = self._has_key
        backup = self.stt_fallback_provider if has_key(self.stt_fallback_provider) else None
        stt = self.stt_provider if has_key(self.stt_provider) else (backup or "mock")
        if self.sarvam_api_key and self.sarvam_primary_stt:
            # Sarvam first; the Whisper service that would otherwise be main becomes the backup
            return {"llm": self.llm_provider if has_key(self.llm_provider) else "mock",
                    "stt": "sarvam", "stt_fallback": stt if stt != "mock" else None,
                    "language_id": "sarvam", "stt_last_resort": None,
                    "llm_key_set": has_key(self.llm_provider), "stt_key_set": True}
        return {"llm": self.llm_provider if has_key(self.llm_provider) else "mock",
                "stt": stt,
                "stt_fallback": backup if backup and backup != stt else None,
                "language_id": "sarvam" if self.sarvam_api_key else "whisper",
                "stt_last_resort": "sarvam" if self.sarvam_api_key else None,
                "llm_key_set": has_key(self.llm_provider), "stt_key_set": stt != "mock"}


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
