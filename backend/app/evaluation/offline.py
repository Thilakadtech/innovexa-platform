"""Offline rubric evaluator: deterministic, no API key, no network.

A transparent keyword-and-structure heuristic used when no AI provider is configured
or a provider fails. It is not a language model; the UI labels it as such. It follows
the same rubric v1 contract as live models: 1-5 ratings or Unknown, field references,
qualitative confidence, coach suggestions, strategic priorities and routing proposals.

rules-v3: reads the company profile (domains, products, priorities, constraints) and the idea
type, so growth ideas (new products, new revenue, our product, a client's product) are judged on
revenue and client value with a business case, not on internal time savings.
"""
from __future__ import annotations

import re

from ..company import DEFAULT_PROFILE, source
from ..config import GROWTH_TYPES, IDEA_TYPE_KEYS
from .schema import AIReport, BusinessCase, CriterionRating, DepartmentSuggestion, Improvements, PriorityFit, Risk

PRIORITY_RULES = {
    "priority-01": ("Productivity and efficiency",
                    ["hours", "saves", "automat", "faster", "manual", "book", "reserve", "schedul", "turnaround",
                     "speeds up", "wait time", "one-click"]),
    "priority-02": ("Cost optimisation", ["cost", "idle", "spin down", "spins down", "teardown"]),
    "priority-03": ("Quality and reliability",
                    ["test", "regression", "hotfix", "failure", "collision", "rollback", "incident", "overwrite",
                     "migration", "index"]),
    "priority-04": ("Client value and retention", ["client", "customer", "invoice", "billing", "retention", "upsell",
                                                   "end users", "policyholder", "shopper", "patient"]),
    "priority-05": ("Risk, security and compliance", ["pii", "privacy", "compliance", "audit", "mask", "security"]),
    "priority-06": ("Employee experience", ["employee", "mood", "wellbeing", "pantry", "coffee", "morale"]),
    "priority-07": ("Innovation and new revenue", [" ai ", "ai-", "machine learning", "llm", "new product", "revenue",
                                                   "subscription", "launch", "saas", "offering", "new market",
                                                   "licen", "add-on", "module"]),
}
DEPT_RULES = [
    ("Product", ["new product", "saas", "add-on", "module", "feature", "our product", "claimdesk", "shoplens"],
     "Own the product scope, roadmap fit and user research"),
    ("Sales", ["revenue", "sell", "subscription", "pricing", "upsell", "new market", "offering", "clients would pay"],
     "Validate demand and pricing with clients"),
    ("Finance", ["finance", "invoice", "billing"], "Validate the billing and invoicing impact and any cost figures"),
    ("Security", ["pii", "privacy", "compliance", "aadhaar", "mask", "audit"], "Assess privacy and compliance controls"),
    ("DevOps", ["ci/cd", "pipeline", "deploy", "staging", "container"], "Check pipeline and environment changes"),
    ("HR", ["hrms", "leave"], "Confirm HR system data use and access"),
    ("QA", ["regression", "qa ", "testers", "test environment"], "Confirm testing workflow impact"),
    ("DBA", ["sql", "migration", "database", "snapshot"], "Review database risk and data handling"),
    ("Admin", ["pantry", "floor", "furniture", "install"], "Confirm facilities, procurement and upkeep"),
]
INTEGRATIONS = ["slack", "teams", "ci/cd", "pipeline", "hrms", "calendar", "email", "billing sheet", "pull request",
                "production snapshot", "jira"]
