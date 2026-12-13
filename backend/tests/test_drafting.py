from app.services.ai import consistency, drafting
from app.services.ai.llm_base import LLMResult
from app.services.ai.mock_provider import MockLLMProvider


class FakeLLM:
    name, model = "fake", "fake-1"

    def __init__(self, data):
        self.data = data
        self.calls = []

    def complete_json(self, **kw):
        self.calls.append(kw)
        return LLMResult(self.data, self.name, self.model, 1)


def chk(key, status, quote="", seg=""):
    return {"key": key, "status": status, "quote": quote, "segment_id": seg}


# The user's real case: "kal", "5 se 5:30", "Indira Nagar, Hush Puppies store", suspect unknown to her.
TURNS = [
    {"id": "a", "speaker": "complainant",
     "text": "कल शाम 5 से 5:30 के बीच इंदिरा नगर में हश पपीज़ स्टोर के बाहर मेरा पर्स छीन लिया गया।"},
    {"id": "b", "speaker": "officer", "text": "क्या आपने उस आदमी का चेहरा देखा?"},
    {"id": "c", "speaker": "complainant", "text": "नहीं, मुझे नहीं पता वो कौन था, उसने हेलमेट पहना था।"},
]


def test_stated_details_with_real_quotes_are_not_missing():
    llm = FakeLLM({
        "blocks": [{"text": "कल शाम 5 से 5:30 के बीच इंदिरा नगर में हश पपीज़ स्टोर के बाहर मेरा पर्स छीन लिया गया।",
                    "source_segment_ids": ["S1"]},
                   {"text": "मुझे नहीं पता वह कौन था, उसने हेलमेट पहना था।", "source_segment_ids": ["S2", "S3"]}],
        "checklist": [chk("DATE", "stated", "कल", "S1"), chk("TIME", "stated", "शाम 5 से 5:30 के बीच", "S1"),
                      chk("PLACE", "stated", "इंदिरा नगर में हश पपीज़ स्टोर", "S1"),
                      chk("SUSPECT_IDENTITY", "complainant_does_not_know", "मुझे नहीं पता वो कौन था", "S3"),
                      chk("VEHICLE_NUMBER", "not_applicable"), chk("AMOUNT", "not_stated")],
        "omitted_segments": []})
    content, _ = drafting.generate_draft(llm, "hi", TURNS)
    assert [m["key"] for m in content["missing_fields"]] == ["AMOUNT"]
    by_key = {c["key"]: c for c in content["checklist"]}
    assert all(by_key[k]["verified"] for k in ("DATE", "TIME", "PLACE", "SUSPECT_IDENTITY"))
    # paragraph that relies on the officer's question is flagged for the officer
    codes = {f["code"] for f in content["blocks"][1]["flags"]}
    assert "FROM_OFFICER_QUESTION" in codes
    # the officer's question is not reported as "narration missing from the draft"
    assert not content["draft_flags"]


def test_claimed_quote_not_in_transcript_becomes_missing():
    llm = FakeLLM({"blocks": [{"text": TURNS[0]["text"], "source_segment_ids": ["S1"]}],
                   "checklist": [chk("DATE", "stated", "15 नवंबर", "S1")], "omitted_segments": []})
    content, _ = drafting.generate_draft(llm, "hi", TURNS)
    m = content["missing_fields"]
    assert m and m[0]["key"] == "DATE" and "not in the transcript" in m[0]["note"]


def test_quote_from_officer_question_does_not_count():
    llm = FakeLLM({"blocks": [{"text": TURNS[0]["text"], "source_segment_ids": ["S1"]}],
                   "checklist": [chk("SUSPECT_IDENTITY", "stated", "उस आदमी का चेहरा देखा", "S2")],
                   "omitted_segments": []})
    content, _ = drafting.generate_draft(llm, "hi", TURNS)
    assert [m["key"] for m in content["missing_fields"]] == ["SUSPECT_IDENTITY"]


def test_placeholder_for_stated_detail_is_flagged():
    llm = FakeLLM({"blocks": [{"text": "[[UNKNOWN:DATE]] शाम को मेरा पर्स छीना गया।", "source_segment_ids": ["S1"]}],
                   "checklist": [chk("DATE", "stated", "कल", "S1")], "omitted_segments": []})
    content, _ = drafting.generate_draft(llm, "hi", TURNS)
    assert any(f["code"] == "PLACEHOLDER_BUT_STATED" for f in content["blocks"][0]["flags"])


