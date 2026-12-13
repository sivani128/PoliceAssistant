"""Fact Guard — deterministic checks applied to every AI output.

The LLM is treated as an untrusted typist. This module never rewrites text; it
only attaches flags. Blocking flags must be fixed or explicitly acknowledged by
the officer before the complaint can move to read-back.

Pure Python, no framework imports, so it can be unit-tested in isolation.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass, field
from typing import Iterable

from app.services.lexicon import HEDGES, LEGAL_TERMS, QUESTION_STARTERS, UNKNOWN_KEYS

BLOCKING = "blocking"
WARNING = "warning"
INFO = "info"

PLACEHOLDER_RE = re.compile(r"\[\[UNKNOWN:([A-Z_]+)\]\]")
# \d in Python 3 matches all Unicode decimal digits (Devanagari, Bengali, Tamil ...).
NUMBER_RE = re.compile(r"\d(?:[\d,]*\d)?(?:\.\d+)?")
# Indian registration plates: MH12AB1234, DL 3C AB 1234, KA-01-HH-1234, 22BH1234AA
VEHICLE_RE = re.compile(
    r"\b(?:[A-Z]{2}[\s-]?\d{1,2}[\s-]?[A-Z]{0,3}[\s-]?\d{4}|\d{2}[\s-]?BH[\s-]?\d{4}[\s-]?[A-Z]{1,2})\b",
    re.IGNORECASE,
)
LATIN_WORD_RE = re.compile(r"\b[A-Z][a-z]{2,}\b")
SENTENCE_START_RE = re.compile(r"(?:^|[.!?।॥]\s+)([A-Z][a-z]+)")
COMMON_CAPITALISED = {"The", "This", "That", "There", "Then", "When", "After", "Before", "Around",
                      "Maybe", "Perhaps", "About", "Approximately", "And", "But", "Monday", "Tuesday",
                      "Wednesday", "Thursday", "Friday", "Saturday", "Sunday", "January", "February",
                      "March", "April", "May", "June", "July", "August", "September", "October",
                      "November", "December", "Police", "Station"}


@dataclass
class Flag:
    code: str
    severity: str
    message: str
    evidence: str | None = None
    acknowledged: bool = False

    def key(self) -> tuple[str, str | None]:
        return (self.code, self.evidence)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class BlockResult:
    flags: list[Flag] = field(default_factory=list)

    @property
    def has_unresolved_blocking(self) -> bool:
        return any(f.severity == BLOCKING and not f.acknowledged for f in self.flags)


# ---------------------------------------------------------------- normalisation
def normalise(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def _ascii_digits(token: str) -> str:
    out = []
    for ch in token:
        if ch.isdigit():
            out.append(str(unicodedata.digit(ch)))
        elif ch == ".":
            out.append(".")
        # commas / Indian grouping separators dropped
    return "".join(out).lstrip("0") or "0"


def extract_numbers(text: str) -> set[str]:
    return {_ascii_digits(m.group(0)) for m in NUMBER_RE.finditer(text)}


def extract_vehicle_numbers(text: str) -> set[str]:
    return {re.sub(r"[\s-]", "", m.group(0)).upper() for m in VEHICLE_RE.finditer(text)}


def _compact(text: str) -> str:
    return re.sub(r"[\s-]", "", text).upper()


def contains_hedge(text: str) -> bool:
    t = normalise(text)
    return any(normalise(h) in t for words in HEDGES.values() for h in words)


def find_legal_terms(text: str) -> set[str]:
    t = normalise(text)
    found = set()
    for term in LEGAL_TERMS:
        nt = normalise(term)
        if nt.isascii():
            if re.search(rf"(?<![a-z]){re.escape(nt)}(?![a-z])", t):
                found.add(term)
        elif nt in t:
            found.add(term)
    return found


_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?।॥؟])\s+|\n+")
_QUOTED_RE = re.compile(r"[\"“”‘’'«»].*?[\"“”‘’'«»]", re.S)
_STARTERS = {normalise(w) for words in QUESTION_STARTERS.values() for w in words}


def find_questions(text: str) -> list[tuple[str, bool]]:
    """Sentences that look like questions: [(sentence, certain)]. certain = ends with '?'.

    Text inside quotation marks is ignored (a complainant may report what someone asked her).
    """
    out = []
    unquoted = _QUOTED_RE.sub(" ", PLACEHOLDER_RE.sub(" ", text))
    for sent in _SENTENCE_SPLIT_RE.split(unquoted):
        sent = sent.strip()
        if not sent:
            continue
        if sent.endswith(("?", "؟")):
            out.append((sent, True))
            continue
        first = normalise(re.split(r"[\s,]+", sent, maxsplit=1)[0]).strip(".,!।")
        if first in _STARTERS and not sent.endswith(("।", ".", "!", "॥")):
            out.append((sent, False))
    return out


def find_placeholders(text: str) -> list[str]:
    return PLACEHOLDER_RE.findall(text)


# ---------------------------------------------------------------- block checks
def check_block(text: str, origin: str, source_texts: Iterable[str],
                app_tags: Iterable[str] | None = None) -> list[Flag]:
    """Check one draft block against the transcript segments it cites.

    origin: "ai" (fully checked, blocking), "officer" / "officer_edited"
    (officer is the source of truth; differences are recorded as info only).
    app_tags: exact text the app itself added, e.g. the calculated incident date " (12-12-2026)". It is checked
    separately (DATE_CALCULATED), so it is left out of the number check here — only that exact text, nothing else.
    """
    sources = [s for s in source_texts if s]
    source_joined = "\n".join(sources)
    is_ai = origin == "ai"
    sev = BLOCKING if is_ai else INFO
    flags: list[Flag] = []

    for key in find_placeholders(text):
        label = UNKNOWN_KEYS.get(key, key.replace("_", " ").title())
        flags.append(Flag("UNKNOWN_PLACEHOLDER", BLOCKING,
                          f"Missing information: {label}. Ask the complainant, or record that it is not known.",
                          key))

    if is_ai and not sources:
        flags.append(Flag("NO_SOURCE", BLOCKING,
                          "This paragraph does not cite any part of the transcript. Verify every statement or remove it."))

    text_wo_placeholders = PLACEHOLDER_RE.sub(" ", text)

    for sent, certain in find_questions(text):
        short = sent if len(sent) <= 80 else sent[:77] + "…"
        flags.append(Flag("QUESTION_IN_STATEMENT", BLOCKING if certain else WARNING,
                          "This looks like a question. The complaint must contain only the complainant's statement — "
                          "remove the question or rewrite it as what she said. (If she is reporting a question someone "
                          "asked her, put it in quotation marks.)", short))

    for tag in app_tags or ():
        text_wo_placeholders = text_wo_placeholders.replace(tag, " ")
    src_numbers = extract_numbers(source_joined)
    for num in sorted(extract_numbers(text_wo_placeholders) - src_numbers):
        flags.append(Flag("UNSUPPORTED_NUMBER", sev,
                          f"The number '{num}' does not appear in the cited transcript." +
                          ("" if is_ai else " (Added by officer.)"), num))

    src_compact = _compact(source_joined)
    for veh in sorted(extract_vehicle_numbers(text_wo_placeholders)):
        if veh not in src_compact:
            flags.append(Flag("UNSUPPORTED_VEHICLE_NO", sev,
                              f"Vehicle number '{veh}' does not appear in the cited transcript.", veh))

    if is_ai:
        for term in sorted(find_legal_terms(text) - find_legal_terms(source_joined)):
            flags.append(Flag("LEGAL_TERM", BLOCKING,
                              f"Legal term '{term}' was not used by the complainant. "
                              "The assistant must not add legal language.", term))

        if sources and contains_hedge(source_joined) and not contains_hedge(text):
            flags.append(Flag("UNCERTAINTY_DROPPED", BLOCKING,
                              "The complainant expressed uncertainty in the cited narration, "
                              "but this paragraph states it as certain."))
        elif sources and contains_hedge(source_joined):
            flags.append(Flag("UNCERTAINTY_KEPT", INFO,
                              "Uncertainty from the narration is preserved in this paragraph."))

        src_norm = normalise(source_joined)
        sentence_starts = set(SENTENCE_START_RE.findall(text))
        for word in sorted(set(LATIN_WORD_RE.findall(text))):
            if word in COMMON_CAPITALISED or word in sentence_starts:
                continue
            if normalise(word) not in src_norm:
                flags.append(Flag("NEW_NAME", WARNING,
                                  f"'{word}' looks like a name or place that is not in the transcript.", word))
    return flags


def merge_acknowledgements(new_flags: list[Flag], previous: Iterable[dict]) -> list[Flag]:
    """Carry officer acknowledgements forward when a block is re-checked."""
    acked = {(p.get("code"), p.get("evidence")) for p in previous if p.get("acknowledged")}
    for f in new_flags:
        if f.key() in acked and f.code != "UNKNOWN_PLACEHOLDER":
            f.acknowledged = True
    return new_flags


def check_draft(blocks: list[dict], segments: dict[str, str],
                app_tags: Iterable[str] | None = None) -> tuple[list[dict], list[dict]]:
    """Run block checks over a whole draft.

    blocks: [{id, text, source_segment_ids, origin, status, flags?}]
    segments: {segment_id: text}
    Returns (blocks_with_flags, draft_level_flags).
    """
    cited: set[str] = set()
    out_blocks = []
    for b in blocks:
        ids = [i for i in b.get("source_segment_ids", []) if i in segments]
        if b.get("status") != "removed":
            cited.update(ids)
        flags = check_block(b.get("text", ""), b.get("origin", "ai"), [segments[i] for i in ids], app_tags)
        flags = merge_acknowledgements(flags, b.get("flags", []))
        out_blocks.append({**b, "source_segment_ids": ids, "flags": [f.to_dict() for f in flags]})

    draft_flags: list[dict] = []
    for sid in segments:
        if sid not in cited:
            draft_flags.append(Flag("UNCITED_SEGMENT", WARNING,
                                    "This part of the narration is not represented in the draft. "
                                    "Check that no fact was dropped.", sid).to_dict())
    return out_blocks, draft_flags


def block_is_ready(block: dict) -> bool:
    if block.get("status") == "removed":
        return True
    if block.get("status") != "approved":
        return False
    if find_placeholders(block.get("text", "")):
        return False
    return not any(f["severity"] == BLOCKING and not f.get("acknowledged") for f in block.get("flags", []))


# ---------------------------------------------------------------- translation
def check_translation(source_text: str, translated: str) -> list[Flag]:
    flags: list[Flag] = []
    for num in sorted(extract_numbers(source_text) - extract_numbers(translated)):
        flags.append(Flag("NUMBER_LOST", BLOCKING,
                          f"The number '{num}' from the original is missing in the translation.", num))
    for num in sorted(extract_numbers(translated) - extract_numbers(source_text)):
        flags.append(Flag("NUMBER_ADDED", BLOCKING,
                          f"The translation contains '{num}', which is not in the original.", num))
    tcompact = _compact(translated)
    for veh in sorted(extract_vehicle_numbers(source_text)):
        if veh not in tcompact:
            flags.append(Flag("VEHICLE_NO_LOST", BLOCKING,
                              f"Vehicle number '{veh}' is missing in the translation.", veh))
    if contains_hedge(source_text) and not contains_hedge(translated):
        flags.append(Flag("UNCERTAINTY_DROPPED", BLOCKING,
                          "The original expresses uncertainty but the translation does not."))
    for term in sorted(find_legal_terms(translated) - find_legal_terms(source_text)):
        flags.append(Flag("LEGAL_TERM", BLOCKING, f"Translation adds legal term '{term}'.", term))
    if find_placeholders(translated):
        flags.append(Flag("UNKNOWN_PLACEHOLDER", BLOCKING, "Translation contains an unresolved placeholder."))
    return flags


# ---------------------------------------------------------------- quote verification
_SPLIT_RE = re.compile(r"[\s\.,;:!?\"'“”‘’()\[\]{}।॥\-–—/]+")


def _quote_tokens(text: str) -> list[str]:
    out = []
    for tok in _SPLIT_RE.split(normalise(text)):
        if not tok:
            continue
        out.append(_ascii_digits(tok) if tok.isdigit() else tok)
    return out


def quote_in(quote: str, text: str, threshold: float = 0.8) -> bool:
    """True if (almost) all words of `quote` occur in `text`.

    Used to verify that an AI-supplied quotation really comes from the transcript. Tolerates
    punctuation, spacing and digit-script differences, and minor wording slips (threshold).
    """
    q = _quote_tokens(quote)
    if not q:
        return False
    words = set(_quote_tokens(text))
    return sum(1 for w in q if w in words) / len(q) >= threshold
