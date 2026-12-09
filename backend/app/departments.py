"""Per-company departments. Stored in the tenant's AppSetting row "departments" (JSON list), so each
company names its own. The fictional demo tenant falls back to the built-in sample list; a new company
starts with none and the setup checklist asks its admin to add them (nothing is invented for it)."""
from __future__ import annotations

import json

from sqlmodel import Session, select

from .config import DEPARTMENTS
from .models import AppSetting

KEY = "departments"
ADMIN_DEPARTMENT = "Administration"  # where a company's first admin sits until they choose
LEADERSHIP = "Leadership"


def stored_departments(session: Session) -> list[str] | None:
    row = session.exec(select(AppSetting).where(AppSetting.key == KEY)).first()
    if not row or not row.value:
        return None
    try:
        v = json.loads(row.value)
        return [str(x) for x in v] if isinstance(v, list) else None
    except ValueError:
        return None


def idea_departments(session: Session) -> list[str]:
    """Departments an idea can belong to or be routed to. 'Other' is always allowed."""
    from .company import is_demo_tenant
    v = stored_departments(session)
    if v is None:
        v = list(DEPARTMENTS) if is_demo_tenant(session) else []
    return v + ([] if "Other" in v else ["Other"])


def user_departments(session: Session) -> list[str]:
    """Departments a person can belong to: the company's list plus leadership and administration."""
    base = [d for d in idea_departments(session) if d != "Other"]
    extra = [d for d in (LEADERSHIP, ADMIN_DEPARTMENT, "IT Admin") if d not in base]
    return base + extra


def save_departments(session: Session, names: list[str]) -> list[str]:
    clean: list[str] = []
    for n in names:
        n = " ".join(str(n).split())[:60]
        if n and n.lower() not in {c.lower() for c in clean} and n.lower() != "other":
            clean.append(n)
    row = session.exec(select(AppSetting).where(AppSetting.key == KEY)).first() or AppSetting(key=KEY)
    row.value = json.dumps(clean)
    session.add(row)
    return clean
