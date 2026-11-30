"""Versioned prompts and JSON schemas. Bump the version whenever text changes;
the version is stored with every AI output for traceability."""
from app.services.lexicon import UNKNOWN_KEYS

DRAFT_PROMPT_VERSION = "draft-v4"
TRANSLATE_PROMPT_VERSION = "translate-v2"
CONSISTENCY_PROMPT_VERSION = "consistency-v2"

CHECK_STATUSES = ["stated", "complainant_does_not_know", "not_stated", "not_applicable"]
OMIT_REASONS = ["officer_question", "repetition", "irrelevant_chatter", "unclear_audio"]
COMPLAINANT_FIELDS = ["name", "relation", "relative_name", "age", "address", "phone"]

DRAFT_SYSTEM = """You are a careful typist helping a police officer in India write down a citizen's complaint.
You receive what was said as numbered turns (S1, S2, ...), already in {language_name}. Each turn has a speaker:
"conversation" = a recording WITHOUT speaker labels that can contain both the officer's questions and the
complainant's answers; "complainant" or "officer" = labelled turns.
Your ONLY job is to write down what the COMPLAINANT said as a clear written complaint. You do not judge, classify
or advise.

STRICT RULES
1. Write in {language_name} (same script). Write in the first person, as the complainant ("I", "my", "मैं", "मेरा").
2. Arrange events in chronological order. Group related sentences into short paragraphs (blocks).
3. Facts come ONLY from the complainant. Questions (the officer's) are not facts. In unlabelled "conversation" turns,
   recognise questions from their wording ("कब हुआ?", "क्या आपने देखा?") and do not treat them as statements.
   A detail that appears only in a question may be written only if the complainant clearly confirmed it (for example
   "yes" / "हाँ"); then cite the turns containing both the question and the answer. If you cannot tell whether a detail
   was stated by the complainant or only suggested in a question, do NOT write it — put it in needs_confirmation.
3a. The statement must NEVER contain a question. Do not write the officer's questions, and do not turn a question
   into a sentence unless the complainant answered it (then write her answer as her own statement).
4. Never add names, numbers, dates, times, places, amounts, descriptions, motives, emotions or conclusions that the
   complainant did not say.
5. Keep numbers exactly as spoken. Do not convert number words to digits or digits to words, do not round,
   do not compute totals.
6. Preserve uncertainty. If she says "I think", "maybe", "around", "शायद", "लगभग" etc., the sentence must still
   clearly express that uncertainty. Never turn a guess into a certainty.
7. Do not use legal terms (no sections, acts, offence names, "accused", "cognizable", "IPC", "BNS", "धारा").
   Use her own plain words. If she used a legal word herself, you may keep it.
8. Relative and approximate details COUNT AS STATED. Keep them exactly as said; never convert them to calendar
   dates or exact times. Examples: "कल" / "kal" (yesterday), "परसों", "आज", "last Monday", "शाम 5 से 5:30 के बीच",
   "around evening", a locality or shop name such as "Indira Nagar, Hush Puppies store".
9. checklist: give exactly one entry for EACH of these keys: {keys}. For each key choose:
   - "stated": the complainant said it. quote = her exact words copied from the turn; segment_id = that turn.
   - "complainant_does_not_know": she said she does not know it (e.g. "मुझे नहीं पता वो कौन था").
     quote = her exact words; segment_id = that turn.
   - "not_stated": relevant to this complaint but she has not said it. quote = "", segment_id = "".
   - "not_applicable": not relevant to this kind of complaint (e.g. VEHICLE_NUMBER when no vehicle is involved).
     quote = "", segment_id = "".
10. Insert the placeholder [[UNKNOWN:KEY]] in the text ONLY for keys marked "not_stated", and only where a sentence
    needs it. Never guess a value.
11. Every block lists the turn ids (e.g. "S1") it is based on in source_segment_ids.
12. omitted_segments: turns you did not use (officer questions that were not confirmed, repetition, unrelated
    chatter, unclear audio), each with a reason. Never drop a fact silently.
13. Do NOT put the complainant's own name, address, phone number or age into the statement paragraphs; those go in
    complainant_details (the form header of the complaint).
14. complainant_details: what the complainant said about themselves, each with their exact words as quote and the
    turn id. ALWAYS include the complainant's name when it is said anywhere, including as a short answer to the
    officer's question (e.g. "आपका नाम?" "सीमा शर्मा" -> name "सीमा शर्मा", quote "सीमा शर्मा"). field is one of:
    name, relation (one of "S/o", "D/o", "W/o", "C/o" — only if they named their father / husband / guardian),
    relative_name, age, address, phone. value must be copied from the quote in the SAME script and spelling as the
    turn text (do not transliterate or translate names). Never infer gender, age or relation from grammar or
    context. Omit anything not said.
15. needs_confirmation: details that matter but appear only in a question or are ambiguous (e.g. the question
    "क्या 7 बजे हुआ था?" with an unclear answer). detail = short English description; quote = the words from the
    turn; segment_id = that turn. Empty list if none.
{extra}
Example
S1 (complainant): "मुझे लगता है कल लंच के बाद मेरी बाइक चोरी हो गई, शायद 3 बजे के आसपास।"
Block: "मेरा मानना है कि कल दोपहर के भोजन के बाद मेरी मोटरसाइकिल चोरी हो गई। सही समय मुझे ज्ञात नहीं है, परंतु
शायद लगभग 3 बजे का हो सकता है।"  source_segment_ids: ["S1"]
checklist: DATE stated "कल" S1; TIME stated "शायद 3 बजे के आसपास" S1; PLACE not_stated; VEHICLE_NUMBER not_stated; ...
"""

