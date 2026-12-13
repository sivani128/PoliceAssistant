"""Dates calculated from the complainant's words, people and relationships, and other voices."""
from datetime import date

from app.services.ai import dates, drafting
from app.services.ai.llm_base import LLMResult

REF = "2026-12-13T05:00:00+00:00"      # Sunday 13-12-2026, 10:30 India time


class FakeLLM:
    name, model = "fake", "fake-1"

    def __init__(self, data):
        self.data = data

    def complete_json(self, **kw):
        self.data_kw = kw
        return LLMResult(self.data, self.name, self.model, 1)


def chk(key, status, quote="", seg="", question=""):
    return {"key": key, "status": status, "quote": quote, "segment_id": seg, "question": question}


def test_relative_dates_in_many_languages():
    ref = date(2026, 12, 13)
    expect = {"कल शाम": date(2026, 12, 12), "परसों": date(2026, 12, 11), "2 दिन पहले": date(2026, 12, 11),
              "दो दिन पहले": date(2026, 12, 11), "३ दिन पहले": date(2026, 12, 10), "yesterday night": date(2026, 12, 12),
              "3 days ago": date(2026, 12, 10), "पिछले सोमवार": date(2026, 12, 7), "10 तारीख": date(2026, 12, 10),
              "25 तारीख": date(2026, 11, 25), "काल रात्री": date(2026, 12, 12), "ਕੱਲ੍ਹ": date(2026, 12, 12),
              "நேற்று": date(2026, 12, 12), "ನಿನ್ನೆ": date(2026, 12, 12), "ગઈકાલે": date(2026, 12, 12),
              "আজ": ref, "10/12/2026": date(2026, 12, 10)}
    for words, want in expect.items():
        got = dates.parse_relative(words, ref)
        assert got and got[0] == want, (words, got)


def test_no_false_dates():
    ref = date(2026, 12, 13)
    for words in ("आजकल चोरी बहुत होती है", "कला केंद्र के पास", "kalyan nagar", "मेरा नाम सीमा है", "next to the bank"):
        assert dates.parse_relative(words, ref) is None, words


def test_future_dates_are_never_written():
    assert dates.resolve("20 तारीख", REF) is not None              # 20-11-2026, the most recent 20th
    assert dates.resolve("40 तारीख", REF) is None                   # not a date


def test_recorded_late_at_night_uses_india_date():
    # 20:00 UTC on 12 Dec is 01:30 on 13 Dec in India: "कल" is then 12 Dec
    info = dates.resolve("कल", "2026-12-12T20:00:00+00:00")
    assert info["display"] == "12-12-2026" and info["recorded_on"] == "13-12-2026"


TURNS = [{"id": "a", "speaker": "conversation", "said_at": REF,
          "text": "मेरा नाम रमेश है। मेरा बेटा सोनू 2 दिन पहले से लापता है, उसकी उम्र 12 साल है। "
                  "साहब मैं इनका भाई हूँ, सोनू मंगलवार को गया था।"}]


def _draft(extra=None):
    data = {"blocks": [{"text": "मेरा बेटा सोनू 2 दिन पहले से लापता है।", "source_segment_ids": ["S1"]}],
            "checklist": [chk("DATE", "stated", "2 दिन पहले", "S1"),
                          chk("PLACE", "not_stated", question="सोनू आखिरी बार कहाँ देखा गया था?"),
                          chk("PERSON_DESCRIPTION", "not_stated", question="सोनू ने क्या पहना था?"),
                          chk("WITNESS", "not_stated", question="क्या किसी ने देखा?")],
            "omitted_segments": [],
            "complainant_details": [
                {"field": "name", "value": "रमेश", "quote": "मेरा नाम रमेश है", "segment_id": "S1"},
                {"field": "victim_name", "value": "सोनू", "quote": "मेरा बेटा सोनू", "segment_id": "S1"},
                {"field": "victim_relation", "value": "son", "quote": "मेरा बेटा सोनू", "segment_id": "S1"},
                {"field": "victim_age", "value": "12", "quote": "उसकी उम्र 12 साल है", "segment_id": "S1"}],
            "needs_confirmation": [],
            "when": {"quote": "2 दिन पहले", "segment_id": "S1", "relative": "days_ago", "n": 2, "weekday": "",
                     "day": 0, "month": 0, "year": 0},
            "people": [{"name": "सोनू", "role": "victim", "relation_to_complainant": "मेरा बेटा",
                        "relation_type": "son", "description": "उम्र 12 साल", "quote": "मेरा बेटा सोनू",
                        "segment_id": "S1"},
                       {"name": "राजू", "role": "suspect", "relation_to_complainant": "", "relation_type": "unknown",
                        "description": "", "quote": "राजू ने उसे बुलाया", "segment_id": "S1"}],     # invented quote
            "other_speakers": [{"who": "family_member", "relation": "भाई", "summary": "Says Sonu left on Tuesday.",
                                "quote": "सोनू मंगलवार को गया था", "segment_id": "S1", "adds_new_fact": True},
                               {"who": "bystander", "relation": "", "summary": "x", "quote": "कुछ और कहा",
                                "segment_id": "S1", "adds_new_fact": False}],                  # invented quote
            "unclear_parts": [{"quote": "साहब मैं इनका भाई हूँ", "segment_id": "S1", "reason": "overlapping_voices"}]}
    data.update(extra or {})
    return drafting.generate_draft(FakeLLM(data), "hi", TURNS, category="missing_person")[0]


