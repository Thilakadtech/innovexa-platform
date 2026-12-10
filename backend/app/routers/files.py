"""Attachments and AI document summaries.

Upload is JSON with base64 content (no extra multipart dependency). Idea files start unlinked and
are linked to the idea when it is submitted; until then only the uploader can see them. Once linked
they follow the idea's own visibility rules. Company documents are for administrators only.
"""
from __future__ import annotations

import base64
import binascii
import logging
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from .. import files as F
from ..audit import audit
from ..auth import Actor, can_view, current_user, require
from ..company import active_profile, as_dict
from ..db import get_session
from ..evaluation.providers import resolve
from ..models import Attachment, Idea, Role
from ..secrets_store import company_credentials
from .ideas import ai_defaults

log = logging.getLogger("innovexa.files")
router = APIRouter(prefix="/api")


class UploadIn(BaseModel):
    filename: str = Field(min_length=1, max_length=200)
    content_type: Optional[str] = Field(default="", max_length=120)
    data_base64: str
    purpose: Literal["idea", "company", "problem"] = "idea"


public = F.attachment_public


def can_access(session: Session, user: Actor, a: Attachment) -> bool:
    if a.purpose == "company":
        return user.has(Role.ADM)
    if a.idea_id:
        idea = session.get(Idea, a.idea_id)
        return bool(idea) and can_view(session, user, idea)
    if a.problem_id:
        from ..problems import can_view_problem
        from ..models import ProblemStatement
        p = session.get(ProblemStatement, a.problem_id)
        return bool(p) and can_view_problem(session, user, p)
    return a.uploaded_by_id == user.id


def get_attachment(session: Session, user: Actor, att_id: str) -> Attachment:
    a = session.get(Attachment, att_id)
    if not a or not can_access(session, user, a):
        raise HTTPException(404, "File not found")
    return a


