"""Send the finalized complaint to the complainant on WhatsApp.

This version uses WhatsApp's click-to-chat link (https://wa.me/<number>?text=...): it opens WhatsApp on the
officer's computer or phone with the message filled in, and the officer presses Send from the station's own
WhatsApp account. Nothing is sent by the server and no WhatsApp Business account is needed.
"""
from __future__ import annotations

import unicodedata
from datetime import datetime
from urllib.parse import quote
from zoneinfo import ZoneInfo

from app.services.export.model import ExportDoc

IST = ZoneInfo("Asia/Kolkata")
# Above this many characters some WhatsApp apps do not fill the whole message from the link; the officer can use
# "Copy text" and paste instead.
LONG_MESSAGE_CHARS = 3500


def normalize_phone(raw: str | None) -> str | None:
    """Return the number in international form without '+' (e.g. 919876543210), or None if it is not usable.

    Accepts digits in any Indian script, spaces, dashes and brackets. A 10-digit Indian mobile number
    (starting 6-9) gets the 91 country code; a leading 0 is dropped."""
    if not raw:
        return None
    s = raw.strip()
    plus = s.startswith("+") or s.startswith("00")
    digits = "".join(str(unicodedata.digit(ch)) for ch in s if unicodedata.digit(ch, None) is not None)
    if s.startswith("00"):
        digits = digits[2:]
    if not plus:
        if len(digits) == 11 and digits.startswith("0"):
            digits = digits[1:]
        if len(digits) == 10 and digits[0] in "6789":
            return "91" + digits
        if len(digits) == 12 and digits.startswith("91") and digits[2] in "6789":
            return digits
        return None
    return digits if 8 <= len(digits) <= 15 else None


def display_phone(n: str) -> str:
    if len(n) == 12 and n.startswith("91"):
        return f"+91 {n[2:7]} {n[7:]}"
    return "+" + n


def _fmt(dt: datetime | None) -> str:
    return dt.astimezone(IST).strftime("%d-%m-%Y %H:%M") if dt else "—"


def build_message(doc: ExportDoc) -> str:
    """Information copy for the complainant: the finalized original, plus verified translations."""
    name = (doc.complainant or {}).get("name") or ""
    lines = [
        f"*Copy of your complaint* — {doc.station_name}, {doc.district}",
        f"Reference: {doc.reference_no}",
        f"Recorded by: {doc.officer_name}" + (f" ({doc.officer_rank})" if doc.officer_rank else ""),
        f"Finalized: {_fmt(doc.finalized_at)} IST",
    ]
    if name:
        lines.append(f"Complainant: {name}")
    for sec in doc.sections:
        if sec.is_original or sec.verified:
            lines += ["", f"*{sec.label}*", sec.text.strip()]
    lines += ["", "_This is an information copy. The copy you signed at the police station is the official "
              "record. It is not an FIR unless registered as one by the officer in charge._"]
    return "\n".join(lines)


def click_to_chat_url(phone: str, text: str) -> str:
    return f"https://wa.me/{phone}?text={quote(text, safe='')}"