def test_hallucinations_still_blocked():
    segs = [("seg-a", "I think my bike was stolen sometime after lunch. Maybe around 3 PM.")]
    llm = FakeLLM({"blocks": [{"text": "The accused stole my motorcycle worth 50000 rupees.",
                               "source_segment_ids": ["S1", "S9"]}], "checklist": [], "omitted_segments": []})
    content, _ = drafting.generate_draft(llm, "en", segs)
    b = content["blocks"][0]
    assert b["source_segment_ids"] == ["seg-a"]
    assert {"LEGAL_TERM", "UNSUPPORTED_NUMBER", "UNCERTAINTY_DROPPED"} <= {f["code"] for f in b["flags"]}


def test_officer_edit_resolves_placeholder_and_readiness():
    segs = [("seg-a", "I think my bike was stolen sometime after lunch. Maybe around 3 PM."),
            ("seg-b", "It was parked outside the vegetable market.")]
    llm = FakeLLM({"blocks": [{"text": "I believe my motorcycle was stolen on [[UNKNOWN:DATE]] after lunch, maybe "
                                       "around 3 PM.", "source_segment_ids": ["S1"]},
                              {"text": "It was parked outside the vegetable market.", "source_segment_ids": ["S2"]}],
                   "checklist": [chk("DATE", "not_stated"), chk("TIME", "stated", "around 3 PM", "S1")],
                   "omitted_segments": []})
    content, _ = drafting.generate_draft(llm, "en", segs)
    assert drafting.readiness(content)
    blocks = [dict(b) for b in content["blocks"]]
    blocks[0]["text"] = blocks[0]["text"].replace("[[UNKNOWN:DATE]]", "a date not known to me")
    for b in blocks:
        b["status"] = "approved"
    new = drafting.apply_officer_edits(content, blocks, content["missing_fields"], segs)
    assert new["blocks"][0]["origin"] == "officer_edited" and new["blocks"][1]["origin"] == "ai"
    assert new["missing_fields"][0]["status"] == "resolved"
    assert drafting.readiness(new) == []


def test_open_consistency_alert_blocks_readback_until_resolved():
    content, _ = drafting.generate_draft(MockLLMProvider(), "hi", TURNS)
    for b in content["blocks"]:
        b["status"] = "approved"
    content["missing_fields"] = []
    content["consistency_alerts"] = [{"id": "x1", "segment_a": "a", "quote_a": "5", "segment_b": "c",
                                      "quote_b": "7", "topic": "time", "status": "open"}]
    assert any("Statements differ" in p for p in drafting.readiness(content))
    new = drafting.apply_officer_edits(content, content["blocks"], [], TURNS, {"x1": "clarified"})
    assert not any("Statements differ" in p for p in drafting.readiness(new))


def test_incorporate_adds_only_new_answers():
    first = TURNS[:1]
    content, _ = drafting.generate_draft(MockLLMProvider(), "hi", first)
    assert drafting.new_turn_ids(content, TURNS) == ["b", "c"]
    updated, info = drafting.incorporate(MockLLMProvider(), "hi", TURNS, content, 2)
    texts = [b["text"] for b in updated["blocks"]]
    import re
    # the app adds the calculated date after "कल"; otherwise the paragraph is the complainant's words
    assert re.sub(r" \(\d{2}-\d{2}-\d{4}\)", "", texts[0]) == TURNS[0]["text"] and "(" in texts[0]
    assert TURNS[2]["text"] in texts and len(texts) == 2
    assert info["incorporated_turns"] == 2
    assert drafting.new_turn_ids(updated, TURNS) == []


def test_consistency_alerts_are_verified():
    turns = [{"id": "a", "speaker": "complainant", "text": "यह शाम 5 बजे हुआ।"},
             {"id": "b", "speaker": "officer", "text": "क्या यह 7 बजे हुआ?"},
             {"id": "c", "speaker": "complainant", "text": "हाँ, लगभग 7 बजे हुआ था।"}]
    llm = FakeLLM({"alerts": [
        {"segment_a": "S1", "quote_a": "शाम 5 बजे", "segment_b": "S3", "quote_b": "लगभग 7 बजे",
         "topic": "time", "kind": "conflict", "explanation": "Time given as 5 pm, later about 7."},
        # invented quote -> must be discarded
        {"segment_a": "S1", "quote_a": "सुबह 9 बजे", "segment_b": "S3", "quote_b": "7 बजे",
         "topic": "time", "kind": "conflict", "explanation": "x"},
        # officer's words -> must be discarded
        {"segment_a": "S2", "quote_a": "7 बजे", "segment_b": "S1", "quote_b": "5 बजे",
         "topic": "time", "kind": "conflict", "explanation": "x"}]})
    alerts, _ = consistency.check(llm, "hi", turns)
    assert len(alerts) == 1 and alerts[0]["segment_a"] == "a" and alerts[0]["segment_b"] == "c"
    merged = consistency.merge(alerts, [{**alerts[0], "status": "clarified"}])
    assert merged[0]["status"] == "clarified"


