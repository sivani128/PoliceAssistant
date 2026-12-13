"""CCTNS bridge document.

This is a NEUTRAL interchange format owned by this project ("policeassistant.cctns_bridge").
It is NOT the CCTNS schema. When a state / NCRB CCTNS integration specification
is available, implement `app.integrations.cctns_adapter.CCTNSAdapter` to map this
document to that schema. Keeping our own versioned format means the MVP never
depends on CCTNS.
"""
from __future__ import annotations

from app.services.export.model import ExportDoc

SCHEMA_ID = "policeassistant.cctns_bridge"
SCHEMA_VERSION = "0.1.0"


def build_bridge(doc: ExportDoc, complaint_id: str) -> dict:
    c = doc.complainant
    return {
        "$schema": f"{SCHEMA_ID}/{SCHEMA_VERSION}",
        "source_system": {"name": "policeassistant", "complaint_id": complaint_id, "reference_no": doc.reference_no},
        "police_station": {"code": doc.station_code, "name": doc.station_name, "district": doc.district,
                           "state": doc.state},
        "recording_officer": {"name": doc.officer_name, "rank": doc.officer_rank, "badge_no": doc.officer_badge},
        "complainant": {k: c.get(k) for k in ("name", "age", "gender", "address", "phone")},
        "registration": {"place": doc.registered_place or doc.station_name,
                         "registered_at": (doc.registered_at or doc.created_at).isoformat(),
                         "type_of_matter": doc.category},
        "complaint_for": ({"filing_for": "other", "name": c.get("victim_name") or None,
                           "relation_to_complainant": c.get("victim_relation") or None,
                           "age": c.get("victim_age") or None}
                          if c.get("filing_for") == "other" else {"filing_for": c.get("filing_for") or None}),
        "narration": {
            "language": doc.narration_language,
            "original_text": next((s.text for s in doc.sections if s.is_original), None),
            "original_text_sha256": doc.sha256,
            "translations": [{"language": s.language, "text": s.text, "officer_verified": s.verified}
                             for s in doc.sections if not s.is_original],
        },
        "timestamps": {
            "created_at": doc.created_at.isoformat(),
            "read_back_at": doc.readback_at.isoformat() if doc.readback_at else None,
            "finalized_at": doc.finalized_at.isoformat() if doc.finalized_at else None,
        },
        # Deliberately absent: offence heads, sections, FIR number, cognizability.
        # Those are officer / legal decisions made in CCTNS, not by this assistant.
        "ai_assistance": {"used_for": ["speech_to_text", "draft_structuring", "translation"],
                          "officer_reviewed": True},
        "signature": {"mode": "physical_on_printed_copy"},
    }
