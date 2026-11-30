"""Integration seam for CCTNS and post-MVP intelligence. MVP ships no-op implementations."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class CCTNSAdapter(Protocol):
    def push(self, bridge_document: dict) -> str:
        """Send a bridge document to CCTNS; return the CCTNS-side reference. Must be officer-triggered."""
        ...


class NoOpCCTNSAdapter:
    def push(self, bridge_document: dict) -> str:
        raise NotImplementedError("CCTNS integration is not enabled in the MVP. Use the JSON export.")


@dataclass
class Question:
    key: str
    text: dict[str, str]          # language -> question text
    slot: str
    source_ref: str               # SOP / procedure reference, set by the legal cell
    pack_version: str


class QuestionRecommender(Protocol):
    def recommend(self, category: str | None, filled_slots: set[str]) -> list[Question]:
        """Recommend only. Never auto-ask. See docs/ARCHITECTURE.md §12."""
        ...


class NoOpRecommender:
    def recommend(self, category: str | None, filled_slots: set[str]) -> list[Question]:
        return []
