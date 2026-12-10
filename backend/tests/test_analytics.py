"""Analytics spec (KPIs as documented; unapproved targets/thresholds provisional)."""
from tests.conftest import ADMIN, EMP, LAKSHMI, SUNITA, as_

ANIKA = as_("u-anika")


def test_dashboard_states_basis_scope_and_data_label(demo):
    d = demo.get("/api/delivery/dashboard", headers=SUNITA).json()
    assert d["meta"]["data"] == "simulated" and "Corvanta" in d["meta"]["tenant"]
    for k in ("pipeline", "decision_turnaround", "approval_rate", "implementation_rate", "owner_coverage", "verified_impact"):
        assert d["kpi_basis"][k]
    assert "approved /" in d["kpi_basis"]["approval_rate"] and "parked" in d["kpi_basis"]["approval_rate"]


def test_targets_provisional_until_independent_approval(demo):
    i = demo.get("/api/delivery/initiatives/1", headers=SUNITA).json()
    m = i["metrics"][0]
    assert m["target_status"] == "proposed"  # owner's proposal: not yet a committed company outcome
    assert demo.post(f"/api/delivery/metrics/{m['id']}/approve-target", headers=ANIKA).status_code == 403  # owner
    assert demo.post(f"/api/delivery/metrics/{m['id']}/approve-target", headers=EMP).status_code in (403, 404)
    r = demo.post(f"/api/delivery/metrics/{m['id']}/approve-target", headers=SUNITA)
    assert r.status_code == 200, r.text
    assert next(x for x in r.json()["metrics"] if x["id"] == m["id"])["target_status"] == "approved"
    assert demo.post(f"/api/delivery/metrics/{m['id']}/approve-target", headers=SUNITA).status_code == 409


def test_data_quality_lists_gaps_with_provisional_thresholds(demo):
    assert demo.get("/api/delivery/data-quality", headers=EMP).status_code == 403
    assert demo.get("/api/delivery/data-quality", headers=ADMIN).status_code == 403  # admin-only: no idea records
    d = demo.get("/api/delivery/data-quality", headers=SUNITA).json()
    assert "provisional" in d["thresholds"]["status"]
    assert d["counts"].get("provisional_target", 0) >= 1
    assert all(set(x) == {"kind", "ref", "detail"} for x in d["issues"])


def test_attainment_not_calculable_is_explained(demo):
    i = demo.get("/api/delivery/initiatives/1", headers=LAKSHMI).json()
    for m in i["metrics"]:
        if m["realisation_pct"] is None:
            assert m["attainment_note"]