def test_date_is_calculated_and_written_next_to_the_words():
    c = _draft()
    assert c["incident_date"]["display"] == "11-12-2026" and c["incident_date"]["source"] == "rule"
    text = c["blocks"][0]["text"]
    assert "2 दिन पहले (11-12-2026)" in text
    codes = [f["code"] for f in c["blocks"][0]["flags"]]
    assert "DATE_CALCULATED" in codes and "UNSUPPORTED_NUMBER" not in codes     # its own date is not "invented"


def test_invented_number_next_to_date_is_still_caught():
    c = _draft({"blocks": [{"text": "मेरा बेटा सोनू 2 दिन पहले से लापता है, 99 लोग थे।", "source_segment_ids": ["S1"]}]})
    assert "UNSUPPORTED_NUMBER" in [f["code"] for f in c["blocks"][0]["flags"]]


def test_someone_else_and_relationship():
    c = _draft()
    sugg = {s["field"]: s["value"] for s in c["complainant_suggestions"]}
    assert sugg["filing_for"] == "other" and sugg["victim_relation"] == "son" and sugg["victim_name"] == "सोनू"
    assert sugg["victim_age"] == "12" and sugg["name"] == "रमेश"


def test_people_and_other_voices_need_real_quotes():
    c = _draft()
    assert [p["name"] for p in c["people"]] == ["सोनू"] and c["people"][0]["relation_label"] == "Son"
    assert len(c["other_speakers"]) == 1 and c["other_speakers"][0]["adds_new_fact"]
    assert c["unclear_parts"][0]["reason"] == "overlapping_voices"


def test_missing_info_is_ordered_by_type_of_matter_and_has_questions():
    c = _draft()
    keys = [m["key"] for m in c["missing_fields"]]
    assert keys[:2] == ["PLACE", "PERSON_DESCRIPTION"] and keys[-1] == "WITNESS"
    assert c["missing_fields"][0]["importance"] == "essential" and c["missing_fields"][-1]["importance"] == "useful"
    assert c["missing_fields"][0]["question"].endswith("?")


def test_ai_date_used_only_when_its_quote_is_real():
    c = _draft({"checklist": [chk("DATE", "not_stated")],
                "when": {"quote": "पिछले हफ्ते", "segment_id": "S1", "relative": "weeks_ago", "n": 1,
                         "weekday": "", "day": 0, "month": 0, "year": 0}})
    assert c["incident_date"] is None


def test_self_filing_drops_other_person_fields():
    c = _draft({"complainant_details": [
        {"field": "filing_for", "value": "self", "quote": "मेरा नाम रमेश है", "segment_id": "S1"},
        {"field": "victim_name", "value": "सोनू", "quote": "मेरा बेटा सोनू", "segment_id": "S1"}]})
    fields = {s["field"] for s in c["complainant_suggestions"]}
    assert "victim_name" not in fields


def test_only_essential_missing_details_hold_up_read_back():
    c = _draft()
    for b in c["blocks"]:
        b["status"] = "approved"
        for f in b["flags"]:
            f["acknowledged"] = True
    c["other_speakers"] = [{**o, "status": "ignored"} for o in c["other_speakers"]]
    problems = drafting.readiness(c)
    assert any("Place of incident" in p for p in problems)          # essential for a missing person
    assert not any("Witness" in p for p in problems)                # useful only



