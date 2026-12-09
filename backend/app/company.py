"""Company profile: what the company does, for whom, and what it is trying to achieve.

Injected into every evaluation prompt (all providers) and used by the offline rubric, so
alignment, market fit and feasibility are judged against this company, not a generic one.
Versioned like the approval policy: an admin edit creates a new version; each evaluation
records the version it used. The seeded profile is entirely fictional (hackathon rule).
"""
from __future__ import annotations

import re
from typing import Optional

from sqlmodel import Session, select

from .config import PROFILE_SOURCE
from .models import CompanyProfile

DEFAULT_PROFILE = {
    "name": "Corvanta Technologies (fictional)",
    "industry": "IT services and software products",
    "about": ("A 2,000-person IT services company headquartered in Pune, India. It builds, tests and runs software "
              "for mid-size clients on fixed-price and time-and-materials contracts, and is growing a small "
              "portfolio of its own software products."),
    "domains": ["Banking and financial services", "Insurance", "Retail and e-commerce", "Healthcare"],
    "products_services": [
        {"name": "Custom software delivery", "description": "Web, mobile and backend development for client projects"},
        {"name": "QA and test automation", "description": "Managed testing, regression suites and test environments"},
        {"name": "Cloud and DevOps managed services", "description": "CI/CD, cloud hosting and 24x7 support for client systems"},
        {"name": "Data and analytics services", "description": "Data platforms, reporting and migrations for clients"},
        {"name": "ClaimDesk", "description": "Own SaaS product: claims workflow platform used by 6 regional insurers"},
        {"name": "ShopLens", "description": "Own SaaS product: retail store analytics dashboard used by 14 retailers"},
    ],
    "clients_markets": ("About 40 active clients in India, the Middle East and the UK. The top 5 clients bring 45% of "
                        "revenue. Banking and insurance clients require strict data-privacy and audit controls."),
    "strategic_priorities": [
        {"id": "priority-01", "label": "Productivity and efficiency",
         "detail": "Deliver client projects faster with less manual work"},
        {"id": "priority-02", "label": "Cost optimisation", "detail": "Reduce cloud, tooling and bench costs"},
        {"id": "priority-03", "label": "Quality and reliability",
         "detail": "Fewer production defects and missed SLAs for clients"},
        {"id": "priority-04", "label": "Client value and retention",
         "detail": "Grow revenue from existing clients and improve the products we build for them"},
        {"id": "priority-05", "label": "Risk, security and compliance",
         "detail": "Protect client data; pass BFSI and healthcare audits"},
        {"id": "priority-06", "label": "Employee experience", "detail": "Retain skilled engineers; improve wellbeing"},
        {"id": "priority-07", "label": "Innovation and new revenue",
         "detail": "Grow own products (ClaimDesk, ShopLens) and new service lines to 15% of revenue in 3 years"},
    ],
    "constraints": ("Client production data must stay in client-approved environments. New products must reuse the "
                    "existing cloud platform. Investment above INR 50,000 needs leadership approval. "
                    "No dedicated sales team for products yet: account managers sell to existing clients."),
}

FIELDS = ("name", "industry", "about", "domains", "products_services", "clients_markets", "strategic_priorities",
          "constraints")


def is_demo_tenant(session: Session) -> bool:
    """True only for the seeded fictional demo company, which is the only tenant given sample content."""
    from .config import DEMO_TENANT_ID
    from .tenancy import current_tenant
    return current_tenant(session) == DEMO_TENANT_ID


def empty_profile(session: Session) -> dict:
    from .models import Tenant
    from .tenancy import current_tenant
    t = session.get(Tenant, current_tenant(session))
    return {"name": t.name if t else "Your company", "industry": "Not set yet",
            "about": "Company profile not set up yet. An administrator should describe the company, its products, "
                     "clients and strategic priorities before AI evaluations rely on it.",
            "domains": [], "products_services": [], "clients_markets": None, "strategic_priorities": [],
            "constraints": None}


def active_profile(session: Session) -> CompanyProfile:
    p = session.exec(select(CompanyProfile).order_by(CompanyProfile.version.desc())).first()
    if not p:
        if is_demo_tenant(session):
            p = CompanyProfile(version=1, note="Seeded demo profile (fictional company)", **DEFAULT_PROFILE)
        else:
            # A real customer starts empty: company facts are never invented (master prompt).
            p = CompanyProfile(version=1, note="Empty template: an administrator must fill this in",
                               **empty_profile(session))
        session.add(p)
        session.commit()
        session.refresh(p)
    return p


