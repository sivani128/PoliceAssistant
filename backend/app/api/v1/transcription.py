"""Speech input.

WebSocket protocol (utterance streaming with client-side pause detection):
  1. client -> {"type":"auth","token":"<JWT>"}            (first frame; token never in URL/logs)
  2. client -> binary WAV frame (one utterance, PCM16 mono)  (repeat)
  3. server -> {"type":"ack","n":k} then {"type":"segment","segment":{...}} per utterance.
     All utterances of one connection (one Start→Stop recording) are joined into ONE transcript
     entry; each "segment" message carries the same id with the text so far.
  4. client -> {"type":"turn","speaker":"officer"|"complainant","language":"auto"|<code>}
     starts a NEW transcript entry for that speaker (conversation mode). "auto" = detect the
     spoken language; anything not in the complaint's language is converted into it, keeping
     the words as spoken alongside.
     {"type":"turn","speaker":"auto","languages":{"complainant":"hi","officer":"auto"}} = hands-free:
     each utterance is matched against the officer's voiceprint; a change of voice starts a new entry
     automatically and uncertain decisions are flagged SPEAKER_UNSURE for one-tap correction.
  5. client -> {"type":"end"}                               (server closes)
Audio is processed in memory only and never written to disk or DB.
"""
from __future__ import annotations

import asyncio
import json
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import DomainError
from app.core.rbac import CONTENT_ROLES, client_ip, content_user, user_from_token
from app.db.session import SessionLocal, get_db
from app.models import User
from app.schemas import Segment
from app.services import audit
from app.services import complaint_service as svc
from app.services import intake
from app.services.ai.llm_base import AIUnavailable, get_llm_provider
from app.services.lexicon import SUPPORTED_NARRATION_LANGUAGES
from app.services import voiceprint
from app.services.ai import fact_guard as fg
from app.services.speech import speaker as spk
from app.services.speech.stt_base import get_stt_provider
from app.services.speech import routing as route
from app.services.speech import sarvam_lid
from app.services.speech.wav import InvalidAudio, inspect_wav, read_limited

router = APIRouter(prefix="/complaints", tags=["speech"])


