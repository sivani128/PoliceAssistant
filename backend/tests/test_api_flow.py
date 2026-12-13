import pathlib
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


def test_recording_uses_sarvam_language_id_only_while_language_is_unknown():
    import app.api.v1.transcription as tr
    src = pathlib.Path(tr.__file__).read_text()
    assert src.count("sarvam_lid.detect_or_none(") == 1 and "if c.language_auto:" in src and tr.LID_UTTERANCES == 6


def test_conversation_in_english_tab(client):
    h = login(client, "off")
    c = client.post("/api/v1/complaints", json={"narration_language": "hi"}, headers=h).json()
    for t in ("मेरा फोन 12 तारीख को खो गया", "उसका नंबर 98765 43210 था"):
        client.post(f"/api/v1/complaints/{c['id']}/segments", json={"text": t, "language": "hi"}, headers=h)
    r = client.post(f"/api/v1/complaints/{c['id']}/conversation/english", headers=h)
    assert r.status_code == 200, r.text
    turns = r.json()["turns"]
    assert len(turns) == 2 and all(t["text"].startswith("[MOCK EN]") and t["text"].isascii() for t in turns)
    # nothing changes in the complaint itself
    assert client.get(f"/api/v1/complaints/{c['id']}", headers=h).json()["segments"][0]["text"] == "मेरा फोन 12 तारीख को खो गया"
    # another officer cannot read it
    assert client.post(f"/api/v1/complaints/{c['id']}/conversation/english", headers=login(client, "off2")).status_code == 403


def test_english_copy_flags_changed_numbers_and_retries_missing_turns():
    from app.services.ai import translation as tr
    from app.services.ai.llm_base import LLMResult

    class P:
        def complete_json(self, *, task, user, **k):
            import json
            if task == "translate_turns":     # leaves out S2 and changes a number in S1
                return LLMResult({"turns": [{"id": "S1", "translation": "My phone was lost on the 13th"}]}, "p", "m", 0)
            return LLMResult({"translation": "His number was 98765 43210"}, "p", "m", 0)

    out, _ = tr.turns_to_english(P(), [{"id": "S1", "speaker": "complainant", "text": "मेरा फोन 12 तारीख को खो गया"},
                                       {"id": "S2", "speaker": "complainant", "text": "उसका नंबर 98765 43210 था"}], "hi")
    assert out[0]["flags"] and out[1]["text"] == "His number was 98765 43210" and not out[1]["flags"]
    assert tr.turns_to_english(P(), [{"id": "S1", "speaker": "officer", "text": "When?"}], "en")[0][0]["text"] == "When?"


def test_story_board_and_who_spoke(client):
    h = login(client, "off")
    c = client.post("/api/v1/complaints", json={"narration_language": "hi"}, headers=h).json()
    empty = client.post(f"/api/v1/complaints/{c['id']}/storyboard", headers=h).json()["slots"]
    assert [s["key"] for s in empty] == ["who", "what", "when", "where", "how", "witnesses"] and not any(s["value"] for s in empty)
    client.post(f"/api/v1/complaints/{c['id']}/segments", headers=h,
                json={"text": "मेरा बेटा सोनू 2 दिन पहले बाज़ार के पास से लापता है।", "language": "hi"})
    slots = {s["key"]: s for s in client.post(f"/api/v1/complaints/{c['id']}/storyboard", headers=h).json()["slots"]}
    assert slots["what"]["value"] and slots["what"]["segment_id"]
    assert slots["when"]["date"]["display"]                         # "2 दिन पहले" -> a calendar date, by code
    assert not slots["witnesses"]["value"]                           # not said -> empty (the slot glows in the UI)
    r = client.post(f"/api/v1/complaints/{c['id']}/who-spoke", headers=h, json={"text": "कब हुआ यह?", "before": []}).json()
    assert r == {"who": "officer", "sure": True}
    assert client.post(f"/api/v1/complaints/{c['id']}/storyboard", headers=login(client, "off2")).status_code == 403


