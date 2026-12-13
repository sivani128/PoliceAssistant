"""Versioned prompts and JSON schemas. Bump the version whenever text changes;
the version is stored with every AI output for traceability."""
from app.services.lexicon import RELATION_TYPES, UNKNOWN_KEYS

DRAFT_PROMPT_VERSION = "draft-v5"
TRANSLATE_PROMPT_VERSION = "translate-v2"
CONSISTENCY_PROMPT_VERSION = "consistency-v3"

CHECK_STATUSES = ["stated", "complainant_does_not_know", "not_stated", "not_applicable"]
OMIT_REASONS = ["officer_question", "repetition", "irrelevant_chatter", "unclear_audio"]
COMPLAINANT_FIELDS = ["name", "relation", "relative_name", "age", "gender", "address", "phone", "filing_for",
                      "victim_name", "victim_relation", "victim_age"]
PERSON_ROLES = ["victim", "suspect", "witness", "companion", "family_member", "other"]
OTHER_SPEAKER_KINDS = ["companion", "family_member", "bystander", "unknown"]
UNCLEAR_REASONS = ["overlapping_voices", "argument", "background_noise", "cut_off", "unclear_words"]
WHEN_RELATIVE = ["none", "today", "yesterday", "day_before_yesterday", "days_ago", "weeks_ago", "last_weekday",
                 "date_of_month", "other"]
