"""PRD v2.0 demo release gate: scenarios C1-C5 and tests T06-T09 (C1 and C3 are in test_ideas.py)."""
from tests.conftest import (ADMIN, DEEPAK, EMP, FARHAN, KAVYA, LAKSHMI, LEELA, MEERA, MGR, NEHA, NISHA, SNEHA, SUNITA,
                            VIKRAM, REV, as_)

TRIO = ["IDEA-001", "IDEA-002", "IDEA-003"]


def go(c, iid, who, to, reason=None, code=200):
    r = c.post(f"/api/ideas/{iid}/transition", headers=who, json={"to_status": to, "reason": reason})
    assert r.status_code == code, r.text
    return r.json()


def route(c, iid, **kw):
    kw.setdefault("consult_departments", kw.get("departments", []))  # these scenarios ask every department
    r = c.post(f"/api/ideas/{iid}/routing", headers=MGR, json=kw)
    assert r.status_code == 200, r.text
    return r.json()


def review(c, iid, who, dept=None, sme=None, rec="support", code=200, blocking=False):
    d = c.get(f"/api/ideas/{iid}", headers=who).json()
    a = next(x for x in d["reviews"] if (x["department"] == dept and x["kind"] == "department") or
             (sme and x["sme_area"] == sme))
    r = c.post(f"/api/ideas/{iid}/reviews/{a['id']}", headers=who,
               json={"recommendation": rec, "comments": f"{dept or sme} view on {iid}", "blocking": blocking})
    assert r.status_code == code, r.text
    return r.json()


def test_c2_overlap_link_keeps_credit(client):
    m = client.get("/api/overlap/ideas/IDEA-001/similar", headers=EMP).json()["matches"]
    assert {"IDEA-002", "IDEA-003"} <= {x["idea_id"] for x in m} and len(m) <= 3
    assert all(x["overlap_type"] in ("same_problem", "overlapping_solution", "complementary") and x["differences"]
               for x in m)
    r = client.post("/api/overlap/links", headers=EMP, json={"source_id": "IDEA-002", "target_id": "IDEA-001",
                                                             "note": "Same staging problem"}).json()
    assert r["status"] == "requested"
    assert client.post(f"/api/overlap/links/{r['link_id']}/confirm", headers=EMP).status_code == 403
    assert client.post(f"/api/overlap/links/{r['link_id']}/confirm", headers=MGR).json()["status"] == "confirmed"
    links = client.get("/api/overlap/ideas/IDEA-001/links", headers=EMP).json()
    assert links["related"][0]["idea_id"] == "IDEA-002" and links["related"][0]["confirmed_by"] == "Anita Desai"
    for iid, who in (("IDEA-001", "Priya Nair"), ("IDEA-002", "Rahul Mehta")):
        d = client.get(f"/api/ideas/{iid}", headers=EMP).json()
        assert d["idea"]["submitter"] == who and any(h["kind"] == "link" for h in d["history"])
    assert client.post("/api/overlap/merge", headers=EMP, json={
        "idea_ids": ["IDEA-001", "IDEA-002"], "title": "t", "department": "QA", "description": "d",
        "expected_impact": "i"}).status_code == 403