def test_story_board_drops_words_never_said():
    from app.services.ai import storyboard
    from app.services.ai.llm_base import LLMResult

    class P:
        def complete_json(self, **k):
            return LLMResult({"slots": [{"key": "where", "value": "Railway station", "quote": "at the railway station"},
                                        {"key": "what", "value": "Phone stolen", "quote": "my phone was stolen"}]}, "p", "m", 0)

    out = {s["key"]: s for s in storyboard.build(P(), [{"id": "a", "speaker": "conversation",
                                                        "text": "Sir, my phone was stolen yesterday.", "said_at": None}], "en")}
    assert out["what"]["value"] == "Phone stolen" and out["where"]["value"] == ""      # invented place is dropped



def test_statement_english_check_copy(client):
    h = login(client, "off")
    c = client.post("/api/v1/complaints", json={"narration_language": "hi"}, headers=h).json()
    client.post(f"/api/v1/complaints/{c['id']}/segments", headers=h,
                json={"text": "मेरा बेटा सोनू 2 दिन पहले बाज़ार के पास से लापता है।", "language": "hi"})
    empty = client.post(f"/api/v1/complaints/{c['id']}/statement/english", headers=h).json()
    assert empty["blocks"] == []                                     # no statement yet
    d = client.post(f"/api/v1/complaints/{c['id']}/draft/generate", headers=h).json()
    r = client.post(f"/api/v1/complaints/{c['id']}/statement/english", headers=h).json()
    assert [b["id"] for b in r["blocks"]] == [b["id"] for b in d["content"]["blocks"]]
    assert all(b["text"].startswith("[MOCK EN]") for b in r["blocks"])
    after = client.get(f"/api/v1/complaints/{c['id']}", headers=h).json()["draft"]["content"]["blocks"]
    assert [b["text"] for b in after] == [b["text"] for b in d["content"]["blocks"]]     # statement unchanged
    assert client.post(f"/api/v1/complaints/{c['id']}/statement/english", headers=login(client, "off2")).status_code == 403


def test_no_language_screen_language_is_the_one_spoken_most(client):
    h = login(client, "off")
    c = client.post("/api/v1/complaints", json={}, headers=h).json()            # no language chosen
    assert c["language_auto"] is True
    cid = c["id"]
    client.put(f"/api/v1/complaints/{cid}/complainant", json={"name": "सुनील"}, headers=h)
    client.post(f"/api/v1/complaints/{cid}/segments", headers=h, json={"text": "What happened?", "language": "en"})
    long_mr = "माझा मोबाईल काल संध्याकाळी बाजारात चोरीला गेला. मी तिथे भाजी घेत होतो."
    client.post(f"/api/v1/complaints/{cid}/segments", headers=h, json={"text": long_mr, "language": "mr"})
    before = client.get(f"/api/v1/complaints/{cid}", headers=h).json()
    assert before["segments"][0]["text"] == "What happened?"                  # kept as spoken until settled
    client.post(f"/api/v1/complaints/{cid}/draft/generate", headers=h)
    after = client.get(f"/api/v1/complaints/{cid}", headers=h).json()
    assert after["narration_language"] == "mr" and after["language_auto"] is False
    assert after["segments"][0]["text"].startswith("[MOCK MR TRANSLATION]")   # the officer's English converted
    assert after["segments"][1]["text"] == long_mr                            # Marathi kept as spoken
    assert after["complainant"]["name"] == "सुनील"


def test_officer_choosing_language_ends_auto_mode(client):
    h = login(client, "off")
    cid = client.post("/api/v1/complaints", json={"narration_language": "auto"}, headers=h).json()["id"]
    client.post(f"/api/v1/complaints/{cid}/segments", headers=h, json={"text": "मेरा फोन खो गया", "language": "hi"})
    r = client.patch(f"/api/v1/complaints/{cid}/language", json={"narration_language": "gu"}, headers=h).json()
    assert r["narration_language"] == "gu" and r["language_auto"] is False
    assert r["segments"][0]["text"].startswith("[MOCK GU TRANSLATION]")



