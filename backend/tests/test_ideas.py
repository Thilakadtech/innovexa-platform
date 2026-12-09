"""Core loop: submission, AI rubric v1, revisions, access and provider handling."""
import pytest

from app.evaluation import providers
from app.seed import SAMPLE_IDEAS
from tests.conftest import ADMIN, EMP, MGR, VIKRAM

CRITERIA = {"impact", "alignment", "feasibility", "cost_effectiveness", "effort", "risk"}
W = {"impact": 25, "alignment": 20, "feasibility": 20, "cost_effectiveness": 15, "effort": 10, "risk": 10}


def test_requires_a_seeded_identity(client):
    assert client.get("/api/ideas").status_code == 401
    assert client.get("/api/ideas", headers={"X-User-Id": "u-nobody"}).status_code == 401
    # a client-sent role header grants nothing
    assert client.post("/api/ideas/IDEA-001/transition", headers={**EMP, "X-Role": "manager"},
                       json={"to_status": "Under Review"}).status_code == 403
    users = client.get("/api/users").json()
    assert {"u-rahul", "u-anita", "u-sunita", "u-omar"} <= {u["id"] for u in users}
    assert client.get("/api/me", headers=MGR).json()["roles"] == ["EMP", "REV"]


def test_all_samples_are_seeded_and_evaluated_with_rubric_v1(client):
    ideas = client.get("/api/ideas", headers=MGR).json()
    assert len(ideas) == 11  # 8 organizer + 3 growth ideas; the triage reviewer may see the sensitive IDEA-007
    for i in ideas:
        assert i["status"] == "Submitted"
        ev = client.get(f"/api/ideas/{i['id']}", headers=MGR).json()["evaluation"]
        assert ev["status"] == "done" and ev["rubric_version"] == "rubric-v1" and ev["prompt_version"] == "prompt-v3" and ev["profile_version"] == 1
        rep = ev["report"]
        assert {c["key"] for c in rep["criteria"]} == CRITERIA
        for c in rep["criteria"]:
            assert c["rating"] is None or 1 <= c["rating"] <= 5
            assert c["rationale"] and c["confidence"] in ("low", "medium", "high")
            assert all(r.startswith((i["id"] + ".", "PROFILE-v1.priority-", "PROFILE-v1.company")) for r in c["references"])
        ratings = {c["key"]: c["rating"] for c in rep["criteria"]}
        if None in ratings.values():
            assert ev["weighted_score"] is None and ev["complete"] is False  # "Incomplete assessment"
        else:
            assert ev["weighted_score"] == round(sum(W[k] * ratings[k] / 5 for k in W), 1)
        imp = rep["improvements"]
        assert imp["suggested_title"] and imp["suggested_problem"] and imp["suggested_solution"]
        assert imp["mvp_scope"] and imp["success_metrics"] and rep["risks"]
        assert rep["suggested_departments"] and rep["confidence"]


def test_prd_score_example():
    from app.evaluation.schema import AIReport
    from app.evaluation.service import compute_score
    from app.evaluation.offline import evaluate_offline
    rep = evaluate_offline({"id": "IDEA-001", "title": "x", "department": "QA",
                            "description": "A long enough description of a booking bot for staging servers in QA.",
                            "expected_impact": "Saves 5 hours/week"})
    for c, r in zip(rep.criteria, [4, 5, 3, 4, 3, 4]):  # PRD example ratings in rubric order
        c.rating = r
    assert compute_score(AIReport.model_validate(rep.model_dump())) == 78.0
    rep.criteria[0].rating = None
    assert compute_score(rep) is None


def test_vague_idea_gets_specific_gaps_not_dismissal(client):
    """C3 / FR-05: IDEA-008 names codebase, current effort and validation method; nothing invented."""
    rep = client.get("/api/ideas/IDEA-008", headers=MGR).json()["evaluation"]["report"]
    assert rep["clarity"] == "vague"
    gaps = " ".join(rep["missing_information"]).lower()
    assert "codebase" in gaps and "effort" in gaps and "validat" in gaps
    assert len(rep["improvements"]["clarifying_questions"]) >= 3
    assert rep["improvements"]["mvp_scope"] and rep["risks"] and rep["improvements"]["success_metrics"]
    assert rep["improvements"]["suggested_title"] != "App Idea"
    assert any(c["rating"] is None for c in rep["criteria"])  # Unknown, not a low score


