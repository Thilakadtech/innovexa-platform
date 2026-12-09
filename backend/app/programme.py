"""Innovation programmes (Innovation-to-Impact, P0).

A programme is TENANT DATA: one company's rules for running innovation (categories, scoring rubric, validity
threshold, fair-play rules, rewards, review panel, decision SLA, showcase). Nothing here is a global default:
a company without a programme keeps the standard Innovexa flow and rubric. Templates are only starting points
an administrator applies explicitly; the AdTech Innovation League template is transcribed from AdTech's
official rulebook and leaves every undisclosed amount empty.

Every save creates a new version row. Ideas pin the version they were submitted under; panel decisions and
rewards pin the version they were made under, so history stays traceable to the rules that applied.

Principles enforced here:
- the backend computes every score from ratings and the programme rubric (AI supplies recommendations only);
- only named panel members decide validity and rewards; a contributor never decides on their own innovation;
- an AI score never creates a reward and never makes an idea valid by itself;
- unknown ratings are never turned into low ratings: an incomplete rating set has no score.
"""
from __future__ import annotations

import copy
import re
from datetime import date, datetime, timedelta
from typing import Optional

from sqlmodel import Session, select

from .models import (Idea, InnovationContributor, InnovationProgramme, InnovationReward, PanelDecision,
                     RewardAllocation, User, utcnow)

RUBRIC_PREFIX = "prog-"

# Panel outcomes. `status` = the idea status it moves an idea to while the idea is still before approval
# (None = programme status only; spending approval stays with the company's approval policy).
OUTCOMES = {
    "valid": {"label": "Valid", "status": None},
    "needs_clarification": {"label": "Needs clarification", "status": "Needs Revision"},
    "needs_revision": {"label": "Needs revision", "status": "Needs Revision"},
    "not_eligible": {"label": "Not eligible", "status": None},
    "duplicate": {"label": "Duplicate (earlier submission wins)", "status": None},
    "already_in_backlog": {"label": "Already planned / in backlog", "status": None},
    "approved_for_poc": {"label": "Approved for POC", "status": None},
    "approved_for_pilot": {"label": "Approved for pilot", "status": None},
    "approved_for_rollout": {"label": "Approved for rollout", "status": None},
    "poc_validated": {"label": "POC / prototype validated", "status": None},
    "implementation_confirmed": {"label": "Implementation confirmed", "status": None},
    "business_impact_confirmed": {"label": "New scope or billing confirmed", "status": None},
    "parked": {"label": "Parked", "status": "Parked"},
    "rejected": {"label": "Rejected", "status": "Rejected"},
}
# Outcomes that only make sense once the panel has found the innovation valid.
NEEDS_VALID = {"approved_for_poc", "approved_for_pilot", "approved_for_rollout", "poc_validated",
               "implementation_confirmed", "business_impact_confirmed"}
CUSTOMER_GATED = {"approved_for_poc", "approved_for_pilot", "approved_for_rollout"}
STAGE_FLOOR = {"poc_validated": 4, "implementation_confirmed": 6}  # panel-confirmed maturity

CREDENTIAL_PATTERNS = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\b(sk|rk|pk)-[A-Za-z0-9_\-]{20,}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_\-]{30,}\b"),
    re.compile(r"(?i)\b(password|passwd|pwd|api[_ -]?key|secret|token)\s*[:=]\s*\S{6,}"),
]

