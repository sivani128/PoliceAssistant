"""End-to-end lifecycle against SQLite with mock AI. Requires the full requirements.txt."""
import base64
import os
import tempfile

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("sqlalchemy")

_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False).name
os.environ.update(DATABASE_URL=f"sqlite:///{_db}", JWT_SECRET="x" * 40, APP_ENV="test",
                  KEK_BASE64=base64.b64encode(os.urandom(32)).decode(), LLM_PROVIDER="mock", STT_PROVIDER="mock")

from fastapi.testclient import TestClient  # noqa: E402

from app.core.security import hash_password  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Role, Station, User  # noqa: E402

PW = "a-long-test-password"


@pytest.fixture(scope="module")
def client():
    Base.metadata.create_all(engine)
    db = SessionLocal()
    st = Station(code="T01", name="Test PS", district="D", state="S")
    db.add(st)
    db.flush()
    for u, r in [("off", Role.officer), ("off2", Role.officer), ("aud", Role.auditor)]:
        db.add(User(username=u, full_name=u, role=r, password_hash=hash_password(PW),
                    station_id=st.id if r == Role.officer else None))
    db.commit()
    db.close()
    return TestClient(app)


def login(client, u):
    r = client.post("/api/v1/auth/login", json={"username": u, "password": PW})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_full_lifecycle(client):
    h = login(client, "off")
    c = client.post("/api/v1/complaints", json={"narration_language": "en"}, headers=h).json()
    cid = c["id"]
    assert c["reference_no"] == f"T01/{c['created_at'][:4]}/000001"

    client.post(f"/api/v1/complaints/{cid}/segments", json={"text": "I think my bike was stolen yesterday after "
                                                                    "lunch, maybe around 3 PM."}, headers=h)
    client.put(f"/api/v1/complaints/{cid}/complainant", json={"name": "Asha"}, headers=h)

    # other officers cannot see it
    assert client.get(f"/api/v1/complaints/{cid}", headers=login(client, "off2")).status_code == 403
    # auditors cannot read content
    assert client.get(f"/api/v1/complaints/{cid}", headers=login(client, "aud")).status_code == 403

    d = client.post(f"/api/v1/complaints/{cid}/draft/generate", headers=h).json()
    assert client.post(f"/api/v1/complaints/{cid}/readback/start", headers=h).status_code == 409

    blocks = [{**b, "status": "approved"} for b in d["content"]["blocks"]]
    # every missing detail must be dealt with by the officer before read-back; here: "not known / not applicable"
    missing = d["content"]["missing_fields"]
    assert missing and all(m.get("question") for m in missing if m["source"] == "ai")
    r = client.put(f"/api/v1/complaints/{cid}/draft", headers=h,
                   json={"base_version": d["version"], "blocks": blocks, "missing_fields": missing})
    assert any("Missing information" in x for x in r.json()["readiness"])
    missing = [{**m, "status": "not_applicable"} for m in missing]
    r = client.put(f"/api/v1/complaints/{cid}/draft", headers=h,
                   json={"base_version": r.json()["version"], "blocks": r.json()["content"]["blocks"],
                         "missing_fields": missing})
    assert r.status_code == 200, r.text
    assert r.json()["readiness"] == []

    assert client.post(f"/api/v1/complaints/{cid}/readback/start", headers=h).status_code == 200
    f = client.post(f"/api/v1/complaints/{cid}/finalize", headers=h,
                    json={"readback_confirmed": True, "attestation": True}).json()
    assert f["status"] == "finalized" and len(f["final_text_sha256"]) == 64

    t = client.post(f"/api/v1/complaints/{cid}/translations/hi", headers=h).json()
    assert t["verified"] is False
    assert client.post(f"/api/v1/complaints/{cid}/translations/hi/verify", headers=h,
                       json={"acknowledge_flags": True}).json()["verified"]
    assert client.get(f"/api/v1/complaints/{cid}/export/docx", headers=h).status_code == 200
    assert client.get(f"/api/v1/complaints/{cid}/export/json", headers=h).json()["narration"]["translations"]

    bad = client.post(f"/api/v1/complaints/{cid}/purge", headers=h, json={"reason": "done, final printed",
                                                                          "confirm_reference_no": "wrong"})
    assert bad.status_code == 422
    p = client.post(f"/api/v1/complaints/{cid}/purge", headers=h,
                    json={"reason": "done, final printed", "confirm_reference_no": c["reference_no"]}).json()
    assert p["status"] == "purged" and p["segments"] == [] and p["final_text"]

    v = client.get("/api/v1/audit/verify", headers=login(client, "aud")).json()
    assert v["valid"] and v["checked"] > 10


