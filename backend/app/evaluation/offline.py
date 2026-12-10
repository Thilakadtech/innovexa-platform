"""Offline rubric evaluator: deterministic, no API key, no network.

A transparent keyword-and-structure heuristic used when no AI provider is configured
or a provider fails. It is not a language model; the UI labels it as such. It follows
the same rubric v1 contract as live models: 1-5 ratings or Unknown, field references,
qualitative confidence, coach suggestions, strategic priorities and routing proposals.

rules-v4 (assessment engine v2): also reads the idea's attached documents; matches the company's OWN
priorities by their label and detail (rules-v3 assumed the demo company's priority ids, so another company's
"priority-01" could be matched with the wrong words); never claims more than moderate alignment (keyword
matches show relevance of words, not of outcomes); adds idea understanding, alignment class and a problem-
validation view that never claims a problem is proven; flags personal-calendar or account access as a risk.

rules-v3: reads the company profile (domains, products, priorities, constraints) and the idea
type, so growth ideas (new products, new revenue, our product, a client's product) are judged on
revenue and client value with a business case, not on internal time savings.
"""
from __future__ import annotations

import re

from ..company import DEFAULT_PROFILE, source
from ..config import GROWTH_TYPES, IDEA_TYPE_KEYS, INNOVATION_TEXT_FIELDS
from .schema import (VALUE_TYPE_LABELS, ValueAssessment, ValueItem, PLAUSIBLE_NOT_ESTABLISHED, AIReport, Alternative, BusinessCase, Claim, CriterionRating,
                     DepartmentSuggestion, IdeaUnderstanding, Improvements, PriorityAlignment, PriorityFit,
                     ProblemValidationView, Risk, StrategicAlignment, ValidatorSuggestion)

# Theme words for matching ANY company's priorities by what their label says (rules-v4).
THEMES = {
    "employee": ["employee", "staff", "wellbeing", "well-being", "work-life", "work life", "morale", "burnout", "stress",
                 "engagement", "retention", "personal", "family", "health"],
    "capability": ["training", "learning", "skill", "upskill", "mentor", "career"],
    "ai": [" ai ", "ai-", "artificial intelligence", "machine learning", "llm", "assistant", "chatbot", "claude", "gpt",
           "copilot", "gemini"],
    "automation": ["automat", "auto-", "workflow", "bot "],
    "efficien": ["hours", "saves", "faster", "manual", "turnaround", "throughput", "productiv", "cycle time"],
    "productiv": ["hours", "saves", "faster", "manual", "turnaround", "throughput", "productiv"],
    "cost": ["cost", "spend", "budget", "idle", "licen", "savings"],
    "quality": ["defect", "regression", "incident", "failure", "rework", "bug"],
    "reliab": ["outage", "incident", "uptime", "sla", "failure"],
    "client": ["client", "customer", "account", "renewal", "nps", "csat"],
    "customer": ["client", "customer", "end users", "nps", "csat"],
    "security": ["security", "pii", "privacy", "access control", "vulnerab"],
    "compliance": ["compliance", "audit", "regulat", "gdpr", "dpdp"],
    "risk": ["risk", "compliance", "security", "privacy"],
    "innovation": ["new product", "prototype", "innovat", "platform", "accelerator"],
    "revenue": ["revenue", "pricing", "subscription", "upsell", "new market", "monetis", "monetiz"],
    "engineering": ["engineering", "platform", "api", "architecture", "framework", "accelerator"],
    "digital": ["digital", "platform", "cloud", "app"],
}
STOP = {"and", "the", "for", "with", "our", "from", "into", "more", "less", "that", "this", "their", "across", "through"}


def priority_keywords(p: dict) -> list[str]:
    """Words that suggest an idea touches this company priority. For a label matching one of the demo rules
    (rules-v3), those exact keywords are used, so the demo company's results are unchanged."""
    label = str(p.get("label") or "").lower()
    for _pid, (name, kw) in PRIORITY_RULES.items():
        if name.lower() == label:
            return list(kw)
    words: list[str] = []
    for theme, kw in THEMES.items():
        if theme in label:
            words += kw
    text = f"{label} {str(p.get('detail') or '').lower()}"
    words += [w for w in re.findall(r"[a-z][a-z\-]{4,}", text) if w not in STOP and not any(w in k for k in words)]
    return list(dict.fromkeys(words))


