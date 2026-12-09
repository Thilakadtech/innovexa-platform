"""Business-growth ideas (new products, client and product improvements) and the company profile."""
from tests.conftest import ADMIN, EMP, MGR


def ev_of(c, iid, who=MGR):
    return c.get(f"/api/ideas/{iid}", headers=who).json()["evaluation"]


def test_growth_samples_are_judged_as_growth_with_business_case(client):
    expected = {"IDEA-009": "new_product", "IDEA-010": "client_improvement", "IDEA-011": "product_improvement"}
    for iid, t in expected.items():
        ev = ev_of(client, iid)
        rep = ev["report"]
        assert rep["idea_type"] == t and rep["business_case"], iid
        assert ev["complete"] and ev["weighted_score"] >= 60, (iid, ev["weighted_score"])  # demo shows a score
        refs = [r for c in rep["criteria"] for r in c["references"]]
        assert "PROFILE-v1.company" in refs  # judged against the company profile
    assert ev_of(client, "IDEA-001")["report"]["business_case"] is None  # internal improvement
    rep9 = ev_of(client, "IDEA-009")["report"]
    assert {"Product", "Sales", "Finance"} <= {d["department"] for d in rep9["suggested_departments"]}
    assert "priority-07" in {p["priority_id"] for p in rep9["strategic_priorities"]}


def test_growth_filter_and_type_validation(client):
    growth = client.get("/api/ideas?idea_type=growth", headers=MGR).json()
    assert {i["id"] for i in growth} == {"IDEA-009", "IDEA-010", "IDEA-011"}
    bad = client.post("/api/ideas", headers=EMP, json={"description": "Sell our test lab as a service", "idea_type": "x"})
    assert bad.status_code == 422


def test_new_product_without_pricing_is_incomplete_not_low(client):
    r = client.post("/api/ideas", headers=EMP, json={
        "idea_type": "new_product", "title": "Hospital appointment app",
        "description": "Build and launch a new appointment booking app for hospitals that we sell as our own product."})
    rep = ev_of(client, r.json()["idea"]["id"], EMP)["report"]
    cost = next(c for c in rep["criteria"] if c["key"] == "cost_effectiveness")
    assert cost["rating"] is None and "Unknown" in cost["rationale"]
    assert any("Pricing" in m for m in rep["missing_information"])


def test_company_profile_versioned_and_used_by_new_evaluations(client):
    prof = client.get("/api/company-profile", headers=EMP).json()["active"]
    assert prof["version"] == 1 and prof["strategic_priorities"]
    body = {k: prof[k] for k in ("name", "industry", "about", "domains", "products_services", "clients_markets",
                                 "strategic_priorities", "constraints")}
    body["domains"] = body["domains"] + ["Logistics"]
    assert client.put("/api/company-profile", headers=EMP, json=body).status_code == 403
    r = client.put("/api/company-profile", headers=ADMIN, json={**body, "note": "Added logistics clients"})
    assert r.status_code == 200 and r.json()["active"]["version"] == 2
    assert client.post("/api/ideas/IDEA-009/evaluate", headers=MGR, json={"provider": "offline"}).status_code in (200, 202)
    d = client.get("/api/ideas/IDEA-009", headers=MGR).json()
    versions = sorted(e["profile_version"] for e in d["evaluations"])
    assert versions == [1, 2]  # the earlier evaluation keeps the profile it used
    assert client.get("/api/meta", headers=EMP).json()["company"]["version"] == 2
