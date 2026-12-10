"""Initiatives & impact measurement (spec sections 3-12, acceptance criteria 1-18)."""
import pytest

from tests.conftest import EMP, FARHAN, KAVYA, MGR, NEHA, SNEHA, SUNITA, as_

ANIKA, RAVI = as_("u-anika"), as_("u-ravi")
D = "/api/delivery"


def get(c, n, who=MGR):
    return c.get(f"{D}/initiatives/{n}", headers=who).json()


def add_metric(c, n, who, **kw):
    body = {"name": "Metric", "unit": "per month", "direction": "decrease", "planned": 1, **kw}
    return c.post(f"{D}/initiatives/{n}/metrics", headers=who, json=body)


def report(c, metric_id, who, value, period, evidence="E-T-1", **kw):
    return c.post(f"{D}/metrics/{metric_id}/measurements", headers=who,
                  json={"on": "2027-01-10", "value": value, "period": period, "evidence_ref": evidence, **kw})


def metric(view, name):
    return next(m for m in view["metrics"] if m["name"] == name)


def planning_initiative(owner="u-neha"):
    """A planning-stage initiative inserted directly (the approval flow itself is covered in test_prd)."""
    from sqlmodel import Session
    from app.db import engine
    from app.tenancy import bind_tenant
    from delivery.models import Initiative
    with Session(engine) as s:
        bind_tenant(s, "t-corvanta")
        i = Initiative(title="Planning test", source_idea_ids="IDEA-008", owner="Neha Joshi", owner_id=owner,
                       tenant_id="t-corvanta")
        s.add(i)
        s.commit()
        return i.id


# 1, 14: several metrics per initiative, in different outcome categories, no forced financial metric
def test_multiple_metrics_and_outcome_categories(demo):
    r = add_metric(demo, 2, RAVI, name="Developer satisfaction with reviews", unit="score (1-5)", direction="increase",
                   baseline=3.1, baseline_period="Nov 2026 survey", evidence_ref="SURVEY-11", planned=4,
                   outcome_category="employee", measurement_method="Same 5-question pulse survey, 30+ responses",
                   evidence_required="Survey export", verifier_id="u-farhan")
    assert r.status_code == 201, r.text
    v = get(demo, 2)
    assert len(v["metrics"]) == 3
    cats = {m["outcome_category"] for m in v["metrics"]}
    assert {"employee", "operational", "technical"} <= cats and "financial" not in cats
    m = metric(v, "Developer satisfaction with reviews")
    assert m["verifier"] == "Farhan Sheikh" and m["measurement_method"].startswith("Same 5-question")
    assert m["target_status"] == "proposed" and m["baseline_status"] == "established"
    assert add_metric(demo, 2, RAVI, name="x", baseline=1, evidence_ref="E", outcome_category="vibes").status_code == 422


# 2: baseline with evidence; evidence is required for an established baseline
def test_baseline_recorded_with_evidence(demo):
    assert add_metric(demo, 2, RAVI, name="No evidence", baseline=10).status_code == 422
    r = add_metric(demo, 2, RAVI, name="With evidence", baseline=10, evidence_ref="LOG-1", baseline_period="Oct 2026")
    assert r.status_code == 201
    m = metric(get(demo, 2), "With evidence")
    assert m["baseline"] == 10 and m["evidence_ref"] == "LOG-1" and m["baseline_status_label"] == "Baseline established"


# 3, 5: missing baseline is never zero; a baseline measurement task can be created
def test_missing_baseline_is_not_zero_and_task_can_be_created(demo):
    assert add_metric(demo, 2, RAVI, name="Nothing").status_code == 422  # no baseline, no task, no reason
    r = add_metric(demo, 2, RAVI, name="Support requests", baseline_status="measuring",
                   baseline_task="Count support requests for two weeks from the helpdesk", baseline_task_due="2027-01-29")
    assert r.status_code == 201, r.text
    m = metric(get(demo, 2), "Support requests")
    assert m["baseline"] is None and m["baseline_status"] == "measuring"
    assert m["baseline_task_due"] == "2027-01-29"
    assert "still being measured" in m["attainment_note"]
    report(demo, m["id"], RAVI, 4, "Jan 2027")
    m = metric(get(demo, 2), "Support requests")
    assert m["actual"] == 4 and m["realisation_pct"] is None and m["planned_improvement"] is None
    # finishing the task with evidence establishes it
    r = demo.post(f"{D}/metrics/{m['id']}/baseline", headers=RAVI,
                  json={"status": "established", "value": 9, "period": "2 weeks", "evidence_ref": "HELPDESK-EXPORT"})
    m = metric(r.json(), "Support requests")
    assert m["baseline"] == 9 and m["baseline_task"].startswith("Count support")
    assert m["realisation_pct"] == pytest.approx((9 - 4) / (9 - 1) * 100, abs=0.1)