def as_dict(p: Optional[CompanyProfile]) -> dict:
    if p is None:
        return {"version": 0, **DEFAULT_PROFILE}
    d = {k: getattr(p, k) for k in FIELDS}
    d.update(version=p.version, note=p.note, created_by=p.created_by,
             created_at=p.created_at.isoformat() if p.created_at else None)
    return d


def source(profile: dict) -> str:
    return f"{PROFILE_SOURCE}-v{profile.get('version', 0)}"


def priorities(profile: dict) -> list[dict]:
    return list(profile.get("strategic_priorities") or [])


def priority_label(profile: dict, pid: str) -> str:
    return next((p["label"] for p in priorities(profile) if p.get("id") == pid), pid)


def reference_pattern(profile: dict) -> str:
    """Regex fragment for resolvable profile references."""
    return rf"{re.escape(source(profile))}\.(priority-\d\d|company)"


def prompt_block(profile: dict) -> str:
    src = source(profile)
    products = "\n".join(f"  - {x.get('name')}: {x.get('description', '')}" for x in profile.get("products_services") or [])
    pris = "\n".join(f"  - {p['id']}: {p['label']}" + (f" ({p['detail']})" if p.get("detail") else "")
                     for p in priorities(profile))
    return f"""Company profile {src} (trusted configuration; cite as {src}.company or {src}.<priority id>):
- Company: {profile.get('name')}, industry: {profile.get('industry')}
- About: {profile.get('about')}
- Client domains served: {", ".join(profile.get('domains') or [])}
- Products and services:
{products}
- Clients and markets: {profile.get('clients_markets') or 'not stated'}
- Constraints: {profile.get('constraints') or 'none stated'}
- Strategic priorities:
{pris}"""


IDEA_FIELD_LABELS = {
    "title": "Title", "description": "Description", "expected_impact": "Expected impact", "problem": "Problem",
    "solution": "Solution", "affected_people": "Who is affected", "evidence": "Evidence",
    "target_customer": "Target customer", "market_opportunity": "Market opportunity", "revenue_model": "Revenue model",
    "completed_work": "Work already completed", "remaining_work": "What remains", "technologies": "Technologies used",
    "effort_invested": "Effort invested", "results": "Results or observations", "limitations": "Known limitations",
    "risks_dependencies": "Risks and dependencies", "security_notes": "Security and customer-data notes",
    "poc_description": "POC / solution description", "technical_approach": "Technical approach",
    "what_works": "What works today", "tested": "What has been tested", "test_results": "Test results",
    "deployment_status": "Deployment status", "adoption": "Existing users or adoption",
    "measured_results": "Measured results", "demo_link": "Demo link", "repo_link": "Repository link",
}


def _clip(t: str, n: int = 260) -> str:
    t = " ".join(str(t or "").split())
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


def resolve_references(session: Session, idea, references: list[str]) -> dict[str, dict]:
    """Turn evaluation references into what a person can read: the company-profile priority or company
    description it points to (from the profile version the assessment used), or the idea field it quotes.
    {ref: {"kind": "priority"|"company"|"idea", "label": str, "quote": str}}. Unresolvable refs are left out."""
    out: dict[str, dict] = {}
    profiles: dict[int, Optional[CompanyProfile]] = {}
    for ref in dict.fromkeys(references):
        head, _, part = ref.partition(".")
        if head.startswith(f"{PROFILE_SOURCE}-v"):
            try:
                v = int(head.split("-v", 1)[1])
            except ValueError:
                continue
            if v not in profiles:
                profiles[v] = session.exec(select(CompanyProfile).where(CompanyProfile.version == v)).first()
            p = profiles[v]
            if not p:
                continue
            if part == "company":
                out[ref] = {"kind": "company", "label": f"Company profile: {p.name}",
                            "quote": _clip(p.about or p.industry)}
            else:
                pr = next((x for x in (p.strategic_priorities or []) if x.get("id") == part), None)
                if pr:
                    out[ref] = {"kind": "priority", "label": f"Strategic priority: {pr.get('label', part)}",
                                "quote": _clip(pr.get("detail") or pr.get("label") or "")}
        elif idea is not None and head == idea.id and part:
            value = getattr(idea, part, None) if part in ("title", "description", "expected_impact") \
                else (idea.details or {}).get(part)
            if value:
                out[ref] = {"kind": "idea", "label": f"From the idea: {IDEA_FIELD_LABELS.get(part, part)}",
                            "quote": _clip(value)}
    return out
