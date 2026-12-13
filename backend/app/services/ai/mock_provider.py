"""Deterministic offline provider for demos, CI and development without API keys.

Drafting: one block per complainant turn, text kept verbatim, plus a rule-based checklist.
Translation: returns the source text with a clear MOCK marker. Consistency: reports nothing.
"""
from __future__ import annotations

import json
import re

from app.services.ai.llm_base import LLMResult

_TIME = re.compile(r"\d{1,2}\s*[:.]\s*\d{2}|\b\d{1,2}\s*(am|pm)\b|\d{1,2}\s*(?:बजे|वाजता|વાગ્યે)", re.I)
_DATE = re.compile(r"\d{1,2}[/-]\d{1,2}|\b(yesterday|today|monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
                   r"\b|कल|आज|परसों|काल|ગઈકાલે|આજે|গতকাল", re.I)


_PLACE = re.compile(r"[^\s,।.]+\s+(?:के पास|के बाहर|में स्थित)|near [A-Za-z ]+|पास|बाज़ार|बाजार|स्टेशन", re.I)
_PHONE = re.compile(r"(?<!\d)[6-9]\d{9}(?!\d)")
_FATHER = re.compile(r"(?:मेरे पिता का नाम|पिता का नाम|my father's name is)\s+([^\s,।.]+(?:\s+[^\s,।.]+)?)", re.I)
# Questions the offline stand-in suggests for missing details (Hindi and English only).
_ASK = {
    "hi": {"PLACE": "यह घटना ठीक किस जगह हुई?", "VEHICLE_NUMBER": "आपकी गाड़ी का नंबर क्या है?",
           "PROPERTY_DESCRIPTION": "चोरी हुई चीज़ कैसी दिखती है — रंग, मॉडल, कोई निशान?",
           "SUSPECT_IDENTITY": "क्या आपने किसी को देखा? वह कैसा दिखता था?", "WITNESS": "क्या किसी और ने यह देखा?"},
    "en": {"PLACE": "Where exactly did this happen?", "VEHICLE_NUMBER": "What is the vehicle's registration number?",
           "PROPERTY_DESCRIPTION": "What does the item look like — colour, model, any marks?",
           "SUSPECT_IDENTITY": "Did you see anyone? What did they look like?", "WITNESS": "Did anyone else see it?"},
}
_NAME = re.compile(r"(?:मेरा नाम|my name is)\s+([^\s,।.]+(?:\s+[^\s,।.]+)?)", re.I)


class MockLLMProvider:
    name = "mock"
    model = "mock-deterministic-v2"

    def complete_json(self, *, system: str, user: str, schema: dict, schema_name: str, task: str) -> LLMResult:
        payload = json.loads(user)
        if task == "draft":
            turns = payload["turns"]
            new = set(payload.get("new_turn_ids") or [t["id"] for t in turns])
            comp = [t for t in turns if t["speaker"] != "officer"]

            def item(key, rx):
                if key == "DATE":                      # same date words the app understands ("2 दिन पहले", "कल" ...)
                    from datetime import date as _d
                    from app.services.ai.dates import parse_relative
                    for t in comp:
                        r = parse_relative(t["text"], _d.today())
                        if r:
                            return {"key": key, "status": "stated", "quote": r[1], "segment_id": t["id"]}
                for t in comp:
                    m = rx.search(t["text"])
                    if m:
                        return {"key": key, "status": "stated", "quote": m.group(0), "segment_id": t["id"]}
                return {"key": key, "status": "not_stated", "quote": "", "segment_id": ""}

            data = {"blocks": [{"text": t["text"].strip(), "source_segment_ids": [t["id"]]}
                               for t in comp if t["text"].strip() and t["id"] in new],
                    "checklist": [item("DATE", _DATE), item("TIME", _TIME), item("PLACE", _PLACE)]
                    + [{"key": k, "status": "not_stated", "quote": "", "segment_id": ""}
                       for k in ("VEHICLE_NUMBER", "PROPERTY_DESCRIPTION", "SUSPECT_IDENTITY", "WITNESS")],
                    "omitted_segments": [{"segment_id": t["id"], "reason": "officer_question"}
                                         for t in turns if t["speaker"] == "officer" and t["id"] in new],
                    "complainant_details": [], "needs_confirmation": []}
            ask = _ASK.get(payload.get("language"), _ASK["en"])
            for c in data["checklist"]:
                c["question"] = ask.get(c["key"], "") if c["status"] == "not_stated" else ""
            for rx, field in ((_NAME, "name"), (_FATHER, "relative_name"), (_PHONE, "phone")):
                for t in comp:
                    m = rx.search(t["text"])
                    if m:
                        value = m.group(1) if m.groups() else m.group(0)
                        data["complainant_details"].append({"field": field, "value": value, "quote": m.group(0),
                                                            "segment_id": t["id"]})
                        if field == "relative_name":
                            data["complainant_details"].append({"field": "relation", "value": "S/o" if "पिता" in m.group(0)
                                                                or "father" in m.group(0).lower() else "C/o",
                                                                "quote": m.group(0), "segment_id": t["id"]})
                        break
        elif task == "consistency":
            data = {"alerts": []}
        elif task == "matter":
            from app.services.intake import keyword_category
            cat = keyword_category(payload.get("complainant_said", ""))
            data = {"category": cat or "other", "clear": cat is not None}
        else:
            data = {"translation": f"[MOCK {payload['target_language'].upper()} TRANSLATION] {payload['text']}"}
        return LLMResult(data=data, provider=self.name, model=self.model, latency_ms=0)
