"""Per-company scoring rubric. A company admin can change the weight of every criterion and add their
own criteria; the weights must total 100. Each save is a new version (rubric-t<n>), kept in the tenant's
AppSetting "rubric_versions" (JSON list). Past evaluations keep the version they were scored with.
Without a saved version the built-in PRD rubric (rubric-v1) applies."""
from __future__ import annotations

import json
import re
from typing import Optional

from sqlmodel import Session, select

from .config import CRITERIA, RUBRIC_VERSION
from .models import AppSetting, utcnow

KEY = "rubric_versions"
BUILTIN_KEYS = {c["key"] for c in CRITERIA}
DEFAULT_ANCHORS = ["Weak", "Adequate", "Strong"]


DEFAULT_DESCRIPTIONS = {c["key"]: c.get("description", "") for c in CRITERIA}


def with_default_descriptions(version: Optional[dict]) -> Optional[dict]:
    """Built-in criteria saved without a "what it measures" text get the default one (read-time only: stored
    versions are not rewritten). Custom criteria are left as the admin wrote them."""
    if not version:
        return version
    crit = [({**c, "description": DEFAULT_DESCRIPTIONS[c["key"]]}
             if not (c.get("description") or "").strip() and c.get("key") in DEFAULT_DESCRIPTIONS else c)
            for c in version.get("criteria") or []]
    return {**version, "criteria": crit}


def _row(session: Session) -> Optional[AppSetting]:
    return session.exec(select(AppSetting).where(AppSetting.key == KEY)).first()


def versions(session: Session) -> list[dict]:
    row = _row(session)
    try:
        v = json.loads(row.value) if row and row.value else []
    except ValueError:
        v = []
    builtin = {"version": RUBRIC_VERSION, "criteria": CRITERIA, "created_by": "Innovexa default", "created_at": None,
               "note": "Built-in rubric (PRD v2.0)"}
    return [builtin] + [with_default_descriptions(x) for x in (v if isinstance(v, list) else [])]


def active_rubric(session: Session) -> dict:
    return versions(session)[-1]


def weights(criteria: list[dict]) -> dict[str, float]:
    return {c["key"]: float(c["weight"]) for c in criteria}


def _key(label: str, taken: set[str]) -> str:
    base = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")[:40] or "criterion"
    k, n = base, 2
    while k in taken:
        k, n = f"{base}_{n}", n + 1
    return k


def save_rubric(session: Session, items: list[dict], actor: str, note: Optional[str]) -> dict:
    """items: [{key?, label, weight, description?}]. Validates and appends a new version."""
    if not 2 <= len(items) <= 12:
        raise ValueError("Use between 2 and 12 criteria")
    known = {c["key"]: c for c in active_rubric(session)["criteria"]} | {c["key"]: c for c in CRITERIA}
    out, taken = [], set()
    for it in items:
        label = " ".join(str(it.get("label", "")).split())[:60]
        if not label:
            raise ValueError("Every criterion needs a name")
        w = it.get("weight")
        if not isinstance(w, (int, float)) or w <= 0 or w > 100:
            raise ValueError(f"Weight for {label} must be between 1 and 100")
        key = it.get("key") if it.get("key") in known and it.get("key") not in taken else _key(label, taken | BUILTIN_KEYS - {it.get("key")})
        taken.add(key)
        base = known.get(key, {})
        desc = " ".join(str(it.get("description") or base.get("description") or "").split())[:300]
        out.append({"key": key, "label": label, "weight": round(float(w), 1), "description": desc,
                    "anchors": base.get("anchors") or DEFAULT_ANCHORS, "custom": key not in BUILTIN_KEYS})
    total = round(sum(c["weight"] for c in out), 1)
    if abs(total - 100) > 0.05:
        raise ValueError(f"Weights must add up to 100 (now {total:g})")
    stored = versions(session)[1:]
    ver = {"version": f"rubric-t{len(stored) + 1}", "criteria": out, "created_by": actor,
           "created_at": utcnow().isoformat(), "note": (note or "")[:300] or None}
    row = _row(session) or AppSetting(key=KEY)
    row.value = json.dumps(stored + [ver])
    session.add(row)
    return ver


def find_version(session: Session, version: str) -> Optional[dict]:
    """A company rubric version (rubric-v1 / rubric-tN) or a programme rubric (prog-<key>-v<n>)."""
    hit = next((v for v in versions(session) if v["version"] == version), None)
    if hit is None and (version or "").startswith("prog-"):
        from .programme import find_rubric
        hit = with_default_descriptions(find_rubric(session, version))
    return hit


def rubric_for_idea(session: Session, idea) -> dict:
    """The rubric an idea is assessed with: its programme's pinned rubric, else the company's active rubric."""
    if getattr(idea, "programme_key", None):
        from .programme import for_idea, rubric_id
        p = for_idea(session, idea)
        if p and (p.config or {}).get("rubric"):
            return find_version(session, rubric_id(p)) or active_rubric(session)
    return active_rubric(session)
