"""Offline text helpers: a small concept lexicon, a TF-IDF embedder and facet
extraction used by the heuristic (no-LLM) explanations.

This is the fallback path for demos without an API key. With a key, embeddings
come from the configured provider and explanations from the LLM."""
from __future__ import annotations

import math
import re
from collections import Counter

# Concept facets: canonical label -> trigger phrases (lower-case, matched on word
# boundaries). Used to (1) collapse synonyms before TF-IDF and (2) explain overlap
# in plain words. GUESS: hand-written for typical enterprise ideas; extend freely.
FACETS: dict[str, list[str]] = {
    "shared test/staging environments": [
        "staging", "staging server", "staging servers", "test environment", "test environments",
        "qa environment", "lower environment", "lower environments", "environment booking",
    ],
    "reserving or scheduling a shared resource": [
        # Only shared-resource wording: a bare "calendar" or "schedule" (a personal planner) is not this.
        "reserve", "reserving", "reservation", "booking", "calendar booking", "book a server",
        "book servers", "scheduler", "2-hour blocks", "time slot", "slots",
    ],
    "locking to prevent clashes": [
        "lock", "locks", "lock manager", "blocks deployments", "clash", "clashing", "collision",
        "collisions", "overwrite", "overwrites", "conflict", "conflicts",
    ],
    "auto-releasing idle resources": [
        "idle", "auto-release", "auto-releases", "auto release", "spins down", "teardown",
        "auto-teardown", "tear down", "shut down",
    ],
    "protecting test runs from interruptions": [
        "regression runs", "active automated tests", "mid-test", "blocked testing", "test run", "test runs",
    ],
    "deployment pipeline (CI/CD)": [
        "ci/cd", "pipeline", "pipelines", "deploy", "deploying", "deployment", "deployments", "release",
    ],
    "chat-tool integration (Slack/Teams)": ["slack", "microsoft teams", "ms teams", "teams channel", "bot", "chatbot"],
    "cloud cost reduction": ["cloud costs", "cloud cost", "costs", "cost", "spins down idle"],
    "database changes and reviews": ["sql", "migration", "migrations", "database", "alter", "index", "indexes"],
    "data privacy and compliance": ["pii", "masking", "privacy", "compliance", "aadhaar", "pan", "audit", "audits"],
    "leave, billing and invoicing": ["leave", "ooo", "invoice", "invoicing", "billing", "hrms", "holiday"],
    # "ai" alone is not a concept: almost every idea now mentions it.
    "AI-assisted engineering": ["unit tests", "code review", "ai code review", "ai-generated tests"],
    "workplace amenities": ["coffee", "espresso", "pantry", "office", "floor"],
}

STOP = set("""a an the and or of to in on for with by at from as is are be that this it its
so if we our you your their they them can will should would into than then use using across
before after per via all any each about out up down not no do does done make makes""".split())

# Words that describe almost any improvement idea (effort, automation, speed, benefit). They say
# nothing about WHAT the idea is, so they must not make two ideas look alike. GUESS: tuned on the
# false "Weekly Life Planner vs regression testing" match (10 Dec 2026); extend when needed.
GENERIC = set("""manual manually automate automated automates automating automation automatic automatically
ai ai-assisted ai-powered ai-driven ai-based smart intelligent tool tools solution solutions system systems
platform app application process processes workflow workflows time times save saves saved saving savings
reduce reduces reduced reducing reduction effort efforts faster fast quick quickly better improve improves
improved improving improvement efficiency efficient easy easier help helps helping enable enables allow allows
lets let new build create creates creating every week weeks weekly day days daily month monthly hour hours
minutes less more much many lot lots repetitive tedious task tasks work working employee employees team teams
people staff company organisation organization idea ideas also get gets just like want need needs way ways
using based within without while where when which who what how there here have has had been being one two
three full whole entire""".split())

_WORD = re.compile(r"[a-z0-9][a-z0-9/\-]*")


def facets_of(text: str) -> list[str]:
    low = " " + text.lower() + " "
    found = []
    for label, phrases in FACETS.items():
        for p in phrases:
            if re.search(r"(?<![a-z0-9])" + re.escape(p) + r"(?![a-z0-9])", low):
                found.append(label)
                break
    return found


def _stem(t: str) -> str:
    # Plurals only: "tests"/"test", "servers"/"server". Anything smarter needs a real stemmer.
    if len(t) > 4 and t.endswith("ies"):
        return t[:-3] + "y"
    if len(t) > 3 and t.endswith("s") and not t.endswith(("ss", "us", "is")):
        return t[:-1]
    return t


def content_words(text: str) -> list[str]:
    """Specific words only: no stop words, no generic improvement vocabulary."""
    return [_stem(t) for t in _WORD.findall(text.lower())
            if t not in STOP and t not in GENERIC and len(t) > 2]


def tokens(text: str) -> list[str]:
    toks = content_words(text)
    # Facet labels are added as extra pseudo-tokens so synonyms
    # ("reserve" / "calendar booking" / "lock") land close together.
    toks += ["facet:" + f for f in facets_of(text) for _ in range(2)]
    return toks


class TfidfEmbedder:
    """Tiny TF-IDF embedder fitted on the current idea corpus. Vectors are
    L2-normalised dicts, so cosine similarity is a dot product."""

    def __init__(self, corpus: list[str]):
        self.docs = [Counter(tokens(t)) for t in corpus]
        n = max(len(corpus), 1)
        df = Counter()
        for d in self.docs:
            df.update(d.keys())
        self.idf = {t: math.log((1 + n) / (1 + c)) + 1.0 for t, c in df.items()}

    def embed(self, text: str) -> dict[str, float]:
        tf = Counter(tokens(text))
        vec = {t: (1 + math.log(c)) * self.idf.get(t, math.log(2) + 1.0) for t, c in tf.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {t: v / norm for t, v in vec.items()}


def sparse_cos(a: dict[str, float], b: dict[str, float]) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(v * b.get(t, 0.0) for t, v in a.items())


def key_terms(text: str, n: int = 6) -> list[str]:
    c = Counter(t for t in _WORD.findall(text.lower()) if t not in STOP and t not in GENERIC and len(t) > 3)
    return [t for t, _ in c.most_common(n)]
