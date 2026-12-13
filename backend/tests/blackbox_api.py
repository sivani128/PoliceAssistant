"""Black-box API test: drives a RUNNING PoliceAssistant server over HTTP only (no imports from the app).

Usage:  python tests/blackbox_api.py [base_url]     (default http://127.0.0.1:8000)
Needs the demo users (DEMO_MODE seed). Works with the offline AI stand-in or real AI keys.
Prints one line per check and exits non-zero if any check fails.
"""
from __future__ import annotations

import io
import json
import math
import struct
import sys
import urllib.error
import urllib.request
import uuid
import wave

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000").rstrip("/") + "/api/v1"
PASSWORD = "ChangeMe!2026dev"
results: list[tuple[bool, str]] = []


def call(method, path, body=None, token=None, raw=None, headers=None):
    h = {"Authorization": f"Bearer {token}"} if token else {}
    data = None
    if raw is not None:
        data, h["Content-Type"] = raw
    elif body is not None:
        data, h["Content-Type"] = json.dumps(body).encode(), "application/json"
    h.update(headers or {})
    req = urllib.request.Request(BASE + path, method=method, data=data, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            payload = r.read()
            ctype = r.headers.get("Content-Type", "")
            return r.status, (json.loads(payload) if "json" in ctype and payload else payload)
    except urllib.error.HTTPError as e:
        payload = e.read()
        try:
            return e.code, json.loads(payload)
        except Exception:
            return e.code, payload


def check(ok: bool, what: str, extra=""):
    results.append((bool(ok), what))
    print(("PASS " if ok else "FAIL ") + what + (f"  -> {extra}" if (extra and not ok) else ""))


def multipart(fields: dict, files: dict) -> tuple[bytes, str]:
    b = "----pa" + uuid.uuid4().hex
    out = io.BytesIO()
    for k, v in fields.items():
        out.write(f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode())
    for k, (name, data, ctype) in files.items():
        out.write(f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"; filename=\"{name}\"\r\n"
                  f"Content-Type: {ctype}\r\n\r\n".encode() + data + b"\r\n")
    out.write(f"--{b}--\r\n".encode())
    return out.getvalue(), f"multipart/form-data; boundary={b}"


def tone_wav(seconds=1.0, rate=16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * 220 * i / rate)))
                               for i in range(int(seconds * rate))))
    return buf.getvalue()


def login(user):
    st, t = call("POST", "/auth/login", {"username": user, "password": PASSWORD})
    return t["access_token"] if st == 200 else None


