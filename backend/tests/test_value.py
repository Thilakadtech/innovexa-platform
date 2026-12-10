"""Value to the company (core of every idea) and the switched-off programme layer."""
from tests.conftest import ADMIN, EMP, LAKSHMI


def test_every_idea_gets_a_value_assessment_with_claims_kept_apart(client):
    r = client.post("/api/ideas", headers=EMP, json={
        "description": "Squad leads copy Jira numbers into the weekly status deck by hand. A script could build it "
                       "for every team in ten minutes and avoid copy errors.",
        "expected_impact": "About 2 hours saved per squad lead per week across 6 squads; fewer copy errors."})
    iid = r.json()["idea"]["id"]
    d = client.get(f"/api/ideas/{iid}", headers=EMP).json()
    v = d["value"]
    assert v["assessed"] and v["summary"]
    types = [i["type"] for i in v["items"]]
    assert "time_saved" in types and "quality" in types
    assert all(i["basis"] in ("employee_claim", "employee_measured", "ai_estimate") for i in v["items"])
    assert v["realisation"] == "potential" and v["verified"] == [] and v["claimed"][0]["label"] == "Expected impact"
    assert d["evaluation"]["prompt_version"] == "prompt-v8"


def test_implemented_innovation_is_realised_claimed_not_verified(client):
    r = client.post("/api/ideas", headers=EMP, json={
        "description": "A script builds the weekly status deck from Jira for every squad, used every Friday.",
        "expected_impact": "Saves about 2 hours per squad lead each week.", "maturity_stage": 6,
        "details": {"adoption": "6 squads use it weekly", "measured_results": "Deck time down from 2 h to 10 min"}})
    v = client.get(f"/api/ideas/{r.json()['idea']['id']}", headers=EMP).json()["value"]
    assert v["realisation"] == "realised_claimed" and v["stage"] == 6
    assert any(i["basis"] == "employee_measured" for i in v["items"])
    assert {c["label"] for c in v["claimed"]} >= {"Results the employee measured", "Users and adoption"}


def test_delivery_measurements_show_as_measured_and_verified_separately(demo):
    ideas = demo.get("/api/ideas", headers=LAKSHMI).json()
    seen = False
    for s in ideas:
        v = demo.get(f"/api/ideas/{s['id']}", headers=LAKSHMI).json()["value"]
        if v["measured"]:
            seen = True
            assert all("metric" in m and "value" in m for m in v["measured"])
            assert all(m.get("verified_by") for m in v["verified"])
            assert v["realisation"] in ("measured", "verified")
            if v["verified"]:  # no stale "what would show the value is real" list once verified
                assert v["realisation"] == "verified" and v["evidence_needed"] == []
    assert seen


def test_programme_layer_is_off_by_default(client, monkeypatch):
    from app import config
    monkeypatch.setattr(config, "PROGRAMMES_ENABLED", False)
    assert client.post("/api/programmes/from-template", headers=ADMIN,
                       json={"template": "adtech-innovation-league"}).status_code == 404
    lst = client.get("/api/programmes", headers=EMP).json()
    assert lst["enabled"] is False and lst["programmes"] == [] and lst["templates"] == []
    me = client.get("/api/me", headers=EMP).json()
    assert me["programmes_enabled"] is False and me["is_panel"] is False
    # stages and the fast track still work without any programme
    r = client.post("/api/ideas", headers=EMP, json={"description": "A working script that builds the weekly deck.",
                                                     "maturity_stage": 4})
    d = client.get(f"/api/ideas/{r.json()['idea']['id']}", headers=EMP).json()
    assert d["idea"]["pathway"] == "fast_track" and d["innovation"]["programme"] is None