WEEKDAY_NAMES = ["", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

DRAFT_SYSTEM = """You are a careful typist helping a police officer in India write down a citizen's complaint.
You receive what was said as numbered turns (S1, S2, ...), already in {language_name}. Each turn has a speaker:
"conversation" = a recording WITHOUT speaker labels that can contain both the officer's questions and the
complainant's answers; "complainant" or "officer" = labelled turns.
Your ONLY job is to write down what the COMPLAINANT said as a clear written complaint. You do not judge, classify
or advise.

STRICT RULES
1. Write in {language_name} (same script) only. Turns may contain speech written in another script (Hindi in Urdu
   script, words in English letters): read it as speech and write it in {language_name}. Write in the first person, as the complainant ("I", "my", "मैं", "मेरा").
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
9. checklist: give exactly one entry for EACH of these keys: {keys}. Type of matter (the officer's reference
   label, may be "not selected"): {matter}. For each key choose:
   - "stated": the complainant said it. quote = her exact words copied from the turn; segment_id = that turn.
   - "complainant_does_not_know": she said she does not know it (e.g. "मुझे नहीं पता वो कौन था").
     quote = her exact words; segment_id = that turn.
   - "not_stated": relevant to this complaint but she has not said it. quote = "", segment_id = "".
   - "not_applicable": not relevant to this kind of complaint (e.g. VEHICLE_NUMBER when no vehicle is involved).
     quote = "", segment_id = "".
   question: ONLY for "not_stated", one short, polite question in {language_name} the officer can ask to get it
   (e.g. "आपकी मोटरसाइकिल का नंबर क्या है?"); otherwise "".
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
    relative_name, age, address, phone; and, when the complaint is about SOMEONE ELSE (e.g. "my son is missing",
    "my father was beaten"): filing_for ("self" or "other"), victim_name, victim_age, victim_relation (that person's
    relation to the complainant, one of: {relations}). value must be copied from the quote in the SAME script and
    spelling as the turn text (do not transliterate or translate names), except relation, filing_for and
    victim_relation, which use the fixed values above. filing_for "self" when the harm or loss is the
    complainant's own. Also gender ("Male" or "Female") - ONLY from the complainant's own words: what they say about themselves ("I am a woman"), their stated relation (son of / daughter of / wife of), or a gendered first-person verb in their own sentence (Hindi/Marathi "मैं गई थी" = Female, "मैं गया था" = Male); quote those words. Never from the name, the voice or anyone else's words. Never infer age or relation from grammar or context. Omit anything not
    said. A name must be a person's name, never a relation word ("बीवी", "wife", "बेटा").
15. needs_confirmation: details that matter but appear only in a question or are ambiguous (e.g. the question
    "क्या 7 बजे हुआ था?" with an unclear answer). detail = short English description; quote = the words from the
    turn; segment_id = that turn. Empty list if none.
16. when: the words that say WHEN the incident happened, copied exactly ("कल शाम", "2 दिन पहले", "पिछले सोमवार",
    "10 तारीख"), with their turn id. Do NOT calculate a calendar date; the app calculates it from the recording
    date. relative: "today", "yesterday", "day_before_yesterday", "days_ago" (n = number of days), "weeks_ago"
    (n = weeks), "last_weekday" (weekday in English), "date_of_month" (day; month 1-12 and year only if said, else
    0), "other", or "none" (quote "") if nothing was said about when.
17. people: everyone the complainant mentions who is involved (victim, suspect, witness, a person with them, family),
    each with name (as said, or "" if not said), role, relation_to_complainant (the words as said, e.g. "मेरा भाई",
    or ""), relation_type (one of: {relations}; "unknown" unless the words make it clear), description (as said, or
    ""), quote (exact words) and turn id. Do not list the complainant themselves.
18. SEVERAL VOICES: a recording may contain other people (someone who came with the complainant, relatives,
    a bystander), interruptions, an argument, or voices speaking over each other. Write ONLY the complainant's own
    account in the statement. Words said by another person go in other_speakers (who, relation as said, a short
    English summary, quote, turn id, adds_new_fact = true if it gives a fact the complainant did not say) and are
    NOT written as the complainant's facts unless the complainant clearly confirmed them. If you cannot tell who
    said a fact, do not write it: put it in needs_confirmation. Garbled, cut-off or overlapping words go in
    unclear_parts with the reason. Signs of another speaker: "मैं इनका भाई हूँ", "साहब, मैं बताता हूँ", talking
    about the complainant in the third person, or contradicting and arguing.
{extra}
Example
S1 (complainant): "मुझे लगता है कल लंच के बाद मेरी बाइक चोरी हो गई, शायद 3 बजे के आसपास।"
Block: "मेरा मानना है कि कल दोपहर के भोजन के बाद मेरी मोटरसाइकिल चोरी हो गई। सही समय मुझे ज्ञात नहीं है, परंतु
शायद लगभग 3 बजे का हो सकता है।"  source_segment_ids: ["S1"]
checklist: DATE stated "कल" S1; TIME stated "शायद 3 बजे के आसपास" S1; PLACE not_stated (question "यह घटना कहाँ
हुई?"); VEHICLE_NUMBER not_stated; ...  when: quote "कल", relative "yesterday", segment S1.
"""

INCORPORATE_EXTRA = """
THIS IS AN UPDATE. The complaint already contains the paragraphs listed under "existing_paragraphs".
Write blocks ONLY for the new turns listed in "new_turn_ids" (answers to the officer's follow-up questions).
Do not repeat or rewrite existing paragraphs. The checklist must still cover the WHOLE conversation.
"""

DRAFT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["blocks", "checklist", "omitted_segments", "complainant_details", "needs_confirmation", "when",
                 "people", "other_speakers", "unclear_parts"],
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
                "required": ["key", "status", "quote", "segment_id", "question"],
                "properties": {"key": {"type": "string", "enum": list(UNKNOWN_KEYS)},
                               "status": {"type": "string", "enum": CHECK_STATUSES},
                               "quote": {"type": "string"},
                               "segment_id": {"type": "string"},
                               "question": {"type": "string"}},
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
        "when": {
            "type": "object", "additionalProperties": False,
            "required": ["quote", "segment_id", "relative", "n", "weekday", "day", "month", "year"],
            "properties": {"quote": {"type": "string"}, "segment_id": {"type": "string"},
                           "relative": {"type": "string", "enum": WHEN_RELATIVE}, "n": {"type": "integer"},
                           "weekday": {"type": "string", "enum": WEEKDAY_NAMES}, "day": {"type": "integer"},
                           "month": {"type": "integer"}, "year": {"type": "integer"}},
        },
        "people": {
            "type": "array",
            "items": {
                "type": "object", "additionalProperties": False,
                "required": ["name", "role", "relation_to_complainant", "relation_type", "description", "quote",
                             "segment_id"],
                "properties": {"name": {"type": "string"}, "role": {"type": "string", "enum": PERSON_ROLES},
                               "relation_to_complainant": {"type": "string"},
                               "relation_type": {"type": "string", "enum": list(RELATION_TYPES)},
                               "description": {"type": "string"}, "quote": {"type": "string"},
                               "segment_id": {"type": "string"}},
            },
        },
        "other_speakers": {
            "type": "array",
            "items": {
                "type": "object", "additionalProperties": False,
                "required": ["who", "relation", "summary", "quote", "segment_id", "adds_new_fact"],
                "properties": {"who": {"type": "string", "enum": OTHER_SPEAKER_KINDS}, "relation": {"type": "string"},
                               "summary": {"type": "string"}, "quote": {"type": "string"},
                               "segment_id": {"type": "string"}, "adds_new_fact": {"type": "boolean"}},
            },
        },
        "unclear_parts": {
            "type": "array",
            "items": {
                "type": "object", "additionalProperties": False, "required": ["quote", "segment_id", "reason"],
                "properties": {"quote": {"type": "string"}, "segment_id": {"type": "string"},
                               "reason": {"type": "string", "enum": UNCLEAR_REASONS}},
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
8. Write the WHOLE translation in {target_name} script only. Words in Urdu (Arabic) script or in English letters that
   are part of the speech are rewritten in {target_name}; never leave them in another script.
Return JSON {{"translation": "..."}}.
"""

TRANSLATE_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["translation"],
    "properties": {"translation": {"type": "string"}},
}

TRANSLATE_TURNS_PROMPT_VERSION = "translate-turns-v1"
TRANSLATE_TURNS_SYSTEM = """You translate a police complaint interview in India from {source_name} into English, turn by
turn, so an officer can read the whole conversation in English. Input: turns with an id, a speaker and text.
RULES
1. Translate every turn faithfully, sentence by sentence. Do not add, remove, merge, summarise, answer or explain.
2. Keep the speaker's voice (first person stays first person; a question stays a question).
3. Keep every number, date, time, amount, vehicle number, phone number and ID exactly as written (same digits).
4. Write personal names, shop names and place names in English letters; do not translate them.
5. Keep uncertainty words ("I think", "maybe", "around"). Do not add legal terms.
6. The output is ENGLISH ONLY, in English letters. The input may mix Hindi in Devanagari, Hindi in Urdu (Arabic) script
   and English: translate ALL of it into English. Never output Urdu, Hindi or any other script.
Return JSON {{"turns": [{{"id": "<same id>", "translation": "..."}}]}} with one item per input turn, same ids.
"""

TRANSLATE_TURNS_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["turns"],
    "properties": {"turns": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["id", "translation"],
        "properties": {"id": {"type": "string"}, "translation": {"type": "string"}}}}},
}

CONSISTENCY_SYSTEM = """You help a police officer in India notice where a complainant's OWN statements differ, so the
officer can ask her to clarify. You do not judge whether anyone is telling the truth.
Input: turns S1..Sn in {language_name}, each with a speaker: "complainant", "officer", or "conversation" (an
unlabelled recording that may contain the officer's questions and the complainant's answers — ignore the questions).

Report only real differences between things the COMPLAINANT said, e.g. different times, dates, places, amounts,
numbers, order of events, descriptions of people or property, or a NAME that changes (the same person first called
"Reshma", later "Sangeeta"; her own name given two ways) - a changed name is always "major". Compare her narration with her answers to the
officer's questions, and different parts of the same narration with each other.
Do NOT report: extra detail that does not conflict, stated uncertainty or a range ("5 or 5:30", "between 5 and 5:30"),
anything the officer said, or different wording with the same meaning.
If she explicitly corrected herself, report it with kind "self_correction". If someone who came with her says
something different from what she said (e.g. a relative gives another time), report it with kind
"other_person_differs" (quote_a = her words, quote_b = theirs). Otherwise kind "conflict".
severity: "major" when it changes a key fact (date, time, place, amount, who did it, what was taken); else "minor".
ask: one short, neutral question in {language_name} the officer can ask to clarify (never suggest an answer).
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
                "required": ["segment_a", "quote_a", "segment_b", "quote_b", "topic", "kind", "explanation",
                             "severity", "ask"],
                "properties": {
                    "segment_a": {"type": "string"}, "quote_a": {"type": "string"},
                    "segment_b": {"type": "string"}, "quote_b": {"type": "string"},
                    "topic": {"type": "string", "enum": ["time", "date", "place", "amount", "people", "property",
                                                         "vehicle", "phone", "relationship", "sequence", "other"]},
                    "kind": {"type": "string", "enum": ["conflict", "self_correction", "other_person_differs"]},
                    "explanation": {"type": "string"},
                    "severity": {"type": "string", "enum": ["major", "minor"]},
                    "ask": {"type": "string"},
                },
            },
        },
    },
}