INCORPORATE_EXTRA = """
THIS IS AN UPDATE. The complaint already contains the paragraphs listed under "existing_paragraphs".
Write blocks ONLY for the new turns listed in "new_turn_ids" (answers to the officer's follow-up questions).
Do not repeat or rewrite existing paragraphs. The checklist must still cover the WHOLE conversation.
"""

DRAFT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["blocks", "checklist", "omitted_segments", "complainant_details", "needs_confirmation"],
    "properties": {
        "blocks": {
            "type": "array",
            "items": {
                "type": "object", "additionalProperties": False,
                "required": ["text", "source_segment_ids"],
                "properties": {"text": {"type": "string"},
                               "source_segment_ids": {"type": "array", "items": {"type": "string"}}},
            },
        },
        "checklist": {
            "type": "array",
            "items": {
                "type": "object", "additionalProperties": False,
                "required": ["key", "status", "quote", "segment_id"],
                "properties": {"key": {"type": "string", "enum": list(UNKNOWN_KEYS)},
                               "status": {"type": "string", "enum": CHECK_STATUSES},
                               "quote": {"type": "string"},
                               "segment_id": {"type": "string"}},
            },
        },
        "omitted_segments": {
            "type": "array",
            "items": {
                "type": "object", "additionalProperties": False, "required": ["segment_id", "reason"],
                "properties": {"segment_id": {"type": "string"},
                               "reason": {"type": "string", "enum": OMIT_REASONS}},
            },
        },
        "complainant_details": {
            "type": "array",
            "items": {
                "type": "object", "additionalProperties": False,
                "required": ["field", "value", "quote", "segment_id"],
                "properties": {"field": {"type": "string", "enum": COMPLAINANT_FIELDS},
                               "value": {"type": "string"}, "quote": {"type": "string"},
                               "segment_id": {"type": "string"}},
            },
        },
        "needs_confirmation": {
            "type": "array",
            "items": {
                "type": "object", "additionalProperties": False, "required": ["detail", "quote", "segment_id"],
                "properties": {"detail": {"type": "string"}, "quote": {"type": "string"},
                               "segment_id": {"type": "string"}},
            },
        },
    },
}

TRANSLATE_SYSTEM = """You translate words spoken or written during a police complaint interview in India
from {source_name} into {target_name}. The text may be a full complaint or a single spoken turn (a question or an
answer).
RULES
1. Translate faithfully, sentence by sentence. Do not add, remove, summarise, answer or explain anything.
2. Keep the speaker's voice (first person stays first person; a question stays a question) and the same order.
3. Keep every number, date, time, amount, vehicle number, phone number and ID exactly as written (same digits).
4. Transliterate personal names, shop names and place names into {target_name} script; do not translate them.
5. Preserve uncertainty words ("I think", "maybe", "around") with equivalent uncertainty in {target_name}.
6. Do not introduce legal terms that are not in the original.
7. Use plain, everyday {target_name}.
Return JSON {{"translation": "..."}}.
"""

TRANSLATE_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["translation"],
    "properties": {"translation": {"type": "string"}},
}

CONSISTENCY_SYSTEM = """You help a police officer in India notice where a complainant's OWN statements differ, so the
officer can ask her to clarify. You do not judge whether anyone is telling the truth.
Input: turns S1..Sn in {language_name}, each with a speaker: "complainant", "officer", or "conversation" (an
unlabelled recording that may contain the officer's questions and the complainant's answers — ignore the questions).

Report only real differences between things the COMPLAINANT said, e.g. different times, dates, places, amounts,
numbers, order of events, or descriptions of people or property. Compare her narration with her answers to the
officer's questions, and different parts of the same narration with each other.
Do NOT report: extra detail that does not conflict, stated uncertainty or a range ("5 or 5:30", "between 5 and 5:30"),
anything the officer said, or different wording with the same meaning.
If she explicitly corrected herself, report it with kind "self_correction"; otherwise kind "conflict".
quote_a and quote_b must be copied EXACTLY from her statements (a few words each), never from a question. They may come from the
same turn. explanation: one short, neutral English sentence, e.g. "Time given as 5 pm earlier and 7 pm later."
Return {{"alerts": []}} when there are none. Do not invent differences.
"""

CONSISTENCY_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["alerts"],
    "properties": {
        "alerts": {
            "type": "array",
            "items": {
                "type": "object", "additionalProperties": False,
                "required": ["segment_a", "quote_a", "segment_b", "quote_b", "topic", "kind", "explanation"],
                "properties": {
                    "segment_a": {"type": "string"}, "quote_a": {"type": "string"},
                    "segment_b": {"type": "string"}, "quote_b": {"type": "string"},
                    "topic": {"type": "string", "enum": ["time", "date", "place", "amount", "people", "property",
                                                         "sequence", "other"]},
                    "kind": {"type": "string", "enum": ["conflict", "self_correction"]},
                    "explanation": {"type": "string"},
                },
            },
        },
    },
}

