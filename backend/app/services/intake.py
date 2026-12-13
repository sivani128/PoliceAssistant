"""Voice help on the New Complaint page, for complainants who cannot read the dropdowns.

* Language: the complainant says anything in their own language (or anyone says a language's name, e.g.
  "Punjabi" / "पंजाबी"); we return the language to select.
* Type of matter: the complainant says in a sentence what happened; we suggest one of the station's reference
  labels. It is only a suggestion for the officer's own reference, never a legal classification.

Pure functions here; the API endpoint does the transcription. Audio is never stored.
"""
from __future__ import annotations

import json
import re

SUPPORTED = ("hi", "bn", "mr", "ta", "te", "kn", "ml", "pa", "gu", "or", "en")

# Names people say for each language: English, the language's own name, and the Hindi name.
LANGUAGE_NAMES = {
    "hi": ["hindi", "हिंदी", "हिन्दी"],
    "bn": ["bengali", "bangla", "বাংলা", "बंगाली", "बांग्ला"],
    "mr": ["marathi", "मराठी"],
    "ta": ["tamil", "தமிழ்", "तमिल"],
    "te": ["telugu", "తెలుగు", "तेलुगु", "तेलगु"],
    "kn": ["kannada", "ಕನ್ನಡ", "कन्नड़", "कन्नड"],
    "ml": ["malayalam", "മലയാളം", "मलयालम"],
    "pa": ["punjabi", "panjabi", "ਪੰਜਾਬੀ", "पंजाबी"],
    "gu": ["gujarati", "ગુજરાતી", "गुजराती"],
    "or": ["odia", "oriya", "ଓଡ଼ିଆ", "ଓଡିଆ", "उड़िया", "ओड़िया", "ओडिया"],
    "en": ["english", "अंग्रेजी", "अंग्रेज़ी", "इंग्लिश"],
}
# Whisper sometimes labels spoken Hindi as Urdu (the spoken languages are very close).
DETECTED_ALIASES = {"ur": "hi"}

_SCRIPTS = [("hi", 0x0900, 0x097F), ("bn", 0x0980, 0x09FF), ("pa", 0x0A00, 0x0A7F), ("gu", 0x0A80, 0x0AFF),
            ("or", 0x0B00, 0x0B7F), ("ta", 0x0B80, 0x0BFF), ("te", 0x0C00, 0x0C7F), ("kn", 0x0C80, 0x0CFF),
            ("ml", 0x0D00, 0x0D7F)]
_SCRIPT_OF = {"hi": "deva", "mr": "deva", "bn": "beng", "pa": "guru", "gu": "gujr", "or": "orya", "ta": "taml",
              "te": "telu", "kn": "knda", "ml": "mlym", "en": "latn"}
_SCRIPT_NAME = {"hi": "deva", "bn": "beng", "pa": "guru", "gu": "gujr", "or": "orya", "ta": "taml", "te": "telu",
                "kn": "knda", "ml": "mlym"}

NAMED_MAX_WORDS = 5  # a language name counts only in a short answer ("Punjabi", "मुझे पंजाबी आती है")


def named_language(text: str) -> str | None:
    """The language whose name was said, in a short answer; the earliest one if several."""
    t = (text or "").casefold()
    if not t or len(t.split()) > NAMED_MAX_WORDS:
        return None
    best = None
    for code, names in LANGUAGE_NAMES.items():
        for n in names:
            m = re.search(r"(?<!\w)" + re.escape(n.casefold()) + r"(?!\w)", t)
            if m and (best is None or m.start() < best[0]):
                best = (m.start(), code)
    return best[1] if best else None


def script_language(text: str) -> str | None:
    """Language suggested by the main script of the text (Devanagari -> Hindi, Latin -> English)."""
    counts: dict[str, int] = {}
    for ch in text or "":
        cp = ord(ch)
        code = "en" if ("a" <= ch.lower() <= "z") else next((c for c, lo, hi in _SCRIPTS if lo <= cp <= hi), None)
        if code:
            counts[code] = counts.get(code, 0) + 1
    return max(counts, key=counts.get) if counts else None