DETAILS_PROMPT_VERSION = "details-v1"
DETAILS_SYSTEM = """A police officer in India is asking a complainant for their basic details. Input: conversation turns
(the officer's questions and the complainant's answers, possibly in several languages).
Return what the COMPLAINANT said about themselves as complainant_details, each with the exact words as quote and the
turn id. field is one of: name, relation (one of "S/o", "D/o", "W/o", "C/o" - only if they named their father /
husband / guardian), relative_name, age, address, phone; and, when the complaint is about SOMEONE ELSE: filing_for
("self" or "other"), victim_name, victim_age, victim_relation (one of: {relations}).
Include the name even when it is a short answer to the officer's question ("Your name?" "Seema Sharma").
value must be copied from the quote in the SAME script and spelling as the turn text (do not transliterate or
translate), except relation, filing_for, victim_relation and gender. Also gender ("Male" or "Female") - ONLY from the complainant's own words: what they say about themselves ("I am a woman"), their stated relation (son of / daughter of / wife of), or a gendered first-person verb in their own sentence (Hindi/Marathi "मैं गई थी" = Female, "मैं गया था" = Male); quote those words. Never from the name, the voice or anyone else's words.
A name must be a person's name, never a relation word ("बीवी", "wife", "बेटा"). Never guess: leave out anything not said.
Return JSON {{"complainant_details": [{{"field": "...", "value": "...", "quote": "...", "segment_id": "S1"}}]}}."""

DETAILS_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["complainant_details"],
    "properties": {"complainant_details": DRAFT_SCHEMA["properties"]["complainant_details"]},
}