# 4: a genuinely new metric starts at zero (with a reason); a missing value never becomes zero
def test_new_metric_zero_baseline(demo):
    assert add_metric(demo, 2, RAVI, name="Zero no reason", baseline_status="new_zero").status_code == 422
    r = add_metric(demo, 2, RAVI, name="Revenue from the review add-on", unit="INR/month", direction="increase",
                   kind="financial", planned=50000, baseline_status="new_zero",
                   baseline_note="The add-on did not exist before; no revenue stream to measure")
    assert r.status_code == 201, r.text
    m = metric(get(demo, 2), "Revenue from the review add-on")
    assert m["baseline"] == 0 and m["baseline_status"] == "new_zero" and m["outcome_category"] == "financial"
    report(demo, m["id"], RAVI, 20000, "Jan 2027")
    m = metric(get(demo, 2), "Revenue from the review add-on")
    assert m["realisation_pct"] == 40.0  # zero baseline handled: 20000 / 50000


# D: baseline unavailable with reason; approval states the caveat
def test_baseline_unavailable_with_reason(demo):
    hotfix = metric(get(demo, 2), "Production hotfixes from migrations")
    assert hotfix["baseline_status"] == "unavailable" and hotfix["baseline"] is None
    assert "cannot be verified" in hotfix["attainment_note"]
    r = demo.post(f"{D}/metrics/{hotfix['id']}/approve-target", headers=SUNITA, json={"decision": "approve"})
    assert r.status_code == 200
    hist = r.json()["review_history"]
    assert any("cannot be verified" in e["comment"] for e in hist if e["action"] == "target_approved")


# 6: proposed, provisional and approved targets are distinct; approval needs an independent reviewer
def test_target_states(demo):
    r = add_metric(demo, 2, RAVI, name="Rollback scripts present", unit="%", direction="increase", planned=95,
                   baseline_status="measuring", baseline_task="Audit the last 30 migration PRs")
    mid = r.json()["id"]
    assert metric(get(demo, 2), "Rollback scripts present")["target_status"] == "proposed"
    assert demo.post(f"{D}/metrics/{mid}/approve-target", headers=RAVI).status_code == 403  # owner
    assert demo.post(f"{D}/metrics/{mid}/approve-target", headers=EMP).status_code in (403, 404)
    r = demo.post(f"{D}/metrics/{mid}/approve-target", headers=SUNITA, json={"decision": "approve"})
    assert r.status_code == 409 and "provisional" in r.json()["detail"]  # no baseline yet
    r = demo.post(f"{D}/metrics/{mid}/approve-target", headers=SUNITA, json={"decision": "provisional", "note": "Until the audit"})
    assert metric(r.json(), "Rollback scripts present")["target_status"] == "provisional"
    demo.post(f"{D}/metrics/{mid}/baseline", headers=RAVI,
              json={"status": "established", "value": 64, "evidence_ref": "AUDIT-30"})
    r = demo.post(f"{D}/metrics/{mid}/approve-target", headers=SUNITA, json={"decision": "approve"})
    m = metric(r.json(), "Rollback scripts present")
    assert m["target_status"] == "approved" and m["target_approved_by"] == "Sunita Rao"
    # changing the target sends it back to proposed
    r = demo.patch(f"{D}/metrics/{mid}", headers=RAVI, json={"planned": 90})
    assert metric(r.json(), "Rollback scripts present")["target_status"] == "proposed"


