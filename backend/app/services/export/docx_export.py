"""DOCX export. Word performs Indic shaping at render time; we set the complex-script
font (w:cs) so Devanagari, Bengali, Tamil etc. render with an Indic-capable font."""
from __future__ import annotations

from app.services.lexicon import RELATION_TYPES

import io
from datetime import datetime
from zoneinfo import ZoneInfo

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

from app.services.export.model import ExportDoc
from app.services.lexicon import SUPPORTED_NARRATION_LANGUAGES

IST = ZoneInfo("Asia/Kolkata")
CS_FONT = "Nirmala UI"     # ships with Windows; covers all major Indic scripts
LATIN_FONT = "Calibri"


def _fmt(dt: datetime | None) -> str:
    return dt.astimezone(IST).strftime("%d-%m-%Y %H:%M IST") if dt else "—"


def _run(paragraph, text: str, size: float = 11.5, bold: bool = False, color: RGBColor | None = None):
    r = paragraph.add_run(text)
    r.bold = bold
    r.font.size = Pt(size)
    r.font.name = LATIN_FONT
    rpr = r._element.get_or_add_rPr()
    fonts = rpr.find(qn("w:rFonts"))
    if fonts is None:
        fonts = rpr.makeelement(qn("w:rFonts"), {})
        rpr.insert(0, fonts)
    fonts.set(qn("w:cs"), CS_FONT)
    fonts.set(qn("w:ascii"), LATIN_FONT)
    fonts.set(qn("w:hAnsi"), LATIN_FONT)
    szcs = rpr.makeelement(qn("w:szCs"), {qn("w:val"): str(int(size * 2))})
    rpr.append(szcs)
    if color:
        r.font.color.rgb = color
    return r


def render_docx(doc: ExportDoc) -> bytes:
    d = Document()
    lang_name = SUPPORTED_NARRATION_LANGUAGES.get(doc.narration_language, doc.narration_language)
    c = doc.complainant
    for idx, s in enumerate(doc.sections):
        if idx > 0:
            d.add_section(WD_SECTION.NEW_PAGE)
        _run(d.add_paragraph(), "Complaint / शिकायत", 15, bold=True)
        _run(d.add_paragraph(), f"{doc.station_name} ({doc.station_code}), {doc.district}, {doc.state}", 9)

        rows = [
            ("Reference No. (not an FIR No.)", doc.reference_no),
            ("Registered at", f"{doc.registered_place or doc.station_name}, {_fmt(doc.registered_at or doc.created_at)}"),
            *([("Type of matter", doc.category)] if doc.category else []),
            ("Complainant", " ".join(x for x in [c.get("name", ""), f", Age {c['age']}" if c.get("age") else "",
                                                 f", {c['gender']}" if c.get("gender") else ""] if x)),
            ("Address", c.get("address", "")),
            ("Phone", c.get("phone", "")),
            *([("Complaint made for", " ".join(x for x in [
                c.get("victim_name", ""),
                f"({RELATION_TYPES.get(c.get('victim_relation', ''), '').lower()} of the complainant)"
                if c.get("victim_relation") else "",
                f", Age {c['victim_age']}" if c.get("victim_age") else ""] if x) or "Another person")]
              if c.get("filing_for") == "other" else []),
            ("Narrated in", lang_name),
            ("This copy", s.label),
            ("Recorded by", f"{doc.officer_rank or ''} {doc.officer_name} {f'({doc.officer_badge})' if doc.officer_badge else ''}".strip()),
            ("Finalised on", _fmt(doc.finalized_at)),
        ]
        t = d.add_table(rows=len(rows), cols=2)
        t.style = "Table Grid"
        for i, (k, v) in enumerate(rows):
            _run(t.cell(i, 0).paragraphs[0], k, 10, bold=True)
            _run(t.cell(i, 1).paragraphs[0], v or "", 10)

        _run(d.add_paragraph(), s.label, 12.5, bold=True)
        if not s.verified:
            _run(d.add_paragraph(), "UNVERIFIED MACHINE TRANSLATION — NOT FOR SIGNATURE", 11, bold=True,
                 color=RGBColor(0xB0, 0, 0))
        for para in s.text.split("\n\n"):
            p = d.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            _run(p, para)
        if s.is_original:
            _run(d.add_paragraph(), f"Read over to the complainant in {lang_name} on {_fmt(doc.readback_at)}, "
                                    "who stated it is correctly recorded.", 10)

        sig = d.add_table(rows=1, cols=2)
        _run(sig.cell(0, 0).paragraphs[0], "\n\n\n______________________________\nSignature / thumb impression of "
                                           "complainant\nशिकायतकर्ता के हस्ताक्षर / अंगूठा निशान\nDate:", 9.5)
        _run(sig.cell(0, 1).paragraphs[0], f"\n\n\n______________________________\nSignature of officer\n"
                                           f"{doc.officer_rank or ''} {doc.officer_name}\nDate:", 9.5)
        _run(d.add_paragraph(), doc.disclaimer_en, 8.5)
        _run(d.add_paragraph(), doc.disclaimer_hi, 8.5)
        _run(d.add_paragraph(), f"SHA-256 of original text: {doc.sha256 or '—'}", 7.5)

    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()