def _transcribe_and_store(complaint_id: uuid.UUID, user_id: uuid.UUID, wav: bytes, ip: str | None,
                          append_to: uuid.UUID | None = None, speaker: str = "complainant",
                          language_mode: str | None = None, auto: dict | None = None,
                          fallback: str | None = None) -> dict:
    """Transcribe one utterance and add it to the current turn (or start a new turn).

    language_mode: None -> complaint's language; "auto" -> detect; or an explicit language code.
    fallback: the complainant's language, chosen by the officer. With "auto" it is used only when detection gives
    no language or one we do not handle; it never forces recognition, because the officer may speak another language.
    """
    s = get_settings()
    duration = inspect_wav(wav, s.max_utterance_seconds, s.max_utterance_bytes)
    db = SessionLocal()
    try:
        user = db.get(User, user_id)
        c = svc.get_for_user(db, user, complaint_id, lock=True)
        svc.require_owner(user, c)
        svc.require_editable(c)
        narr = c.narration_language
        segs = svc.list_segments(db, c)
        current = next((x for x in segs if append_to and x["id"] == str(append_to)), None)

        speaker_flags, decision = [], None
        if auto:   # hands-free: who is speaking is decided from the voice
            samples, _ = spk.wav_to_samples(wav)
            session = spk.load_session(s.speaker_model_path)
            emb = spk.embed(samples, session)
            decision = spk.classify(emb, auto["officer"], auto["voices"], len(samples) / 16000,
                                    s.speaker_threshold, s.speaker_margin, s.speaker_min_seconds)
            speaker = decision.speaker
            language_mode = auto["languages"].get(speaker) or None
            if decision.unsure:
                speaker_flags = [fg.Flag("SPEAKER_UNSURE", fg.WARNING,
                                         f"Not sure this was the {speaker}. Tap 'switch speaker' if it was the "
                                         f"{'complainant' if speaker == 'officer' else 'officer'}.").to_dict()]
            if current and current["speaker"] != speaker:
                current = None       # the voice changed -> new entry
        hint = None if language_mode == "auto" else (language_mode or narr)

        stt = get_stt_provider()
        prompt = current["original_text"] if (current and hint) else None
        fb = fallback if fallback in SUPPORTED_NARRATION_LANGUAGES else None
        if c.language_auto:
            # language not known yet: Sarvam identifies it for the first few utterances (Whisper cannot hear Odia and
            # often mixes up Marathi/Hindi); the officer sees it at the top and confirms. Then Whisper as usual.
            votes = dict(c.language_votes or {})
            n = int(votes.get("_lid", 0))
            if hint is None and n < LID_UTTERANCES and s.provider_status()["stt"] != "sarvam":   # Sarvam STT detects itself
                lid = sarvam_lid.detect_or_none(wav, s)
                votes["_lid"] = n + 1
                c.language_votes = votes
                lid_lang = intake.DETECTED_ALIASES.get(lid.language or "", lid.language) if lid else None
                if lid_lang in SUPPORTED_NARRATION_LANGUAGES:
                    hint = lid_lang
            fb = fb or c.detected_language       # e.g. Odia detected earlier -> later Odia speech goes to Sarvam
            if hint is None and language_mode == "auto" and c.detected_language:
                hint = c.detected_language       # the language heard most so far (no per-utterance guessing)
        elif language_mode == "auto" and narr in SUPPORTED_NARRATION_LANGUAGES:
            # language known (detected and confirmed, or chosen): transcribe every utterance in it. Whisper's own
            # per-utterance guess writes Hindi as Urdu script, as English letters, or even translates it to English.
            hint = narr
            prompt = current["original_text"] if current else None
        # Whisper writes every language except Odia; Odia goes to Sarvam (services/speech/routing.py)
        # with detection on, Whisper ignores the language; a backup that cannot detect uses it
        result = route.transcribe(stt, wav, hint or fb or narr, prompt, detect=hint is None, expect=(fb, narr))
        if hint is None and result.text:
            # Whisper's guess on a short turn is often "Hindi" for Marathi or "English" for romanised speech
            result.language = intake.refine_detected(result.language, result.text)
        spoken = result.language or hint or fb or narr
        if spoken not in SUPPORTED_NARRATION_LANGUAGES:
            # detection gave a language we do not handle (e.g. Urdu for Punjabi or Hindi speech) -> retry in the
            # complainant's language if the officer set one, otherwise in the statement language
            spoken = fb or narr
            result = route.transcribe(stt, wav, spoken, None, detect=False)
        if result.text and spoken != "ur" and _mostly_arabic_script(result.text):
            # Hindi/Punjabi speech written in Urdu script: redo it in the complaint's language
            spoken = spoken if spoken in SUPPORTED_NARRATION_LANGUAGES else narr
            result = route.transcribe(stt, wav, spoken, None, detect=False)
        if not result.text:
            db.rollback()
            return {}
        svc.vote_language(c, spoken, result.text)          # auto mode: count what was said in each language
        text, flags = svc.convert_to_narration_language(c, result.text, spoken, get_llm_provider())
        flags = flags + speaker_flags + _script_flags(spoken, result.text)
        dur = result.duration_ms or duration
        if current:   # same turn: extend its transcript
            seg = svc.append_to_segment(db, c, append_to, text, result.confidence, dur, spoken_text=result.text,
                                        spoken_language=spoken, flags=flags)
        else:         # first utterance of a turn (or the officer deleted the entry mid-turn)
            seg = svc.add_segment(db, c, text, "speech", result.confidence, dur, speaker=speaker,
                                  spoken_language=spoken, spoken_text=result.text, flags=flags)
        audit.record(db, user, "segment.transcribe", "complaint", c.id,
                     {"seq": seg["seq"], "duration_ms": duration, "appended": bool(current), "speaker": speaker,
                      "auto_speaker": bool(auto), "speaker_score": decision.officer_score if decision else None,
                      "spoken_language": spoken, "converted": spoken != narr,
                      "provider": result.provider, "model": result.model}, ip)
        db.commit()
        if c.language_auto:
            seg = {**seg, "detected_language": c.detected_language}
        return seg
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