def test_fair_evaluation_of_employee_experience_and_dba_ideas(client):
    """C1: IDEA-004 and IDEA-006 get criterion rationale and references; wellbeing is judged on its value."""
    for iid in ("IDEA-004", "IDEA-006"):
        ev = client.get(f"/api/ideas/{iid}", headers=MGR).json()["evaluation"]
        assert ev["complete"] and ev["weighted_score"] > 40
        assert all(c["references"] for c in ev["report"]["criteria"])
    rep6 = client.get("/api/ideas/IDEA-006", headers=MGR).json()["evaluation"]["report"]
    assert any(p["priority_id"] == "priority-06" for p in rep6["strategic_priorities"])
    assert client.get("/api/ideas/IDEA-006", headers=MGR).json()["idea"]["status"] == "Submitted"  # no auto decision


def test_privacy_idea_flags_data_risk(client):
    rep = client.get("/api/ideas/IDEA-007", headers=MGR).json()["evaluation"]["report"]
    assert any("data" in r["risk"].lower() for r in rep["risks"])
    assert any("self-reported" in a for a in rep["assumptions"])
    assert "Security" in [d["department"] for d in rep["suggested_departments"]]


def test_submit_with_description_only_and_coach_accept_creates_revision(client):
    r = client.post("/api/ideas", headers=EMP, json={
        "description": "A web portal where testers request masked datasets for their environment without a DBA ticket."})
    assert r.status_code == 201
    d = r.json()
    iid = d["idea"]["id"]
    assert iid == "IDEA-012" and d["idea"]["department"] == "Dev" and d["idea"]["title"]
    assert d["idea"]["submitter_id"] == "u-rahul" and d["can_revise"]
    sug = client.get(f"/api/ideas/{iid}", headers=EMP).json()["evaluation"]["report"]["improvements"]
    # accepting AI suggestions = a new revision; the original stays untouched
    d = client.put(f"/api/ideas/{iid}", headers=EMP, json={
        "title": sug["suggested_title"], "description": d["idea"]["description"],
        "details": {"problem": sug["suggested_problem"], "solution": sug["suggested_solution"]},
        "change_note": "Accepted AI coach suggestions"}).json()
    assert d["idea"]["revision"] == 2 and d["idea"]["details"]["problem"] == sug["suggested_problem"]
    assert d["revisions"][0]["details"] is None and d["revisions"][0]["revision"] == 1
    assert d["evaluation"]["revision"] == 2
    # someone else cannot revise
    assert client.put(f"/api/ideas/{iid}", headers=VIKRAM, json={"description": "x" * 20}).status_code == 403


def test_search_permitted_ideas(client):
    found = client.get("/api/ideas?q=staging", headers=VIKRAM).json()
    assert {"IDEA-001", "IDEA-002", "IDEA-003"} <= {i["id"] for i in found}
    assert all(i["id"] != "IDEA-007" for i in client.get("/api/ideas?q=mask", headers=VIKRAM).json())
    assert [i["id"] for i in client.get("/api/ideas?mine=true", headers=EMP).json()] == ["IDEA-008", "IDEA-002"]


def test_withdraw_by_submitter_only(client):
    assert client.post("/api/ideas/IDEA-008/transition", headers=MGR,
                       json={"to_status": "Withdrawn", "reason": "x"}).status_code == 403
    assert client.post("/api/ideas/IDEA-008/transition", headers=EMP, json={"to_status": "Withdrawn"}).status_code == 422
    d = client.post("/api/ideas/IDEA-008/transition", headers=EMP,
                    json={"to_status": "Withdrawn", "reason": "Will resubmit with a named codebase."}).json()
    assert d["idea"]["status"] == "Withdrawn"
    assert client.get("/api/ideas/IDEA-008", headers=VIKRAM).status_code == 200  # still discoverable


