"""Deterministic offline provider for demos, CI and development without API keys.

Drafting: one block per complainant turn, text kept verbatim, plus a rule-based checklist.
Translation: returns the source text with a clear MOCK marker. Consistency: reports nothing.
"""
from __future__ import annotations

import json
import re

from app.services.ai.llm_base import LLMResult

_TIME = re.compile(r"\d{1,2}\s*[:.]\s*\d{2}|\b\d{1,2}\s*(am|pm)\b|बजे|वाजता|વાગ્યે", re.I)
_DATE = re.compile(r"\d{1,2}[/-]\d{1,2}|\b(yesterday|today|monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
                   r"\b|कल|आज|परसों|काल|ગઈકાલે|આજે|গতকাল", re.I)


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
                for t in comp:
                    m = rx.search(t["text"])
                    if m:
                        return {"key": key, "status": "stated", "quote": m.group(0), "segment_id": t["id"]}
                return {"key": key, "status": "not_stated", "quote": "", "segment_id": ""}

            data = {"blocks": [{"text": t["text"].strip(), "source_segment_ids": [t["id"]]}
                               for t in comp if t["text"].strip() and t["id"] in new],
                    "checklist": [item("DATE", _DATE), item("TIME", _TIME)],
                    "omitted_segments": [{"segment_id": t["id"], "reason": "officer_question"}
                                         for t in turns if t["speaker"] == "officer" and t["id"] in new],
                    "complainant_details": [], "needs_confirmation": []}
            for t in comp:
                m = _NAME.search(t["text"])
                if m:
                    data["complainant_details"].append({"field": "name", "value": m.group(1), "quote": m.group(0),
                                                        "segment_id": t["id"]})
                    break
        elif task == "consistency":
            data = {"alerts": []}
        else:
            data = {"translation": f"[MOCK {payload['target_language'].upper()} TRANSLATION] {payload['text']}"}
        return LLMResult(data=data, provider=self.name, model=self.model, latency_ms=0)