def test_c4_c5_idea_005_full_journey(client):
    # --- C4 review: routing, PMO + Finance reviews, revision loop, leadership route, rationale
    d = route(client, "IDEA-005", departments=["PMO", "Finance"], investment_inr=60000, risk_level="medium",
              sensitive_data=False)
    assert d["route"]["route"] == "leadership" and "above the INR 50,000 company limit" in d["route"]["reasons"][0]
    go(client, "IDEA-005", EMP, "Under Review", code=403)  # employees cannot triage
    go(client, "IDEA-005", MGR, "Under Review")
    review(client, "IDEA-005", MGR, "PMO")
    review(client, "IDEA-005", NISHA, "Finance", code=403)  # PMO head is not a Finance reviewer
    go(client, "IDEA-005", MGR, "Needs Revision", reason="Name the client billing systems in scope.")
    d = client.put("/api/ideas/IDEA-005", headers=VIKRAM, json={
        "title": "One-Click Client Holiday & Leave Sync", "department": "PMO",
        "description": "Parse OOO emails and calendar invites; flag mismatches between HRMS leave and the client "
                       "billing sheets for the 3 largest accounts before month-end invoicing.",
        "expected_impact": "Prevents invoice disputes and saves 12 hours/month for Finance.",
        "change_note": "Named the billing scope"}).json()
    assert d["idea"]["status"] == "Under Review" and d["idea"]["revision"] == 2
    assert next(r for r in d["reviews"] if r["department"] == "PMO")["stale"]
    d = go(client, "IDEA-005", MGR, "Decision Pending", code=409)
    assert "stale" in d["detail"] and "Finance review is pending" in d["detail"]
    review(client, "IDEA-005", MGR, "PMO")  # re-confirmation
    review(client, "IDEA-005", KAVYA, "Finance", rec="support_with_conditions")
    go(client, "IDEA-005", MGR, "Decision Pending")
    go(client, "IDEA-005", NISHA, "Approved", "ok", code=403)   # department head cannot: leadership route
    go(client, "IDEA-005", VIKRAM, "Approved", "ok", code=403)  # submitter / employee cannot
    go(client, "IDEA-005", SUNITA, "Approved", code=422)        # reason required
    d = go(client, "IDEA-005", SUNITA, "Approved", "Approved for the 3-account pilot; Finance validates savings.")
    dec = d["decisions"][-1]
    assert dec["outcome"] == "Approved" and dec["policy_version"] == 1 and dec["route"] == "leadership"
    assert dec["actor_name"] == "Sunita Rao"

    # --- C5 execution and verified impact (PRD simulated IDEA-005 numbers)
    # On approval the submitter owns the project by default; leadership hands it to Neha here.
    auto = d["initiative"]
    assert auto["owner_id"] == "u-vikram" and any(h["kind"] == "ownership" for h in d["history"])
    body = {"title": "Leave & billing sync pilot", "source_idea_ids": "IDEA-005", "owner_id": "u-neha",
            "contributors": "Vikram Shah", "resource_note": "1 analyst, 4 weeks", "target_date": "2027-03-01"}
    assert client.post("/api/delivery/initiatives", headers=SUNITA, json=body).status_code == 409  # already tracked
    iid = auto["id"]
    assert client.patch(f"/api/delivery/initiatives/{iid}", headers=MGR, json={"owner_id": "u-neha"}).status_code == 403
    client.patch(f"/api/delivery/initiatives/{iid}", headers=SUNITA, json={"owner_id": "u-neha"})
    init = client.patch(f"/api/delivery/initiatives/{iid}", headers=NEHA, json={
        "title": body["title"], "contributors": "Vikram Shah", "resource_note": body["resource_note"],
        "target_date": body["target_date"]}).json()
    assert init["owner"] == "Neha Joshi" and init["idea_statuses"]["IDEA-005"] == "Approved"
    assert client.post(f"/api/delivery/initiatives/{iid}/start", headers=NEHA).status_code == 409  # no plan yet
    assert client.post(f"/api/delivery/initiatives/{iid}/milestones", headers=KAVYA,
                       json={"title": "x", "due_date": "2027-02-01"}).status_code == 403
    ms = client.post(f"/api/delivery/initiatives/{iid}/milestones", headers=NEHA,
                     json={"title": "Mismatch report live for 3 accounts", "due_date": "2027-02-01"}).json()
    metric = client.post(f"/api/delivery/initiatives/{iid}/metrics", headers=NEHA, json={
        "name": "Reconciliation effort", "unit": "hours/month", "direction": "decrease", "baseline": 20,
        "baseline_period": "per month", "planned": 8, "target_period": "per month",
        "contributor_estimate": "12 hours/month saved (unverified claim)", "evidence_ref": "E-005-A"}).json()
    d = client.post(f"/api/delivery/initiatives/{iid}/start", headers=NEHA).json()
    assert d["idea_statuses"]["IDEA-005"] == "In Implementation"
    assert client.post(f"/api/delivery/initiatives/{iid}/complete", headers=NEHA, json={"note": "done"}).status_code == 409
    client.patch(f"/api/delivery/milestones/{ms['id']}", headers=NEHA, json={"status": "done"})
    d = client.post(f"/api/delivery/initiatives/{iid}/complete", headers=NEHA,
                    json={"note": "Report runs before every month-end close."}).json()
    assert d["idea_statuses"]["IDEA-005"] == "Implemented"
    actual = {"on": "2027-01-10", "value": 10, "period": "Dec 2026", "evidence_ref": "E-005-B"}
    m = client.post(f"/api/delivery/metrics/{metric['id']}/measurements", headers=NEHA, json=actual).json()
    # T09: duplicate benefit count and self-verification are rejected
    assert client.post(f"/api/delivery/metrics/{metric['id']}/measurements", headers=NEHA, json=actual).status_code == 409
    assert client.post(f"/api/delivery/measurements/{m['id']}/verify", headers=NEHA, json={"accept": True}).status_code == 403
    assert client.post(f"/api/delivery/measurements/{m['id']}/verify", headers=VIKRAM, json={"accept": True}).status_code == 403
    dash = client.get("/api/delivery/dashboard", headers=MGR).json()
    assert dash["verified_impact"] == [] and dash["unverified_impact"][0]["improvement"] == 10
    d = client.post(f"/api/delivery/measurements/{m['id']}/verify", headers=KAVYA,
                    json={"accept": True, "note": "Comparable monthly periods; logs E-005-A/B checked."}).json()
    met = d["metrics"][0]
    assert met["verified_improvement"] == 10 and met["verified_attainment_pct"] == 83.3
    assert d["idea_statuses"]["IDEA-005"] == "Impact Verified"
    dash = client.get("/api/delivery/dashboard", headers=MGR).json()
    assert dash["verified_impact"] == [{"metric": "Reconciliation effort", "unit": "hours/month",
                                        "period": "Dec 2026", "improvement": 10.0}]
    assert dash["pipeline"]["Impact Verified"] == 1 and dash["simulation_label"]
    go(client, "IDEA-005", VIKRAM, "Closed", "x", code=403)
    d = go(client, "IDEA-005", MGR, "Closed", "Outcome: 10 h/month released. Lesson: tag billing codes early.")
    kinds = {h["kind"] for h in d["history"]}
    assert {"routing", "review", "revised", "status_changed", "ownership", "milestone", "verification"} <= kinds


