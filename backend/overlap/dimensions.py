"""Structured comparison of two ideas on the four things that make them the same idea:
the problem, the solution, the people affected and the intended outcome.

Why this exists: a single embedding of "title + description + impact" mostly measures the
*genre* of a text. Two short ideas that both say "use AI to automate a manual task and save
time" land close together even when one is about personal calendars and the other about
regression testing. Comparing each dimension on its specific vocabulary (generic words such
as manual/automate/time/effort are ignored) keeps the score tied to what the ideas are about.

Deterministic and offline: it needs no API key and runs next to whichever embedder is set."""
from __future__ import annotations

import re
from typing import Optional

from .textutil import TfidfEmbedder, sparse_cos

DIMENSIONS = ("problem", "solution", "users", "outcome")
# Problem and solution decide whether two ideas would be built as one initiative. People affected
# weigh little on their own: two ideas from the same team share users without being the same idea.
WEIGHTS = {"problem": 0.40, "solution": 0.35, "users": 0.10, "outcome": 0.15}

# Who is affected: canonical group -> phrases (lower case, word boundaries).
# GUESS: typical enterprise and client groups; extend freely.
ROLES: dict[str, list[str]] = {
    "qa": ["qa", "qa engineers", "qa engineer", "testers", "tester", "test engineers", "quality assurance", "qa team"],
    "developers": ["developers", "developer", "devs", "programmers", "software engineers", "engineering team",
                   "engineers", "engineer"],
    "devops": ["devops", "sre", "sres", "platform team", "operations team", "ops team"],
    "dba": ["dba", "dbas", "database administrators", "database administrator"],
    "delivery": ["delivery teams", "delivery team", "project managers", "project manager", "pmo",
                 "delivery managers", "scrum masters", "squads", "squad"],
    "finance": ["finance", "accountants", "accounts team", "billing team"],
    "hr": ["hr", "recruiters", "human resources", "people team"],
    "sales": ["sales", "account managers", "account manager", "sales team"],
    "support": ["support agents", "support team", "helpdesk", "service desk"],
    "leadership": ["leadership", "executives", "leaders", "heads of department"],
    "store_staff": ["store managers", "store manager", "retailers", "retail staff", "stores"],
    "insurers": ["insurers", "insurer", "claims handlers", "adjusters"],
    "shoppers": ["shoppers", "shopper", "consumers", "end customers", "buyers"],
    "clients": ["clients", "client", "customers", "customer", "advertisers", "publishers", "brands"],
    "individuals": ["individuals", "individual users", "individual", "personal", "my week", "myself",
                    "google calendar users", "employees", "employee", "staff", "everyone", "colleagues",
                    "people"],
    "admin": ["facilities", "office administrators", "admin team"],
}

# Sentences that describe a pain rather than the fix.
PROBLEM_CUES = re.compile(
    r"\b(problem|pain|struggl\w*|waste\w*|spend\w*|spent|lose|loses|losing|lost|delay\w*|slow|tedious|"
    r"repetitive|error[- ]prone|broken|fail\w*|clash\w*|collision\w*|overwrit\w*|risk\w*|hard to|difficult|"
    r"too (?:long|much|many)|no way to|cannot|can't|lack\w*|missing|disputes?|blocked|frustrat\w*|"
    r"keep asking|abandon\w*|manual(?:ly)?)\b", re.I)
_SENT = re.compile(r"(?<=[.!?])\s+")


def _phrase_in(p: str, low: str) -> bool:
    return re.search(r"(?<![a-z0-9])" + re.escape(p) + r"(?![a-z0-9])", low) is not None


def roles_of(text: str) -> set[str]:
    low = " " + (text or "").lower() + " "
    return {r for r, phrases in ROLES.items() if any(_phrase_in(p, low) for p in phrases)}


def views(title: str, description: str, expected_impact: str, details: Optional[dict] = None) -> dict[str, str]:
    """The text that speaks to each dimension. Structured fields win when the employee filled them in."""
    d = details or {}
    desc = (description or "").strip()
    sents = [s for s in _SENT.split(desc) if s.strip()]
    pain = " ".join(s for s in sents if PROBLEM_CUES.search(s))
    problem = (d.get("problem") or "").strip() or pain or f"{title}. {desc}"
    solution = (d.get("solution") or "").strip()
    solution = f"{title}. {solution}" if solution else f"{title}. {desc}"
    users = " ".join(filter(None, [d.get("affected_people"), d.get("target_customer"), title, desc]))
    outcome = (expected_impact or "").strip()
    return {"problem": problem, "solution": solution, "users": users, "outcome": outcome}


class DimensionScorer:
    """Per-dimension similarity for a set of ideas. IDF is fitted on all dimension texts of the
    corpus, so words common to every idea in this company count for little."""

    def __init__(self, idea_views: dict[str, dict[str, str]]):
        corpus = [v[k] for v in idea_views.values() for k in ("problem", "solution", "outcome") if v[k]]
        self.tf = TfidfEmbedder(corpus or [""])
        self.vec = {i: {k: self.tf.embed(v[k]) if v[k] else {} for k in ("problem", "solution", "outcome")}
                    for i, v in idea_views.items()}
        self.roles = {i: roles_of(v["users"]) for i, v in idea_views.items()}

    def users_sim(self, a: str, b: str) -> Optional[float]:
        ra, rb = self.roles[a], self.roles[b]
        if not ra or not rb:
            return None  # not stated on one side: unknown, not a mismatch
        return len(ra & rb) / len(ra | rb)

    def compare(self, a: str, b: str) -> dict[str, Optional[float]]:
        out: dict[str, Optional[float]] = {}
        for k in ("problem", "solution", "outcome"):
            va, vb = self.vec[a][k], self.vec[b][k]
            out[k] = round(max(0.0, min(1.0, sparse_cos(va, vb))), 3) if va and vb else None
        u = self.users_sim(a, b)
        out["users"] = round(u, 3) if u is not None else None
        return {k: out[k] for k in DIMENSIONS}


def weighted(dims: dict[str, Optional[float]]) -> float:
    known = {k: v for k, v in dims.items() if v is not None}
    if not known:
        return 0.0
    w = sum(WEIGHTS[k] for k in known)
    return sum(WEIGHTS[k] * v for k, v in known.items()) / w


def clearly_different(dims: dict[str, Optional[float]]) -> bool:
    """Different problem and a different solution (or different people): never a duplicate,
    whatever the embedding says."""
    p, s, u = dims.get("problem"), dims.get("solution"), dims.get("users")
    low = lambda x: x is not None and x < 0.12  # noqa: E731
    return low(p) and (low(s) or (u is not None and u == 0.0))