@router.post("/files", status_code=201)
def upload(body: UploadIn, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    if body.purpose == "company":
        require(user, Role.ADM, action="upload company documents")
    elif body.purpose == "problem":
        require(user, Role.EMP, Role.REV, Role.SME, Role.DEP, Role.LDR, Role.OWN, action="attach evidence to problems")
    else:
        require(user, Role.EMP, action="attach files to ideas")
    try:
        data = base64.b64decode(body.data_base64, validate=True)
    except (binascii.Error, ValueError) as e:
        raise HTTPException(422, "The file could not be read") from e
    if not data:
        raise HTTPException(422, "The file is empty")
    if len(data) > F.MAX_BYTES:
        raise HTTPException(413, "Files can be up to 10 MB")
    name = F.safe_name(body.filename)
    try:
        text, note = F.extract_text(name, data)
    except F.ExtractError as e:
        raise HTTPException(422, str(e)) from e
    a = Attachment(id=F.new_id(), purpose=body.purpose, filename=name, content_type=(body.content_type or "")[:120],
                   size=len(data), sha256=F.sha256(data), text=text, text_chars=len(text), note=note,
                   uploaded_by=user.name, uploaded_by_id=user.id)
    F.store(user.tenant_id or "default", a.id, data)
    session.add(a)
    if body.purpose == "company":
        audit(session, "settings_changed", user.name, actor_id=user.id, note=f"Company document uploaded: {name}")
    session.commit()
    session.refresh(a)
    return public(a)


@router.get("/files")
def list_files(purpose: Literal["idea", "company", "problem"] = "company", idea_id: Optional[str] = None,
               user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    stmt = select(Attachment).where(Attachment.purpose == purpose).order_by(Attachment.created_at.desc())
    if idea_id:
        stmt = stmt.where(Attachment.idea_id == idea_id)
    return [public(a) for a in session.exec(stmt).all() if can_access(session, user, a)]


@router.get("/files/{att_id}")
def download(att_id: str, inline: bool = False, user: Actor = Depends(current_user),
             session: Session = Depends(get_session)):
    """The original file. inline=true serves a PDF for the in-app viewer; every other type is always a download
    (never rendered by the browser, so an uploaded HTML or script file cannot run on this site)."""
    a = get_attachment(session, user, att_id)
    data = F.load(user.tenant_id or "default", a.id)
    if data is None:
        raise HTTPException(404, "The stored file is missing (it was uploaded before files were kept in the database "
                                 "and the server has since restarted). Please upload it again.")
    safe = a.filename.replace('"', "")
    is_pdf = a.filename.lower().endswith(".pdf") and data[:5] == b"%PDF-"
    if inline and is_pdf:
        return Response(data, media_type="application/pdf",
                        headers={"Content-Disposition": f'inline; filename="{safe}"', "X-Content-Type-Options": "nosniff",
                                 "Content-Security-Policy": "sandbox; default-src 'none'"})
    return Response(data, media_type="application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="{safe}"',
                             "X-Content-Type-Options": "nosniff"})


@router.get("/files/{att_id}/text")
def file_text(att_id: str, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """Readable text of a file, for previewing Word, PowerPoint, Excel, CSV, text and Markdown in the app."""
    a = get_attachment(session, user, att_id)
    return {"id": a.id, "filename": a.filename, "text": a.text or "", "note": a.note,
            "pdf": a.filename.lower().endswith(".pdf")}


@router.delete("/files/{att_id}", status_code=204)
def delete_file(att_id: str, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """Remove an unsubmitted idea file (its uploader) or a company document (an administrator).
    Files on a submitted idea stay with the idea's record."""
    a = get_attachment(session, user, att_id)
    if a.purpose == "idea" and (a.idea_id or a.uploaded_by_id != user.id):
        raise HTTPException(409, "Files on a submitted idea are part of its record")
    if a.purpose == "problem" and (a.problem_id or a.uploaded_by_id != user.id):
        raise HTTPException(409, "Evidence on a filed problem statement is part of its record")
    if a.purpose == "company":
        require(user, Role.ADM, action="remove company documents")
        audit(session, "settings_changed", user.name, actor_id=user.id, note=f"Company document removed: {a.filename}")
    F.remove(user.tenant_id or "default", a.id)
    session.delete(a)
    session.commit()
    return Response(status_code=204)


def link_to_idea(session: Session, user: Actor, idea_id: str, ids: List[str]) -> None:
    """Attach the uploader's unlinked idea files to their idea (called on submit and revise)."""
    for att_id in dict.fromkeys(ids or []):
        a = session.get(Attachment, att_id)
        if not a or a.purpose != "idea" or a.uploaded_by_id != user.id or (a.idea_id and a.idea_id != idea_id):
            raise HTTPException(422, "One of the attached files is not available")
        if not a.idea_id:  # the revision it arrived with: earlier revisions' assessments never see it
            idea = session.get(Idea, idea_id)
            a.linked_revision = idea.revision if idea else None
        a.idea_id = idea_id
        session.add(a)


def link_to_problem(session: Session, user: Actor, problem_id: str, ids: List[str]) -> None:
    """Attach the uploader's unlinked evidence files to the problem statement they are filing."""
    for att_id in dict.fromkeys(ids or []):
        a = session.get(Attachment, att_id)
        if not a or a.purpose != "problem" or a.uploaded_by_id != user.id or (a.problem_id and a.problem_id != problem_id):
            raise HTTPException(422, "One of the evidence files is not available")
        a.problem_id = problem_id
        session.add(a)


# ------------------------------------------------------------------ AI summaries

class DraftIn(BaseModel):
    file_ids: List[str] = Field(default_factory=list, max_length=10)
    notes: Optional[str] = Field(default="", max_length=8000)  # idea: the employee's own words; company: client details


def _texts(session: Session, user: Actor, ids: List[str], purpose: str, notes: str = "") -> list[tuple[str, str]]:
    out = []
    for i in ids:
        a = get_attachment(session, user, i)
        if a.purpose != purpose:
            raise HTTPException(422, "Wrong kind of file for this summary")
        out.append((a.filename, a.text or ""))
    if not any(t for _, t in out) and not notes.strip():
        raise HTTPException(422, "None of these files has readable text to summarise")
    return out


def _run(session: Session, system: str, user_prompt: str, schema):
    """The company's default AI model, with the company's own key. None means use the fallback."""
    provider, model = ai_defaults(session)
    with company_credentials(session):
        p = resolve(provider)
        if p.name == "offline":
            return None, None, "No AI model is connected, so the text was pulled from your files. Edit it as needed."
        try:
            out = p.generate(system, user_prompt, schema, model)
            if not any(v not in (None, "", [], {}) for v in out.model_dump().values()):
                # Every field has a default, so a reply in the wrong shape still parses: as all blanks.
                log.warning("Document summary from %s came back empty", p.name)
                return None, None, f"{p.label} returned an empty draft, so the text was pulled from your files instead."
            return out, p.label, None
        except Exception as e:  # noqa: BLE001 (any provider failure falls back, never blocks)
            log.warning("Document summary failed with %s: %s", p.name, type(e).__name__)
            return None, None, f"{p.label} could not summarise the files, so the text was pulled from them instead."


@router.post("/ideas/draft")
def idea_draft(body: DraftIn, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """Suggest editable idea fields from the attached files. Nothing is saved until the person submits."""
    require(user, Role.EMP, action="submit ideas")
    files = _texts(session, user, body.file_ids, "idea")
    prompt = ("Draft the idea fields from these documents."
              + (" The employee's own description comes first in <notes>; keep its intent." if body.notes else "")
              + "\n\n" + F.docs_block(files, body.notes or ""))
    draft, by, note = _run(session, F.idea_system(), prompt, F.IdeaDraft)
    if draft is None:
        draft = F.offline_idea_draft(files, body.notes or "")
    return {"draft": draft.model_dump(), "by": by or "Text from your files", "ai": by is not None, "note": note}


@router.post("/company-profile/draft")
def profile_draft(body: DraftIn, user: Actor = Depends(current_user), session: Session = Depends(get_session)):
    """Suggest company profile fields from company documents and client details, for the admin to review.
    Saving still goes through PUT /company-profile, which creates a new version."""
    require(user, Role.ADM, action="set up the company profile")
    files = _texts(session, user, body.file_ids, "company", body.notes or "")
    current = as_dict(active_profile(session))
    prompt = (f"The current profile is for '{current.get('name') or 'an unnamed company'}'. Draft the profile from "
              "these documents. <notes> holds client details typed by the administrator.\n\n"
              + F.docs_block(files, body.notes or ""))
    draft, by, note = _run(session, F.profile_system(), prompt, F.ProfileDraft)
    if draft is None:
        draft = F.offline_profile_draft(files, body.notes or "")
    audit(session, "settings_changed", user.name, actor_id=user.id,
          note=f"Company profile draft generated from {len(files)} document(s) ({by or 'text extraction'}); not saved yet")
    session.commit()
    return {"draft": draft.model_dump(), "by": by or "Text from your files", "ai": by is not None, "note": note,
            "sources": [n for n, _ in files]}
