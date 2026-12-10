"""Reporting-manager workflow (user decision, 9 Dec 2026): the submitter's manager triages, reviews and approves;
leadership only above the budget limit; on approval the submitter owns the project and builds the team."""
from tests.conftest import ADMIN, EMP, MGR, NISHA, LAKSHMI, SUNITA, as_

RAVI = as_("u-ravi")  # Rahul's reporting manager (Dev)


def submit(c, who=EMP):
    r = c.post("/api/ideas", headers=who, json={
        "title": "Flaky test quarantine dashboard", "department": "Dev",
        "description": "Track flaky tests per service and quarantine them automatically after three failures.",
        "expected_impact": "Fewer blocked merges."})
    assert r.status_code == 201, r.text
    return r.json()


def go(c, iid, who, to, reason="ok", code=200):
    r = c.post(f"/api/ideas/{iid}/transition", headers=who, json={"to_status": to, "reason": reason})
    assert r.status_code == code, r.text
    return r.json()


def route(c, iid, who=RAVI, inv=20000, **kw):
    r = c.post(f"/api/ideas/{iid}/routing", headers=who, json={
        "departments": ["Dev"], "investment_inr": inv, "risk_level": "low", "sensitive_data": False, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def test_manager_approves_within_limit_and_submitter_owns(client):
    d = submit(client)
    iid = d["idea"]["id"]
    assert d["idea"]["manager_id"] == "u-ravi" and d["manager"]["name"] == "Ravi Kumar"
    queue = {i["id"]: i["my_action"] for i in client.get("/api/ideas?action=true", headers=RAVI).json()}
    assert queue.get(iid) == "triage"
    assert iid not in {i["id"] for i in client.get("/api/ideas?action=true", headers=MGR).json()}
    d = route(client, iid)
    assert d["route"]["route"] == "manager" and d["route"]["approver_name"] == "Ravi Kumar" and d["reviews"] == []
    go(client, iid, RAVI, "Under Review")
    d = client.get(f"/api/ideas/{iid}", headers=RAVI).json()
    assert [a["label"] for a in d["actions"] if a["enabled"]][:2] == ["Approve", "Reject"]
    assert not any(a["to"] == "Decision Pending" for a in d["actions"])
    go(client, iid, NISHA, "Approved", code=403)      # another manager
    go(client, iid, LAKSHMI, "Approved", code=403)    # a department head who is not the manager
    go(client, iid, EMP, "Approved", code=403)        # the submitter
    d = go(client, iid, RAVI, "Approved", "Good fit; start with two services.")
    assert d["idea"]["status"] == "Approved" and d["decisions"][-1]["route"] == "manager"
    init = d["initiative"]
    assert init["owner_id"] == "u-rahul"
    # the owner builds the team and plans the work
    r = client.patch(f"/api/delivery/initiatives/{init['id']}", headers=EMP,
                     json={"contributors": "Priya Nair, Arjun Rao", "target_date": "2027-02-01"})
    assert r.status_code == 200 and r.json()["contributors"] == "Priya Nair, Arjun Rao"
    assert client.patch(f"/api/delivery/initiatives/{init['id']}", headers=MGR,
                        json={"contributors": "x"}).status_code == 403
    r = client.post(f"/api/delivery/initiatives/{init['id']}/milestones", headers=EMP,
                    json={"title": "Dashboard for two services", "due_date": "2027-01-15"})
    assert r.status_code == 201
    # the manager may hand ownership to someone else
    assert client.patch(f"/api/delivery/initiatives/{init['id']}", headers=RAVI,
                        json={"owner_id": "u-anika"}).json()["owner"] == "Anika Rao"


def test_above_limit_goes_to_leadership(client):
    iid = submit(client)["idea"]["id"]
    d = route(client, iid, inv=80000)
    assert d["route"]["route"] == "leadership" and "Ravi Kumar (reporting manager) endorses" in d["route"]["reasons"][0]
    go(client, iid, RAVI, "Under Review")
    d = client.get(f"/api/ideas/{iid}", headers=RAVI).json()
    assert any(a["label"] == "Endorse and send to leadership" and a["enabled"] for a in d["actions"])
    go(client, iid, RAVI, "Approved", code=403)
    go(client, iid, RAVI, "Decision Pending", reason=None)
    go(client, iid, RAVI, "Approved", code=403)
    d = go(client, iid, SUNITA, "Approved", "Funded for Q1.")
    assert d["decisions"][-1]["route"] == "leadership" and d["initiative"]["owner_id"] == "u-rahul"


def test_manager_asks_for_changes_and_rejects(client):
    iid = submit(client)["idea"]["id"]
    route(client, iid)
    go(client, iid, RAVI, "Under Review")
    go(client, iid, RAVI, "Needs Revision", "Add how many merges were blocked last month.")
    client.put(f"/api/ideas/{iid}", headers=EMP, json={
        "title": "Flaky test quarantine dashboard", "department": "Dev",
        "description": "Track flaky tests per service and quarantine them after three failures; 41 merges blocked in Nov.",
        "expected_impact": "Fewer blocked merges."})
    d = go(client, iid, RAVI, "Rejected", "Covered by the CI upgrade already planned.")
    assert d["decisions"][-1]["outcome"] == "Rejected" and d["initiative"] is None


def test_consults_block_until_done(client):
    iid = submit(client)["idea"]["id"]
    d = route(client, iid, sme_areas=["security"])
    go(client, iid, RAVI, "Under Review")
    assert "security SME review is pending" in go(client, iid, RAVI, "Approved", code=409)["detail"]


def test_no_manager_falls_back_to_reviewers(client):
    client.put("/api/tenant/people/u-rahul", headers=ADMIN,
               json={"department": "Dev", "title": "Software developer", "roles": ["EMP"], "manager_id": None})
    d = submit(client)
    assert d["idea"]["manager_id"] is None
    iid = d["idea"]["id"]
    assert client.get("/api/ideas?action=true", headers=MGR).json()[0]["id"] == iid
    d = route(client, iid, who=MGR)
    assert d["route"]["route"] == "department_head"


def test_people_reporting_manager(client):
    url = "/api/tenant/people/u-priya"
    base = {"department": "QA", "title": "QA engineer", "roles": ["EMP"]}
    assert client.put(url, headers=ADMIN, json={**base, "manager_id": "u-priya"}).status_code == 422  # self
    assert client.put("/api/tenant/people/u-ravi", headers=ADMIN, json={
        "department": "Dev", "title": "x", "roles": ["EMP", "REV", "OWN"], "manager_id": "u-rahul"}).status_code == 422  # loop
    assert client.put(url, headers=ADMIN, json={**base, "manager_id": "u-omar"}).status_code == 422  # admin-only
    r = client.put(url, headers=ADMIN, json={**base, "manager_id": "u-lakshmi"}).json()
    assert r["manager_id"] == "u-lakshmi" and r["manager_name"] == "Lakshmi Rao"
    assert client.put(url, headers=ADMIN, json=base).json()["manager_id"] == "u-lakshmi"  # unchanged when omitted
    people = {p["id"]: p for p in client.get("/api/tenant/people", headers=ADMIN).json()["people"]}
    assert people["u-rahul"]["manager_name"] == "Ravi Kumar"
    assert client.get("/api/me", headers=RAVI).json()["is_manager"] is True
    assert client.get("/api/me", headers=EMP).json()["is_manager"] is False


def test_leadership_decides_directly_without_extra_hop(client):
    # Rahul reports to Sunita (Leadership). Above the limit, she triages and approves in one go.
    client.put("/api/tenant/people/u-rahul", headers=ADMIN,
               json={"department": "Dev", "title": "Software developer", "roles": ["EMP"], "manager_id": "u-sunita"})
    iid = submit(client)["idea"]["id"]
    assert {i["id"]: i["my_action"] for i in client.get("/api/ideas?action=true", headers=SUNITA).json()}[iid] == "triage"
    route(client, iid, who=SUNITA, inv=500000)
    go(client, iid, SUNITA, "Under Review")
    d = client.get(f"/api/ideas/{iid}", headers=SUNITA).json()
    labels = [a["label"] for a in d["actions"] if a["enabled"]]
    assert "Approve" in labels and not any("leadership" in x for x in labels)
    d = go(client, iid, SUNITA, "Approved", "Funded.")
    assert d["idea"]["status"] == "Approved" and d["initiative"]["owner_id"] == "u-rahul"


def test_leadership_triages_and_decides_when_no_manager(client):
    client.put("/api/tenant/people/u-rahul", headers=ADMIN,
               json={"department": "Dev", "title": "Software developer", "roles": ["EMP"], "manager_id": None})
    iid = submit(client)["idea"]["id"]
    assert iid in {i["id"] for i in client.get("/api/ideas?action=true", headers=SUNITA).json()}
    d = route(client, iid, who=SUNITA, inv=10000)
    assert d["reviews"] == [] and d["route"]["route"] == "department_head"
    go(client, iid, SUNITA, "Under Review")
    assert go(client, iid, SUNITA, "Approved", "Go ahead.")["idea"]["status"] == "Approved"
