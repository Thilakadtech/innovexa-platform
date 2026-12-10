"""Persistence for overlap detection.

Owns two tables (idea_embedding, idea_link). Reads and inserts into the shared
"idea" table with plain SQL so this package does not import the main app's models."""
from __future__ import annotations

import hashlib
import json
import re
import weakref
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterator, Optional

from sqlalchemy import text
from typing import Optional

from sqlmodel import Field, Session, SQLModel, select


class IdeaEmbedding(SQLModel, table=True):
    tenant_id: Optional[str] = Field(default=None, index=True)  # owning tenant; set by the host app (null only in the stand-alone demo)
    __tablename__ = "idea_embedding"
    idea_id: str = Field(primary_key=True)
    provider: str = Field(primary_key=True)   # e.g. "gemini:gemini-embedding-001"
    text_hash: str                            # re-embed when the idea text changes
    vector: str                               # JSON list of floats
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class IdeaLink(SQLModel, table=True):
    """Relationship between two ideas.
    kind = "related"     : user linked two ideas that stay separate
           "merged_into" : source_id was merged into target_id (the new combined idea)
    """
    tenant_id: Optional[str] = Field(default=None, index=True)  # owning tenant; set by the host app (null only in the stand-alone demo)
    __tablename__ = "idea_link"
    id: Optional[int] = Field(default=None, primary_key=True)
    source_id: str = Field(index=True)
    target_id: str = Field(index=True)
    kind: str
    similarity: Optional[float] = None
    note: Optional[str] = None
    created_by: Optional[str] = None
    confirmed_by: Optional[str] = None  # reviewer who confirmed a related link (None = requested only)
    relation: Optional[str] = None  # same_problem | overlapping_solution | complementary
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


def create_tables(engine) -> None:
    SQLModel.metadata.create_all(engine, tables=[IdeaEmbedding.__table__, IdeaLink.__table__])


@dataclass
class IdeaRow:
    id: str
    title: str
    department: str
    description: str
    expected_impact: str
    status: str = "Submitted"
    submitter: Optional[str] = None
    details: Optional[dict] = None  # problem / solution / affected_people when the employee filled them in

    def text(self) -> str:
        return idea_text(self.title, self.description, self.expected_impact, self.details)

    def as_dict(self) -> dict:
        return self.__dict__.copy()


# Structured fields that say what the idea is about (sent to the embedder when filled in).
TEXT_DETAILS = (("problem", "Problem"), ("solution", "Solution"), ("affected_people", "Who is affected"),
                ("target_customer", "Target customer"))


def idea_text(title: str, description: str, expected_impact: str, details: Optional[dict] = None) -> str:
    # Department is left out on purpose: the same idea from two departments is
    # exactly the duplicate we want to catch. Attachments are left out too: a long guide would
    # swamp the short fields that state the problem and the solution.
    parts = [f"{title.strip()}. {description.strip()}"]
    for key, label in TEXT_DETAILS:
        v = str((details or {}).get(key) or "").strip()
        if v:
            parts.append(f"{label}: {v}")
    parts.append(f"Expected impact: {expected_impact.strip()}")
    return " ".join(parts)


def text_hash(t: str) -> str:
    return hashlib.sha256(t.encode()).hexdigest()[:16]


def _tenant(session: Session) -> Optional[str]:
    """Tenant bound by the host app (raw SQL is not covered by its automatic filter, so filter here).
    Fails closed in a request session with no tenant; None only in the stand-alone demo."""
    t = session.info.get("tenant_id")
    if not t and session.info.get("tenant_required"):
        raise RuntimeError("No tenant bound to this request")
    return t


def _scope(session: Session) -> tuple[str, dict]:
    t = _tenant(session)
    return (" WHERE tenant_id = :tenant", {"tenant": t}) if t else ("", {})


_COLS = "id, title, department, description, expected_impact, status, submitter"


def _details(v) -> Optional[dict]:
    if isinstance(v, dict):
        return v
    if isinstance(v, str) and v.strip():
        try:
            d = json.loads(v)
            return d if isinstance(d, dict) else None
        except ValueError:
            return None
    return None