ADTECH_TEMPLATE = {
    "name": "Innovation League",
    "description": ("Bring the idea. Make the impact. Win rewards. Open to everyone: every team, every role. "
                    "Small counts: turning a two-hour manual task into ten minutes is real innovation."),
    "source": "AdTech Innovation League Rulebook (official launch rulebook, 8 pages)",
    "active_from": None,
    "active_to": None,
    "submissions_open": True,
    "eligible_departments": [],  # empty = every department
    "categories": [
        {"key": "improve", "label": "Improve",
         "description": "Make a process, product or delivery activity faster, simpler or more reliable."},
        {"key": "automate", "label": "Automate",
         "description": "Use AI, scripts, tools or workflows to remove repetitive manual work."},
        {"key": "customer", "label": "Customer",
         "description": "Solve a pain point or add value for Breg, Daikin or any customer."},
        {"key": "create", "label": "Create",
         "description": "Build a reusable capability, feature or service that opens a new opportunity."},
    ],
    "multiple_categories": True,
    "pathways": ["new_idea", "fast_track"],
    "rubric": [
        {"key": "impact", "label": "Impact", "weight": 30, "description": "Hours saved, defects cut, quality gained",
         "anchors": ["Little measurable benefit", "Clear benefit for a team", "Large recurring hours, defect or quality gain"]},
        {"key": "business_value", "label": "Business value", "weight": 25,
         "description": "Customer value, new customer scope or billing",
         "anchors": ["No customer or business value shown", "Plausible customer or business value",
                     "Clear customer value, new scope or billing"]},
        {"key": "feasibility", "label": "Feasibility", "weight": 20, "description": "Can we realistically build it?",
         "anchors": ["Unclear how to build it", "Buildable with known effort", "Already built or simple to build"]},
        {"key": "reusability", "label": "Reusability", "weight": 15, "description": "Works across teams or customers",
         "anchors": ["One person or task only", "Reusable within a team", "Reusable across teams or customers"]},
        {"key": "clarity", "label": "Clarity", "weight": 10, "description": "Problem and solution clearly stated",
         "anchors": ["Problem or solution unclear", "Mostly clear", "Specific problem and workable solution, clearly stated"]},
    ],
    "validity_threshold": 60,
    "validity_definition": ("A valid idea names a specific problem, a workable solution and a believable impact, "
                            "and scores 60 or more out of 100."),
    "rules": {
        "first_in_wins": True,
        "new_ideas_only": True,
        "require_backlog_check": True,
        "require_duplicate_check": True,
        "team_split_equal": True,
        "redistribute_excluded_shares": False,
        "panel_members_ineligible": True,
        "panel_decisions_final": True,
        "confidentiality_ack_required": True,
        "customer_approval_required": True,
        "customer_names": ["Breg", "Daikin"],
        "monthly_limits": [{"group": "idea_voucher", "limit": 2, "basis": "submission_month"}],
    },
    "rewards": [
        {"key": "valid_idea", "stage": "Valid idea accepted by the panel", "label": "₹1,000 gift voucher",
         "amount_inr": 1000, "disclosed": True, "requires": "valid", "limit_group": "idea_voucher"},
        {"key": "successful_poc", "stage": "Successful POC or prototype", "label": "Innovation reward",
         "amount_inr": None, "disclosed": False, "requires": "poc_validated", "limit_group": None},
        {"key": "rolled_out", "stage": "Implemented and rolled out", "label": "Cash reward",
         "amount_inr": None, "disclosed": False, "requires": "implementation_confirmed", "limit_group": None},
        {"key": "business_impact", "stage": "New customer scope or billing secured", "label": "Business impact prize",
         "amount_inr": None, "disclosed": False, "requires": "business_impact_confirmed", "limit_group": None},
        {"key": "annual_award", "stage": "Best of the year", "label": "Annual Innovation Award",
         "amount_inr": None, "disclosed": False, "requires": "valid", "limit_group": None},
    ],
    "rewards_stack": True,
    "rewards_note": "Rewards stack: an idea earns at each stage it reaches. Higher-stage amounts scale with measured "
                    "impact and will be disclosed later.",
    "panel_member_ids": [],
    "poc_expectations": "Time-boxed build with a mentor.",
    "pilot_expectations": "Tried with a real team or customer.",
    "quick_wins_to_rollout": True,
    "sla": {
        "working_days": 7,
        "confirmed": False,
        "note": ("The rulebook says 'panel decision within 7 working days' (How to submit, page 8) but the lifecycle "
                 "illustration shows '[10] working days' (page 4). 7 is configured until the product owner confirms."),
        "holidays": [],
        "escalation_user_ids": [],
    },
    "showcase": {"cadence": "Alternate Thursdays", "name": "Knowledge-sharing session",
                 "note": "Selected ideas are demoed at the alternate-Thursday knowledge-sharing session."},
    "contact": "",
}
TEMPLATES = {"adtech-innovation-league": ADTECH_TEMPLATE}


