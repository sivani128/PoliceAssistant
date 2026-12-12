import uuid

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from sqlalchemy.orm import Session

from app.core.rbac import client_ip, content_user
from app.db.session import get_db
from app.models import User
from app.services import audit
from app.services import complaint_service as svc
from app.services.export.cctns import build_bridge
from app.services.export.docx_export import render_docx
from app.services.export.pdf import render_html, render_pdf
from app.services.export.whatsapp import (LONG_MESSAGE_CHARS, build_message, click_to_chat_url, display_phone,
                                          normalize_phone)
from app.core.errors import Unprocessable
from pydantic import BaseModel, Field

router = APIRouter(prefix="/complaints/{cid}/export", tags=["export"])


def _name(c, ext: str) -> str:
    return f"complaint_{c.reference_no.replace('/', '-')}.{ext}"


def _log(db, user, c, fmt, request, include_unverified):
    audit.record(db, user, "complaint.export", "complaint", c.id,
                 {"format": fmt, "include_unverified": include_unverified}, client_ip(request))


@router.get("/pdf")
def pdf(cid: uuid.UUID, request: Request, include_unverified: bool = False, user: User = Depends(content_user),
        db: Session = Depends(get_db)):
    c = svc.get_for_user(db, user, cid)
    data = render_pdf(svc.build_export(db, c, include_unverified))
    _log(db, user, c, "pdf", request, include_unverified)
    return Response(data, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{_name(c, "pdf")}"'})


@router.get("/docx")
def docx(cid: uuid.UUID, request: Request, include_unverified: bool = False, user: User = Depends(content_user),
         db: Session = Depends(get_db)):
    c = svc.get_for_user(db, user, cid)
    data = render_docx(svc.build_export(db, c, include_unverified))
    _log(db, user, c, "docx", request, include_unverified)
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": f'attachment; filename="{_name(c, "docx")}"'})


@router.get("/html", response_class=HTMLResponse)
def html(cid: uuid.UUID, request: Request, user: User = Depends(content_user), db: Session = Depends(get_db)):
    """Server-rendered print view (same template as the PDF)."""
    c = svc.get_for_user(db, user, cid)
    _log(db, user, c, "html", request, False)
    return HTMLResponse(render_html(svc.build_export(db, c)))


@router.get("/json")
def bridge(cid: uuid.UUID, request: Request, user: User = Depends(content_user), db: Session = Depends(get_db)):
    c = svc.get_for_user(db, user, cid)
    doc = build_bridge(svc.build_export(db, c), str(c.id))
    _log(db, user, c, "json", request, False)
    return JSONResponse(doc, headers={"Content-Disposition": f'attachment; filename="{_name(c, "json")}"'})


class WhatsAppIn(BaseModel):
    phone: str | None = Field(default=None, max_length=24)  # empty = the complainant's number on record
    send: bool = False  # false = preview only; true = the officer is opening WhatsApp (audit-logged)


@router.post("/whatsapp")
def whatsapp(cid: uuid.UUID, body: WhatsAppIn, request: Request, user: User = Depends(content_user),
             db: Session = Depends(get_db)):
    """Message and click-to-chat link to send the finalized complaint to the complainant on WhatsApp."""
    c = svc.get_for_user(db, user, cid)
    doc = svc.build_export(db, c)  # only finalized complaints
    raw = body.phone if (body.phone or "").strip() else (doc.complainant or {}).get("phone")
    phone = normalize_phone(raw)
    text = build_message(doc)
    if body.send:
        if not phone:
            raise Unprocessable("Enter a valid mobile number (10 digits, or with country code)")
        audit.record(db, user, "complaint.share_whatsapp", "complaint", c.id,
                     {"channel": "whatsapp_click_to_chat", "number_on_record": not (body.phone or "").strip()},
                     client_ip(request))
    return {"phone": phone, "phone_display": display_phone(phone) if phone else None,
            "phone_on_record": (doc.complainant or {}).get("phone") or "", "text": text,
            "long": len(text) > LONG_MESSAGE_CHARS, "url": click_to_chat_url(phone, text) if phone else None}