# Very common words that tell languages apart when Whisper's own guess is unreliable: Marathi vs Hindi (both written
# in Devanagari), and every language when Whisper writes the words in English letters ("mera naam ...").
MARATHI_WORDS = {"आहे", "आहेत", "माझं", "माझा", "माझी", "माझे", "नाही", "काय", "होतं", "होती", "होता", "आणि", "मला", "तुम्ही",
                 "आम्ही", "झाली", "झाला", "गेली", "गेला", "साहेब", "आमच्या", "माझ्या", "काल"}
HINDI_WORDS = {"है", "हैं", "मेरा", "मेरी", "मेरे", "नहीं", "और", "था", "थी", "थे", "हूँ", "हूं", "गया", "गई", "मैं", "हम",
               "क्या", "आप", "को", "से", "में"}
ROMAN_WORDS = {
    "hi": {"mera", "meri", "mere", "naam", "hai", "hain", "nahi", "aur", "tha", "thi", "kal", "gaya", "gayi", "main",
           "hum", "aap", "kya", "ko", "se", "mein", "saab", "sahab"},
    "mr": {"majha", "majhi", "maza", "mazi", "maaza", "aahe", "ahe", "nahi", "kay", "hota", "hoti", "aani", "mala",
           "tumhi", "amhi", "zali", "zala", "saheb", "naav", "nav"},
    "pa": {"tusi", "tussi", "sanu", "assi", "kiwe", "kithe", "ji", "hega", "nu", "vich", "da", "di", "de", "naal", "kal"},
    "gu": {"maru", "mari", "maro", "che", "chhe", "nathi", "ane", "hatu", "hati", "kale", "saheb", "tame", "ame"},
    "bn": {"amar", "ami", "achhe", "ache", "nei", "kal", "ar", "ki", "apni", "tumi", "naam", "bolchi"},
    "ta": {"en", "enn", "peyar", "irukku", "illa", "naan", "neenga", "enna", "aiyya", "nethu"},
    "te": {"naa", "peru", "undi", "ledu", "nenu", "meeru", "emi", "ninna", "garu"},
    "kn": {"nanna", "hesaru", "ide", "illa", "naanu", "neevu", "enu", "ninne", "saar"},
    "ml": {"ente", "peru", "aanu", "illa", "njan", "ningal", "enthu", "innale", "saare"},
}


def word_language(text: str) -> str | None:
    """A language suggested by common words in the text, or None when the words do not clearly point to one."""
    words = [w.strip(".,!?।:;\"'()").casefold() for w in (text or "").split()]
    if not words:
        return None
    mr, hi = sum(w in MARATHI_WORDS for w in words), sum(w in HINDI_WORDS for w in words)
    if mr >= 2 and mr > hi:
        return "mr"
    if hi >= 2 and hi > mr:
        return "hi"
    scores = {lang: sum(w in vocab for w in words) for lang, vocab in ROMAN_WORDS.items()}
    best = max(scores, key=scores.get)
    second = sorted(scores.values())[-2]
    if scores[best] >= 2 and scores[best] > second:
        return best
    return None


def pick_language(detected: str | None, text: str) -> tuple[str | None, str]:
    """(language, how): how is "named", "words", "detected" or "script"; language None when we cannot tell.

    Order: a language's name said in a short answer; a distinct script (Gurmukhi, Tamil, ...) in what was written;
    common words (Marathi vs Hindi, or romanised words); then Whisper's own guess."""
    named = named_language(text)
    if named:
        return named, "named"
    d = DETECTED_ALIASES.get(detected or "", detected)
    by_script = script_language(text)
    if by_script and by_script not in ("en", "hi"):          # a script only one supported language uses
        return by_script, "script"
    by_words = word_language(text)
    if by_words and (by_words != d):
        if by_script == "hi" and by_words in ("hi", "mr"):
            return by_words, "words"
        if by_script in (None, "en"):
            return by_words, "words"
    if d in SUPPORTED:
        # trust detection unless the words came back in a clearly different script
        if not by_script or by_script == "en" or _SCRIPT_OF.get(d) == _SCRIPT_OF.get(by_script):
            return d, "detected"
    if by_script in SUPPORTED and by_script != "en":
        return by_script, "script"
    return (d, "detected") if d in SUPPORTED else (None, "unknown")


