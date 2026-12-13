"""Turn what the complainant said about WHEN ("कल", "2 दिन पहले", "last Monday", "10 तारीख") into a calendar date.

Deterministic code, not AI: the same words and the same recording date always give the same date. The words stay
in the statement exactly as said; the calculated date is added next to them and flagged for the officer to confirm
with the complainant. The reference date is the day those words were recorded (India time).

`resolve()` reads the words with built-in rules for every supported language. When the rules do not recognise
them, the AI's structured reading ("when" in the draft) is used, but only if its quote is really in the transcript.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
WEEKDAYS_EN = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

# Letters of the Indian scripts count as part of a word, so "कल" does not match inside "कला" or "कलकत्ता".
_W = r"\wऀ-෿"
_L = rf"(?<![{_W}])"
_R = rf"(?![{_W}])"

DAY_BEFORE_YESTERDAY = ["day before yesterday", "परसों", "परसो", "parson", "parso", "परवा", "પરમ દિવસે", "પરમદિવસે",
                        "পরশু", "நேற்று முன்தினம்", "முந்தாநாள்", "మొన్న", "ಮೊನ್ನೆ", "മിനിഞ്ഞാന്ന്", "ਪਰਸੋਂ"]
YESTERDAY = ["yesterday", "कल", "kal", "काल", "ગઈકાલે", "ગઈ કાલે", "ગઇકાલે", "গতকাল", "কাল", "நேற்று", "నిన్న",
             "ನಿನ್ನೆ", "ഇന്നലെ", "ਕੱਲ੍ਹ", "ਕੱਲ", "ଗତକାଲି"]
TODAY = ["today", "tonight", "this morning", "this evening", "आज", "aaj", "આજે", "আজ", "இன்று", "ఈరోజు", "ఈ రోజు",
         "ಇಂದು", "ഇന്ന്", "ਅੱਜ", "ଆଜି"]

_NUM_WORDS = {
    "one": 1, "a": 1, "an": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10,
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "छह": 6, "छः": 6, "सात": 7, "आठ": 8, "नौ": 9, "दस": 10,
    "दोन": 2, "पाच": 5, "सहा": 6, "नऊ": 9, "बे": 2, "ત્રણ": 3, "ચાર": 4, "પાંચ": 5, "બે": 2, "એક": 1,
}
_NUM = _L + r"(\d{1,3}|" + "|".join(sorted((re.escape(w) for w in _NUM_WORDS), key=len, reverse=True)) + r")"

DAYS_AGO = [
    rf"{_NUM}\s+days?\s+ago", rf"{_NUM}\s+(?:दिन|रोज़|रोज)\s+(?:पहले|पूर्व)", rf"{_NUM}\s+दिवसां?\s*पूर्वी",
    rf"{_NUM}\s+દિવસ\s+પહેલા[ંં]?", rf"{_NUM}\s+দিন\s+আগে", rf"{_NUM}\s+நாட்களுக்கு\s+முன்", rf"{_NUM}\s+రోజుల\s+క్రితం",
    rf"{_NUM}\s+ದಿನಗಳ\s+ಹಿಂದೆ", rf"{_NUM}\s+ദിവസം\s+മുമ്പ്", rf"{_NUM}\s+ਦਿਨ\s+ਪਹਿਲਾਂ", rf"{_NUM}\s+ଦିନ\s+ତଳେ",
    rf"{_NUM}\s+din\s+pehle",
]
WEEKS_AGO = [rf"{_NUM}\s+weeks?\s+ago", rf"{_NUM}\s+(?:हफ़्ते|हफ्ते|सप्ताह)\s+पहले", rf"{_NUM}\s+आठवड्यांपूर्वी"]
LAST_WEEK = ["last week", "पिछले हफ़्ते", "पिछले हफ्ते", "पिछले सप्ताह", "गेल्या आठवड्यात"]

WEEKDAY_WORDS = {
    0: ["monday", "सोमवार", "somvar", "સોમવાર", "সোমবার", "திங்கள்", "సోమవారం", "ಸೋಮವಾರ", "തിങ്കൾ", "ਸੋਮਵਾਰ", "ସୋମବାର"],
    1: ["tuesday", "मंगलवार", "मंगळवार", "mangalvar", "મંગળવાર", "মঙ্গলবার", "செவ்வாய்", "మంగళవారం", "ಮಂಗಳವಾರ",
        "ചൊവ്വ", "ਮੰਗਲਵਾਰ", "ମଙ୍ଗଳବାର"],
    2: ["wednesday", "बुधवार", "budhvar", "બુધવાર", "বুধবার", "புதன்", "బుధవారం", "ಬುಧವಾರ", "ബുധൻ", "ਬੁੱਧਵਾਰ", "ବୁଧବାର"],
    3: ["thursday", "गुरुवार", "बृहस्पतिवार", "guruvar", "ગુરુવાર", "বৃহস্পতিবার", "வியாழன்", "గురువారం", "ಗುರುವಾರ",
        "വ്യാഴം", "ਵੀਰਵਾਰ", "ଗୁରୁବାର"],
    4: ["friday", "शुक्रवार", "shukravar", "શુક્રવાર", "শুক্রবার", "வெள்ளி", "శుక్రవారం", "ಶುಕ್ರವಾರ", "വെള്ളി", "ਸ਼ੁੱਕਰਵਾਰ",
        "ଶୁକ୍ରବାର"],
    5: ["saturday", "शनिवार", "shanivar", "શનિવાર", "শনিবার", "சனி", "శనివారం", "ಶನಿವಾರ", "ശനി", "ਸ਼ਨੀਵਾਰ", "ଶନିବାର"],
    6: ["sunday", "रविवार", "इतवार", "ravivar", "રવિવાર", "রবিবার", "ஞாயிறு", "ఆదివారం", "ಭಾನುವಾರ", "ഞായർ", "ਐਤਵਾਰ",
        "ରବିବାର"],
}
MONTHS = {
    1: ["january", "jan", "जनवरी", "जानेवारी"], 2: ["february", "feb", "फरवरी", "फ़रवरी", "फेब्रुवारी"],
    3: ["march", "mar", "मार्च"], 4: ["april", "apr", "अप्रैल", "एप्रिल"], 5: ["may", "मई", "मे"],
    6: ["june", "jun", "जून"], 7: ["july", "jul", "जुलाई", "जुलै"], 8: ["august", "aug", "अगस्त", "ऑगस्ट"],
    9: ["september", "sep", "sept", "सितंबर", "सितम्बर", "सप्टेंबर"], 10: ["october", "oct", "अक्टूबर", "ऑक्टोबर"],
    11: ["november", "nov", "नवंबर", "नवम्बर", "नोव्हेंबर"], 12: ["december", "dec", "दिसंबर", "दिसम्बर", "डिसेंबर"],
}
DATE_OF_MONTH = [r"(\d{1,2})\s*(?:तारीख|तारीख़|tarikh|tareekh|तारखेला|तारखेस|તારીખે|তারিখ)", r"(\d{1,2})(?:st|nd|rd|th)"]
NUMERIC_DATE = r"(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{2,4})"


def _ascii(s: str) -> str:
    """Indian-script digits to ASCII, one character for one (so match positions stay valid)."""
    return "".join(str(unicodedata.digit(ch)) if unicodedata.digit(ch, None) is not None else ch for ch in s)


def _number(tok: str) -> int | None:
    tok = _ascii(tok.strip()).casefold()
    if tok.isdigit():
        return int(tok)
    return _NUM_WORDS.get(tok)


def _find_word(words: list[str], text: str) -> str | None:
    """The first of `words` found in `text` as a whole word; returns the matched text as written."""
    best = None
    for w in words:
        m = re.search(_L + re.escape(w) + _R, text, re.IGNORECASE)
        if m and (best is None or m.start() < best.start()):
            best = m
    return best.group(0) if best else None


def _last_weekday(ref: date, wd: int) -> date:
    delta = (ref.weekday() - wd) % 7
    return ref - timedelta(days=delta or 7)        # "on Monday" said on a Monday = the previous Monday


def _day_of_month(ref: date, day: int, month: int | None = None, year: int | None = None) -> date | None:
    try:
        if year:
            return date(year, month or ref.month, day)
        if month:
            d = date(ref.year, month, day)
            return d if d <= ref else date(ref.year - 1, month, day)
        d = date(ref.year, ref.month, day)
        if d <= ref:
            return d
        prev = (ref.replace(day=1) - timedelta(days=1))
        return date(prev.year, prev.month, day)
    except ValueError:
        return None


def parse_relative(text: str, ref: date) -> tuple[date, str, bool] | None:
    """(date, the words matched, approximate?) or None. Past tense is assumed: it is a complaint about an event."""
    t = text or ""
    tl = _ascii(t)
    m = re.search(NUMERIC_DATE, tl)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        y = y + 2000 if y < 100 else y
        try:
            return date(y, mo, d), t[m.start():m.end()], False
        except ValueError:
            pass
    for pats, unit in ((DAYS_AGO, 1), (WEEKS_AGO, 7)):
        for p in pats:
            m = re.search(p, tl, re.IGNORECASE)
            if m:
                n = _number(m.group(1))
                if n is not None and 0 < n <= 366:
                    return ref - timedelta(days=n * unit), t[m.start():m.end()], unit == 7
    w = _find_word(DAY_BEFORE_YESTERDAY, t)
    if w:
        return ref - timedelta(days=2), w, False
    w = _find_word(YESTERDAY, t)
    if w:
        return ref - timedelta(days=1), w, False
    w = _find_word(TODAY, t)
    if w:
        return ref, w, False
    w = _find_word(LAST_WEEK, t)
    if w:
        return ref - timedelta(days=7), w, True
    for wd, words in WEEKDAY_WORDS.items():
        w = _find_word(words, t)
        if w:
            return _last_weekday(ref, wd), w, False
    for p in DATE_OF_MONTH:
        m = re.search(p, tl, re.IGNORECASE)
        if m:
            day = int(m.group(1))
            month = None
            for mo, names in MONTHS.items():
                if _find_word(names, t):
                    month = mo
                    break
            d = _day_of_month(ref, day, month)
            if d:
                return d, t[m.start():m.end()], False
    for mo, names in MONTHS.items():
        w = _find_word([n for n in names if len(n) > 3], t)
        if w:
            m = re.search(r"(\d{1,2})\s*" + re.escape(_ascii(w)), tl, re.IGNORECASE) or \
                re.search(re.escape(_ascii(w)) + r"\s*(\d{1,2})", tl, re.IGNORECASE)
            if m:
                d = _day_of_month(ref, int(m.group(1)), mo)
                if d:
                    return d, t[m.start():m.end()], False
    return None


def from_ai(when: dict | None, ref: date) -> tuple[date, bool] | None:
    """The AI's structured reading of the words, used only when the rules above did not recognise them."""
    if not isinstance(when, dict):
        return None
    rel = when.get("relative")
    n = when.get("n") if isinstance(when.get("n"), int) else 0
    try:
        if rel == "today":
            return ref, False
        if rel == "yesterday":
            return ref - timedelta(days=1), False
        if rel == "day_before_yesterday":
            return ref - timedelta(days=2), False
        if rel == "days_ago" and 0 < n <= 366:
            return ref - timedelta(days=n), False
        if rel == "weeks_ago" and 0 < n <= 52:
            return ref - timedelta(days=7 * n), True
        if rel == "last_weekday" and when.get("weekday") in WEEKDAYS_EN:
            return _last_weekday(ref, WEEKDAYS_EN.index(when["weekday"])), False
        if rel == "date_of_month":
            day, month, year = int(when.get("day") or 0), int(when.get("month") or 0), int(when.get("year") or 0)
            if 1 <= day <= 31:
                d = _day_of_month(ref, day, month or None, year or None)
                return (d, False) if d else None
    except (TypeError, ValueError):
        return None
    return None