def test_provider_failure_falls_back_to_offline(client, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake")

    def boom(self, idea, model, *_):
        raise RuntimeError("quota exceeded")
    monkeypatch.setattr(providers.GeminiProvider, "_evaluate", boom)
    assert client.post("/api/ideas/IDEA-004/evaluate", headers=MGR, json={"provider": "gemini"}).status_code == 202
    ev = client.get("/api/ideas/IDEA-004", headers=MGR).json()["evaluation"]
    assert ev["status"] == "done" and ev["provider"] == "offline" and ev["requested_provider"] == "gemini"
    assert "quota exceeded" in ev["error"]


def test_ai_unavailable_keeps_idea_and_allows_manual_review(client, monkeypatch):
    """T08: AI failure leaves the saved idea and manual review available."""
    monkeypatch.setattr("app.evaluation.service.AI_FALLBACK_TO_OFFLINE", False)
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    monkeypatch.setattr(providers.GeminiProvider, "_evaluate", lambda self, idea, model, *_: (_ for _ in ()).throw(TimeoutError("t")))
    client.post("/api/ideas/IDEA-005/evaluate", headers=MGR, json={"provider": "gemini"})
    d = client.get("/api/ideas/IDEA-005", headers=MGR).json()
    assert d["evaluation"]["status"] == "failed" and d["idea"]["status"] == "Submitted"
    assert "AI unavailable" in d["history"][-1]["note"]
    d = client.post("/api/ideas/IDEA-005/routing", headers=MGR, json={
        "departments": ["PMO"], "investment_inr": 0, "risk_level": "low", "sensitive_data": False}).json()
    assert d["idea"]["participating_departments"] == ["PMO"]
    assert client.post("/api/ideas/IDEA-005/transition", headers=MGR,
                       json={"to_status": "Under Review"}).json()["idea"]["status"] == "Under Review"


def test_choose_provider_per_run_and_admin_default(client, monkeypatch):
    from app.evaluation.offline import evaluate_offline
    calls = []

    def fake(self, idea, model, *_):
        calls.append((self.name, model))
        return evaluate_offline(idea)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake")
    monkeypatch.setattr(providers.AnthropicProvider, "_evaluate", fake)
    client.post("/api/ideas/IDEA-001/evaluate", headers=MGR, json={"provider": "anthropic", "model": "claude-sonnet-5-5"})
    assert calls[-1] == ("anthropic", "claude-sonnet-5-5")
    ev = client.get("/api/ideas/IDEA-001", headers=MGR).json()["evaluation"]
    assert ev["provider"] == "anthropic" and ev["model"] == "claude-sonnet-5-5"
    assert client.put("/api/ai/settings", headers=MGR, json={"provider": "anthropic"}).status_code == 403
    m = client.put("/api/ai/settings", headers=ADMIN, json={"provider": "anthropic", "model": "claude-haiku-5-5"}).json()
    assert m["ai"]["default_provider"] == "anthropic"
    client.post("/api/ideas", headers=EMP, json={"title": "Idea X", "department": "Dev",
                "description": "Something concrete enough to evaluate here.", "expected_impact": "Saves 2 hours/week."})
    assert calls[-1] == ("anthropic", "claude-haiku-5-5")


def test_unknown_provider_rejected(client):
    assert client.post("/api/ideas/IDEA-001/evaluate", headers=MGR, json={"provider": "nope"}).status_code == 400


def test_validation_requires_description(client):
    assert client.post("/api/ideas", headers=EMP, json={"title": "Hi", "department": "QA"}).status_code == 422
    assert client.post("/api/ideas", headers=EMP, json={"description": "long enough text", "department": "Nope"}).status_code == 422


@pytest.mark.parametrize("iid", [s[0] for s in SAMPLE_IDEAS])
def test_each_sample_has_reasoned_criteria(client, iid):
    rep = client.get(f"/api/ideas/{iid}", headers=MGR).json()["evaluation"]["report"]
    assert rep["summary"] and rep["recommended_next_step"] and rep["uncertainty"]
    assert "approve" not in rep["recommended_next_step"].lower().split()  # AI never decides


def test_assessment_references_resolve_to_readable_evidence(client):
    d = client.get("/api/ideas/IDEA-003", headers=EMP).json()
    ev = d["evidence"]
    refs = [r for c in d["evaluation"]["report"]["criteria"] for r in c["references"]]
    assert refs and all(r in ev for r in refs)
    pri = [v for k, v in ev.items() if v["kind"] == "priority"]
    assert pri and pri[0]["label"].startswith("Strategic priority: ") and pri[0]["quote"]
    idea = [v for v in ev.values() if v["kind"] == "idea"]
    assert any(v["label"] == "From the idea: Description" and v["quote"] for v in idea)
