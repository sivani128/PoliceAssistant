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