def ref_date(said_at: str | datetime | None) -> date:
    """The India-time calendar day on which the words were recorded (today if unknown)."""
    if isinstance(said_at, str) and said_at:
        try:
            said_at = datetime.fromisoformat(said_at)
        except ValueError:
            said_at = None
    if isinstance(said_at, datetime):
        if said_at.tzinfo is None:
            said_at = said_at.replace(tzinfo=ZoneInfo("UTC"))
        return said_at.astimezone(IST).date()
    return datetime.now(IST).date()


def fmt(d: date) -> str:
    return d.strftime("%d-%m-%Y")


def resolve(quote: str, said_at, ai_when: dict | None = None) -> dict | None:
    """Calculated incident date for the words in `quote`, or None when nothing date-like was said."""
    ref = ref_date(said_at)
    r = parse_relative(quote, ref)
    if r:
        d, words, approx = r
        source = "rule"
    else:
        a = from_ai(ai_when, ref)
        if not a:
            return None
        (d, approx), words, source = a, quote, "ai"
    if d > ref or (ref - d).days > 3660:
        return None                                   # a future or implausible date is never written in
    return {"quote": quote, "words": words, "date": d.isoformat(), "display": fmt(d), "weekday": WEEKDAYS_EN[d.weekday()],
            "recorded_on": fmt(ref), "approximate": approx, "source": source,
            "basis": f"“{words}” said on {fmt(ref)} ({WEEKDAYS_EN[ref.weekday()]})"}


def insert_into_text(text: str, info: dict) -> str | None:
    """Add the calculated date in brackets right after the words in a statement paragraph, once.

    Returns the new text, or None when the words are not in the paragraph or the date is already there."""
    if not info or info["display"] in text:
        return None
    words = info.get("words") or ""
    m = re.search(_L + re.escape(words) + _R, text, re.IGNORECASE) if words else None
    if not m:
        return None
    tag = f" ({'~' if info.get('approximate') else ''}{info['display']})"
    return text[:m.end()] + tag + text[m.end():]