CATEGORY_RULES = [
    ("compliance_and_risk", ["pii", "privacy", "compliance", "mask", "audit"]),
    ("employee_experience", ["coffee", "pantry", "mood", "wellbeing", "morale"]),
    ("new_product_or_service", ["new product", "client offering", "customers will pay", "market"]),
    ("technology_innovation", [" ai ", "ai-", "machine learning", "llm", "scan"]),
    ("process_improvement", ["book", "reserve", "schedul", "lock", "invoice", "leave", "manual", "saves", "automat"]),
]
# Idea type inference when the contributor did not choose one (first match wins).
TYPE_RULES = [
    ("new_revenue", ["revenue stream", "new market", "pricing", "subscription", "upsell", "resell", "new segment",
                     "monetis", "monetiz", "per-seat", "licence fee", "license fee"]),
    ("new_product", ["new product", "launch", "offer clients", "sell to", "package as", "productis", "productiz",
                     "white-label", "white label", "new service line", "new offering", "saas"]),
    ("client_improvement", ["client's", "clients'", "client app", "client portal", "client product", "for the client",
                            "for our client", "their customers", "client's customers", "client system"]),
    ("product_improvement", ["our product", "existing product", "add-on", "new module", "feature for"]),
]
TYPE_LABEL = {"internal_improvement": "internal improvement", "new_product": "new product or service",
              "new_revenue": "new revenue stream", "product_improvement": "improvement to our product",
              "client_improvement": "improvement to a client's product"}
DOMAIN_WORDS = {"Banking and financial services": ["bank", "lending", "loan", "fintech", "financial services", "bfsi"],
                "Insurance": ["insur", "claim", "policyholder", "underwrit"],
                "Retail and e-commerce": ["retail", "store", "e-commerce", "ecommerce", "shopper", "merchandis"],
                "Healthcare": ["health", "hospital", "patient", "clinic"]}
REVENUE_EVIDENCE = ["inr", "₹", "lakh", "crore", "per month", "per year", "/month", "/year", "per client", "per seat",
                    "subscription", "fee", "price", "pricing", "renewal", "would pay", "asked for", "requested"]
VAGUE_TITLES = {"app idea", "idea", "new idea", "suggestion", "improvement", ""}


def _has(text: str, words) -> list[str]:
    return [w for w in words if w in text]


def _first_sentence(t: str) -> str:
    t = t.strip()
    return (t.split(". ")[0].rstrip(".") + ".") if t else ""


def _clamp(v: float) -> int:
    return int(max(1, min(5, round(v))))


def _title_from(description: str) -> str:
    t = re.sub(r"^(we should|i think we should|i think|let'?s|maybe we could|we could)\s+", "",
               description.strip(), flags=re.I)
    words = t.rstrip(".").split()[:9]
    return " ".join(words)[:1].upper() + " ".join(words)[1:] if words else "Untitled idea"


def _idea_type(idea: dict, text: str, product_names: list[str]) -> tuple[str, bool]:
    """(type, chosen_by_contributor)."""
    if idea.get("idea_type") in IDEA_TYPE_KEYS:
        return idea["idea_type"], True
    for t, kw in TYPE_RULES:
        if _has(text, kw):
            return t, False
    if any(n in text for n in product_names):
        return "product_improvement", False
    return "internal_improvement", False