# ---- unlabelled conversation (no speaker selection) ----
CONV = [{"id": "r1", "speaker": "conversation",
         "text": "क्या हुआ? मेरा नाम सीमा शर्मा है, मेरे पति का नाम राजेश शर्मा है। कल शाम मेरा पर्स छीन लिया गया। "
                 "आपका फोन नंबर? 9876543210। क्या 7 बजे हुआ था? पता नहीं, शायद।"}]


def test_unlabelled_conversation_details_and_confirmation():
    llm = FakeLLM({
        "blocks": [{"text": "कल शाम मेरा पर्स छीन लिया गया।", "source_segment_ids": ["S1"]}],
        "checklist": [chk("DATE", "stated", "कल शाम", "S1"), chk("TIME", "not_stated")],
        "omitted_segments": [],
        "complainant_details": [
            {"field": "name", "value": "सीमा शर्मा", "quote": "मेरा नाम सीमा शर्मा है", "segment_id": "S1"},
            {"field": "relation", "value": "W/o", "quote": "मेरे पति का नाम राजेश शर्मा है", "segment_id": "S1"},
            {"field": "relative_name", "value": "राजेश शर्मा", "quote": "मेरे पति का नाम राजेश शर्मा है", "segment_id": "S1"},
            {"field": "phone", "value": "9876543210", "quote": "9876543210", "segment_id": "S1"},
            {"field": "age", "value": "35", "quote": "मेरी उम्र 35 है", "segment_id": "S1"},          # not said -> dropped
            {"field": "address", "value": "MG Road", "quote": "मेरा नाम सीमा शर्मा है", "segment_id": "S1"}],  # value not in quote
        "needs_confirmation": [{"detail": "Time 7 pm only in a question", "quote": "क्या 7 बजे हुआ था", "segment_id": "S1"}]})
    content, _ = drafting.generate_draft(llm, "hi", CONV)
    fields = {d["field"]: d["value"] for d in content["complainant_suggestions"]}
    assert fields == {"name": "सीमा शर्मा", "relation": "W/o", "relative_name": "राजेश शर्मा", "phone": "9876543210",
                      "gender": "Female"}                                   # "wife of" -> Female, marked to check
    assert content["needs_confirmation"][0]["quote"] == "क्या 7 बजे हुआ था"
    assert content["checklist"][0]["verified"]          # quotes from unlabelled turns count


def test_relation_without_relative_name_is_dropped():
    llm = FakeLLM({"blocks": [{"text": "x", "source_segment_ids": ["S1"]}], "checklist": [], "omitted_segments": [],
                   "complainant_details": [{"field": "relation", "value": "W/o", "quote": "मेरे पति", "segment_id": "S1"}],
                   "needs_confirmation": []})
    content, _ = drafting.generate_draft(llm, "hi", CONV)
    assert content["complainant_suggestions"] == []


def test_mock_extracts_spoken_name():
    content, _ = drafting.generate_draft(MockLLMProvider(), "hi", CONV)
    assert content["complainant_suggestions"][0]["value"] == "सीमा शर्मा"


# ---- questions never reach the complaint ----
def test_question_in_statement_is_blocked():
    from app.services.ai import fact_guard as fg
    flags = fg.check_block("कल मेरा पर्स छीना गया। क्या आपने उसका चेहरा देखा?", "ai", ["कल मेरा पर्स छीना गया। क्या आपने उसका चेहरा देखा?"])
    q = [f for f in flags if f.code == "QUESTION_IN_STATEMENT"]
    assert q and q[0].severity == fg.BLOCKING
    # reporting what someone asked her, in quotes, is fine
    assert not fg.find_questions("उसने पूछा 'तुम्हारा फोन कहाँ है?' और भाग गया।")
    # officer-typed text is checked too
    assert any(f.code == "QUESTION_IN_STATEMENT" for f in fg.check_block("When did it happen?", "officer", []))


