"""Overlap detection tests on the 8 sample ideas (offline: local TF-IDF, no LLM)."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine

from overlap import get_session, router, service
from overlap.demo import seed

TRIO = ["IDEA-001", "IDEA-002", "IDEA-003"]


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    for k in ("GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "LLM_PROVIDER", "OVERLAP_EMBED_PROVIDER"):
        monkeypatch.delenv(k, raising=False)


@pytest.fixture
def engine():
    e = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    seed(e)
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


def test_trio_is_the_only_cluster(client):
    r = client.get("/api/overlap/clusters").json()
    assert [c["idea_ids"] for c in r["clusters"]] == [TRIO]
    assert "shared test/staging environments" in r["clusters"][0]["shared_aspects"]


def test_unrelated_ideas_have_no_matches(client):
    for i in ("IDEA-006", "IDEA-005"):
        assert client.get(f"/api/overlap/ideas/{i}/similar").json()["matches"] == []


def test_presubmission_check_finds_staging_ideas(client):
    r = client.post("/api/overlap/check", json={
        "title": "Book test servers from chat", "department": "QA",
        "description": "Let testers reserve a staging environment for a time slot so nobody deploys over their test run.",
        "expected_impact": "Fewer broken regression runs."}).json()
    ids = [m["idea_id"] for m in r["matches"]]
    assert ids and set(ids) <= set(TRIO)
    assert r["matches"][0]["reasons"]


def test_explain_heuristic(client):
    r = client.post("/api/overlap/explain", json={"idea_ids": TRIO}).json()
    assert r["explanation_source"] == "heuristic"
    assert r["recommendation"] == "merge"
    assert len(r["pairwise"]) == 3 and r["overlaps"]


def test_explain_uses_llm_when_configured(client, monkeypatch):
    fake = {"relationship": "overlapping", "common_goal": "Coordinate staging", "overlaps": [],
            "differences": [], "conflicts": [], "recommendation": "merge", "rationale": "x"}
    monkeypatch.setattr(service, "llm_json", lambda *a, **k: fake)
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    r = client.post("/api/overlap/explain", json={"idea_ids": TRIO}).json()
    assert r["explanation_source"] == "llm:gemini" and r["common_goal"] == "Coordinate staging"


def test_llm_failure_falls_back(client, monkeypatch):
    def boom(*a, **k):
        raise service.ProviderError("down")
    monkeypatch.setattr(service, "llm_json", boom)
    r = client.post("/api/overlap/explain", json={"idea_ids": TRIO}).json()
    assert r["explanation_source"] == "heuristic"


def test_merge_flow(client):
    draft = client.post("/api/overlap/merge/preview", json={"idea_ids": TRIO}).json()
    assert draft["source_ids"] == TRIO and len(draft["contributors"]) == 3
    body = {k: draft[k] for k in ("title", "department", "description", "expected_impact")}
    r = client.post("/api/overlap/merge", json={"idea_ids": TRIO, "merged_by": "manager", **body}).json()
    assert r["merged_idea_id"] == "IDEA-009"
    links = client.get("/api/overlap/ideas/IDEA-009/links").json()
    assert sorted(l["idea_id"] for l in links["merged_from"]) == TRIO
    assert client.get("/api/overlap/ideas/IDEA-001/links").json()["merged_into"]["idea_id"] == "IDEA-009"
    # sources leave the active pool; cluster disappears, double merge refused
    assert client.get("/api/overlap/clusters").json()["clusters"] == []
    assert client.post("/api/overlap/merge", json={"idea_ids": TRIO, **body}).status_code == 400


def test_link_and_unlink(client):
    r = client.post("/api/overlap/links", json={"source_id": "IDEA-003", "target_id": "IDEA-007",
                                                "note": "Both touch QA environments"}).json()
    again = client.post("/api/overlap/links", json={"source_id": "IDEA-003", "target_id": "IDEA-007"}).json()
    assert again["link_id"] == r["link_id"]
    assert client.get("/api/overlap/ideas/IDEA-007/links").json()["related"][0]["idea_id"] == "IDEA-003"
    assert client.delete(f"/api/overlap/links/{r['link_id']}").status_code == 200
    assert client.get("/api/overlap/ideas/IDEA-007/links").json()["related"] == []


def test_bad_input(client):
    assert client.post("/api/overlap/explain", json={"idea_ids": ["IDEA-001", "IDEA-999"]}).status_code == 400
    assert client.post("/api/overlap/links", json={"source_id": "IDEA-001", "target_id": "IDEA-001"}).status_code == 400


def test_gemini_embedding_cache(engine, monkeypatch):
    """With a remote provider, vectors are cached and only re-computed when text changes."""
    calls = []

    class Fake:
        name, model = "gemini", "fake"

        def embed_many(self, texts):
            calls.append(len(texts))
            return [[1.0, 0.0] if "taging" in t else [0.0, 1.0] for t in texts]
    monkeypatch.setattr(service, "get_embedder", lambda s: Fake())
    with Session(engine) as s:
        service.clusters(s)
        service.clusters(s)
    assert calls == [8]


def test_manager_ai_setting_overrides_env(engine, monkeypatch):
    from sqlalchemy import text
    monkeypatch.setenv("LLM_PROVIDER", "offline")
    with Session(engine) as s:
        assert service.settings_for(s).resolved_llm_provider() == "none"  # no appsetting table yet
        s.exec(text("CREATE TABLE appsetting (key VARCHAR PRIMARY KEY, value VARCHAR)"))
        s.exec(text("INSERT INTO appsetting VALUES ('llm_provider','anthropic'), ('llm_model','claude-x')"))
        s.commit()
        st = service.settings_for(s)
        assert st.resolved_llm_provider() == "anthropic" and st.anthropic_model == "claude-x"
