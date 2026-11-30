import io
from datetime import datetime, timezone

from docx import Document

from app.services.export.cctns import build_bridge
from app.services.export.docx_export import render_docx
from app.services.export.model import ExportDoc, ExportSection


def sample():
    now = datetime(2026, 11, 25, 8, 0, tzinfo=timezone.utc)
    return ExportDoc(reference_no="DEMO-PS01/2026/000001", station_name="Demo PS", station_code="DEMO-PS01",
                     district="D", state="S", officer_name="R. Patil", officer_rank="SI", officer_badge="1234",
                     complainant={"name": "Asha", "address": "Pune", "phone": "9000000000"},
                     narration_language="mr", created_at=now, readback_at=now, finalized_at=now, sha256="ab" * 32,
                     sections=[ExportSection("mr", "Marathi", "Original (Marathi)", "माझी गाडी चोरीला गेली.\n\nदुसरा परिच्छेद.", True, True),
                               ExportSection("en", "English", "English translation", "My vehicle was stolen.", False, False)])


def test_docx_contains_all_sections_and_marks_unverified():
    d = Document(io.BytesIO(render_docx(sample())))
    text = "\n".join(p.text for p in d.paragraphs)
    assert "माझी गाडी चोरीला गेली." in text and "दुसरा परिच्छेद." in text
    assert "UNVERIFIED MACHINE TRANSLATION" in text
    assert "not a First Information Report" in text


def test_bridge_has_no_legal_fields():
    b = build_bridge(sample(), "cid")
    flat = str(b).lower()
    assert "section" not in flat and "fir_no" not in flat
    assert b["narration"]["translations"][0]["officer_verified"] is False
