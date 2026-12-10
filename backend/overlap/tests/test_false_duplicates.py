"""Regression tests for false duplicate matches (10 Dec 2026).

IDEA-013 "Weekly Life Planner" (a personal Google Calendar + Claude time-blocking guide) was shown
as ~80% similar to a regression-test automation idea. Root cause: with Gemini embeddings the raw
cosine was shown as the similarity and compared with uncalibrated cut-offs (0.72 / 0.80 / 0.90),
but embedding models put almost ANY two short business ideas at 0.7-0.8, especially two that both
say "automate a manual task and save time". Only title, description and impact were embedded.

These tests pin the fix: similarity must reflect problem, solution, people affected and outcome,
generic wording must not count, and true duplicates must still be caught (offline and with a
Gemini-like embedder whose raw cosines are as compressed as the real one's)."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine

from overlap import dimensions, get_session, router, service
from overlap.demo import seed

TRIO = ["IDEA-001", "IDEA-002", "IDEA-003"]

# IDEA-013 as submitted (summary of the attached 11-page guide).
PLANNER = {
    "title": "Weekly Life Planner",
    "description": ("An AI-assisted weekly planner that helps employees organise work, health, family and personal "
                    "commitments into a balanced, colour-coded weekly calendar. Users create six colour-coded "
                    "calendars, Claude interviews them with multiple-choice questions, proposes a weekly schedule "
                    "and, after approval, creates recurring non-overlapping Google Calendar events. Manually "
                    "time-blocking every area of life takes too much effort."),
    "expected_impact": "Better work-life balance and less time spent manually planning the week.",
}
# The team's regression-testing idea (the reported false match).
REGRESSION = {
    "title": "Automate repetitive regression testing",
    "description": ("QA engineers spend days on repetitive manual regression testing before every release. "
                    "Automate regression test execution and run the suite from the CI/CD pipeline so developers "
                    "and delivery teams get results on every build."),
    "expected_impact": "Reduce manual testing effort and ship releases faster with fewer escaped defects.",
}
# A true duplicate of the regression idea, worded differently by another team.
REGRESSION_DUP = {
    "title": "Script our regression suite into the pipeline",
    "description": ("Every sprint our testers re-run the same regression checks by hand before a release. Script "
                    "the regression suite and trigger it from the CI pipeline on each merge."),
    "expected_impact": "Cut manual regression effort and catch breakages before release.",
}


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    for k in ("GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "LLM_PROVIDER", "OVERLAP_EMBED_PROVIDER",
              "OVERLAP_DUPLICATE_THRESHOLD", "OVERLAP_OVERLAP_THRESHOLD", "OVERLAP_RELATED_THRESHOLD"):
        monkeypatch.delenv(k, raising=False)


def _add(s: Session, idea_id: str, body: dict) -> None:
    s.exec(text("INSERT INTO idea VALUES (:id,:title,'X',:description,:expected_impact,'Submitted',1,NULL,"
                "CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)").bindparams(id=idea_id, **body))


@pytest.fixture
def engine():
    e = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    seed(e)
    with Session(e) as s:
        _add(s, "IDEA-013", PLANNER)
        _add(s, "IDEA-019", REGRESSION)
        _add(s, "IDEA-020", REGRESSION_DUP)
        s.commit()
    return e


@pytest.fixture
def client(engine):
    app = FastAPI()
    app.include_router(router, prefix="/api/overlap")

    def _s():
        with Session(engine) as s:
            yield s
    app.dependency_overrides[get_session] = _s
    return TestClient(app)


def _ids(matches):
    return {m["idea_id"]: m for m in matches}


class GeminiLike:
    """Embeddings with the score compression of real models: a large shared component (every
    business text), an 'automation genre' component (anything about manual work / automating /
    AI), a topic component and a little per-text noise. Raw cosines: genre-sharing but unrelated
    pairs ~0.79 (the reported 80%), unrelated pairs ~0.71, same-topic pairs ~0.96."""
    name, model = "gemini", "gemini-like"
    TOPICS = {"staging": ("staging", "test environment"), "regression": ("regression",),
              "planner": ("life planner", "time-block")}

    def __init__(self):
        self.slots: dict[str, int] = {}
        self.sent: list[str] = []

    def _slot(self, key: str) -> int:
        return self.slots.setdefault(key, len(self.slots))

    def embed_many(self, texts):
        self.sent += texts
        out = []
        for t in texts:
            low = t.lower()
            v = [0.0] * 64
            v[0] = 0.8
            if any(w in low for w in ("automat", "manual", "ai-assisted", " ai ")):
                v[1] = 0.35
            topic = next((k for k, words in self.TOPICS.items() if any(w in low for w in words)), None)
            v[2 + self._slot("topic:" + (topic or t))] += 0.4
            v[32 + self._slot("noise:" + t) % 32] += 0.2
            n = sum(x * x for x in v) ** 0.5
            out.append([x / n for x in v])
        return out


# ------------------------------------------------------------------ offline (local TF-IDF)

def test_planner_is_not_a_duplicate_of_regression_testing(client):
    for a, b in (("IDEA-013", "IDEA-019"), ("IDEA-019", "IDEA-013")):
        m = _ids(client.get(f"/api/overlap/ideas/{a}/similar").json()["matches"])
        assert b not in m, m.get(b)


def test_the_four_dimensions_say_why(engine):
    with Session(engine) as s:
        ideas = service.store.load_ideas(s)
        idx = service.SimilarityIndex(s, ideas, service.get_settings())
        d = idx.detail("IDEA-013", "IDEA-019")
    assert d["clearly_different"] is True
    assert d["dimensions"]["problem"] < 0.12 and d["dimensions"]["solution"] < 0.12
    assert d["dimensions"]["users"] == 0.0  # individuals vs QA / developers / delivery teams
    assert d["score"] < 0.1


def test_true_duplicate_is_still_found(client):
    m = _ids(client.get("/api/overlap/ideas/IDEA-019/similar").json()["matches"])
    assert "IDEA-020" in m and m["IDEA-020"]["level"] in ("overlapping", "duplicate")
    assert any("problem" in r for r in m["IDEA-020"]["reasons"])
    assert m["IDEA-020"]["dimensions"]["problem"] > 0.2


def test_staging_trio_still_clusters_and_new_ideas_stay_out(client):
    r = client.get("/api/overlap/clusters").json()
    groups = [c["idea_ids"] for c in r["clusters"]]
    assert TRIO in groups
    assert not any("IDEA-013" in g for g in groups)
    assert all("dimensions" in p for c in r["clusters"] for p in c["pairs"])


def test_generic_wording_alone_does_not_match(client):
    """Two ideas that share only 'manual / automate / AI / save time / effort' wording."""
    r = client.post("/api/overlap/check", json={
        "title": "AI tool to automate manual work", "department": "Finance",
        "description": "Use AI to automate the manual reconciliation of vendor invoices and save time and effort.",
        "expected_impact": "Reduce manual effort and save hours every week."}).json()
    assert not {"IDEA-013", "IDEA-019", "IDEA-020"} & set(_ids(r["matches"]))


def test_structured_fields_drive_the_comparison(client):
    r = client.post("/api/overlap/check", json={
        "title": "Calendar helper", "department": "Admin", "description": "Plan my week with Claude.",
        "expected_impact": "Less planning time.",
        "details": {"problem": "Manually time-blocking a personal Google Calendar every week",
                    "solution": "Claude interviews me and creates recurring non-overlapping calendar events",
                    "affected_people": "Individual Google Calendar users"}}).json()
    m = _ids(r["matches"])
    assert "IDEA-019" not in m and "IDEA-020" not in m


# ------------------------------------------------------------------ Gemini-like embeddings

@pytest.fixture
def gemini(monkeypatch):
    fake = GeminiLike()
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(service, "get_embedder", lambda s: fake)
    return fake


def test_gemini_raw_80_percent_is_no_longer_a_match(engine, client, gemini):
    with Session(engine) as s:
        ideas = service.store.load_ideas(s)
        idx = service.SimilarityIndex(s, ideas, service.settings_for(s))
        d = idx.detail("IDEA-013", "IDEA-019")
    # The reported situation: the raw cosine is ~80%, above the old 'overlapping' cut-off (0.80 / 0.72).
    assert 0.75 <= d["raw_semantic"] <= 0.85
    assert d["score"] < 0.2
    m = _ids(client.get("/api/overlap/ideas/IDEA-013/similar").json()["matches"])
    assert "IDEA-019" not in m and "IDEA-020" not in m


def test_gemini_true_duplicates_still_detected(client, gemini):
    m = _ids(client.get("/api/overlap/ideas/IDEA-019/similar").json()["matches"])
    assert m.get("IDEA-020", {}).get("level") in ("overlapping", "duplicate"), m
    groups = [c["idea_ids"] for c in client.get("/api/overlap/clusters").json()["clusters"]]
    assert TRIO in groups and ["IDEA-019", "IDEA-020"] in groups
    assert not any("IDEA-013" in g for g in groups)


def test_small_portfolio_uses_the_provider_floor(gemini):
    rows = [service.store.IdeaRow("A", PLANNER["title"], "X", PLANNER["description"], PLANNER["expected_impact"]),
            service.store.IdeaRow("B", REGRESSION["title"], "X", REGRESSION["description"],
                                  REGRESSION["expected_impact"])]

    class NoCache:
        def exec(self, *_a, **_k):
            class R:
                def all(self):
                    return []
            return R()

        def commit(self):
            pass

        def add(self, *_a):
            pass

        def get(self, *_a):
            return None
    idx = service.SimilarityIndex(NoCache(), rows, service.get_settings())
    assert idx.baseline == service.EMBED_FLOOR["gemini"]
    assert idx.sim("A", "B") < 0.2


# ------------------------------------------------------------------ helpers

def test_roles_and_views():
    assert dimensions.roles_of("QA engineers, developers and delivery teams") == {"qa", "developers", "delivery"}
    assert dimensions.roles_of("Individual Google Calendar users") == {"individuals"}
    v = dimensions.views("T", "We waste hours re-running checks. Script them.", "Faster",
                         {"solution": "Run checks in CI"})
    assert v["problem"].startswith("We waste") and "Run checks in CI" in v["solution"]


# ------------------------------------------------------------------ status

def test_status_offline(client):
    r = client.get("/api/overlap/status").json()
    assert r["embedding_provider"] == "local" and r["ok"] is True and "offline" in r["model"]


def test_status_gemini_ok_and_failure(client, gemini, monkeypatch):
    r = client.get("/api/overlap/status").json()
    assert r["embedding_provider"] == "gemini" and r["ok"] is True and r["dimensions"] == 64
    assert not any("Weekly" in t for t in gemini.sent)  # only the fixed test sentence is sent

    def boom(_texts):
        raise service.ProviderError("Gemini embeddings failed: 400 API key not valid")
    monkeypatch.setattr(gemini, "embed_many", boom)
    r = client.get("/api/overlap/status").json()
    assert r["ok"] is False and "API key not valid" in r["error"]