class ProgrammeError(ValueError):
    pass


# ------------------------------------------------------------------ versions

def all_rows(session: Session, key: Optional[str] = None) -> list[InnovationProgramme]:
    q = select(InnovationProgramme).order_by(InnovationProgramme.key, InnovationProgramme.version)
    if key:
        q = q.where(InnovationProgramme.key == key)
    return list(session.exec(q).all())


def latest(session: Session, key: str) -> Optional[InnovationProgramme]:
    rows = all_rows(session, key)
    return rows[-1] if rows else None


def get_version(session: Session, key: str, version: int) -> Optional[InnovationProgramme]:
    return session.exec(select(InnovationProgramme).where(InnovationProgramme.key == key,
                                                          InnovationProgramme.version == version)).first()


def enabled() -> bool:
    from . import config
    return config.PROGRAMMES_ENABLED


def programmes(session: Session) -> list[InnovationProgramme]:
    """The newest version of every programme of this company (none while the programme layer is switched off)."""
    if not enabled():
        return []
    out: dict[str, InnovationProgramme] = {}
    for r in all_rows(session):
        out[r.key] = r
    return list(out.values())


def _today() -> date:
    return utcnow().date()


def is_open(p: InnovationProgramme, today: Optional[date] = None) -> bool:
    c = p.config or {}
    if p.status != "active" or not c.get("submissions_open", True):
        return False
    today = today or _today()
    try:
        if c.get("active_from") and today < date.fromisoformat(c["active_from"]):
            return False
        if c.get("active_to") and today > date.fromisoformat(c["active_to"]):
            return False
    except ValueError:
        return False
    return True


def open_programmes(session: Session) -> list[InnovationProgramme]:
    return [p for p in programmes(session) if is_open(p)]


def for_idea(session: Session, idea: Idea) -> Optional[InnovationProgramme]:
    """The programme version the idea was submitted under."""
    if not idea.programme_key or not enabled():
        return None
    return get_version(session, idea.programme_key, idea.programme_version or 1) or latest(session, idea.programme_key)


def rubric_id(p: InnovationProgramme) -> str:
    return f"{RUBRIC_PREFIX}{p.key}-v{p.version}"


def find_rubric(session: Session, version: str) -> Optional[dict]:
    """Resolve a pinned programme rubric id (prog-<key>-v<n>) to {version, criteria}."""
    m = re.match(rf"^{RUBRIC_PREFIX}(.+)-v(\d+)$", version or "")
    if not m:
        return None
    p = get_version(session, m.group(1), int(m.group(2)))
    if not p:
        return None
    return {"version": version, "criteria": copy.deepcopy(p.config.get("rubric") or []), "created_by": p.created_by,
            "created_at": p.created_at.isoformat() if p.created_at else None,
            "note": f"{p.name} v{p.version} rubric", "programme": p.key}


# ------------------------------------------------------------------ config validation

def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "programme"


def _str(v, n: int) -> str:
    return " ".join(str(v or "").split())[:n]