# ---------------------------------------------------------------- type of matter
CATEGORIES = {
    "vehicle_theft": "Vehicle theft (bike, scooter, car, auto, cycle stolen)",
    "theft_other": "Theft of other property (phone, money, jewellery, bag, house break-in)",
    "cyber_fraud": "Cyber / online fraud (UPI, OTP, bank call, online shopping, social media)",
    "missing_person": "Missing person (someone has not come home / cannot be found)",
    "lost_article": "Lost article or document (lost, not stolen: phone, Aadhaar, licence, wallet)",
    "hurt": "Physical hurt or quarrel (beaten, attacked, fight, threatened)",
    "other": "Anything else",
}

MATTER_SYSTEM = """A police officer in India is opening a complaint. The complainant said, in their own words and
language, what happened. Choose the ONE reference label that best matches what they said, so the officer can file it.
This is only a label for the officer's own reference: it is NOT a legal classification and NOT a decision about any
offence. Use "other" when it does not clearly fit. Do not guess details that were not said.

Labels:
{labels}

Return JSON: {{"category": one of the label keys, "clear": true if what was said clearly fits that label}}."""

MATTER_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["category", "clear"],
    "properties": {"category": {"type": "string", "enum": list(CATEGORIES)}, "clear": {"type": "boolean"}},
}

# Used when the AI is busy: a few common words in Indian languages and English.
_KEYWORDS = [
    ("cyber_fraud", ["otp", "upi", "fraud", "online", "dhokha", "thagi", "fasavnuk", "paytm", "phonepe", "gpay", "link", "ठगी", "धोखा", "फ्रॉड",
                     "ऑनलाइन", "फसवणूक", "છેતરપિંડી", "মোসা", "மோசடி", "మోసం", "ವಂಚನೆ", "തട്ടിപ്പ്", "ਠੱਗੀ"]),
    ("missing_person", ["missing", "lapata", "laapata", "gayab", "bepatta", "लापता", "गुम", "बेपत्ता", "गायब", "ગુમ", "নিখোঁজ", "காணவில்லை", "కనిపించడం",
                        "ಕಾಣೆ", "കാണാതായ", "ਲਾਪਤਾ", "ନିଖୋଜ"]),
    ("vehicle_theft", ["bike", "scooter", "scooty", "car", "cycle", "motorcycle", "gaadi", "gadi", "गाड़ी", "गाडी", "बाइक",
                       "स्कूटर", "मोटरसाइकिल", "ગાડી", "বাইক", "வண்டி", "బైక్", "ಬೈಕ್", "ബൈക്ക്", "ਗੱਡੀ"]),
    ("lost_article", ["lost", "kho gaya", "kho gayi", "harvala", "खो", "गुम हो", "हरवल", "ખોવાઈ", "হারিয়ে", "தொலைந்த", "పోయింది", "ಕಳೆದು",
                      "നഷ്ടപ്പെട്ട", "ਗੁਆਚ", "ହଜି"]),
    ("theft_other", ["stolen", "theft", "chori", "choree", "chor", "चोरी", "चोर", "चुरा", "ચોરી", "চুরি", "திருட்டு", "దొంగ", "ಕಳ್ಳತನ", "മോഷണം",
                     "ਚੋਰੀ", "ଚୋରି"]),
    ("hurt", ["beat", "hit", "fight", "attack", "maara", "marpeet", "maarpeet", "jhagda", "मारा", "मारपीट", "पीटा", "झगड़ा", "मारहाण", "માર", "মার",
              "அடித்த", "కొట్ట", "ಹೊಡೆ", "അടിച്ചു", "ਕੁੱਟ"]),
]