def main():
    # ---------------------------------------------------------------- auth
    st, _ = call("POST", "/auth/login", {"username": "officer1", "password": "wrong-password"})
    check(st == 401, "login with wrong password is refused (401)", st)
    st, _ = call("POST", "/auth/login", {"username": "", "password": ""})
    check(st == 422, "login with empty fields is a validation error (422)", st)
    st, _ = call("GET", "/complaints")
    check(st == 401, "complaints list without a token is refused (401)", st)
    st, _ = call("GET", "/complaints", token="not-a-real-token")
    check(st == 401, "a forged token is refused (401)", st)
    tok = login("officer1")
    check(tok is not None, "officer1 can sign in")
    aud = login("auditor1")

    # ---------------------------------------------------------------- create validation
    for body, what in [({"narration_language": "xx"}, "unknown statement language"),
                       ({"narration_language": "hi", "incident_category": "murder_case"}, "unknown type of matter"),
                       ({"narration_language": "hi" * 10}, "over-long language code")]:
        st, _ = call("POST", "/complaints", body, tok)
        check(st == 422, f"create complaint rejects {what} (422)", st)
    st, auto = call("POST", "/complaints", {}, tok)
    check(st in (200, 201) and auto.get("language_auto") is True, "create without a language: detected later", st)
    st, c = call("POST", "/complaints", {"narration_language": "hi", "incident_category": "vehicle_theft"}, tok)
    check(st in (200, 201) and c.get("reference_no"), "create complaint with valid data", st)
    cid = c["id"]
    st, _ = call("POST", "/complaints", {"narration_language": "hi"}, aud)
    check(st == 403, "auditor cannot create complaints (403)", st)
    st, _ = call("GET", f"/complaints/{uuid.uuid4()}", token=tok)
    check(st in (403, 404), "unknown complaint id is not found", st)
    st, _ = call("GET", "/complaints/not-a-uuid", token=tok)
    check(st == 422, "malformed complaint id is a validation error (422)", st)

    # ---------------------------------------------------------------- complainant validation
    bad = [({"age": "abc"}, "age that is not a number"), ({"age": "250"}, "age over 120"),
           ({"phone": "call me"}, "phone with letters"), ({"phone": "12"}, "phone with too few digits"),
           ({"relation": "X/o"}, "unknown S/o-type relation"), ({"filing_for": "neighbour"}, "unknown 'complaint is for'"),
           ({"victim_relation": "boss"}, "unknown relation of the person"), ({"name": "x" * 500}, "name over 200 characters")]
    for body, what in bad:
        st, r = call("PUT", f"/complaints/{cid}/complainant", body, tok)
        check(st == 422, f"complainant details reject {what} (422)", st)
    good = {"name": "  रमेश कुमार  ", "age": "४२", "phone": "+91 98765-43210", "relation": "S/o", "relative_name": "सुरेश",
            "filing_for": "other", "victim_name": "सोनू", "victim_relation": "son", "victim_age": "12", "address": "पुणे"}
    st, _ = call("PUT", f"/complaints/{cid}/complainant", good, tok)
    check(st in (200, 204), "complainant details accept valid values (Devanagari digits, +91, spaces)", st)
    st, d = call("GET", f"/complaints/{cid}", token=tok)
    comp = d.get("complainant", {}) if st == 200 else {}
    check(comp.get("age") == "42" and comp.get("name") == "रमेश कुमार",
          "age is normalised to 42 and the name trimmed", comp)
    check(comp.get("filing_for") == "other" and comp.get("victim_relation") == "son",
          "'complaint is for someone else' and their relation are saved", comp)

    # ---------------------------------------------------------------- segments
    st, _ = call("POST", f"/complaints/{cid}/segments", {"text": "", "speaker": "complainant"}, tok)
    check(st == 422, "empty typed turn is rejected (422)", st)
    st, _ = call("POST", f"/complaints/{cid}/segments", {"text": "x" * 6000, "speaker": "complainant"}, tok)
    check(st == 422, "typed turn over 5000 characters is rejected (422)", st)
    st, _ = call("POST", f"/complaints/{cid}/segments", {"text": "ठीक", "speaker": "boss"}, tok)
    check(st == 422, "unknown speaker label is rejected (422)", st)
    turns = ["मेरा नाम रमेश कुमार है। मेरा बेटा सोनू कल शाम से लापता है, उसकी उम्र 12 साल है।",
             "वह बाज़ार के पास खेल रहा था। शायद 6 बजे के आसपास।"]
    for t in turns:
        st, _ = call("POST", f"/complaints/{cid}/segments", {"text": t, "speaker": "complainant"}, tok)
        check(st == 201, "typed complainant turn is saved", st)

    # ---------------------------------------------------------------- draft
    st, d = call("POST", f"/complaints/{cid}/draft/generate", None, tok)
    check(st == 200, "statement is generated", st)
    content = d["content"] if st == 200 else {}
    blocks = content.get("blocks", [])
    check(len(blocks) >= 1, "statement has paragraphs")
    date = content.get("incident_date")
    check(bool(date and date.get("display")), "incident date is calculated from 'कल'", date)
    if date:
        check(any(f"({date['display']})" in b["text"] for b in blocks), "calculated date is written next to the words")
        check(any(f["code"] == "DATE_CALCULATED" for b in blocks for f in b["flags"]),
              "the calculated date is flagged for the officer to confirm")
        check(not any(f["code"] == "UNSUPPORTED_NUMBER" and f.get("evidence") in date["display"].split("-")
                      for b in blocks for f in b["flags"]), "the app's own date is not reported as an invented number")
    missing = content.get("missing_fields", [])
    check(all("importance" in m for m in missing), "missing details carry an importance")
    check(d.get("readiness"), "read-back is not allowed while paragraphs are unapproved")

    st, _ = call("POST", f"/complaints/{cid}/readback/start", None, tok)
    check(st == 409, "read-back cannot start before the statement is ready (409)", st)

    # stale version must be refused
    st, _ = call("PUT", f"/complaints/{cid}/draft", {"base_version": d["version"] + 5, "blocks": blocks}, tok)
    check(st == 409, "saving over a newer version is refused (409)", st)
    st, _ = call("PUT", f"/complaints/{cid}/draft", {"base_version": 0, "blocks": blocks}, tok)
    check(st == 422, "base_version 0 is a validation error (422)", st)
    st, _ = call("PUT", f"/complaints/{cid}/draft",
                 {"base_version": d["version"], "blocks": [{**b, "status": "done"} for b in blocks]}, tok)
    check(st == 422, "unknown paragraph status is rejected (422)", st)

    approved = [{**b, "status": "approved"} for b in blocks]
    resolved = [{**m, "status": "not_applicable"} for m in missing]
    alerts = [{"id": a["id"], "status": "not_an_issue"} for a in content.get("consistency_alerts", [])]
    others = [{"id": o["id"], "status": "ignored"} for o in content.get("other_speakers", [])]
    st, d2 = call("PUT", f"/complaints/{cid}/draft", {"base_version": d["version"], "blocks": approved,
                                                      "missing_fields": resolved, "consistency_alerts": alerts,
                                                      "other_speakers": others}, tok)
    check(st == 200, "officer approves paragraphs and resolves missing details", st)
    check(st == 200 and d2.get("readiness") == [], "statement is ready for read-back", d2.get("readiness") if st == 200 else d2)

    # ---------------------------------------------------------------- read-back and finalize
    st, _ = call("POST", f"/complaints/{cid}/readback/start", None, tok)
    check(st == 200, "read-back starts", st)
    st, _ = call("POST", f"/complaints/{cid}/finalize", {"readback_confirmed": False, "attestation": True}, tok)
    check(st in (409, 422), "finalize without read-back confirmation is refused", st)
    st, f = call("POST", f"/complaints/{cid}/finalize", {"readback_confirmed": True, "attestation": True}, tok)
    check(st == 200 and f.get("status") == "finalized", "complaint is finalized", st)
    st, _ = call("POST", f"/complaints/{cid}/segments", {"text": "और", "speaker": "complainant"}, tok)
    check(st in (409, 422), "a finalized complaint cannot be changed", st)

    # ---------------------------------------------------------------- exports
    for fmt, kind in [("pdf", b"%PDF"), ("docx", b"PK"), ("json", None), ("html", None)]:
        st, body = call("GET", f"/complaints/{cid}/export/{fmt}", token=tok)
        ok = st == 200 and (kind is None or (isinstance(body, bytes) and body.startswith(kind)))
        check(ok, f"export {fmt.upper()} works", st)
        if fmt == "json" and st == 200:
            doc = body if isinstance(body, dict) else json.loads(body)
            check(doc.get("complaint_for", {}).get("relation_to_complainant") == "son",
                  "CCTNS file says the complaint is for the complainant's son", doc.get("complaint_for"))
        if fmt == "html" and st == 200:
            check("Complaint made for" in (body.decode() if isinstance(body, bytes) else str(body)),
                  "printed copy shows who the complaint is made for")

    # ---------------------------------------------------------------- WhatsApp
    st, w = call("POST", f"/complaints/{cid}/export/whatsapp", {"send": False}, tok)
    check(st == 200 and w.get("phone") == "919876543210", "WhatsApp preview uses the complainant's number", w if st != 200 else w.get("phone"))
    check(st == 200 and str(w.get("url", "")).startswith("https://wa.me/919876543210?text="), "WhatsApp link is built")
    st, _ = call("POST", f"/complaints/{cid}/export/whatsapp", {"phone": "12345", "send": True}, tok)
    check(st == 422, "WhatsApp send with an invalid number is refused (422)", st)
    st, _ = call("POST", f"/complaints/{cid}/export/whatsapp", {"phone": "9" * 30, "send": True}, tok)
    check(st == 422, "WhatsApp number over 24 characters is a validation error (422)", st)

    # ---------------------------------------------------------------- voice intake
    wav = tone_wav()
    raw = multipart({"purpose": "weather"}, {"file": ("a.wav", wav, "audio/wav")})
    st, _ = call("POST", "/intake/voice", raw=raw, token=tok)
    check(st == 422, "voice help rejects an unknown purpose (422)", st)
    raw = multipart({"purpose": "language"}, {"file": ("a.wav", b"not audio at all", "audio/wav")})
    st, _ = call("POST", "/intake/voice", raw=raw, token=tok)
    check(st in (422, 503), "voice help rejects a file that is not audio (or says AI is off)", st)
    raw = multipart({"purpose": "language"}, {"file": ("a.wav", wav, "audio/wav")})
    st, _ = call("POST", "/intake/voice", raw=raw, token=tok)
    check(st in (200, 503), "voice help answers for real audio (503 = no AI key, by design)", st)

    # ---------------------------------------------------------------- deletion
    st, c2 = call("POST", "/complaints", {"narration_language": "en"}, tok)
    st, _ = call("POST", f"/complaints/{c2['id']}/delete", {"outcome": "maybe", "confirm_reference_no": c2["reference_no"]}, tok)
    check(st == 422, "delete with an unknown outcome is rejected (422)", st)
    st, _ = call("POST", f"/complaints/{c2['id']}/delete", {"outcome": "not_converted", "confirm_reference_no": "WRONG"}, tok)
    check(st in (409, 422), "delete with the wrong reference number is refused", st)
    st, _ = call("POST", f"/complaints/{c2['id']}/delete", {"outcome": "not_converted", "confirm_reference_no": c2["reference_no"]}, tok)
    check(st == 200, "delete with the right reference number works", st)

    # ---------------------------------------------------------------- audit
    st, a = call("GET", "/audit?limit=50", token=aud)
    check(st == 200, "auditor can read the audit log", st)
    if st == 200:
        text = json.dumps(a, ensure_ascii=False)
        check("रमेश" not in text and "9876543210" not in text, "audit log contains no complaint content or phone numbers")
    st, _ = call("GET", "/audit", token=tok)
    check(st == 403, "officer cannot read the audit log (403)", st)

    failed = [w for ok, w in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