# 7, 8, 9, 10, 12: history, owner reports, no self-verification, decisions, more evidence
def test_reporting_and_independent_verification(demo):
    turnaround = metric(get(demo, 2), "Migration PR review turnaround")
    first = turnaround["measurements"][0]
    r = report(demo, turnaround["id"], RAVI, 15, "Dec 2026", evidence="E-004-C", note="After rollout to 2 teams")
    assert r.status_code == 201
    new = r.json()
    # owner (and reporter) cannot verify their own result
    assert demo.post(f"{D}/measurements/{new['id']}/verify", headers=RAVI, json={"decision": "verify"}).status_code == 403
    assert not next(x for x in metric(get(demo, 2, RAVI), "Migration PR review turnaround")["measurements"]
                    if x["id"] == new["id"])["can_verify"]
    # not authorised
    assert demo.post(f"{D}/measurements/{new['id']}/verify", headers=SNEHA, json={"decision": "verify"}).status_code == 403
    # reasons required for anything but verify
    assert demo.post(f"{D}/measurements/{new['id']}/verify", headers=FARHAN,
                     json={"decision": "request_evidence"}).status_code == 422
    r = demo.post(f"{D}/measurements/{new['id']}/verify", headers=FARHAN,
                  json={"decision": "request_evidence", "note": "Attach the Git host export"})
    assert r.status_code == 200
    m = metric(r.json(), "Migration PR review turnaround")
    assert m["verification_status"] == "needs_evidence" and m["verified_actual"] is None
    # cannot verify until the owner adds evidence
    assert demo.post(f"{D}/measurements/{new['id']}/verify", headers=FARHAN, json={"decision": "verify"}).status_code == 409
    r = demo.post(f"{D}/measurements/{new['id']}/evidence", headers=RAVI, json={"evidence_ref": "GIT-EXPORT-DEC"})
    x = next(x for x in metric(r.json(), "Migration PR review turnaround")["measurements"] if x["id"] == new["id"])
    assert x["evidence_ref"] == "E-004-C; GIT-EXPORT-DEC" and x["verification"] == "unverified"
    r = demo.post(f"{D}/measurements/{new['id']}/verify", headers=FARHAN,
                  json={"decision": "verify", "note": "Export matches; comparable months"})
    v = r.json()
    m = metric(v, "Migration PR review turnaround")
    assert m["verified_actual"] == 15 and m["verified_by"] == "Farhan Sheikh"
    assert m["verified_attainment_pct"] == pytest.approx((20 - 15) / (20 - 12) * 100, abs=0.1)
    # history is preserved: both measurements remain; every decision is in the review history
    assert {x["id"] for x in m["measurements"]} >= {first["id"], new["id"]}
    actions = [e["action"] for e in v["review_history"] if e["subject"] == "measurement" and e["subject_id"] == new["id"]]
    assert actions == ["verify", "evidence_added", "request_evidence", "reported"]  # newest first


def test_reject_and_return_for_correction(demo):
    blocked = metric(get(demo, 1), "Blocked testing time")
    pending = next(x for x in blocked["measurements"] if x["verification"] == "unverified")
    r = demo.post(f"{D}/measurements/{pending['id']}/verify", headers=KAVYA,
                  json={"decision": "return", "note": "Week 0 includes a public holiday; report a normal week"})
    assert r.status_code == 200
    b = metric(r.json(), "Blocked testing time")
    assert b["actual"] == 3.5  # the returned value no longer counts as the latest reported result
    # the returned one is still in the history and a corrected value can be reported for the same period
    assert any(x["verification"] == "returned" for x in b["measurements"])
    corrected = report(demo, blocked["id"], ANIKA, 2.2, "Week 0", evidence="E-001-D").json()
    r = demo.post(f"{D}/measurements/{corrected['id']}/verify", headers=KAVYA,
                  json={"decision": "reject", "note": "Booking log does not support this figure"})
    b = metric(r.json(), "Blocked testing time")
    assert b["verification_status"] == "rejected" and b["verified_actual"] == 3.5


# designated verifier must be independent and authorised
def test_designated_verifier_must_be_independent(demo):
    r = add_metric(demo, 2, RAVI, name="x", baseline=1, evidence_ref="E", verifier_id="u-ravi")
    assert r.status_code == 422 and "owner" in r.json()["detail"]
    r = add_metric(demo, 2, RAVI, name="y", baseline=1, evidence_ref="E", verifier_id="u-rahul")
    assert r.status_code == 422 and "not authorised" in r.json()["detail"]


