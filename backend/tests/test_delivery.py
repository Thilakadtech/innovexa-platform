"""Delivery tracking on the demo seed: owner-only edits, ROI kept as a scenario, verification."""
import pytest

from tests.conftest import EMP, FARHAN, KAVYA, LAKSHMI, MGR, SNEHA, SUNITA, as_

ANIKA, RAVI = as_("u-anika"), as_("u-ravi")


def init(c, n, who=MGR):
    return c.get(f"/api/delivery/initiatives/{n}", headers=who).json()


def test_dashboard_totals_and_pipeline(demo):
    d = demo.get("/api/delivery/dashboard", headers=MGR).json()
    t = d["totals"]
    assert t["initiatives"] == 3 and t["ideas_in_delivery"] == 5
    assert t["milestones_overdue"] == 1 and t["health"]["at_risk"] == 1
    assert d["pipeline"]["In Implementation"] == 4 and d["pipeline"]["Implemented"] == 1
    assert d["kpis"]["owner_coverage_pct"] == 100.0 and d["kpis"]["approval_rate_pct"] == 100.0
    assert d["kpis"]["decision_turnaround_days_median"] == 6.0
    assert d["simulation_label"].startswith("Simulated")
    # verified and unverified totals are separate, grouped by metric, unit and period
    assert {"metric": "Blocked testing time", "unit": "hours/week", "period": "Week -4", "improvement": 1.5} \
        in d["verified_impact"]
    assert all(x["period"] != "Week -4" for x in d["unverified_impact"] if x["metric"] == "Blocked testing time")


def test_sensitive_initiative_hidden(demo):
    assert 3 not in [i["id"] for i in demo.get("/api/delivery/initiatives", headers=EMP).json()]
    assert demo.get("/api/delivery/initiatives/3", headers=EMP).status_code == 404
    assert demo.get("/api/delivery/dashboard", headers=EMP).json()["totals"]["initiatives"] == 2
    assert demo.get("/api/delivery/initiatives/3", headers=SNEHA).status_code == 200


def test_roi_is_a_labelled_scenario_not_verified_money(demo):
    staging = init(demo, 1)
    roi = staging["roi_scenario_planned"]
    assert roi["annual_benefit"] == 260000 and roi["roi_pct"] == 333.3 and roi["payback_months"] == 2.4
    assert "Scenario only" in roi["label"]
    assert "realised_annual_benefit" not in demo.get("/api/delivery/dashboard", headers=MGR).json()["totals"]


def test_decrease_metric_attainment(demo):
    pii = init(demo, 3, SNEHA)
    refresh = next(m for m in pii["metrics"] if m["name"] == "QA data refresh time")
    assert refresh["realisation_pct"] == pytest.approx((48 - 9) / (48 - 8) * 100, abs=0.1)
    assert refresh["verified_attainment_pct"] is None and refresh["actual_verification"] == "unverified"


def test_only_owner_edits_and_only_approver_assigns(demo):
    i = init(demo, 2)
    overdue = next(m for m in i["milestones"] if m["overdue"])
    assert demo.patch(f"/api/delivery/milestones/{overdue['id']}", headers=MGR, json={"status": "done"}).status_code == 403
    demo.patch(f"/api/delivery/milestones/{overdue['id']}", headers=RAVI, json={"status": "done"})
    i = init(demo, 2)
    assert i["suggested_health"] == "on_track"
    assert next(m for m in i["milestones"] if m["id"] == overdue["id"])["completed_on"] == "2027-01-15"
    demo.post("/api/delivery/initiatives/2/updates", headers=RAVI, json={"health": "on_track", "note": "Unblocked"})
    assert init(demo, 2)["health"] == "on_track"
    # owner reassignment needs the approver (leadership here)
    assert demo.patch("/api/delivery/initiatives/2", headers=RAVI, json={"owner_id": "u-neha"}).status_code == 403
    assert demo.patch("/api/delivery/initiatives/2", headers=SUNITA, json={"owner_id": "u-neha"}).json()["owner"] == "Neha Joshi"


def test_new_initiative_requires_approved_untracked_idea(demo):
    r = demo.post("/api/delivery/initiatives", headers=SUNITA,
                  json={"title": "x", "source_idea_ids": "IDEA-006", "owner_id": "u-neha"})
    assert r.status_code == 409 and "not Approved" in r.json()["detail"]
    r = demo.post("/api/delivery/initiatives", headers=SUNITA,
                  json={"title": "x", "source_idea_ids": "IDEA-001", "owner_id": "u-neha"})
    assert r.status_code == 409


def test_verification_moves_implemented_idea_to_impact_verified(demo):
    pii = init(demo, 3, LAKSHMI)
    m = pii["metrics"][0]["measurements"][-1]
    assert not m["can_verify"]  # Lakshmi is the owner and reporter
    assert demo.post(f"/api/delivery/measurements/{m['id']}/verify", headers=LAKSHMI, json={"accept": True}).status_code == 403
    assert demo.post(f"/api/delivery/measurements/{m['id']}/verify", headers=FARHAN,
                     json={"accept": False}).status_code == 422  # reason required to return
    d = demo.post(f"/api/delivery/measurements/{m['id']}/verify", headers=KAVYA,
                  json={"accept": True, "note": "Masking report checked against clone log."}).json()
    assert d["idea_statuses"]["IDEA-007"] == "Impact Verified"
    assert d["metrics"][0]["verified_attainment_pct"] == 100.0


def test_returned_actual_can_be_resubmitted(demo):
    m = init(demo, 2, RAVI)["metrics"][0]
    meas = m["measurements"][-1]
    demo.post(f"/api/delivery/measurements/{meas['id']}/verify", headers=KAVYA,
              json={"accept": False, "note": "Median uses only 3 PRs; extend the sample."})
    r = demo.post(f"/api/delivery/metrics/{m['id']}/measurements", headers=RAVI,
                  json={"on": "2027-01-14", "value": 17, "period": meas["period"], "evidence_ref": "E-004-C"})
    assert r.status_code == 201
    assert init(demo, 2, RAVI)["metrics"][0]["actual"] == 17