def test_t06_delegated_department_approval(client):
    d = route(client, "IDEA-006", departments=["Admin"], investment_inr=30000, risk_level="low", sensitive_data=False)
    assert d["route"]["route"] == "department_head" and d["route"]["approver_department"] == "Admin"
    go(client, "IDEA-006", MGR, "Under Review")
    review(client, "IDEA-006", MGR, "Admin", code=403)  # only an Admin reviewer
    review(client, "IDEA-006", LEELA, "Admin")
    go(client, "IDEA-006", MGR, "Decision Pending")
    go(client, "IDEA-006", NISHA, "Approved", "ok", code=403)   # other department's head
    go(client, "IDEA-006", MEERA, "Approved", "ok", code=403)   # submitter
    d = go(client, "IDEA-006", DEEPAK, "Approved", "Approved within delegated authority: one machine, 3rd floor.")
    assert d["decisions"][-1]["route"] == "department_head"


def test_t07_privacy_sensitive_specialist_consult(client):
    # High risk no longer forces leadership (user decision, 9 Dec): a specialist consult is recommended, and
    # once a reviewer adds one it must be complete before the decision.
    d = route(client, "IDEA-007", departments=["DBA"], investment_inr=10000, risk_level="high", sensitive_data=True,
              sme_areas=["security"])
    assert d["route"]["route"] == "department_head" and d["route"]["sme_recommended"] and not d["route"]["sme_required"]
    assert any(r["kind"] == "sme" and r["sme_area"] == "security" for r in d["reviews"])
    go(client, "IDEA-007", MGR, "Under Review")
    review(client, "IDEA-007", LAKSHMI, "DBA")
    assert "security SME review is pending" in go(client, "IDEA-007", MGR, "Decision Pending", code=409)["detail"]
    review(client, "IDEA-007", FARHAN, sme="security", rec="support_with_conditions")
    go(client, "IDEA-007", MGR, "Decision Pending")
    go(client, "IDEA-007", SNEHA, "Approved", "ok", code=403)  # submitter
    assert go(client, "IDEA-007", LAKSHMI, "Approved", "Approved with SME conditions.")["idea"]["status"] == "Approved"


