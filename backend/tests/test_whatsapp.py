from datetime import datetime, timezone
from urllib.parse import unquote

from app.services.export.model import ExportDoc, ExportSection
from app.services.export.whatsapp import build_message, click_to_chat_url, display_phone, normalize_phone


def test_indian_numbers():
    assert normalize_phone("98765 43210") == "919876543210"
    assert normalize_phone("098765-43210") == "919876543210"
    assert normalize_phone("+91 98765 43210") == "919876543210"
    assert normalize_phone("919876543210") == "919876543210"
    assert normalize_phone("९८७६५४३२१०") == "919876543210"  # Devanagari digits
    assert normalize_phone("+44 7700 900123") == "447700900123"


def test_rejects_bad_numbers():
    for bad in (None, "", "12345", "1234567890", "not known"):
        assert normalize_phone(bad) is None


def test_message_and_link():
    doc = ExportDoc(reference_no="PS1/2026/7", station_name="Kothrud PS", station_code="PS1", district="Pune",
                    state="MH", officer_name="A Officer", officer_rank="SI", officer_badge="1", complainant={"name": "R K"},
                    narration_language="mr", created_at=datetime.now(timezone.utc), readback_at=None,
                    finalized_at=datetime(2026, 12, 13, 6, 0, tzinfo=timezone.utc), sha256="x",
                    sections=[ExportSection("mr", "Marathi", "Original (Marathi)", "माझी तक्रार.", True, True),
                              ExportSection("en", "English", "English translation", "unchecked", False, False)])
    text = build_message(doc)
    assert "PS1/2026/7" in text and "माझी तक्रार." in text and "13-12-2026 11:30" in text
    assert "unchecked" not in text  # unverified translations are never sent
    url = click_to_chat_url("919876543210", text)
    assert url.startswith("https://wa.me/919876543210?text=") and unquote(url.split("=", 1)[1]) == text
    assert display_phone("919876543210") == "+91 98765 43210"