def validate_config(session: Session, cfg: dict) -> dict:
    """Check and normalise an administrator's programme configuration. Raises ProgrammeError."""
    c = copy.deepcopy(cfg or {})
    c["name"] = _str(c.get("name"), 80)
    if not c["name"]:
        raise ProgrammeError("The programme needs a name")
    c["description"] = str(c.get("description") or "")[:2000]
    for k in ("active_from", "active_to"):
        if c.get(k):
            try:
                date.fromisoformat(str(c[k]))
            except ValueError as e:
                raise ProgrammeError(f"{k} must be a date (YYYY-MM-DD)") from e
        else:
            c[k] = None
    c["submissions_open"] = bool(c.get("submissions_open", True))
    cats = c.get("categories") or []
    if not 1 <= len(cats) <= 12:
        raise ProgrammeError("Use between 1 and 12 innovation categories")
    seen = set()
    for cat in cats:
        cat["label"] = _str(cat.get("label"), 40)
        if not cat["label"]:
            raise ProgrammeError("Every category needs a name")
        cat["key"] = _str(cat.get("key"), 40) or _slug(cat["label"])
        if cat["key"] in seen:
            raise ProgrammeError(f"Category {cat['label']} is listed twice")
        seen.add(cat["key"])
        cat["description"] = str(cat.get("description") or "")[:300]
    c["pathways"] = [p for p in (c.get("pathways") or ["new_idea", "fast_track"]) if p in ("new_idea", "fast_track")] \
        or ["new_idea", "fast_track"]
    rub = c.get("rubric") or []
    if not 2 <= len(rub) <= 12:
        raise ProgrammeError("The rubric needs between 2 and 12 criteria")
    keys = set()
    for r in rub:
        r["label"] = _str(r.get("label"), 60)
        r["key"] = _str(r.get("key"), 40) or _slug(r["label"]).replace("-", "_")
        if not r["label"] or r["key"] in keys:
            raise ProgrammeError("Every criterion needs a unique name")
        keys.add(r["key"])
        w = r.get("weight")
        if not isinstance(w, (int, float)) or isinstance(w, bool) or not 0 < w <= 100:
            raise ProgrammeError(f"Weight for {r['label']} must be between 1 and 100")
        r["weight"] = round(float(w), 1)
        r["description"] = str(r.get("description") or "")[:300]
        anchors = r.get("anchors") or ["Weak", "Adequate", "Strong"]
        r["anchors"] = [str(a)[:120] for a in anchors][:3] if len(anchors) >= 3 else ["Weak", "Adequate", "Strong"]
    total = round(sum(r["weight"] for r in rub), 1)
    if abs(total - 100) > 0.05:
        raise ProgrammeError(f"Rubric weights must add up to 100 (now {total:g})")
    t = c.get("validity_threshold", 60)
    if not isinstance(t, (int, float)) or isinstance(t, bool) or not 0 <= t <= 100:
        raise ProgrammeError("The validity threshold must be between 0 and 100")
    c["validity_threshold"] = float(t)
    rules = c.setdefault("rules", {})
    for flag in ("first_in_wins", "new_ideas_only", "require_backlog_check", "require_duplicate_check",
                 "team_split_equal", "redistribute_excluded_shares", "panel_members_ineligible",
                 "panel_decisions_final", "confidentiality_ack_required", "customer_approval_required"):
        rules[flag] = bool(rules.get(flag, False))
    rules["customer_names"] = [_str(n, 60) for n in rules.get("customer_names") or [] if _str(n, 60)][:30]
    limits = []
    for lim in rules.get("monthly_limits") or []:
        n = lim.get("limit")
        if not isinstance(n, int) or n < 0:
            raise ProgrammeError("A monthly limit must be a whole number")
        basis = lim.get("basis") if lim.get("basis") in ("submission_month", "decision_month") else "submission_month"
        limits.append({"group": _str(lim.get("group"), 40) or "default", "limit": n, "basis": basis})
    rules["monthly_limits"] = limits
    rewards, rkeys = [], set()
    for rw in c.get("rewards") or []:
        rw = dict(rw)
        rw["label"] = _str(rw.get("label"), 80)
        rw["stage"] = _str(rw.get("stage"), 120)
        rw["key"] = _str(rw.get("key"), 40) or _slug(rw["stage"] or rw["label"]).replace("-", "_")
        if not rw["label"] or rw["key"] in rkeys:
            raise ProgrammeError("Every reward needs a unique name")
        rkeys.add(rw["key"])
        amt = rw.get("amount_inr")
        if amt in ("", None):
            rw["amount_inr"], rw["disclosed"] = None, False
        else:
            if not isinstance(amt, (int, float)) or isinstance(amt, bool) or amt < 0:
                raise ProgrammeError(f"Amount for {rw['label']} must be a positive number or empty (not disclosed)")
            rw["amount_inr"], rw["disclosed"] = float(amt), True
        if rw.get("requires") not in OUTCOMES:
            rw["requires"] = "valid"
        rw["limit_group"] = rw.get("limit_group") or None
        rewards.append(rw)
    c["rewards"] = rewards
    c["rewards_stack"] = bool(c.get("rewards_stack", True))
    panel = list(dict.fromkeys(c.get("panel_member_ids") or []))
    if panel:
        users = {u.id: u for u in session.exec(select(User).where(User.id.in_(panel))).all()}  # this tenant only
        bad = [p for p in panel if p not in users or not users[p].is_active]
        if bad:
            raise ProgrammeError(f"Unknown or inactive panel member(s): {', '.join(bad)}")
    c["panel_member_ids"] = panel
    sla = c.setdefault("sla", {})
    wd = sla.get("working_days", 7)
    if not isinstance(wd, int) or isinstance(wd, bool) or not 1 <= wd <= 60:
        raise ProgrammeError("The decision SLA must be between 1 and 60 working days")
    sla["working_days"] = wd
    sla["confirmed"] = bool(sla.get("confirmed", False))
    hol = []
    for h in sla.get("holidays") or []:
        try:
            hol.append(date.fromisoformat(str(h)).isoformat())
        except ValueError as e:
            raise ProgrammeError(f"Holiday {h} is not a date (YYYY-MM-DD)") from e
    sla["holidays"] = sorted(set(hol))
    sla["note"] = str(sla.get("note") or "")[:600]
    sla["escalation_user_ids"] = list(sla.get("escalation_user_ids") or [])
    c.setdefault("showcase", {})
    return c