_HAS_DETAILS: "weakref.WeakKeyDictionary" = weakref.WeakKeyDictionary()


def _has_details(session: Session) -> bool:
    """The main app's idea table has a JSON `details` column; the stand-alone demo table has none.
    Checked once per engine (no failing query, so a pending transaction is never rolled back)."""
    bind = session.get_bind()
    key = getattr(bind, "engine", bind)
    if key not in _HAS_DETAILS:
        from sqlalchemy import inspect
        try:
            _HAS_DETAILS[key] = any(c["name"] == "details" for c in inspect(bind).get_columns("idea"))
        except Exception:
            _HAS_DETAILS[key] = False
    return _HAS_DETAILS[key]


def _select(session: Session, where: str, params: dict) -> list[IdeaRow]:
    if _has_details(session):
        rows = session.exec(text(f"SELECT {_COLS}, details FROM idea" + where).bindparams(**params)).all()
        return [IdeaRow(*r[:7], details=_details(r[7])) for r in rows]
    rows = session.exec(text(f"SELECT {_COLS} FROM idea" + where).bindparams(**params)).all()
    return [IdeaRow(*r) for r in rows]


def load_ideas(session: Session) -> list[IdeaRow]:
    where, params = _scope(session)
    return _select(session, where, params)


def load_idea(session: Session, idea_id: str) -> Optional[IdeaRow]:
    where, params = _scope(session)
    where = (where + " AND id = :id") if where else " WHERE id = :id"
    rows = _select(session, where, {"id": idea_id, **params})
    return rows[0] if rows else None


def next_idea_id(session: Session) -> str:
    # Ids are unique across tenants (primary key), so this counter reads every tenant on purpose.
    ids = [r[0] for r in session.exec(text("SELECT id FROM idea")).all()]
    nums = [int(m.group(1)) for i in ids if (m := re.fullmatch(r"IDEA-(\d+)", i or ""))]
    return f"IDEA-{(max(nums) if nums else 0) + 1:03d}"


def insert_idea(session: Session, *, title: str, department: str, description: str,
                expected_impact: str, submitter: str) -> str:
    new_id = next_idea_id(session)
    now = datetime.now(timezone.utc)
    t = _tenant(session)
    cols, vals, extra = ("tenant_id, ", ":tenant, ", {"tenant": t}) if t else ("", "", {})
    session.exec(text(
        f"INSERT INTO idea ({cols}id, title, department, description, expected_impact, status, revision, "
        f"submitter, created_at, updated_at) VALUES ({vals}:id, :title, :dept, :desc, :impact, 'Submitted', 1, "
        ":sub, :now, :now)"
    ).bindparams(id=new_id, title=title, dept=department, desc=description, impact=expected_impact,
                 sub=submitter, now=now, **extra))
    return new_id


# ---------------------------------------------------------------- embeddings cache
def cached_vectors(session: Session, provider: str) -> dict[str, tuple[str, list[float]]]:
    rows = session.exec(select(IdeaEmbedding).where(IdeaEmbedding.provider == provider)).all()
    return {r.idea_id: (r.text_hash, json.loads(r.vector)) for r in rows}


def save_vector(session: Session, provider: str, idea_id: str, h: str, vec: list[float]) -> None:
    row = session.get(IdeaEmbedding, (idea_id, provider))
    if row:
        row.text_hash, row.vector = h, json.dumps(vec)
    else:
        row = IdeaEmbedding(idea_id=idea_id, provider=provider, text_hash=h, vector=json.dumps(vec))
    session.add(row)


def links_for(session: Session, idea_id: str) -> list[IdeaLink]:
    return list(session.exec(select(IdeaLink).where(
        (IdeaLink.source_id == idea_id) | (IdeaLink.target_id == idea_id))).all())


def all_links(session: Session) -> list[IdeaLink]:
    return list(session.exec(select(IdeaLink)).all())
