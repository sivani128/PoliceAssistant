"""Stop coughs, clicks and background noise from becoming words.

Whisper, given a cough or a noise, often "hears" a polite phrase it saw at the end of many videos while it was
trained: "धन्यवाद", "Thank you", "Thanks for watching", "Subscribe". Two checks, applied to every recording:

1. Segments Whisper itself rates as probably not speech (high no_speech_prob with low confidence), or as
   repetitive garbage (high compression ratio), are dropped — the rule OpenAI's own Whisper uses.
2. If what is left is ONLY one of these typical phrases (in any supported language), the recording is treated as
   having no speech. A complainant's real "thank you" carries no fact, so nothing of value is lost.
"""
from __future__ import annotations

import re
import unicodedata

NO_SPEECH_PROB = 0.6
LOW_LOGPROB = -1.0
MAX_COMPRESSION = 2.4

PHRASES = {
    # thanks
    "धन्यवाद", "आपका धन्यवाद", "बहुत बहुत धन्यवाद", "शुक्रिया", "बहुत शुक्रिया", "थैंक यू", "धन्यवाद जी",
    "thank you", "thank you very much", "thanks", "thanks for watching", "thank you for watching",
    "ধন্যবাদ", "நன்றி", "ధన్యవాదాలు", "ధన్యవాదం", "ಧನ್ಯವಾದಗಳು", "ಧನ್ಯವಾದ", "നന്ദി", "આભાર", "ਧੰਨਵਾਦ", "ଧନ୍ୟବାଦ",
    "شکریہ",
    # video endings
    "subscribe", "please subscribe", "like and subscribe", "सब्सक्राइब करें", "चैनल को सब्सक्राइब करें",
    "subtitles by the amara.org community", "you", "bye", "bye bye", "ok", "okay",
}

_BRACKETS = re.compile(r"[\[(（【♪].*?[\])）】♪]")         # [Music], (coughs), ♪ ... ♪


def _norm(text: str) -> str:
    t = _BRACKETS.sub(" ", text or "").casefold()
    t = "".join(ch for ch in t if not unicodedata.category(ch).startswith("P") and ch not in "♪…")
    return " ".join(t.split())


def _get(seg, key):
    return seg.get(key) if isinstance(seg, dict) else getattr(seg, key, None)


def keep_segment(seg) -> bool:
    nsp, lp, cr = _get(seg, "no_speech_prob"), _get(seg, "avg_logprob"), _get(seg, "compression_ratio")
    if nsp is not None and lp is not None and nsp > NO_SPEECH_PROB and lp < LOW_LOGPROB:
        return False
    if cr is not None and cr > MAX_COMPRESSION:
        return False
    return True


def clean(text: str, segments) -> tuple[str, bool]:
    """(text to keep, was anything dropped?). Empty text means: no speech in this recording."""
    dropped = False
    if segments:
        kept = [s for s in segments if keep_segment(s)]
        if len(kept) != len(segments):
            dropped = True
            text = " ".join((_get(s, "text") or "").strip() for s in kept).strip()
    if _norm(text) in PHRASES or not _norm(text):
        return "", dropped or bool((text or "").strip())
    return (text or "").strip(), dropped