def save(session: Session, cfg: dict, actor_name: str, key: Optional[str] = None, status: str = "active",
         note: Optional[str] = None) -> InnovationProgramme:
    clean = validate_config(session, cfg)
    if status not in ("draft", "active", "closed"):
        raise ProgrammeError("Status must be draft, active or closed")
    key = key or _slug(clean["name"])
    prev = latest(session, key)
    row = InnovationProgramme(key=key, version=(prev.version + 1) if prev else 1, name=clean["name"], status=status,
                              config=clean, note=(note or "")[:300] or None, created_by=actor_name)
    session.add(row)
    session.flush()
    return row


# ------------------------------------------------------------------ people

def panel_ids(p: Optional[InnovationProgramme]) -> list[str]:
    return list((p.config or {}).get("panel_member_ids") or []) if p else []


def is_panel(p: Optional[InnovationProgramme], user_id: str) -> bool:
    return user_id in panel_ids(p)


def contributors(session: Session, idea_id: str, include_removed: bool = False) -> list[InnovationContributor]:
    rows = session.exec(select(InnovationContributor).where(InnovationContributor.idea_id == idea_id)
                        .order_by(InnovationContributor.id)).all()
    return [r for r in rows if include_removed or r.removed_at is None]


def is_contributor(session: Session, idea: Idea, user_id: str) -> bool:
    return idea.submitter_id == user_id or any(c.user_id == user_id for c in contributors(session, idea.id))


# ------------------------------------------------------------------ SLA

def add_working_days(start: date, n: int, holidays: set[str]) -> date:
    d, left = start, n
    while left > 0:
        d += timedelta(days=1)
        if d.weekday() < 5 and d.isoformat() not in holidays:
            left -= 1
    return d


def sla_view(session: Session, idea: Idea, p: Optional[InnovationProgramme]) -> Optional[dict]:
    if not p:
        return None
    sla = (p.config or {}).get("sla") or {}
    n = int(sla.get("working_days") or 7)
    start = (idea.created_at or utcnow()).date()
    due = add_working_days(start, n, set(sla.get("holidays") or []))
    first = session.exec(select(PanelDecision).where(PanelDecision.idea_id == idea.id)
                         .order_by(PanelDecision.id)).first()
    today = _today()
    decided_on = first.created_at.date() if first else None
    return {"working_days": n, "confirmed": bool(sla.get("confirmed")), "note": sla.get("note") or "",
            "submitted_on": start.isoformat(), "due_on": due.isoformat(),
            "decided_on": decided_on.isoformat() if decided_on else None,
            "met": (decided_on <= due) if decided_on else None,
            "overdue": (not first) and today > due,
            "days_left": None if first else (due - today).days}


# ------------------------------------------------------------------ scoring