def test_additions_are_proposals_until_submitted():
    first = [{"id": "r1", "speaker": "conversation", "text": "कल शाम मेरा पर्स छीन लिया गया।"}]
    content, _ = drafting.generate_draft(MockLLMProvider(), "hi", first)
    more = first + [{"id": "r2", "speaker": "conversation", "text": "उसने काली जैकेट पहनी थी।"}]
    proposed, _ = drafting.incorporate(MockLLMProvider(), "hi", more, content, 2, as_addition=True)
    adds = [b for b in proposed["blocks"] if b.get("addition")]
    assert len(adds) == 1 and proposed["pending_addition_turns"] == ["r2"]
    assert "जैकेट" not in drafting.compose_final_text(proposed)           # not in the complaint yet
    assert any("waiting" in p for p in drafting.readiness(proposed))
    # officer submits: additions become part of the statement
    submitted = [{**b, "addition": False} for b in proposed["blocks"]]
    after = drafting.apply_officer_edits(proposed, submitted, [], more)
    assert after["pending_addition_turns"] == [] and "जैकेट" in drafting.compose_final_text(after)


def test_questions_only_addition_adds_nothing():
    first = [{"id": "r1", "speaker": "conversation", "text": "कल शाम मेरा पर्स छीन लिया गया।"}]
    content, _ = drafting.generate_draft(MockLLMProvider(), "hi", first)
    more = first + [{"id": "q", "speaker": "conversation", "text": "क्या आपने उसका चेहरा देखा?"}]
    llm = FakeLLM({"blocks": [], "checklist": [], "omitted_segments": [{"segment_id": "S2", "reason": "officer_question"}],
                   "complainant_details": [], "needs_confirmation": []})
    proposed, _ = drafting.incorporate(llm, "hi", more, content, 2, as_addition=True)
    assert not any(b.get("addition") for b in proposed["blocks"])
    assert drafting.new_turn_ids(proposed, more) == []
    assert not proposed["draft_flags"]                                    # the question is not "missing narration"
    done = drafting.apply_officer_edits(proposed, proposed["blocks"], [], more)
    assert done["pending_addition_turns"] == []



def test_name_given_as_short_answer_is_prefilled():
    turns = [{"id": "q", "speaker": "conversation", "text": "आपका नाम क्या है? सीमा शर्मा। मेरा पर्स कल छीना गया।"}]
    llm = FakeLLM({"blocks": [{"text": "कल मेरा पर्स छीना गया।", "source_segment_ids": ["S1"]}],
                   "checklist": [], "omitted_segments": [], "needs_confirmation": [],
                   "complainant_details": [{"field": "name", "value": "सीमा शर्मा", "quote": "आपका नाम", "segment_id": "S1"},
                                           {"field": "address", "value": "MG Road", "quote": "आपका नाम", "segment_id": "S1"}]})
    content, _ = drafting.generate_draft(llm, "hi", turns)
    assert {d["field"]: d["value"] for d in content["complainant_suggestions"]} == {"name": "सीमा शर्मा"}


def test_typed_language_detection():
    import pytest
    pytest.importorskip("sqlalchemy")
    from app.services.complaint_service import typed_language
    assert typed_language("My purse was stolen near the shop", "hi") == "en"
    assert typed_language("मेरा पर्स चोरी हो गया", "hi") is None          # already Hindi
    assert typed_language("मेरा पर्स चोरी हो गया", "mr") is None          # same script as Marathi
    assert typed_language("મારું પર્સ ચોરાઈ ગયું", "hi") == "gu"
    assert typed_language("मेरा पर्स [[UNKNOWN:TIME]] को", "hi") is None  # placeholder letters ignored
    assert typed_language("My purse was stolen", "en") is None
    assert typed_language("12345", "hi") is None



def test_empty_statement_is_retried_then_reported():
    import pytest
    calls = []

    class LLM:
        def __init__(self, answers): self.answers = answers
        def complete_json(self, *, task, **k):
            calls.append(task)
            from app.services.ai.llm_base import LLMResult
            return LLMResult(self.answers.pop(0), "p", "m", 0)

    empty = {"blocks": [], "checklist": [], "omitted_segments": [], "complainant_details": [], "needs_confirmation": []}
    good = {**empty, "blocks": [{"text": "मेरा बेटा मुझे घर से निकाल रहा है।", "source_segment_ids": ["S1"]}]}
    turns = [{"id": "a", "speaker": "conversation", "text": "मेरा बेटा मुझे घर से बाहर निकाल रहा है।"}]
    content, _ = drafting.generate_draft(LLM([empty, good]), "hi", turns)
    assert calls == ["draft", "draft_retry"] and len(content["blocks"]) == 1
    with pytest.raises(drafting.DraftError):
        drafting.generate_draft(LLM([empty, empty]), "hi", turns)
