from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.v1 import auth, complaints, conversation, exports, intake, story, transcription, translations, voice
from app.api.v1.audit_admin import admin_router, audit_router
from app.core import crypto
from app.core.config import get_settings
from app.core.errors import DomainError
from app.db.session import engine
from app.services.ai.llm_base import AIUnavailable

settings = get_settings()
app = FastAPI(title="PoliceAssistant — Complaint Drafting Assistant", version="0.1.0",
              docs_url="/api/docs" if settings.app_env != "prod" else None, openapi_url="/api/openapi.json")

app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_origin_regex=settings.cors_origin_regex,
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    if "/export/html" not in request.url.path:
        resp.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
    return resp


@app.exception_handler(DomainError)
async def domain_error(_: Request, exc: DomainError):
    return JSONResponse({"detail": exc.message, "problems": exc.details}, status_code=exc.status_code)


@app.exception_handler(crypto.CryptoShredded)
async def shredded(_: Request, exc: crypto.CryptoShredded):
    return JSONResponse({"detail": str(exc)}, status_code=410)


@app.exception_handler(AIUnavailable)
async def ai_unavailable(_: Request, exc: AIUnavailable):
    msg = ("The AI drafting service has reached its usage limit for the moment. Nothing is lost: wait about a "
           "minute and press the button again, or type the text yourself." if exc.rate_limited else
           "The AI drafting service is not responding right now. Nothing is lost: try again in a minute, or type "
           "the text yourself.")
    return JSONResponse({"detail": msg}, status_code=503)


api_prefix = "/api/v1"
for r in (auth.router, voice.router, intake.router, complaints.router, transcription.router, translations.router, conversation.router,
          story.router, exports.router,
          audit_router, admin_router):
    app.include_router(r, prefix=api_prefix)


@app.api_route("/health", methods=["GET", "HEAD"])   # HEAD: uptime monitors (UptimeRobot) check with HEAD
def health():
    return {"status": "ok"}


@app.get(f"{api_prefix}/meta")
def meta():
    """Public, content-free status for the UI: demo login hint and whether AI keys are set."""
    st = settings.provider_status()
    return {"demo_mode": settings.demo_mode, **st,
            "demo_users": ["officer1", "sho1", "admin1", "auditor1"] if settings.demo_mode else [],
            "demo_password": __import__("os").getenv("SEED_PASSWORD", "ChangeMe!2026dev") if settings.demo_mode else None}


@app.get("/ready")
def ready():
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    st = settings.provider_status()
    return {"status": "ready", "llm": st["llm"], "stt": st["stt"], "stt_fallback": st.get("stt_fallback"), "language_id": st["language_id"], "stt_last_resort": st["stt_last_resort"]}