def rubric(p: InnovationProgramme) -> list[dict]:
    return list((p.config or {}).get("rubric") or [])


def panel_score(p: InnovationProgramme, ratings: Optional[dict]) -> tuple[Optional[float], list[str]]:
    """(score, missing criteria). SUM(rating x weight) / 5, one decimal. None when any criterion is unrated:
    an unknown rating is reported as missing, never converted into a low rating."""
    crit = rubric(p)
    ratings = ratings or {}
    missing = [c["key"] for c in crit if ratings.get(c["key"]) in (None, "")]
    for k, v in ratings.items():
        if k not in {c["key"] for c in crit}:
            raise ProgrammeError(f"{k} is not a criterion of this programme")
        if v not in (None, "") and (isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= 5):
            raise ProgrammeError(f"Rating for {k} must be a whole number from 1 to 5")
    if missing:
        return None, missing
    return round(sum(float(c["weight"]) * ratings[c["key"]] / 5 for c in crit), 1), []


def threshold(p: InnovationProgramme) -> float:
    return float((p.config or {}).get("validity_threshold", 60))


def ai_eligibility(p: InnovationProgramme, ev) -> dict:
    """What the AI score means for the programme: advisory only. An incomplete run has no score."""
    t = threshold(p)
    if ev is None or ev.status != "done":
        return {"state": "no_assessment", "label": "No AI assessment yet", "threshold": t}
    if not (ev.rubric_version or "").startswith(RUBRIC_PREFIX + p.key + "-"):
        return {"state": "other_rubric", "label": f"AI assessment used {ev.rubric_version}, not this programme's rubric",
                "threshold": t}
    if ev.weighted_score is None:
        return {"state": "incomplete", "label": "Incomplete AI assessment: " + ", ".join(ev.missing_criteria or [])
                + " not rated", "threshold": t, "missing": ev.missing_criteria or []}
    above = ev.weighted_score >= t
    return {"state": "meets" if above else "below", "score": ev.weighted_score, "threshold": t,
            "label": (f"AI suggests {ev.weighted_score:g}/100: at or above the {t:g} threshold (the panel decides)"
                      if above else f"AI suggests {ev.weighted_score:g}/100: below the {t:g} threshold "
                                    "(not a rejection; the panel decides)")}


# ------------------------------------------------------------------ eligibility checks

def mentions_customers(p: InnovationProgramme, text: str) -> list[str]:
    names = ((p.config or {}).get("rules") or {}).get("customer_names") or []
    low = text.lower()
    return [n for n in names if re.search(rf"\b{re.escape(n.lower())}\b", low)]


def credential_hits(text: str) -> bool:
    return any(rx.search(text or "") for rx in CREDENTIAL_PATTERNS)


def decisions(session: Session, idea_id: str) -> list[PanelDecision]:
    return list(session.exec(select(PanelDecision).where(PanelDecision.idea_id == idea_id)
                             .order_by(PanelDecision.id)).all())


def has_valid(session: Session, idea_id: str) -> bool:
    """Valid once the panel said so, unless a later decision withdrew it (not eligible, duplicate, backlog,
    rejected)."""
    state = False
    for d in decisions(session, idea_id):
        if d.outcome == "valid":
            state = True
        elif d.outcome in ("not_eligible", "duplicate", "already_in_backlog", "rejected"):
            state = False
    return state