# 11, 13: evidence required for verification; a POC is recognised without a financial claim
def test_poc_outcome_needs_evidence_and_claims_no_money(demo):
    v = get(demo, 2)
    poc = next(o for o in v["outcomes"] if o["achievement_stage"] == "working_poc")
    assert poc["status"] == "verified" and v["achievement_stage"] == "working_poc"
    lesson = next(o for o in v["outcomes"] if o["category"] == "learning")
    assert lesson["evidence_missing"]
    r = demo.post(f"{D}/outcomes/{lesson['id']}/verify", headers=FARHAN, json={"decision": "verify"})
    assert r.status_code == 422 and "Evidence required" in r.json()["detail"]
    demo.post(f"{D}/outcomes/{lesson['id']}/evidence", headers=RAVI, json={"evidence_ref": "WIKI-LESSONS-12"})
    assert demo.post(f"{D}/outcomes/{lesson['id']}/verify", headers=FARHAN, json={"decision": "verify"}).status_code == 200
    s = demo.get(f"{D}/dashboard", headers=MGR).json()["impact_summary"]
    tech = next(c for c in s["categories"] if c["category"] == "technical")
    fin = next(c for c in s["categories"] if c["category"] == "financial")
    assert any("Working POC" in o["title"] for o in tech["outcomes"])
    assert all(x["metric"] != "Working POC" for x in fin["verified"])
    assert next(x for x in s["achievement_reached"] if x["stage"] == "working_poc")["initiatives"] >= 1


# stages are never advanced automatically, and later stages have prerequisites
def test_achievement_stage_rules(demo):
    r = demo.post(f"{D}/initiatives/2/outcomes", headers=RAVI, json={
        "category": "operational", "title": "Implemented for all teams", "evidence_ref": "E-ROLL",
        "achievement_stage": "implemented"})
    o = next(x for x in r.json()["outcomes"] if x["title"] == "Implemented for all teams")
    assert r.json()["achievement_stage"] == "working_poc"  # recording it does not advance anything
    r = demo.post(f"{D}/outcomes/{o['id']}/verify", headers=FARHAN, json={"decision": "verify"})
    assert r.status_code == 409 and "not implemented" in r.json()["detail"]
    r = demo.post(f"{D}/initiatives/2/outcomes", headers=RAVI, json={
        "category": "financial", "title": "Impact", "evidence_ref": "E", "achievement_stage": "impact_verified"})
    o = next(x for x in r.json()["outcomes"] if x["title"] == "Impact")
    r = demo.post(f"{D}/outcomes/{o['id']}/verify", headers=FARHAN, json={"decision": "verify"})
    assert r.status_code == 409 and "verified metric result" in r.json()["detail"]
    assert demo.post(f"{D}/initiatives/2/outcomes", headers=FARHAN,
                     json={"category": "technical", "title": "x"}).status_code == 403  # owner only


# 15: unlike units are never combined; results without a usable baseline are never summed
def test_incompatible_units_never_combined(demo):
    s = demo.get(f"{D}/dashboard", headers=MGR).json()["impact_summary"]
    for c in s["categories"]:
        keys = [(x["metric"], x["unit"], x["period"], x["basis"], x["initiative_id"]) for x in c["verified"]]
        assert len(keys) == len(set(keys))
    fin = next(c for c in s["categories"] if c["category"] == "financial")
    assert fin["verified"] == [{"metric": "Staging cloud cost", "unit": "INR/month", "period": "Oct 2026",
                                "basis": "improvement", "value": 8000.0, "initiative_id": None}]
    op = next(c for c in s["categories"] if c["category"] == "operational")
    assert all(x["unit"] != "INR/month" for x in op["verified"])  # hours are not money
    assert "never added" in s["basis"]