def test_t08_access_denied_and_restricted_hidden(client):
    route(client, "IDEA-006", departments=["Admin"], investment_inr=30000, risk_level="low", sensitive_data=False)
    go(client, "IDEA-006", MGR, "Under Review")
    review(client, "IDEA-006", LEELA, "Admin")
    go(client, "IDEA-006", MGR, "Decision Pending")
    go(client, "IDEA-006", EMP, "Approved", "self-service", code=403)  # employee approval denied
    # IDEA-007 is sensitive: invisible to other employees, admins and leadership without a grant
    for who in (EMP, ADMIN, SUNITA):
        assert "IDEA-007" not in [i["id"] for i in client.get("/api/ideas", headers=who).json()]
        assert client.get("/api/ideas/IDEA-007", headers=who).status_code == 404
        assert client.get("/api/overlap/ideas/IDEA-007/similar", headers=who).status_code == 404
        m = client.post("/api/overlap/check", headers=who, json={
            "title": "Mask PII in QA snapshots", "description": "Mask customer emails, phone numbers and Aadhaar "
            "fields when production snapshots are cloned to QA.", "expected_impact": "Privacy compliance"}).json()
        assert all(x["idea_id"] != "IDEA-007" for x in m["matches"])
    assert client.get("/api/ideas/IDEA-007", headers=SNEHA).status_code == 200  # contributor
    assert client.get("/api/ideas/IDEA-007", headers=MGR).status_code == 200    # triage reviewer
    # routing grants exactly the people involved
    route(client, "IDEA-007", departments=["DBA"], investment_inr=90000, risk_level="high", sensitive_data=True)
    assert client.get("/api/ideas/IDEA-007", headers=SUNITA).status_code == 200  # above the limit: leadership
    assert client.get("/api/ideas/IDEA-007", headers=EMP).status_code == 404


def test_t09_threshold_change_reroutes_pending_only(client):
    # a decided idea under policy v1
    route(client, "IDEA-006", departments=["Admin"], investment_inr=30000, risk_level="low", sensitive_data=False)
    go(client, "IDEA-006", MGR, "Under Review")
    review(client, "IDEA-006", LEELA, "Admin")
    go(client, "IDEA-006", MGR, "Decision Pending")
    go(client, "IDEA-006", DEEPAK, "Approved", "Delegated approval.")
    # a pending idea at INR 30,000 in one department
    route(client, "IDEA-008", departments=["Dev"], investment_inr=30000, risk_level="low", sensitive_data=False)
    assert client.get("/api/ideas/IDEA-008", headers=MGR).json()["route"]["route"] == "department_head"
    assert client.put("/api/policy", headers=MGR, json={"threshold_inr": 20000}).status_code == 403
    p = client.put("/api/policy", headers=ADMIN, json={"threshold_inr": 20000, "note": "Tighter POC budget"}).json()
    assert p["active"]["version"] == 2 and len(p["versions"]) == 2
    # D-03: a routed idea is not silently re-routed; it is flagged until a reviewer re-routes it
    r = client.get("/api/ideas/IDEA-008", headers=MGR).json()["route"]
    assert r["route"] == "department_head" and r["policy_version"] == 1 and r["route_outdated"]
    assert client.post("/api/ideas/IDEA-008/reroute", headers=EMP, json={"reason": "x" * 5}).status_code in (403, 404)
    r = client.post("/api/ideas/IDEA-008/reroute", headers=MGR, json={"reason": "Policy v2 applies"}).json()["route"]
    assert r["route"] == "leadership" and r["policy_version"] == 2 and not r["route_outdated"]
    assert client.post("/api/ideas/IDEA-008/reroute", headers=MGR, json={"reason": "again"}).status_code == 409
    dec = client.get("/api/ideas/IDEA-006", headers=MGR).json()["decisions"][-1]
    assert dec["policy_version"] == 1 and dec["route"] == "department_head"  # history unchanged
    log = client.get("/api/audit", headers=MGR).json()
    assert log[0]["kind"] == "routing" and "Re-routed from policy v1" in log[0]["note"]
    assert any(e["kind"] == "policy_changed" and "v2" in e["note"] for e in log)
    admin_log = client.get("/api/audit", headers=ADMIN).json()  # admin-only: workspace events, no idea activity
    assert admin_log and all(e["idea_id"] is None for e in admin_log)
    assert any(e["kind"] == "policy_changed" for e in admin_log)
    assert client.get("/api/audit", headers=EMP).status_code == 403