def test_age_said_in_words_is_kept_for_checking():
    from app.services.ai.drafting import verify_complainant_details
    turns = [{"id": "a", "speaker": "conversation", "text": "मेरा नाम रमेश कुमार है, मेरी उम्र बयालीस साल है।"}]
    items = [{"field": "age", "value": "42", "quote": "मेरी उम्र बयालीस साल है", "segment_id": "S1"},
             {"field": "name", "value": "Ramesh Kumar", "quote": "मेरा नाम रमेश कुमार है", "segment_id": "S1"},
             {"field": "address", "value": "Pune", "quote": "मेरा नाम रमेश कुमार है", "segment_id": "S1"}]
    out = {d["field"]: d for d in verify_complainant_details(items, {"S1": "a"}, turns)}
    assert out["age"]["value"] == "42" and out["age"]["check"]       # said in words, quote is about age
    assert "address" not in out                                        # not in the quote: never invented
    assert "name" not in out                                           # other script: still needs her exact words



def test_gender_from_own_words_or_relation_and_relation_words_are_not_names():
    from app.services.ai.drafting import verify_complainant_details
    turns = [{"id": "a", "speaker": "conversation", "text": "मेरा नाम सीमा है, मैं कल बाज़ार गई थी। यह शिकायत मेरी बीवी के बारे में है।"},
             {"id": "b", "speaker": "conversation", "text": "मेरा नाम रवि है, मेरे पिता का नाम सुरेश है।"}]
    out = {d["field"]: d for d in verify_complainant_details(
        [{"field": "gender", "value": "female", "quote": "मैं कल बाज़ार गई थी", "segment_id": "S1"},
         {"field": "victim_name", "value": "बीवी", "quote": "मेरी बीवी के बारे में", "segment_id": "S1"}],
        {"S1": "a"}, turns)}
    assert out["gender"]["value"] == "Female" and "victim_name" not in out
    out2 = {d["field"]: d for d in verify_complainant_details(
        [{"field": "name", "value": "रवि", "quote": "मेरा नाम रवि है", "segment_id": "S2"},
         {"field": "relation", "value": "S/o", "quote": "मेरे पिता का नाम सुरेश है", "segment_id": "S2"},
         {"field": "relative_name", "value": "सुरेश", "quote": "मेरे पिता का नाम सुरेश है", "segment_id": "S2"}],
        {"S2": "b"}, turns)}
    assert out2["gender"]["value"] == "Male" and out2["gender"]["check"]       # from "son of", marked to check
    none = verify_complainant_details([{"field": "gender", "value": "Female", "quote": "never said this", "segment_id": "S1"}],
                                      {"S1": "a"}, turns)
    assert none == []                                                           # no real quote: never filled



def test_name_change_is_flagged_even_without_the_ai():
    from app.services.ai import consistency
    turns = [{"id": "a", "speaker": "conversation", "text": "मेरी बीवी रेशमा कल से घर नहीं आई।"},
             {"id": "b", "speaker": "conversation", "text": "मेरी पत्नी संगीता बाज़ार गई थी।"}]
    people = [{"name": "रेशमा", "role": "victim", "relation_type": "wife", "relation_label": "Wife",
               "quote": "मेरी बीवी रेशमा", "segment_id": "a"},
              {"name": "संगीता", "role": "victim", "relation_type": "wife", "relation_label": "Wife",
               "quote": "मेरी पत्नी संगीता", "segment_id": "b"}]
    alerts = consistency.name_conflicts(people, turns)
    assert len(alerts) == 1 and alerts[0]["topic"] == "name" and alerts[0]["severity"] == "major"
    assert "रेशमा" in alerts[0]["explanation"] and "संगीता" in alerts[0]["explanation"]
    same = [dict(people[0]), {**people[0], "name": "रेशमा खान", "quote": "मेरी पत्नी संगीता", "segment_id": "b"}]
    assert consistency.name_conflicts(same, turns) == []            # fuller form of the same name: no alert
    own = consistency.own_name_conflicts([{"field": "name", "value": "Reshma", "quote": "q1", "segment_id": "a"},
                                          {"field": "name_also", "value": "Sangeeta", "quote": "q2", "segment_id": "b"}], turns)
    assert len(own) == 1 and "Reshma" in own[0]["explanation"]