def keyword_category(text: str) -> str | None:
    t = (text or "").casefold()
    if not t:
        return None
    vehicle = any(k in t for k in _KEYWORDS[2][1])
    for cat, words in _KEYWORDS:
        if any(k.casefold() in t for k in words):
            if cat == "theft_other" and vehicle:
                return "vehicle_theft"
            return cat
    return None


def ai_category(provider, text: str) -> tuple[str, bool, dict]:
    labels = "\n".join(f"- {k}: {v}" for k, v in CATEGORIES.items())
    r = provider.complete_json(system=MATTER_SYSTEM.format(labels=labels),
                               user=json.dumps({"complainant_said": text}, ensure_ascii=False),
                               schema=MATTER_SCHEMA, schema_name="matter_label", task="matter")
    cat = str(r.data.get("category", ""))
    if cat not in CATEGORIES:
        cat = "other"
    return cat, bool(r.data.get("clear")), {"provider": r.provider, "model": r.model}


# Words to expect when the complainant says what happened, per language. Passed to the speech model as a hint so
# short answers ("चोरी") are written correctly instead of being guessed as another language.
MATTER_HINTS = {
    "hi": "चोरी, बाइक चोरी, गाड़ी, मोबाइल, पैसे, ऑनलाइन धोखाधड़ी, OTP, लापता, गुम, खो गया, मारपीट, झगड़ा",
    "mr": "चोरी, गाडी चोरी, मोबाईल, पैसे, ऑनलाइन फसवणूक, OTP, बेपत्ता, हरवले, मारहाण, भांडण",
    "gu": "ચોરી, ગાડી, મોબાઇલ, પૈસા, ઓનલાઇન છેતરપિંડી, OTP, ગુમ, ખોવાઈ ગયું, મારામારી",
    "bn": "চুরি, বাইক, মোবাইল, টাকা, অনলাইন প্রতারণা, OTP, নিখোঁজ, হারিয়ে গেছে, মারধর",
    "pa": "ਚੋਰੀ, ਗੱਡੀ, ਮੋਬਾਈਲ, ਪੈਸੇ, ਠੱਗੀ, OTP, ਲਾਪਤਾ, ਗੁਆਚ ਗਿਆ, ਕੁੱਟਮਾਰ",
    "ta": "திருட்டு, வண்டி, மொபைல், பணம், மோசடி, OTP, காணவில்லை, தொலைந்தது, அடிதடி",
    "te": "దొంగతనం, బైక్, మొబైల్, డబ్బు, మోసం, OTP, కనిపించడం లేదు, పోయింది, కొట్టారు",
    "kn": "ಕಳ್ಳತನ, ಬೈಕ್, ಮೊಬೈಲ್, ಹಣ, ವಂಚನೆ, OTP, ಕಾಣೆಯಾಗಿದ್ದಾರೆ, ಕಳೆದುಹೋಯಿತು, ಹೊಡೆದಾಟ",
    "ml": "മോഷണം, ബൈക്ക്, മൊബൈൽ, പണം, തട്ടിപ്പ്, OTP, കാണാതായി, നഷ്ടപ്പെട്ടു, അടി",
    "or": "ଚୋରି, ଗାଡ଼ି, ମୋବାଇଲ, ଟଙ୍କା, ଠକେଇ, OTP, ନିଖୋଜ, ହଜିଗଲା, ମାଡ଼",
    "en": "theft, stolen, bike, phone, money, online fraud, OTP, missing, lost, beaten, fight",
}


def refine_detected(detected: str | None, text: str) -> str | None:
    """Whisper's language guess for a recorded turn, corrected by the script and common words of what it wrote.
    (No "language name" rule here: in a conversation, saying "Punjabi" does not mean speaking Punjabi.)"""
    d = DETECTED_ALIASES.get(detected or "", detected)
    by_script = script_language(text)
    if by_script and by_script not in ("en", "hi") and by_script in SUPPORTED:
        return by_script
    by_words = word_language(text)
    if by_words and by_words != d and (by_script in (None, "en") or (by_script == "hi" and by_words in ("hi", "mr"))):
        return by_words
    return d