def test_self_approval_blocked(client):
    d = client.post("/api/ideas", headers=SUNITA, json={
        "title": "Quarterly innovation showcase", "department": "PMO",
        "description": "A quarterly internal showcase where teams demo implemented ideas to leadership and peers.",
        "expected_impact": "More visibility for implemented ideas."}).json()
    iid = d["idea"]["id"]
    route(client, iid, departments=["PMO"], investment_inr=100000, risk_level="low", sensitive_data=False)
    go(client, iid, MGR, "Under Review")
    review(client, iid, MGR, "PMO")
    go(client, iid, MGR, "Decision Pending")
    assert "Self-approval is blocked" in go(client, iid, SUNITA, "Approved", "mine", code=403)["detail"]


def test_hold_when_policy_inputs_missing(client):
    d = route(client, "IDEA-004", departments=["DBA"])
    assert d["route"]["route"] == "hold" and "confirmed investment" in d["route"]["next_action"]
    go(client, "IDEA-004", MGR, "Under Review")
    review(client, "IDEA-004", LAKSHMI, "DBA")
    assert "confirm" in go(client, "IDEA-004", MGR, "Decision Pending", code=409)["detail"]


def test_demo_seed_state(demo):
    s = {i["id"]: i["status"] for i in demo.get("/api/ideas", headers=MGR).json()}
    assert s["IDEA-005"] == s["IDEA-008"] == "Submitted" and s["IDEA-006"] == "Under Review"
    assert s["IDEA-001"] == s["IDEA-004"] == "In Implementation" and s["IDEA-007"] == "Implemented"
    links = demo.get("/api/overlap/ideas/IDEA-001/links", headers=as_("u-priya")).json()["related"]
    assert {x["idea_id"] for x in links} == {"IDEA-002", "IDEA-003"}


def _merge(c, ids, headers):
    body = {"title": "Combined idea", "department": "DBA", "description": "Combined description of the merged ideas.",
            "expected_impact": "Fewer duplicate efforts"}
    return c.post("/api/overlap/merge", json={"idea_ids": ids, **body}, headers=headers)


def test_merged_idea_gets_revision_history_and_evaluation(client):
    assert _merge(client, TRIO, EMP).status_code == 403  # only a reviewer may merge
    r = _merge(client, TRIO, REV)
    assert r.status_code == 200, r.text
    new_id = r.json()["merged_idea_id"]
    d = client.get(f"/api/ideas/{new_id}", headers=REV).json()
    assert d["idea"]["status"] == "Submitted"
    assert len(d["revisions"]) == 1 and "Merged from" in (d["revisions"][0]["change_note"] or "")
    assert any(h["kind"] == "submitted" for h in d["history"])
    assert d["evaluations"] and d["evaluations"][0]["status"] == "done"
    # contributors are credited and count as submitters (no self-approval for them)
    assert "Rahul" in d["idea"]["submitter"]


def test_merged_sensitive_idea_stays_restricted(client):
    new_id = _merge(client, ["IDEA-004", "IDEA-007"], REV).json()["merged_idea_id"]
    assert client.get(f"/api/ideas/{new_id}", headers=SNEHA).status_code == 200
    assert client.get(f"/api/ideas/{new_id}", headers=EMP).status_code == 404
