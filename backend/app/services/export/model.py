from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

DISCLAIMER_EN = ("This is a written record of the complaint as narrated orally by the complainant, prepared by the "
                 "officer with typing assistance from software and reviewed by the officer. It is not a First "
                 "Information Report (FIR) unless registered as such by the officer in charge.")
DISCLAIMER_HI = ("यह शिकायतकर्ता द्वारा मौखिक रूप से दी गई शिकायत का लिखित रूप है, जिसे अधिकारी ने सॉफ़्टवेयर की "
                 "टाइपिंग सहायता से तैयार किया है और जाँचा है। यह तब तक प्रथम सूचना रिपोर्ट (FIR) नहीं है जब तक "
                 "प्रभारी अधिकारी द्वारा इसे दर्ज न किया जाए।")


@dataclass
class ExportSection:
    language: str
    language_name: str
    label: str
    text: str
    verified: bool
    is_original: bool


@dataclass
class ExportDoc:
    reference_no: str
    station_name: str
    station_code: str
    district: str
    state: str
    officer_name: str
    officer_rank: str | None
    officer_badge: str | None
    complainant: dict
    narration_language: str
    created_at: datetime
    readback_at: datetime | None
    finalized_at: datetime | None
    sha256: str | None
    sections: list[ExportSection] = field(default_factory=list)
    registered_place: str | None = None         # set when the complaint was started; cannot be changed
    registered_at: datetime | None = None
    category: str | None = None                 # type of matter, as a label
    disclaimer_en: str = DISCLAIMER_EN
    disclaimer_hi: str = DISCLAIMER_HI