LID_UTTERANCES = 6            # Sarvam language identification only while the language is unknown


def _mostly_arabic_script(text: str) -> bool:
    letters = [ch for ch in text if ch.isalpha()]
    arabic = sum(1 for ch in letters if 0x0600 <= ord(ch) <= 0x06FF or 0x0750 <= ord(ch) <= 0x077F)
    return bool(letters) and arabic / len(letters) > 0.3


def _script_flags(spoken: str | None, text: str) -> list[dict]:
    """Whisper cannot write Odia: Odia speech comes back in another script (often Kannada). Warn the officer."""
    if spoken != "or" or not text:
        return []
    got = intake.script_language(text)
    if got is None or got == "or":
        return []
    return [fg.Flag("WRONG_SCRIPT", fg.WARNING,
                    "Spoken in Odia, but it came back in another script (Whisper cannot write Odia; Odia needs the Sarvam key). "
                    "Check this entry and type it in Odia if needed.").to_dict()]


def _dictate(complaint_id: uuid.UUID, user_id: uuid.UUID, wav: bytes, ip: str | None, target: str) -> dict:
    """Voice instead of typing for corrections: transcribe one utterance and return the text.

    Nothing is added to the transcript. target "statement" -> converted into the statement language (with the same
    conversion checks as recorded speech); target "field" -> the words as spoken (names, addresses)."""
    s = get_settings()
    if s.provider_status()["stt"] == "mock":
        raise HTTPException(503, "AI key not set, so speech cannot be transcribed. Please type instead.")
    duration = inspect_wav(wav, s.max_utterance_seconds, s.max_utterance_bytes)
    db = SessionLocal()
    try:
        user = db.get(User, user_id)
        c = svc.get_for_user(db, user, complaint_id)
        svc.require_owner(user, c)
        svc.require_editable(c)
        narr = c.narration_language
        stt = get_stt_provider()
        result = route.transcribe(stt, wav, narr, None, detect=True, expect=(narr,))
        spoken = result.language or narr
        if spoken not in SUPPORTED_NARRATION_LANGUAGES:
            result = route.transcribe(stt, wav, narr, None, detect=False)
            spoken = narr
        if not result.text:
            return {"text": "", "spoken_text": "", "spoken_language": spoken, "converted": False, "flags": []}
        text, flags = result.text, []
        if target == "statement":
            text, flags = svc.convert_to_narration_language(c, result.text, spoken, get_llm_provider())
        audit.record(db, user, "dictation.transcribe", "complaint", c.id,
                     {"target": target, "duration_ms": duration, "spoken_language": spoken,
                      "converted": target == "statement" and spoken != narr,
                      "provider": result.provider, "model": result.model}, ip)
        db.commit()
        return {"text": text, "spoken_text": result.text, "spoken_language": spoken,
                "converted": target == "statement" and spoken != narr, "flags": flags}
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _load_voiceprint(user_id: uuid.UUID):
    if not voiceprint.available():
        return None
    db = SessionLocal()
    try:
        return voiceprint.load(db, user_id)
    finally:
        db.close()


@router.post("/{cid}/segments/audio", response_model=Segment, status_code=201)
async def upload_utterance(cid: uuid.UUID, request: Request, file: UploadFile = File(...),
                           speaker: str = Form("conversation"), language: str = Form(""),
                           fallback: str = Form(""), user: User = Depends(content_user)):
    """Non-WebSocket fallback: upload one WAV utterance (always starts a new turn)."""
    try:
        data = await read_limited(file, get_settings().max_utterance_bytes)
    except InvalidAudio as e:
        raise HTTPException(422, str(e))
    if language not in ("", "auto") and language not in SUPPORTED_NARRATION_LANGUAGES:
        language = "auto"
    try:
        seg = await run_in_threadpool(_transcribe_and_store, cid, user.id, data, client_ip(request), None,
                                      speaker if speaker in ("complainant", "officer", "conversation") else "conversation",
                                      language or None, None, fallback or None)
    except InvalidAudio as e:
        raise HTTPException(422, str(e))
    if not seg:
        raise HTTPException(422, "No speech recognised")
    return seg