def test_detected_language_shown_for_confirmation(client, monkeypatch):
    from app.api.v1 import transcription as tr
    from app.services.speech import sarvam_lid
    from app.services.speech.stt_base import TranscriptionResult
    calls = []

    class STT:
        name = "groq"
        def transcribe(self, wav, language, prompt=None, detect=False):
            calls.append((language, detect))
            return TranscriptionResult("माझा मोबाईल चोरीला गेला", None, 900, "groq", "whisper", language)

    monkeypatch.setattr(tr, "get_stt_provider", lambda: STT())
    monkeypatch.setattr(sarvam_lid, "detect_or_none", lambda wav, s: sarvam_lid.LanguageGuess("mr", 0.92, "x"))
    h = login(client, "off")
    cid = client.post("/api/v1/complaints", json={}, headers=h).json()["id"]
    r = client.post(f"/api/v1/complaints/{cid}/segments/audio", headers=h, data={"language": "auto"},
                    files={"file": ("a.wav", _tone_wav(), "audio/wav")})
    assert r.status_code == 201, r.text
    assert r.json()["detected_language"] == "mr" and calls[-1] == ("mr", False)   # Whisper told it is Marathi
    d = client.get(f"/api/v1/complaints/{cid}", headers=h).json()
    assert d["language_auto"] is True and d["detected_language"] == "mr"
    ok = client.patch(f"/api/v1/complaints/{cid}/language", json={"narration_language": "mr"}, headers=h).json()
    assert ok["language_auto"] is False and ok["narration_language"] == "mr" and ok["detected_language"] is None



def test_basic_details_filled_from_conversation(client):
    h = login(client, "off")
    cid = client.post("/api/v1/complaints", json={}, headers=h).json()["id"]
    client.put(f"/api/v1/complaints/{cid}/complainant", json={"phone": "9000000000"}, headers=h)   # typed by officer
    client.post(f"/api/v1/complaints/{cid}/segments", headers=h, json={
        "text": "मेरा नाम रमेश कुमार है, मेरे पिता का नाम सुरेश कुमार है। मेरा फोन नंबर 9876543210 है।", "language": "hi"})
    r = client.post(f"/api/v1/complaints/{cid}/complainant/from-conversation", headers=h).json()
    assert r["complainant"]["name"] == "रमेश कुमार" and "name" in r["filled"]
    assert r["complainant"]["phone"] == "9000000000"                 # the officer's entry is never overwritten
    assert "name" in r["complainant"]["prefilled"]                  # marked "from conversation - please check"



def test_known_language_is_used_for_every_utterance_and_urdu_script_is_redone(client, monkeypatch):
    from app.api.v1 import transcription as tr
    from app.services.speech.stt_base import TranscriptionResult
    calls = []

    class STT:
        name = "groq"
        def transcribe(self, wav, language, prompt=None, detect=False):
            calls.append((language, detect))
            if detect:                                   # Whisper's own guess: Urdu script for Hindi speech
                return TranscriptionResult("جس کو بولتا ہے", None, 900, "groq", "whisper", "ur")
            return TranscriptionResult("जिसको बोलते हैं विश्रांतवाडी", None, 900, "groq", "whisper", language)

    monkeypatch.setattr(tr, "get_stt_provider", lambda: STT())
    h = login(client, "off")
    cid = client.post("/api/v1/complaints", json={"narration_language": "hi"}, headers=h).json()["id"]
    r = client.post(f"/api/v1/complaints/{cid}/segments/audio", headers=h, data={"language": "auto"},
                    files={"file": ("a.wav", _tone_wav(), "audio/wav")})
    assert r.status_code == 201 and r.json()["text"] == "जिसको बोलते हैं विश्रांतवाडी"
    assert calls == [("hi", False)]                      # language known: no per-utterance guessing at all
    assert tr._mostly_arabic_script("جس کو بولتا ہے") and not tr._mostly_arabic_script("जिसको बोलते हैं")