def decision_blockers(session: Session, idea: Idea, p: InnovationProgramme, outcome: str,
                      score: Optional[float], missing: list[str]) -> list[str]:
    rules = (p.config or {}).get("rules") or {}
    elig = idea.eligibility or {}
    out = []
    if outcome == "valid":
        if missing:
            out.append("Rate every criterion before marking it valid (missing: " + ", ".join(missing) + ").")
        elif score is not None and score < threshold(p):
            out.append(f"The panel score {score:g} is below the validity threshold {threshold(p):g}. "
                       "Record 'Needs revision' or 'Not eligible' instead.")
        if rules.get("require_backlog_check") and (elig.get("backlog") or {}).get("status") not in ("clear",):
            out.append("Record the backlog check first (new ideas only).")
        if rules.get("new_ideas_only") and (elig.get("backlog") or {}).get("status") == "in_backlog":
            out.append("It is already planned or in the backlog, so it does not qualify.")
        dup = (elig.get("duplicate") or {}).get("status")
        if rules.get("require_duplicate_check") and dup not in ("none", "earliest"):
            out.append("Record the duplicate check first (first in wins).")
        if rules.get("first_in_wins") and dup == "later_duplicate":
            out.append("An earlier submission of the same idea exists; the earlier one wins.")
    if outcome in NEEDS_VALID and not has_valid(session, idea.id):
        out.append("The panel has not found it valid yet.")
    if outcome in CUSTOMER_GATED and rules.get("customer_approval_required"):
        cust = elig.get("customer") or {}
        if cust.get("required") and cust.get("status") != "approved":
            out.append("It touches customer systems: record the customer's approval before a POC, pilot or rollout starts.")
    return out


# ------------------------------------------------------------------ rewards

def reward_rule(p: InnovationProgramme, key: str) -> Optional[dict]:
    return next((r for r in (p.config or {}).get("rewards") or [] if r.get("key") == key), None)


def _period(idea: Idea, basis: str, when: datetime) -> str:
    d = idea.created_at if basis == "submission_month" and idea.created_at else when
    return d.strftime("%Y-%m")


def plan_allocations(session: Session, idea: Idea, p: InnovationProgramme, rule: dict,
                     when: Optional[datetime] = None) -> list[dict]:
    """Who gets what share of one reward, applying the programme's rules: equal split among named members,
    panel members excluded, monthly limits per person. Returns rows to store (excluded rows included)."""
    when = when or utcnow()
    rules = (p.config or {}).get("rules") or {}
    people = contributors(session, idea.id)
    if not people:
        return []
    limit = next((lim for lim in rules.get("monthly_limits") or [] if lim["group"] == rule.get("limit_group")), None)
    panel = set(panel_ids(p))
    rows = []
    for c in people:
        row = {"user_id": c.user_id, "name": c.name, "status": "allocated", "excluded_reason": None,
               "period": _period(idea, limit["basis"], when) if limit else None}
        u = session.get(User, c.user_id)
        if rules.get("panel_members_ineligible") and c.user_id in panel:
            row.update(status="excluded", excluded_reason="Panel members are not eligible for rewards.")
        elif u is None or not u.is_active:
            row.update(status="excluded", excluded_reason="Not an active member of the company.")
        elif limit:
            groups = {r.get("key") for r in (p.config or {}).get("rewards") or [] if r.get("limit_group") == limit["group"]}
            used = session.exec(select(RewardAllocation).where(
                RewardAllocation.user_id == c.user_id, RewardAllocation.status == "allocated",
                RewardAllocation.period == row["period"], RewardAllocation.milestone.in_(groups))).all()
            if len(used) >= limit["limit"]:
                row.update(status="excluded", excluded_reason=(
                    f"Monthly limit reached: up to {limit['limit']} per person per month ({row['period']})."))
        rows.append(row)
    n_all = len(rows)
    eligible = [r for r in rows if r["status"] == "allocated"]
    denom = len(eligible) if rules.get("redistribute_excluded_shares") else n_all
    amount = rule.get("amount_inr")
    for r in rows:
        if r["status"] == "allocated" and denom:
            r["share"] = round(1 / denom, 4)  # team entries split rewards equally among named members
        else:
            r["share"] = 0.0
        r["amount_inr"] = (round(amount / denom, 2) if r["status"] == "allocated" and denom else 0.0) \
            if amount is not None else None
    return rows


def rewards(session: Session, idea_id: str) -> list[dict]:
    out = []
    for r in session.exec(select(InnovationReward).where(InnovationReward.idea_id == idea_id)
                          .order_by(InnovationReward.id)).all():
        allocs = session.exec(select(RewardAllocation).where(RewardAllocation.reward_id == r.id)
                              .order_by(RewardAllocation.id)).all()
        out.append({**r.model_dump(), "allocations": [a.model_dump() for a in allocs]})
    return out
