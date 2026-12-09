"""Company onboarding (spec sections 4, 7, 11): invitations, roles, suspension, setup checklist, launch.
All names, emails and values are fictional test data."""
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from tests.test_auth import PW, XRW, login


@pytest.fixture()
def newco(client):
    """A tenant fresh from 'create-tenant': pending setup, one admin with a password."""
    from app.db import engine
    from app.models import Role, Tenant, User
    from app.security import hash_password
    from app.tenancy import bind_tenant
    with Session(engine) as s:
        s.add(Tenant(id="t-new", name="NewCo (fictional)", status="pending_setup"))
        s.commit()
        bind_tenant(s, "t-new")
        s.add(User(id="u-pat", name="Pat Admin", department="IT Admin", roles=[Role.EMP, Role.ADM],
                   email="pat@pilot.example", password_hash=hash_password(PW)))
        s.commit()
    from tests.conftest import set_departments
    set_departments("t-new")
    import app.routers.auth as auth
    auth._failures.clear()
    import app.main as main
    c = TestClient(main.app, headers=XRW)
    assert login(c).status_code == 200
    return c


def invite(c, name, email, roles, dept="Dev"):
    r = c.post("/api/tenant/people", json={"name": name, "email": email, "department": dept, "roles": roles})
    assert r.status_code == 201, r.text
    return r.json()


def accept(path, password="Strong-Pass-12345"):
    import app.main as main
    c = TestClient(main.app, headers=XRW)
    token = path.split("token=")[1]
    assert c.get(f"/api/auth/invite?token={token}").json()["tenant_name"] == "NewCo (fictional)"
    return c, c.post("/api/auth/accept", json={"token": token, "password": password})


def test_invite_accept_and_link_is_single_use(newco):
    d = invite(newco, "Robin Reviewer", "robin@newco.example", ["REV"])
    assert d["person"]["status"] == "invited" and d["person"]["roles"] == ["REV"]  # no implicit Employee role
    c, r = accept(d["invite_path"], "weak")
    assert r.status_code == 422
    c, r = accept(d["invite_path"])
    assert r.status_code == 200 and r.json()["tenant_status"] == "pending_setup"
    # not an admin, so the unfinished workspace is closed to them
    assert c.get("/api/ideas").status_code == 403
    token = d["invite_path"].split("token=")[1]
    assert c.get(f"/api/auth/invite?token={token}").status_code == 404
    people = {p["email"]: p for p in newco.get("/api/tenant/people").json()["people"]}
    assert people["robin@newco.example"]["status"] == "active"


def test_duplicate_email_and_bad_input_rejected(newco):
    invite(newco, "Sam One", "sam@newco.example", ["EMP"])
    r = newco.post("/api/tenant/people", json={"name": "Sam Two", "email": "SAM@newco.example", "department": "Dev"})
    assert r.status_code == 409
    assert newco.post("/api/tenant/people", json={"name": "X Y", "email": "nope", "department": "Dev"}).status_code == 422
    assert newco.post("/api/tenant/people", json={"name": "X Y", "email": "x@y.example", "department": "Moon",
                                                  "roles": ["EMP"]}).status_code == 422
    assert newco.post("/api/tenant/people", json={"name": "X Y", "email": "x@y.example", "department": "Dev",
                                                  "roles": ["GOD"]}).status_code == 422


def test_admin_guards_and_suspension(newco):
    me = "u-pat"
    assert newco.put(f"/api/tenant/people/{me}", json={"department": "IT Admin", "roles": ["EMP"]}).status_code == 409
    assert newco.post(f"/api/tenant/people/{me}/suspend").status_code == 409
    d = invite(newco, "Lee Lead", "lee@newco.example", ["LDR"])
    c, _ = accept(d["invite_path"])
    uid = d["person"]["id"]
    assert newco.post(f"/api/tenant/people/{uid}/suspend").json()["status"] == "suspended"
    assert c.get("/api/me").status_code == 401  # signed out everywhere
    assert newco.post(f"/api/tenant/people/{uid}/reactivate").json()["status"] == "active"


def test_non_admin_cannot_manage_people(demo):
    from tests.conftest import EMP
    assert demo.get("/api/tenant/people", headers=EMP).status_code == 403
    assert demo.post("/api/tenant/people", headers=EMP, json={"name": "A B", "email": "a@b.example",
                                                             "department": "Dev"}).status_code == 403


def test_people_list_is_tenant_scoped(newco):  # the seeded demo tenant users exist too
    ids = {p["id"] for p in newco.get("/api/tenant/people").json()["people"]}
    assert ids == {"u-pat"}


def test_launch_requires_confirmed_setup(newco):
    s = newco.get("/api/tenant/setup").json()
    assert s["tenant"]["status"] == "pending_setup" and not s["ready"]
    assert newco.post("/api/tenant/launch").status_code == 409
    newco.put("/api/company-profile", json={
        "name": "NewCo (fictional)", "industry": "Test industry", "about": "A fictional company used in tests only.",
        "strategic_priorities": [{"id": "priority-01", "label": "Grow", "detail": "Test priority"}]})
    newco.put("/api/policy", json={"threshold_inr": 100000, "note": "Confirmed in test"})
    for name, email, roles in [("Dee Head", "dee@newco.example", ["DEP"]), ("Rae Rev", "rae@newco.example", ["REV"])]:
        invite(newco, name, email, roles)
    s = newco.get("/api/tenant/setup").json()
    assert s["ready"], s["checks"]
    assert newco.post("/api/tenant/launch").json()["status"] == "active"
    assert newco.post("/api/tenant/launch").status_code == 409


def test_unconfirmed_policy_puts_routes_on_hold(newco):
    """A real tenant's seeded policy is only an example: approvals are blocked until an admin saves one."""
    from app.db import engine
    from app.models import Idea
    from app.policy import compute_route
    from app.tenancy import bind_tenant
    with Session(engine) as s:
        bind_tenant(s, "t-new")
        idea = Idea(id="IDEA-900", title="t", department="Dev", description="d", expected_impact="e", submitter="x",
                    participating_departments=["Dev"], investment_inr=0, risk_level="low", sensitive_data=False)
        r = compute_route(s, idea)
        assert r["route"] == "hold" and "confirmed by an administrator" in r["next_action"]
    newco.put("/api/policy", json={"threshold_inr": 100000, "note": "Confirmed"})
    with Session(engine) as s:
        bind_tenant(s, "t-new")
        assert compute_route(s, idea)["route"] == "department_head"