VALIDATORS = [  # (theme words in the idea, who validates, why)
    (["employee", "staff", "wellbeing", "work-life", "personal", "family", "health", "morale"], "HR",
     "Employee-experience problem: HR can confirm whether employees report it and how widely"),
    (["pii", "privacy", "personal data", "calendar", "access", "security", "confidential"], "Information Security",
     "Access to personal or company data and accounts needs a security and privacy review"),
    (["cost", "revenue", "inr", "₹", "budget", "pricing", "invoice"], "Finance", "Financial claims need Finance validation"),
    (["integration", "api", "architecture", "deploy", "pipeline", "database", "calendar tool"], "Engineering / IT",
     "Technical dependencies and tool access need an engineering view"),
    (["client", "customer"], "Customer-facing business owner", "Customer problems need confirmation from the account owner"),
    (["manual", "process", "turnaround", "hours", "approval", "booking"], "Process owner / Department head",
     "Process inefficiency claims need the process owner's data"),
]
RULE_WORDS = re.compile(r"\b(only|never|do not|don't|must|before|after|approve|approval|no overlap|overlap|each|every|"
                        r"split|recurring|verify|summari[sz]e|confirm)\b", re.I)


def key_elements(description: str, docs: list[dict]) -> list[str]:
    """Extractive: sentences from the documents that state steps or rules (no AI, no paraphrase). Lines wrapped
    by the PDF layout are joined first, so a rule is not cut in half."""
    out: list[str] = []
    for d in docs:
        text = re.sub(r"(?<![.!?:])\n(?=[a-z(])", " ", d.get("text") or "")  # re-join wrapped lines
        for chunk in re.split(r"\n+", text):
            for sent in re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", chunk).strip(" -•\t")):
                if 30 <= len(sent) <= 240 and RULE_WORDS.search(sent) and sent not in out and not sent.endswith("?"):
                    out.append(sent)
                if len(out) >= 10:
                    return out
    if not out and description:
        out = [s.strip() for s in re.split(r"(?<=[.!?])\s+", description) if len(s.strip()) > 20][:5]
    return out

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
    extra += " " + " ".join(str(idea.get(k) or "") for k in INNOVATION_TEXT_FIELDS if k not in ("demo_link", "repo_link"))
    docs = idea.get("_documents") or []
    doc_text = " ".join(str(d.get("text") or "") for d in docs)
    field_text = f" {title} {description} {expected_impact} {extra} ".lower()  # the employee's own words
    text = f"{field_text} {doc_text} ".lower()
    permitted = set(idea.get("_permitted") or [])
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
    by_id = {p["id"]: p for p in profile.get("strategic_priorities") or [] if p.get("id")}
    # Alignment is judged on the employee's own description of the outcome, not on every word of a how-to document.
    matched = {pid: _has(field_text, priority_keywords(p)) for pid, p in by_id.items()}
    priorities = [pid for pid, words in matched.items() if words]
    def _by_label(name: str) -> str | None:
        return next((pid for pid, p in by_id.items() if str(p.get("label", "")).lower() == name.lower()), None)
    innov, client_pr = _by_label(PRIORITY_RULES["priority-07"][0]), _by_label(PRIORITY_RULES["priority-04"][0])
    if growth and innov and idea_type in ("new_product", "new_revenue") and innov not in priorities:
        priorities.append(innov)
    if growth and client_pr and idea_type in ("client_improvement", "product_improvement") and client_pr not in priorities:
        priorities.append(client_pr)
    integrations = _has(text, INTEGRATIONS)
    category = next((c for c, kw in CATEGORY_RULES if _has(text, kw)), "other")
    if idea_type == "new_product":
        category = "new_product_or_service"
    elif idea_type == "new_revenue" or (growth and category in ("other", "process_improvement")):
        category = "business_expansion"
    privacy = bool(_has(text, ["pii", "customer", "aadhaar", "pan/", "personal data", "personal information"]))
    account_access = bool(_has(text, ["calendar", "inbox", "mailbox", "google account", "outlook", "connected account"]))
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
    names = [profile_priorities.get(p, p) for p in priorities]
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
                                     - (1 if auto_action else 0) - (1 if account_access and not privacy else 0))
    risk_bits = list(filter(None, [
        "handles personal or customer data" if privacy else "",
        "touches production systems or data" if production else "",
        "AI-generated output can be wrong" if uses_ai else "",
        "automatic actions could interrupt active work" if auto_action else "",
        "needs access to personal calendars or accounts (permissions, privacy, company data)" if account_access else "",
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
    if account_access:
        risks.append(Risk(risk="Access to personal calendars or accounts exposes private or company information",
                          mitigation="Least-privilege, revocable access; explicit consent; no changes without the person's approval"))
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
    problem_text = idea.get("problem") or (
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
    crit += _programme_criteria(idea, profile, field_text, ref, vague, multi_team, clarity, crit)
    rubric_keys = {c.get("key") for c in (profile.get("rubric") or [])}
    if rubric_keys & {c.key for c in crit}:  # rate only the pinned rubric's criteria (others would be "unknown")
        crit = [c for c in crit if c.key in rubric_keys]
    doc_refs = [d["id"] for d in docs if d.get("id")]
    if permitted:  # cite only sources that exist in this run (empty fields are not sources)
        for c in crit:
            c.references = [r for r in c.references if r in permitted]
            if c.key in ("impact", "feasibility", "risk"):
                c.references += [r for r in doc_refs[:2] if r not in c.references]
    understanding, alignment, problem = _v4_sections(idea, profile, text, description, docs, priorities, matched,
                                                    by_id, permitted, iid, department)
    for c in crit:
        if c.rating is None:
            c.missing_evidence = ["Evidence the sources do not give: see the rationale"]
        if c.key == "impact":
            c.missing_evidence = list(dict.fromkeys(c.missing_evidence + problem.missing_evidence[:2]))
            c.assumptions = ["A potential benefit, not an achieved one"]
        if c.key == "alignment":
            c.assumptions = ["Offline rules match words in the idea, not its outcomes; a reviewer should confirm"]
    alts = [Alternative(title="Run a small voluntary pilot first",
                        description="Test the proposal with a few volunteers for 4 weeks and measure demand and benefit "
                                    "before any wider rollout.",
                        why="Validates the problem and the benefit cheaply", changes_scope=True)]
    return AIReport(
        idea_understanding=understanding,
        strategic_alignment=alignment,
        problem_validation=problem,
        idea_type=idea_type,
        business_case=business_case,
        category=category,
        summary=f"{department} proposes: {suggested_title}. " + _first_sentence(description),
        # Words actually matched for this company's own priority (ids beyond the demo rules, e.g. priority-08,
        # used to raise KeyError and fail the whole assessment).
        strategic_priorities=[PriorityFit(priority_id=p, rationale="Mentions " + ", ".join(
                                  w.strip() for w in (matched.get(p) or [])[:3]) + ".")
                              for p in priorities],
        criteria=crit,
        suggested_departments=suggested_departments,
        benefits=([expected_impact.strip()] if expected_impact.strip() else []) + [f"Supports {n}" for n in names[:2]],
        beneficiaries=([f"Clients in {', '.join(domains)}" if domains else "Target clients (to confirm)"]
                       if growth else []) + [department] + (["Other delivery teams"] if multi_team else []),
        assumptions=assumptions,
        missing_information=missing,
        risks=risks,
        improvements=Improvements(suggested_title=suggested_title, suggested_problem=problem_text,
                                  suggested_solution=solution, mvp_scope=mvp, success_metrics=metrics,
                                  edge_cases=[r.risk for r in risks[:2]], clarifying_questions=questions,
                                  what_changed=("Kept your wording; added a problem statement" if not idea.get("problem")
                                                else "No change to your wording"),
                                  why="A clear problem statement helps reviewers judge impact and plan validation.",
                                  changes_scope=False, alternatives=alts),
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
        value_assessment=_value(idea, field_text, ref, permitted, idea_type, growth, quantified, multi_team, vague,
                                department),
    )


def _v4_sections(idea, profile, text, description, docs, priorities, matched, by_id, permitted, iid, department):
    """Idea understanding, alignment class and problem-validation view (rules-v4). Conservative by design."""
    has_docs = bool(docs)
    probs = [p for p in idea.get("_problems") or [] if p.get("kind") == "problem_statement"]
    pev = [p for p in idea.get("_problems") or [] if p.get("kind") == "problem_evidence"]

    def _line(src: dict, key: str) -> str:
        m = re.search(rf"^{key}: (.+)$", src.get("text") or "", re.M)
        return m.group(1).strip() if m else ""
    linked_stmt = "; ".join(x for x in (_line(p, "What hurts") for p in probs) if x)
    problem_stmt = linked_stmt or idea.get("problem") or (_first_sentence(description) if description else "Not stated")
    understanding = IdeaUnderstanding(
        summary=(description.strip()[:600] or idea.get("title") or "")
                + (f" Supported by {len(docs)} attached document(s)." if has_docs else ""),
        problem_statement=problem_stmt,
        intended_users=idea.get("affected_people") or "Not stated explicitly",
        proposed_solution=idea.get("solution") or _first_sentence(description) or "Not stated",
        key_elements=key_elements(description, docs),
        expected_outcomes=[idea["expected_impact"]] if idea.get("expected_impact") else [],
    )
    src = source(profile)
    if not by_id:
        cls = "insufficient_context"
        expl = "The company profile has no strategic priorities, so alignment cannot be judged."
    elif not priorities:
        cls, expl = "none", "No company priority is mentioned or implied by the idea's text."
    else:
        cls = "moderate" if len(priorities) >= 2 else "weak"
        expl = ("Possible relevance to " + ", ".join(f'"{by_id[p].get("label", p)}"' for p in priorities if p in by_id)
                + ". Offline rules match words, not outcomes, so this is at most moderate; a reviewer or live model "
                  "should confirm whether the proposed outcome supports each priority.")
    pas = [PriorityAlignment(priority_id=p, connection="indirect",
                             rationale="The idea mentions " + ", ".join(f'"{w.strip()}"' for w in (matched.get(p) or [])[:3])
                                       + " (word match only)." if matched.get(p) else "Follows from the idea type.",
                             references=[r for r in [f"{src}.{p}"] if not permitted or r in permitted])
           for p in priorities if p in by_id]
    alignment = StrategicAlignment(classification=cls, explanation=expl, priorities=pas)

    evidence = []
    for f in ("problem", "description", "evidence"):
        r = f"{iid}.{f}"
        if idea.get(f) and (not permitted or r in permitted):
            evidence.append(Claim(statement=f"The employee states: {_first_sentence(str(idea[f]))[:240]}",
                                  kind="employee_claim", references=[r]))
    for p in probs:
        ok = p.get("status") in ("validated", "partially_validated")
        evidence.append(Claim(statement=f"{p.get('label')}: {(_line(p, 'What hurts') or '')[:220]}"
                                        + (" An authorised person has validated this problem." if ok else
                                           " Filed with evidence; not yet validated by an authorised person."),
                              kind="supporting_evidence" if ok else "employee_claim", references=[p["id"]]))
    for e in pev:
        ok = "validated by an authorised" in (e.get("status") or "")
        evidence.append(Claim(statement=f"{e.get('label')}: {(e.get('text') or '')[:200]}",
                              kind="supporting_evidence" if ok else "employee_claim", references=[e["id"]]))
    for d in docs:
        evidence.append(Claim(statement=f"{d.get('label', 'An attached document')} describes the proposal; it shows the "
                                        "approach was designed, not that the problem currently exists in the company.",
                              kind="employee_claim", references=[d["id"]]))
    for e in idea.get("_company_evidence") or []:
        evidence.append(Claim(statement=f"{e['label']} ({e.get('status') or 'unverified'}) may be relevant; a reviewer "
                                        "should check whether it concerns this problem.",
                              kind="supporting_evidence", references=[e["id"]]))
    for v in idea.get("_validations") or []:
        evidence.append(Claim(statement=f"{v['label']}: {v.get('text', '')[:200]}",
                              kind="company_verified" if v.get("status") in ("validated", "partially_validated") else
                              ("contradictory_evidence" if v.get("status") == "disputed" else "supporting_evidence"),
                              references=[v["id"]]))
    validators = [ValidatorSuggestion(who=w, why=why) for kw, w, why in VALIDATORS if _has(text, kw)][:3] or \
        [ValidatorSuggestion(who=f"{department} department head", why="Can confirm whether the problem occurs and matters")]
    who = [v.who for v in validators]
    missing = ["Evidence that the problem occurs in this company beyond the employee's own description",
               "How often it occurs and how many people it affects", "Current impact (time, cost, quality or wellbeing)",
               "Whether an existing tool or initiative already addresses it"]
    if "HR" in who:
        missing.insert(1, "Employee survey or HR feedback on the problem")
    validated = any(v.get("status") in ("validated", "partially_validated") for v in idea.get("_validations") or [])
    steps = [f"Ask {who[0]} to confirm whether the problem is real and how widespread it is",
             "Run a short voluntary survey of the affected group",
             "Check whether an existing tool or initiative already covers it",
             "If demand is confirmed, run a small voluntary pilot and measure the benefit"]
    problem = ProblemValidationView(
        problem=problem_stmt,
        who_experiences=("; ".join(x for x in (_line(p, "Who is affected") for p in probs) if x)
                         or idea.get("affected_people") or "Not stated; the description implies the submitter and similar colleagues"),
        company_relevance=(alignment.explanation if priorities else "Relevance to the company's priorities is not shown by the text."),
        evidence=evidence,
        frequency=(f"As stated in the problem statement: {freq}" + ("" if validated else " (not yet validated)")) if (freq := "; ".join(x for x in (_line(p, "How often") for p in probs) if x)) else "Not established",
        current_impact=(f"As stated in the problem statement: {imp}" + ("" if validated else " (not yet validated)")) if (imp := "; ".join(x for x in (_line(p, "Impact today") for p in probs) if x)) else "Not established",
        missing_evidence=missing, suggested_validators=validators, next_steps=steps,
        conclusion=("Authorised reviewers have recorded validation evidence; see the validation records."
                    if validated else PLAUSIBLE_NOT_ESTABLISHED))
    return understanding, alignment, problem


REUSE_WORDS = ["reusable", "reuse", "template", "library", "framework", "component", "plugin", "across teams",
               "all teams", "any team", "every team", "other teams", "multiple teams", "across projects", "any project",
               "other projects", "multiple clients", "other clients", "any customer", "other customers", "shared",
               "generic", "configurable", "open source"]
CUSTOMER_WORDS = ["customer", "client", "billing", "billable", "invoice", "scope", "upsell", "renewal", "revenue",
                  "account", "sow", "change request"]


def _programme_criteria(idea, profile, field_text, ref, vague, multi_team, clarity, crit):
    """Ratings for programme rubric keys (business_value, reusability, clarity) and the maturity-stage nudge on
    feasibility. Only for keys the pinned rubric actually uses, so the standard six-criterion runs are unchanged.
    Everything here reads the employee's own fields: a stage or a POC is an employee claim, never verified."""
    keys = {c.get("key") for c in (profile.get("rubric") or [])}
    out = []
    stage = idea.get("maturity_stage") if isinstance(idea.get("maturity_stage"), int) else None
    poc_bits = [k for k in ("demo_link", "repo_link", "what_works", "poc_description", "test_results", "measured_results",
                            "adoption") if idea.get(k)]
    if stage and stage >= 4 and poc_bits:
        for c in crit:
            if c.key == "feasibility" and c.rating is not None:
                lift = 2 if stage >= 6 and ("adoption" in poc_bits or "measured_results" in poc_bits) else 1
                c.rating = _clamp(c.rating + lift)
                c.rationale += (f" Plus {lift}: the employee reports a working {'implementation' if stage >= 6 else 'POC'} "
                                f"({', '.join(k.replace('_', ' ') for k in poc_bits[:3])}); this is an employee claim the "
                                "panel should verify (demo or evidence), not a verified fact.")
                c.references = list(dict.fromkeys(c.references + [ref(k) for k in poc_bits[:3]]))
                c.assumptions = list(dict.fromkeys((c.assumptions or []) + ["The reported POC works as described"]))
    elif stage and stage >= 4:
        for c in crit:
            if c.key == "feasibility":
                c.missing_evidence = list(dict.fromkeys((c.missing_evidence or []) + [
                    "Evidence of the working POC (demo link, repository, screenshots without customer data, test results)"]))
    if "business_value" in keys:
        hits = _has(field_text, CUSTOMER_WORDS)
        if vague:
            bv, why, conf = None, "Business value cannot be judged yet: the submission is too brief.", "low"
        elif hits:
            bv = 3 + (1 if _has(field_text, ["billing", "billable", "invoice", "revenue", "scope", "upsell", "change request"]) else 0)
            why = (f"Customer or business value is described (mentions {', '.join(hits[:3])}); demand is the employee's "
                   "assumption until a customer confirms it.")
            conf = "low"
        else:
            bv, why, conf = 2, ("Internal benefit only: no customer value, new scope or billing is described "
                                "(a judgement on what is stated, not missing evidence)."), "medium"
        out.append(CriterionRating(key="business_value", rating=bv, rationale=why, confidence=conf,
                                   references=[ref("description")] + ([ref("expected_impact")] if idea.get("expected_impact") else []),
                                   missing_evidence=["Customer-confirmed feedback, scope or billing evidence"] if bv else
                                   ["Who benefits and how it creates business value"]))
    if "reusability" in keys:
        hits = _has(field_text, REUSE_WORDS)
        if vague:
            ru, why = None, "Reusability cannot be judged yet: the submission is too brief."
        elif hits or multi_team:
            ru = 4 if hits else 3
            why = ("Described as reusable" + (f" ({', '.join(hits[:3])})" if hits else " across teams")
                   + "; reuse is an expectation until another team adopts it.")
        else:
            ru, why = 2, "Described for one team or task; no reuse across teams or customers is mentioned."
        out.append(CriterionRating(key="reusability", rating=ru, rationale=why, confidence="low",
                                   references=[ref("description")],
                                   missing_evidence=["Which other teams or customers could use it"]))
    if "clarity" in keys:
        has_problem = bool(idea.get("problem")) or stage == 1
        has_solution = bool(idea.get("solution") or idea.get("poc_description"))
        base = {"clear": 4, "partly_clear": 3, "vague": 2}[clarity]
        cl = _clamp(base + (1 if has_problem and has_solution and clarity != "vague" else 0))
        why = ({"clear": "Problem and benefit are stated specifically.",
                "partly_clear": "Understandable, but the problem or the benefit is not stated specifically.",
                "vague": "Too brief to tell what problem it solves or how."}[clarity]
               + (" Problem and solution are stated separately." if has_problem and has_solution else ""))
        out.append(CriterionRating(key="clarity", rating=cl, rationale=why, confidence="medium",
                                   references=[ref("description")] + ([ref("problem")] if idea.get("problem") else []),
                                   missing_evidence=[] if cl >= 4 else ["A one-line problem statement and a one-line solution"]))
    return out


VALUE_RULES = [  # (value type, words in the employee's own text)
    ("time_saved", ["hour", "hours", "minutes", "manual", "faster", "time", "repetitive", "copying", "re-key", "rekey"]),
    ("cost_saved", ["cost", "spend", "overspend", "licence", "license", "cloud bill", "savings", "cheaper", "inr", "₹"]),
    ("quality", ["defect", "bug", "error", "errors", "quality", "reliab", "incident", "rework", "accuracy"]),
    ("customer_value", ["customer", "client", "end user", "nps", "csat", "satisfaction"]),
    ("new_revenue", ["revenue", "billing", "billable", "new scope", "upsell", "pricing", "subscription", "sell"]),
    ("risk_reduction", ["risk", "compliance", "audit", "security", "privacy", "outage"]),
    ("employee_experience", ["wellbeing", "morale", "burnout", "employee experience", "stress", "retention"]),
    ("reuse", ["reusable", "reuse", "template", "library", "across teams", "all teams", "other teams", "any project"]),
]


def _value(idea, field_text, ref, permitted, idea_type, growth, quantified, multi_team, vague, department):
    """What value the idea brings to the company, from the employee's own words. Conservative: every item is an
    employee claim or a labelled estimate; nothing is verified, nothing is converted into money."""
    stage = idea.get("maturity_stage") if isinstance(idea.get("maturity_stage"), int) else None
    measured = bool(idea.get("measured_results") or idea.get("test_results") or idea.get("results"))
    probs = [p for p in idea.get("_problems") or [] if p.get("kind") == "problem_statement"]
    prob_text = " ".join(str(p.get("text") or "") for p in probs).lower()
    types = [t for t, words in VALUE_RULES if _has(field_text, words)]
    types += [t for t, words in VALUE_RULES if t not in types and prob_text and _has(prob_text, words)]
    if growth and idea_type in ("new_product", "new_revenue") and "new_revenue" not in types:
        types.append("new_revenue")
    if growth and idea_type in ("client_improvement", "product_improvement") and "customer_value" not in types:
        types.append("customer_value")
    refs = [r for r in (ref("expected_impact"), ref("description")) if not permitted or r in permitted][:1]
    claim = (idea.get("expected_impact") or "").strip()
    items = []
    for t in types[:4]:
        basis = "employee_measured" if measured and stage and stage >= 5 else ("employee_claim" if claim else "ai_estimate")
        desc = (claim if claim and t == types[0] else
                f"{VALUE_TYPE_LABELS[t]} suggested by the description (not quantified)")
        items.append(ValueItem(type=t, description=desc[:300], basis=basis, references=refs,
                               who_benefits=department if t in ("time_saved", "quality", "employee_experience") else
                               ("customers" if t in ("customer_value", "new_revenue") else "the company")))
    for p in probs[:2]:  # the value of solving each linked problem, as its filer stated it
        m = re.search(r"^Impact today: (.+)$", p.get("text") or "", re.M)
        who = re.search(r"^Who is affected: (.+)$", p.get("text") or "", re.M)
        ok = p.get("status") in ("validated", "partially_validated")
        if m:
            items.insert(0, ValueItem(
                type=types[0] if types else "other",
                description=(f"Solves \"{p.get('label', '').split(': ', 1)[-1]}\", which today costs: {m.group(1)}"
                             + (" (problem validated by the company)" if ok else " (filer's claim, not yet validated)"))[:300],
                basis="employee_claim", who_benefits=(who.group(1) if who else department)[:120],
                references=[r for r in [p["id"]] if not permitted or r in permitted]))
    if probs and vague:
        vague = False  # the linked problem says what would improve and for whom
    scale = ("customers" if growth or "customer_value" in types else "company" if multi_team and "reuse" in types
             else "team" if multi_team or quantified else "unknown" if vague else "team")
    realisation = ("realised_claimed" if stage and stage >= 6 else "partly_realised" if stage and stage >= 4
                   else "potential")
    if vague or not items:
        summary = "The value to the company is not clear yet: the submission does not say what would improve or for whom."
    else:
        lead = VALUE_TYPE_LABELS[items[0].type].lower()
        ptxt = ""
        if probs:
            names = ", ".join(f"\"{p.get('label', '').split(': ', 1)[-1]}\"" for p in probs[:2])
            okp = any(p.get("status") in ("validated", "partially_validated") for p in probs)
            ptxt = f"Solving {names} ({'validated by the company' if okp else 'not yet validated'}). "
        labels = list(dict.fromkeys(VALUE_TYPE_LABELS[i.type].lower() for i in items))
        summary = ptxt + (f"Mainly {lead}" + (f", plus {', '.join(labels[1:3])}" if len(labels) > 1 else "")
                   + f" for {'customers' if scale == 'customers' else 'the ' + scale if scale != 'unknown' else 'the company'}"
                   + {"potential": "; this is potential value until it is built and measured.",
                      "partly_realised": "; a POC or pilot exists (employee claim), so part of the value can be shown now.",
                      "realised_claimed": "; the employee says it is in use, so the value can be measured against a baseline."}[realisation])
    needed = ["A baseline: how it is done today and how long or how much it costs"]
    if realisation != "potential":
        needed.append("Before and after measurements from the people using it")
    if "customer_value" in types or "new_revenue" in types:
        needed.append("Confirmation from the customer or account owner")
    if "cost_saved" in types:
        needed.append("Cost figures checked by Finance")
    return ValueAssessment(summary=summary, items=items, scale=scale, realisation=realisation,
                           evidence_needed=needed, confidence="medium" if quantified and not vague else "low")
