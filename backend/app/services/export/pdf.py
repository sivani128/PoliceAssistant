"""PDF export via HTML + WeasyPrint.

WeasyPrint uses Pango/HarfBuzz for text shaping, which is required for correct
rendering of Indic conjuncts and matras. The Docker image installs the Noto font
families for every supported script (fonts-noto-core).
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.services.export.model import ExportDoc
from app.services.lexicon import SUPPORTED_NARRATION_LANGUAGES

_env = Environment(loader=FileSystemLoader(Path(__file__).parent / "templates"),
                   autoescape=select_autoescape(["html"]))
IST = ZoneInfo("Asia/Kolkata")


def _fmt(dt: datetime | None) -> str:
    return dt.astimezone(IST).strftime("%d-%m-%Y %H:%M IST") if dt else "—"


def render_html(doc: ExportDoc) -> str:
    from app.services.lexicon import RELATION_TYPES
    return _env.get_template("complaint.html").render(
        doc=doc, fmt=_fmt, relation_label=lambda k: RELATION_TYPES.get(k, k).lower(), lang_name=SUPPORTED_NARRATION_LANGUAGES.get(doc.narration_language, doc.narration_language))


def render_pdf(doc: ExportDoc) -> bytes:
    from weasyprint import HTML  # heavy native deps; imported lazily
    return HTML(string=render_html(doc)).write_pdf()