def evaluate_offline(idea: dict) -> AIReport:
    profile = idea.get("_profile") or {"version": 0, **DEFAULT_PROFILE}
    src = source(profile)
    profile_priorities = {p["id"]: p["label"] for p in profile.get("strategic_priorities") or []}
    iid = idea.get("id") or "IDEA"
    title = idea.get("title") or ""
    department = idea.get("department") or "Other"
    description = idea.get("description") or ""
    expected_impact = idea.get("expected_impact") or ""
    extra = " ".join(str(idea.get(k) or "") for k in ("problem", "solution", "affected_people", "evidence",
                                                      "target_customer", "market_opportunity", "revenue_model"))
    text = f" {title} {description} {expected_impact} {extra} ".lower()
    ref = lambda f: f"{iid}.{f}"  # noqa: E731
    desc_words = len((description + " " + extra).split())
    numbers = re.findall(r"~?(?:inr\s*|₹\s*)?\d+(?:[.,]\d+)?\s*(?:%|hours?|hrs?|days?|minutes?|/week|/month|lakh|crore|"
                         r"clients?|customers?|users?|insurers?|retailers?)?", expected_impact.lower())
    quantified = bool([n for n in numbers if n.strip()])
    own_products = {str(x.get("name", "")).lower(): str(x.get("name", "")) for x in profile.get("products_services") or []
                    if len(str(x.get("name", "")).split()) == 1}  # own named products, e.g. ClaimDesk
    product_names = list(own_products)
    idea_type, type_chosen = _idea_type(idea, text, product_names)
    growth = idea_type in GROWTH_TYPES
    domains = [d for d in profile.get("domains") or [] if _has(text, DOMAIN_WORDS.get(d, [d.lower()]))]
    products_hit = [n for n in product_names if n in text]
    company_fit = bool(domains or products_hit)
    revenue_evidence = bool(_has(text, REVENUE_EVIDENCE)) or bool(idea.get("revenue_model"))
    matched = {pid: _has(text, kw) for pid, (_, kw) in PRIORITY_RULES.items() if pid in profile_priorities}
    priorities = [pid for pid, words in matched.items() if words]
    if growth and "priority-07" in profile_priorities and idea_type in ("new_product", "new_revenue") \
            and "priority-07" not in priorities:
        priorities.append("priority-07")
    if growth and "priority-04" in profile_priorities and idea_type in ("client_improvement", "product_improvement") \
            and "priority-04" not in priorities:
        priorities.append("priority-04")
    integrations = _has(text, INTEGRATIONS)
    category = next((c for c, kw in CATEGORY_RULES if _has(text, kw)), "other")
    if idea_type == "new_product":
        category = "new_product_or_service"
    elif idea_type == "new_revenue" or (growth and category in ("other", "process_improvement")):
        category = "business_expansion"
    privacy = bool(_has(text, ["pii", "customer", "aadhaar", "pan/", "personal"]))
    production = "production" in text
    uses_ai = bool(re.search(r"\bai\b|machine learning|llm", text))
    auto_action = bool(_has(text, ["auto-release", "auto release", "spins down", "spin down", "teardown", "blocks deploy"]))
    physical = bool(_has(text, ["install", "machine", "furniture", "pantry"])) and not integrations
    multi_team = bool(_has(text, ["squads", "teams", "finance", "developers and testers", "across"]))
    employee_exp = category == "employee_experience"
    # Wellbeing ideas often state benefits qualitatively; that alone is not vagueness (fair consideration).
    vague = desc_words < 15 or title.strip().lower() in VAGUE_TITLES \
        or (not quantified and len(expected_impact.split()) < 4 and not employee_exp)
    claim = f'the contributor claims "{expected_impact.strip()}"' if expected_impact.strip() else "no benefit is stated"
    pol = lambda pid: f"{src}.{pid}"  # noqa: E731
    company_ref = f"{src}.company"
    fit_txt = ", ".join(domains + [own_products[n] for n in products_hit])
    company = re.sub(r"\s*\(.*?\)", "", profile.get("name") or "the company")

    # ---- ratings (5 = most favourable; None = Unknown) ----
    if vague:
        impact, impact_conf = None, "low"
        impact_why = f"Benefit cannot be sized: {claim}, with no baseline or scope."
    elif employee_exp:
        impact, impact_conf = (3 if quantified else 2), "low"
        impact_why = f"Local employee-experience benefit; {claim}. Judged on wellbeing value, not revenue."
    else:
        impact = 3 + (1 if quantified else 0) + (1 if quantified and multi_team and len(priorities) >= 2 else 0)
        impact_conf = "medium" if quantified else "low"
        impact_why = (f"Recurring benefit if {claim} holds; unverified until measured." if quantified else
                      f"Benefit is stated qualitatively ({claim}).")
    align = {0: 1, 1: 3, 2: 4}.get(len(priorities), 5)
    names = [profile_priorities.get(p, PRIORITY_RULES[p][0]) for p in priorities]
    def _why_priority(pid: str, name: str) -> str:
        words = ", ".join(f'"{w.strip()}"' for w in (matched.get(pid) or [])[:3])
        return f'"{name}" (the idea mentions {words})' if words else f'"{name}" (follows from its type: {TYPE_LABEL[idea_type].lower()})'
    rule = "Rule: no match = 1/5, one = 3/5, two = 4/5, three or more = 5/5"
    align_why = (f"Judged against the company's strategic priorities. Supports "
                 + "; ".join(_why_priority(p, n) for p, n in zip(priorities, names))
                 + f". {len(priorities)} matched. {rule}."
                 if names else f"Judged against the company's strategic priorities: none is mentioned or implied by the idea. {rule}.")
    feas = 5 if physical else 4 - (1 if len(integrations) >= 2 else 0) - (1 if uses_ai else 0)
    feas_why = ("Simple procurement and setup; no software integration." if physical else
                (f"Needs integration with {', '.join(integrations)}." if integrations else
                 "No integrations named; approach plausible but untested." if not vague else
                 "Approach plausible, but the target system is not named.")
                + (" AI output quality must be validated." if uses_ai else ""))
    if vague:
        cost, cost_conf, cost_why = None, "low", "No cost, effort or baseline given, so value for money is Unknown."
    else:
        cost = 3 if (physical or not quantified or len(integrations) >= 2) else 4
        cost_conf = "low"
        cost_why = ("One-off purchase plus recurring supplies; value is qualitative." if physical else
                    "Plausible value relative to likely cost; no cost estimate provided (assumption).")
    effort = 4 if physical else _clamp(4 - max(0, len(integrations) - 1) - (1 if uses_ai else 0))
    effort_why = ("Low effort: purchase and install." if physical else
                  f"Effort grows with {len(integrations)} integration(s); no estimate provided." if integrations else
                  "Effort unclear; no estimate provided.")
    risk = 5 if physical else _clamp(5 - (2 if privacy else 0) - (1 if production else 0) - (1 if uses_ai else 0)
                                     - (1 if auto_action else 0))
    risk_bits = list(filter(None, [
        "handles personal or customer data" if privacy else "",
        "touches production systems or data" if production else "",
        "AI-generated output can be wrong" if uses_ai else "",
        "automatic actions could interrupt active work" if auto_action else "",
    ]))
    risk_why = ("Risks: " + "; ".join(risk_bits) + ".") if risk_bits else "Low operational and compliance risk identified."

    # ---- growth ideas: judged on revenue and client value, against the company profile ----
    impact_refs = [ref("expected_impact")] + ([ref("description")] if multi_team else [])
    align_refs = [pol(p) for p in priorities[:3]] + [ref("description")]
    feas_refs, cost_refs, risk_refs = [ref("description")], [ref("expected_impact")], [ref("description")]
    kind = TYPE_LABEL[idea_type]
    if growth:
        value = {"new_product": "revenue and market potential", "new_revenue": "new revenue potential",
                 "product_improvement": "value to the product's users and revenue retention",
                 "client_improvement": "value to the client and its end users, and account growth"}[idea_type]
        if vague:
            impact, impact_conf = None, "low"
            impact_why = f"A {kind}, but its {value} cannot be judged yet: {claim}, with no customer or scope."
        else:
            impact = 3 + (1 if quantified else 0) + (1 if quantified and company_fit else 0)
            impact_conf = "medium" if quantified and company_fit else "low"
            impact_why = (f"Judged on {value}: {claim} (self-reported, unverified)."
                          + (f" Builds on the company's existing {fit_txt}." if company_fit else ""))
        if company_fit:
            align = min(5, align + 1)
            align_why += f" Plus one level: it builds on {company}'s {fit_txt} (company profile)."
            align_refs.append(company_ref)
        else:
            align = max(1, align - 1)
            align_why += " Minus one level: it is outside the domains and products in the company profile."
            align_refs.append(company_ref)
        if idea_type in ("new_product", "new_revenue"):
            feas -= 1
            feas_why += (" Selling it needs go-to-market work; the profile notes there is no dedicated product "
                         "sales team yet (account managers sell to existing clients).")
            feas_refs.append(company_ref)
        elif not company_fit:
            feas -= 1
            feas_why += " Not an area the company profile lists as a current capability."
            feas_refs.append(company_ref)
        if vague:
            cost, cost_conf = None, "low"
            cost_why = "Return on investment is Unknown: no customer, pricing or cost information."
        elif not revenue_evidence and idea_type in ("new_product", "new_revenue"):
            cost, cost_conf = None, "low"
            cost_why = ("Return on investment is Unknown: no pricing, demand or revenue evidence yet "
                        "(not a low score; ask for it).")
        else:
            cost, cost_conf = (4 if revenue_evidence and company_fit else 3), "low"
            cost_why = ("Plausible return: " + ("the submission gives revenue or demand signals"
                        if revenue_evidence else "value to an existing client or product is likely")
                        + "; no build cost estimate yet (assumption).")
        market_risk = idea_type in ("new_product", "new_revenue")
        client_risk = idea_type == "client_improvement"
        risk = _clamp(risk - (1 if market_risk else 0) - (1 if client_risk and not privacy else 0))
        extra_risk = ["clients may not adopt or pay for it" if market_risk else "",
                      "changes a client's system under contract" if client_risk else ""]
        risk_bits = risk_bits + [b for b in extra_risk if b]
        risk_why = ("Risks: " + "; ".join(risk_bits) + ".") if risk_bits else "Low risk identified."
        if client_risk:
            risk_refs.append(company_ref)

    crit = [
        CriterionRating(key="impact", rating=impact, rationale=impact_why, confidence=impact_conf,
                        references=impact_refs),
        CriterionRating(key="alignment", rating=align, rationale=align_why,
                        confidence="medium" if priorities else "low", references=align_refs),
        CriterionRating(key="feasibility", rating=_clamp(feas), rationale=feas_why,
                        confidence="low" if vague else "medium", references=feas_refs),
        CriterionRating(key="cost_effectiveness", rating=cost, rationale=cost_why, confidence=cost_conf,
                        references=cost_refs),
        CriterionRating(key="effort", rating=effort, rationale=effort_why, confidence="low",
                        references=[ref("description")]),
        CriterionRating(key="risk", rating=risk, rationale=risk_why, confidence="medium",
                        references=risk_refs),
    ]

    risks = []
    if privacy:
        risks.append(Risk(risk="Personal or customer data exposure", mitigation="Least-privilege access, audit logging and a privacy review before pilot"))
    if production:
        risks.append(Risk(risk="Mistakes affect production systems or data", mitigation="Start read-only or in shadow mode, with rollback"))
    if uses_ai:
        risks.append(Risk(risk="False positives/negatives from AI output", mitigation="Keep a human reviewer in the loop and track precision on a labelled sample"))
    if auto_action:
        risks.append(Risk(risk="Automatic release or teardown interrupts active work", mitigation="Check for active jobs and notify owners before acting"))
    if len(integrations) >= 2:
        risks.append(Risk(risk="Integration effort is underestimated", mitigation="Prototype against one system first"))
    if physical:
        risks.append(Risk(risk="Ongoing supply and maintenance cost", mitigation="Agree an owner and a monthly budget"))
    if growth and idea_type in ("new_product", "new_revenue"):
        risks.append(Risk(risk="Clients do not adopt or pay for it",
                          mitigation="Get written interest or a paid pilot from 2-3 existing clients before building"))
    if idea_type == "client_improvement":
        risks.append(Risk(risk="Change falls outside the client contract or affects their users",
                          mitigation="Agree scope, data handling and acceptance with the client account owner first"))
    if not risks:
        risks.append(Risk(risk="Low adoption", mitigation="Pilot with one team and collect feedback"))

    metrics = [f"Measure the baseline, then track the claimed {n.strip()} improvement" for n in numbers[:2] if n.strip()]
    if "cost" in text:
        metrics.append("Monthly cloud spend for the affected environments (cost saving, not time saving)")
    if _has(text, ["hours", "time", "faster", "turnaround"]):
        metrics.append("Hours per month spent on the task, before and after (capacity released, not cash)")
    if employee_exp:
        metrics.append("Pulse-survey satisfaction score and usage count before and after")
    if idea_type in ("new_product", "new_revenue"):
        metrics += ["Number of clients agreeing to a paid pilot", "Monthly recurring revenue after 6 months (INR)"]
    elif idea_type == "product_improvement":
        metrics += ["Feature adoption among active product customers", "Renewal rate of product customers"]
    elif idea_type == "client_improvement":
        metrics += ["Client satisfaction (CSAT or NPS) for the account", "Change in the client's target KPI"]
    if not metrics:
        metrics.append("Define one measurable outcome with a baseline before starting")

    missing, questions = [], []
    if uses_ai and "test" in text:
        missing += ["Target codebase or repository for the generated tests",
                    "Current effort spent writing unit tests today (baseline hours)",
                    "Validation method for generated tests (code review, coverage target or mutation testing)"]
        questions += ["Which codebase or repository should this start with?",
                      "How many hours per month does the team spend writing unit tests today?",
                      "How will generated tests be validated before they are trusted?"]
    elif vague:
        missing += ["Concrete scope: which system, team or codebase", "Current baseline (time, cost or defects)",
                    "How success would be validated"]
        questions += ["Which system, team or codebase is this for?", "What is the current baseline (time, cost, defects)?",
                      "What would success look like in numbers after 3 months?"]
    if not quantified:
        missing.append("Quantified benefit and baseline")
        if not vague:
            questions.append("Can you estimate the benefit in hours, cost or incidents?")
    if growth:
        if not idea.get("target_customer"):
            missing.append("Target customer: which clients or users, and how many")
            questions.append("Which clients or users is this for, and have any of them asked for it?")
        if idea_type in ("new_product", "new_revenue") and not revenue_evidence:
            missing.append("Pricing or revenue model and evidence of demand")
            questions.append("How would we charge for it, and what would a client pay?")
        if idea_type in ("new_product", "new_revenue") and not idea.get("market_opportunity"):
            missing.append("Competing products or alternatives clients use today")
    missing.append("Implementation cost estimate (total anticipated spend)")

    mvp = {
        "business_expansion": "Offer it to two or three existing clients as a priced pilot.",
        "process_improvement": "Pilot with one team and one environment for 4 weeks, measuring before and after.",
        "technology_innovation": "Run in advisory mode on one repository or system for 4 weeks; a human makes every final call.",
        "compliance_and_risk": "Cover the highest-risk fields in one dataset first and verify with a sample audit.",
        "employee_experience": "Trial for one month on one floor and run a short before/after pulse survey.",
        "new_product_or_service": "Validate demand with three client conversations before building.",
        "other": "Define a 4-week experiment with one owner and one measurable outcome.",
    }[category]
    mvp = {"new_product": "Validate demand with three existing clients and a clickable prototype before building; "
                          "aim for one paid pilot.",
           "new_revenue": "Offer it to two or three existing clients as a priced pilot for one quarter.",
           "product_improvement": "Ship it behind a flag to a few product customers for 4 weeks and track adoption.",
           "client_improvement": "Agree a small pilot with one client account, with an acceptance KPI, for 4-6 weeks.",
           }.get(idea_type, mvp)
    if vague:
        mvp = "Clarify the scope first (which codebase or team), then " + mvp[0].lower() + mvp[1:]

    depts = [department]
    for d, kw, resp in DEPT_RULES:
        if d not in depts and _has(text, kw):
            depts.append(d)
    if idea_type in ("new_product", "new_revenue"):
        for d in ("Product", "Sales", "Finance"):
            if d not in depts:
                depts.append(d)
    resp_for = {d: r for d, _, r in DEPT_RULES}
    if growth:
        resp_for["Finance"] = "Validate the business case, pricing and cost figures"
    kw_for = {d: kw for d, kw, _ in DEPT_RULES}
    suggested_departments = [DepartmentSuggestion(
        department=d,
        reason=("Contributor's department and likely implementer." if d == department else
                (f"The idea mentions {', '.join(_has(text, kw_for[d])[:2])}." if _has(text, kw_for.get(d, []))
                 else f"Growth ideas need a {d} view.")),
        responsibility=("Confirm feasibility, scope and owner" if d == department else resp_for.get(d, "Review impact")))
        for d in depts]

    assumptions = [f"Contributor estimate is accurate (self-reported): {expected_impact.strip()}"] if quantified else []
    assumptions.append(f"The {department} team will own and adopt the solution")
    suggested_title = _title_from(description) if title.strip().lower() in VAGUE_TITLES else title.strip()
    problem = idea.get("problem") or (
        "Not stated clearly yet: the affected codebase or team and today's cost are unknown." if vague else
        f"Today the benefit described is not achieved: {claim} (unverified).")
    solution = idea.get("solution") or _first_sentence(description)
    business_case = None
    if growth:
        business_case = BusinessCase(
            target_customer=idea.get("target_customer") or (
                f"Existing clients in {', '.join(domains)} (assumption)" if domains else
                "Not stated: name the clients or users"),
            market_opportunity=idea.get("market_opportunity") or (
                f"{claim[0].upper() + claim[1:]}. No market data given; demand is unverified."),
            revenue_potential=(idea.get("revenue_model") or (
                "Signals in the submission: " + ", ".join(_has(text, REVENUE_EVIDENCE)[:3]) + " (unverified)."
                if revenue_evidence else "Unknown: no pricing or demand evidence yet.")),
            client_impact=("Improves the client's product for its end users; " if idea_type == "client_improvement"
                           else "") + (f"benefit claimed: {expected_impact.strip()}" if expected_impact.strip()
                                       else "benefit to clients not stated"),
            company_fit=(f"Builds on {fit_txt} from the company profile." if company_fit else
                         "Not clearly linked to the company's current domains or products.")
                        + (" Go-to-market needs a plan (no dedicated product sales team)."
                           if idea_type in ("new_product", "new_revenue") else ""),
            key_assumptions=[a for a in [
                "Existing clients will pay for it" if idea_type in ("new_product", "new_revenue") else "",
                "The client agrees to the change and its cost" if idea_type == "client_improvement" else "",
                "Users of the product want this feature" if idea_type == "product_improvement" else "",
                f"The claimed benefit holds: {expected_impact.strip()}" if expected_impact.strip() else "",
            ] if a],
            validation_steps=[s for s in [
                "Interview three target clients about the problem and willingness to pay"
                if idea_type in ("new_product", "new_revenue") else "",
                "Confirm with the account manager that the client wants this" if idea_type == "client_improvement" else "",
                "Check product analytics or support tickets for demand" if idea_type == "product_improvement" else "",
                "Estimate build and run cost with Finance before committing",
            ] if s])
    if growth and not type_chosen:
        assumptions.append(f"Read as a {kind} (the contributor did not choose a type)")
    clarity = "vague" if vague else ("clear" if quantified and desc_words >= 20 else "partly_clear")
    return AIReport(
        idea_type=idea_type,
        business_case=business_case,
        category=category,
        summary=f"{department} proposes: {suggested_title}. " + _first_sentence(description),
        strategic_priorities=[PriorityFit(priority_id=p, rationale=f"Mentions {', '.join(_has(text, PRIORITY_RULES[p][1])[:3]).strip()}.")
                              for p in priorities],
        criteria=crit,
        suggested_departments=suggested_departments,
        benefits=([expected_impact.strip()] if expected_impact.strip() else []) + [f"Supports {n}" for n in names[:2]],
        beneficiaries=([f"Clients in {', '.join(domains)}" if domains else "Target clients (to confirm)"]
                       if growth else []) + [department] + (["Other delivery teams"] if multi_team else []),
        assumptions=assumptions,
        missing_information=missing,
        risks=risks,
        improvements=Improvements(suggested_title=suggested_title, suggested_problem=problem,
                                  suggested_solution=solution, mvp_scope=mvp, success_metrics=metrics,
                                  edge_cases=[r.risk for r in risks[:2]], clarifying_questions=questions),
        uncertainty=("Scope and baseline are unknown, so impact and value cannot be rated." if vague else
                     "Benefit figures are the contributor's own estimate and have not been measured."
                     if quantified else "No quantified benefit, so impact is a qualitative judgement."),
        confidence="low" if vague else ("medium" if quantified else "low"),
        recommended_next_step=("Ask the contributor the clarifying questions before deciding." if vague else
                               "Validate demand with two or three existing clients before investing in a build."
                               if idea_type in ("new_product", "new_revenue") else
                               "Agree a small pilot with the client account owner and an acceptance KPI."
                               if idea_type == "client_improvement" else
                               "Consider a limited pilot and validate the claimed impact against a baseline."
                               if quantified else "Ask for a measurable outcome, then consider a small trial."),
        clarity=clarity,
    )