def test_english_copy_never_shows_urdu_or_hindi():
    from app.services.ai import translation as tr
    from app.services.ai.llm_base import LLMResult

    class P:
        def complete_json(self, *, task, user, **k):
            if task == "translate_turns":            # the small model "translates" into Urdu
                return LLMResult({"turns": [{"id": "a", "translation": "میرا بیٹا مجھے گھر سے نکال رہا ہے"}]}, "p", "m", 0)
            return LLMResult({"translation": "My son is throwing me out of the house."}, "p", "m", 0)

    out, _ = tr.turns_to_english(P(), [{"id": "a", "speaker": "conversation", "text": "मेरा बेटा मुझे घर से निकाल रहा है"}], "hi")
    assert out[0]["text"] == "My son is throwing me out of the house."

    class Bad:
        def complete_json(self, *, task, **k):
            return LLMResult({"turns": [{"id": "a", "translation": "میرا بیٹا"}]} if task == "translate_turns"
                             else {"translation": "میرا بیٹا"}, "p", "m", 0)

    out, _ = tr.turns_to_english(Bad(), [{"id": "a", "speaker": "conversation", "text": "मेरा बेटा"}], "hi")
    assert out[0]["text"] == "" and out[0]["flags"][0]["code"] == "NOT_CONVERTED"   # flagged, never shown as English


def test_registration_place_and_time_fixed_and_category_settable(client):
    officer_headers = login(client, "off")
    r = client.post("/api/v1/complaints", json={}, headers=officer_headers)
    assert r.status_code == 201
    c = r.json()
    assert c["registered_place"] and c["registered_at"]
    cid = c["id"]
    r = client.patch(f"/api/v1/complaints/{cid}/registration", json={"incident_category": "cyber_fraud"}, headers=officer_headers)
    assert r.status_code == 200 and r.json()["incident_category"] == "cyber_fraud"
    assert r.json()["registered_place"] == c["registered_place"] and r.json()["registered_at"].rstrip("Z")[:19] == c["registered_at"].rstrip("Z")[:19]
    r = client.patch(f"/api/v1/complaints/{cid}/registration", json={"registered_place": "elsewhere"}, headers=officer_headers)
    assert r.status_code == 422                     # place and time cannot be changed
    r = client.patch(f"/api/v1/complaints/{cid}/registration", json={"incident_category": "nonsense"}, headers=officer_headers)
    assert r.status_code == 422


def test_type_of_matter_suggested_when_statement_prepared(client):
    h = login(client, "off")
    cid = client.post("/api/v1/complaints", json={"narration_language": "hi"}, headers=h).json()["id"]
    client.post(f"/api/v1/complaints/{cid}/segments", headers=h,
                json={"speaker": "complainant", "text": "कल रात मेरी बाइक घर के बाहर से चोरी हो गई।"})
    client.post(f"/api/v1/complaints/{cid}/draft/generate", headers=h)
    assert client.get(f"/api/v1/complaints/{cid}", headers=h).json()["incident_category"] == "vehicle_theft"
    # the officer's choice is never replaced
    cid2 = client.post("/api/v1/complaints", json={"narration_language": "hi", "incident_category": "hurt"}, headers=h).json()["id"]
    client.post(f"/api/v1/complaints/{cid2}/segments", headers=h,
                json={"speaker": "complainant", "text": "मेरी बाइक चोरी हो गई।"})
    client.post(f"/api/v1/complaints/{cid2}/draft/generate", headers=h)
    assert client.get(f"/api/v1/complaints/{cid2}", headers=h).json()["incident_category"] == "hurt"