# 16: attainment is safe with missing values, zero baselines, wrong-way targets and value/range targets
def test_attainment_calculation_rules():
    from delivery.impact import attainment, attainment_basis, attainment_note, target_met
    from delivery.models import Direction, ImpactMetric
    m = ImpactMetric(name="x", unit="u", planned=10, baseline=0, baseline_status="new_zero", direction=Direction.increase)
    assert attainment(m, 5) == 50.0 and attainment(m, None) is None
    m = ImpactMetric(name="x", unit="u", planned=0, baseline=0, baseline_status="established", direction=Direction.decrease)
    assert attainment(m, 0) is None and "not an improvement" in attainment_note(m, 0)  # no division by zero
    m = ImpactMetric(name="x", unit="u", planned=5, baseline=None, direction=Direction.decrease)
    assert attainment(m, 3) is None and "not established" in attainment_note(m, 3)
    m = ImpactMetric(name="x", unit="u", planned=5, baseline=None, baseline_status="measuring", direction=Direction.decrease)
    assert attainment(m, 3) is None
    m = ImpactMetric(name="x", unit="h", planned=2, target_max=4, baseline=8, baseline_status="established",
                     direction=Direction.target)
    assert attainment(m, 3) is None and target_met(m, 3) is True and target_met(m, 5) is False
    assert "met or not met" in attainment_basis(m)
    m = ImpactMetric(name="x", unit="h", planned=12, baseline=20, baseline_status="established", direction=Direction.decrease)
    assert attainment(m, 24) == -50.0  # worse than baseline is shown, not hidden
    assert "(baseline - result)" in attainment_basis(m)


def test_initiative_attainment_is_primary_metric_not_an_average(demo):
    v = get(demo, 1)
    assert v["primary_metric"]["name"] == "Blocked testing time"
    assert v["avg_verified_attainment_pct"] == v["primary_metric"]["verified_attainment_pct"] == 30.0
    assert v["business_objective"].startswith("Stop QA and Dev")


# start gate: a baseline still being measured blocks implementation start
def test_start_needs_baseline_established(demo):
    n = planning_initiative()
    demo.post(f"{D}/initiatives/{n}/milestones", headers=NEHA, json={"title": "m", "due_date": "2027-02-01"})
    r = add_metric(demo, n, NEHA, name="Turnaround", baseline_status="measuring", baseline_task="Time 20 tasks")
    assert r.status_code == 201
    mid = r.json()["id"]
    r = demo.post(f"{D}/initiatives/{n}/start", headers=NEHA)
    assert r.status_code == 409 and "baseline measurement" in r.json()["detail"]
    demo.post(f"{D}/metrics/{mid}/baseline", headers=NEHA, json={"status": "established", "value": 6, "evidence_ref": "T-20"})
    assert demo.post(f"{D}/initiatives/{n}/start", headers=NEHA).status_code == 200


def test_baseline_locked_after_verification(demo):
    cost = metric(get(demo, 1), "Staging cloud cost")
    r = demo.post(f"{D}/metrics/{cost['id']}/baseline", headers=ANIKA,
                  json={"status": "established", "value": 500000, "evidence_ref": "X"})
    assert r.status_code == 409


def test_suggestions_are_labelled_and_store_nothing(demo):
    before = get(demo, 2)
    s = demo.get(f"{D}/initiatives/2/measurement-suggestions", headers=RAVI).json()
    assert s["label"].startswith("Suggestions only")
    assert s["metrics"] and s["target_approaches"] and s["questions"] and s["measurement_risks"]
    assert all("baseline" not in m or m.get("baseline") is None for m in s["metrics"])  # no invented values
    after = get(demo, 2)
    assert len(after["metrics"]) == len(before["metrics"]) and after["outcomes"] == before["outcomes"]


# 17, 18: existing workflows still work (milestones, health, lifecycle) and legacy verify payloads are accepted
def test_existing_workflows_unchanged(demo):
    i = get(demo, 2)
    ms = next(m for m in i["milestones"] if m["status"] != "done")
    assert demo.patch(f"{D}/milestones/{ms['id']}", headers=RAVI, json={"status": "done"}).status_code == 200
    pii = get(demo, 3, SNEHA)
    m = pii["metrics"][0]["measurements"][-1]
    r = demo.post(f"{D}/measurements/{m['id']}/verify", headers=FARHAN, json={"accept": True, "note": "Checked"})
    assert r.status_code == 200 and r.json()["idea_statuses"]["IDEA-007"] == "Impact Verified"
    assert demo.get(f"{D}/data-quality", headers=SUNITA).status_code == 200
    assert demo.get("/api/ideas", headers=MGR).status_code == 200