def test_delete_entry_with_outcome(client):
    h = login(client, "off")
    c = client.post("/api/v1/complaints", json={"narration_language": "hi"}, headers=h).json()
    client.post(f"/api/v1/complaints/{c['id']}/segments", json={"text": "मेरा फोन खो गया"}, headers=h)
    bad = client.post(f"/api/v1/complaints/{c['id']}/delete", headers=h,
                      json={"outcome": "maybe", "confirm_reference_no": c["reference_no"]})
    assert bad.status_code == 422
    r = client.post(f"/api/v1/complaints/{c['id']}/delete", headers=h,
                    json={"outcome": "not_converted", "note": "complainant withdrew", "confirm_reference_no": c["reference_no"]})
    assert r.status_code == 200 and r.json()["status"] == "deleted" and r.json()["outcome"] == "not_converted"
    ids = [x["id"] for x in client.get("/api/v1/complaints", headers=h).json()]
    assert c["id"] not in ids
    deleted = client.get("/api/v1/complaints?status=deleted", headers=h).json()
    assert any(x["id"] == c["id"] for x in deleted)
    d = client.get(f"/api/v1/complaints/{c['id']}", headers=h).json()
    assert d["segments"] == [] and d["final_text"] is None and d["complainant"]["name"] == ""


def test_change_statement_language(client):
    h = login(client, "off")
    c = client.post("/api/v1/complaints", json={"narration_language": "hi"}, headers=h).json()
    client.post(f"/api/v1/complaints/{c['id']}/segments", json={"text": "मेरा फोन खो गया", "language": "hi"}, headers=h)
    r = client.patch(f"/api/v1/complaints/{c['id']}/language", json={"narration_language": "gu"}, headers=h).json()
    assert r["narration_language"] == "gu"
    assert r["segments"][0]["text"].startswith("[MOCK GU TRANSLATION]")      # converted from the words as spoken
    assert r["segments"][0]["original_text"] == "मेरा फोन खो गया"



def test_health_answers_head_for_uptime_monitors(client):
    assert client.get("/health").status_code == 200
    assert client.head("/health").status_code == 200


def _tone_wav(seconds=1.0, rate=16000):
    import io, math, struct, wave
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(6000 * math.sin(2 * math.pi * 200 * i / rate)))
                               for i in range(int(seconds * rate))))
    return buf.getvalue()


def test_language_button_uses_sarvam_when_configured(client, monkeypatch):
    from types import SimpleNamespace
    from app.api.v1 import intake as intake_api
    from app.services.speech import sarvam_lid
    real = intake_api.get_settings()
    fake = SimpleNamespace(**{k: getattr(real, k) for k in ("max_utterance_seconds", "max_utterance_bytes",
                                                             "sarvam_stt_url", "sarvam_min_probability")},
                           sarvam_api_key="k", provider_status=lambda: {"stt": "groq"})
    monkeypatch.setattr(intake_api, "get_settings", lambda: fake)
    h = login(client, "off")
    for said, code, want, how in [("ನನ್ನ ಹೆಸರು ರವಿ", "kn-IN", "kn", "sarvam"),
                                  ("Punjabi", "en-IN", "pa", "named"),          # said the language's name in English
                                  ("माझं नाव सुनील आहे", "mr-IN", "mr", "sarvam")]:
        monkeypatch.setattr(sarvam_lid, "detect", lambda *a, _s=said, _c=code, **k: sarvam_lid.LanguageGuess(
            sarvam_lid.to_app_code(_c), 0.9, _s))
        r = client.post("/api/v1/intake/voice", headers=h, data={"purpose": "language"},
                        files={"file": ("a.wav", _tone_wav(), "audio/wav")})
        assert r.status_code == 200, r.text
        assert (r.json()["language"], r.json()["how"]) == (want, how), r.json()