@router.post("/{cid}/dictate")
async def dictate(cid: uuid.UUID, request: Request, file: UploadFile = File(...), target: str = Form("statement"),
                  user: User = Depends(content_user)):
    """Speak a correction: returns the text to put into an edit box. Audio is not stored."""
    try:
        data = await read_limited(file, get_settings().max_utterance_bytes)
    except InvalidAudio as e:
        raise HTTPException(422, str(e))
    try:
        return await run_in_threadpool(_dictate, cid, user.id, data, client_ip(request),
                                       target if target in ("statement", "field") else "statement")
    except InvalidAudio as e:
        raise HTTPException(422, str(e))


@router.websocket("/{cid}/transcribe")
async def transcribe_ws(ws: WebSocket, cid: uuid.UUID):
    await ws.accept()
    ip = ws.client.host if ws.client else None
    try:
        first = await asyncio.wait_for(ws.receive_json(), timeout=10)
        if first.get("type") != "auth":
            await ws.close(code=4401)
            return

        def _auth():
            db: Session = SessionLocal()
            try:
                u = user_from_token(db, first.get("token", ""))
                if u.role not in CONTENT_ROLES:
                    raise HTTPException(403)
                c = svc.get_for_user(db, u, cid)
                svc.require_owner(u, c)
                svc.require_editable(c)
                return u.id
            finally:
                db.close()

        try:
            user_id = await run_in_threadpool(_auth)
        except (HTTPException, DomainError):
            await ws.close(code=4403)
            return
        await ws.send_json({"type": "ready"})

        n = 0
        session_segment: uuid.UUID | None = None   # one transcript entry per turn
        speaker, language_mode = "conversation", None
        fallback: str | None = None                # the complainant's language, if the officer chose one
        auto: dict | None = None                  # hands-free state for this recording
        while True:
            msg = await ws.receive()
            if msg["type"] == "websocket.disconnect":
                break
            if msg.get("text"):
                m = json.loads(msg["text"])
                if m.get("type") == "end":
                    await ws.close()
                    break
                if m.get("type") == "turn":
                    session_segment = None               # next utterance starts a new entry
                    if m.get("speaker") == "auto":
                        officer = await run_in_threadpool(_load_voiceprint, user_id)
                        if officer is None:
                            auto = None
                            speaker, language_mode = "complainant", (m.get("languages") or {}).get("complainant")
                            await ws.send_json({"type": "auto_unavailable",
                                                "message": "Automatic speaker detection needs your voice setup. "
                                                           "Choose the speaker manually for now."})
                        else:
                            auto = {"officer": officer, "voices": (auto or {}).get("voices") or spk.SessionVoices(),
                                    "languages": m.get("languages") or {}}
                            await ws.send_json({"type": "turn_ack", "speaker": "auto"})
                    else:
                        auto = None
                        speaker = m.get("speaker") if m.get("speaker") in ("complainant", "officer", "conversation") else "conversation"
                        language_mode = m.get("language") or None
                        fallback = m.get("fallback") or None
                        await ws.send_json({"type": "turn_ack", "speaker": speaker})
                continue
            data = msg.get("bytes")
            if not data:
                continue
            n += 1
            await ws.send_json({"type": "ack", "n": n})
            try:
                seg = await run_in_threadpool(_transcribe_and_store, cid, user_id, data, ip, session_segment,
                                              speaker, language_mode, auto, fallback)
                if seg:
                    session_segment = uuid.UUID(seg["id"])
                    await ws.send_json({"type": "segment", "n": n, "segment": seg})
                else:
                    await ws.send_json({"type": "empty", "n": n})
            except InvalidAudio as e:
                await ws.send_json({"type": "error", "n": n, "message": str(e)})
            except DomainError as e:
                await ws.send_json({"type": "error", "n": n, "message": e.message})
            except AIUnavailable:
                await ws.send_json({"type": "error", "n": n, "message": "The AI service is busy right now. Wait "
                                    "about a minute and record that part again, or type it."})
            except Exception:
                await ws.send_json({"type": "error", "n": n, "message": "Transcription failed. Please repeat or type."})
    except (WebSocketDisconnect, asyncio.TimeoutError):
        pass
