"""Tenant isolation (release-blocking, decision D-01): a second fictional tenant must never see or
change the demo tenant's records, through any API, and vice versa."""
import pytest
from sqlmodel import Session, select

from tests.conftest import ADMIN, EMP, MGR

OTHER = {"X-User-Id": "u-zed"}      # employee + reviewer + admin in the other tenant
NEW_IDEA = {"title": "Shared parking rota", "department": "Admin",
            "description": "A simple rota so desks and parking are shared fairly across the week.",
            "expected_impact": "Fewer disputes and better use of the parking spaces we pay for."}


@pytest.fixture()
def two(demo):
    """Demo tenant (seeded) plus a second, empty, fictional tenant with one user."""
    from app.db import engine
    from app.models import Role, Tenant, User
    from app.tenancy import bind_tenant
    with Session(engine) as s:
        # A second demo tenant, so the demo header works; real sign-in is covered in test_auth.py.
        s.add(Tenant(id="t-other", name="Other Co (fictional test tenant)", is_demo=True))
        s.commit()
        bind_tenant(s, "t-other")
        s.add(User(id="u-zed", name="Zed Test", department="Admin", roles=[Role.EMP, Role.REV, Role.ADM]))
        s.commit()
    from tests.conftest import set_departments
    set_departments("t-other")
    return demo


def test_lists_and_reads_are_scoped(two):
    c = two
    assert c.get("/api/ideas", headers=OTHER).json() == []
    assert c.get("/api/ideas/IDEA-001", headers=OTHER).status_code == 404
    assert c.get("/api/delivery/initiatives", headers=OTHER).json() in ([], {"items": []})
    assert c.get("/api/overlap/clusters", headers=OTHER).status_code == 200
    assert "IDEA-001" not in c.get("/api/overlap/clusters", headers=OTHER).text
    # same answer as for an id that does not exist anywhere (no existence leak)
    assert c.get("/api/overlap/ideas/IDEA-001/similar", headers=OTHER).json() == \
        c.get("/api/overlap/ideas/IDEA-999/similar", headers=OTHER).json() | {"detail": "Idea IDEA-001 not found"}
    assert c.get("/api/audit", headers=OTHER).status_code == 200
    assert "IDEA-00" not in c.get("/api/audit", headers=OTHER).text
    users = c.get("/api/users", headers=OTHER).json()
    assert [u["id"] for u in users] == ["u-zed"]


def test_writes_into_another_tenant_are_refused(two):
    c = two
    for path, body in [("/api/ideas/IDEA-005/comments", {"body": "hello"}),
                       ("/api/ideas/IDEA-005/transition", {"to_status": "Under Review"}),
                       ("/api/ideas/IDEA-005/evaluate", {"provider": "offline"})]:
        assert c.post(path, headers=OTHER, json=body).status_code == 404, path
    assert c.put("/api/ideas/IDEA-005", headers=OTHER, json=NEW_IDEA).status_code == 404


def test_new_idea_lands_in_callers_tenant_with_global_unique_id(two):
    c = two
    r = c.post("/api/ideas", headers=OTHER, json=NEW_IDEA)
    assert r.status_code == 201, r.text
    iid = r.json()["idea"]["id"]
    assert iid not in {i["id"] for i in c.get("/api/ideas", headers=MGR).json()}
    assert c.get(f"/api/ideas/{iid}", headers=MGR).status_code == 404
    assert [i["id"] for i in c.get("/api/ideas", headers=OTHER).json()] == [iid]
    # the duplicate check never suggests another tenant's ideas
    m = c.post("/api/overlap/check", headers=OTHER, json={**NEW_IDEA, "title": "Staging environment booking"}).json()
    assert all(x["idea_id"] == iid for x in m["matches"])


def test_settings_profile_and_policy_are_per_tenant(two):
    c = two
    other = c.get("/api/company-profile", headers=OTHER).json()["active"]
    assert "Corvanta" not in other["name"]  # never another tenant's profile
    assert c.put("/api/ai/settings", headers=OTHER, json={"provider": "offline"}).status_code == 200
    from app.db import engine
    from app.models import AppSetting
    with Session(engine) as s:
        rows = s.exec(select(AppSetting)).all()
    assert {r.tenant_id for r in rows} == {"t-other"}


def test_isolation_hooks_fail_closed():
    from app.db import engine, get_session
    from app.models import Idea
    from app.tenancy import TenantContextError
    gen = get_session()
    s = next(gen)
    with pytest.raises(TenantContextError):
        s.exec(select(Idea)).all()
    with pytest.raises(TenantContextError):
        s.add(Idea(id="IDEA-999", title="x", department="Dev", description="d", expected_impact="e", submitter="x"))
        s.flush()
    s.rollback()
    gen.close()
    assert engine  # noqa


def test_cross_tenant_write_refused_at_flush(two):
    from app.db import engine
    from app.models import Comment
    from app.tenancy import TenantContextError, bind_tenant
    with Session(engine) as s:
        bind_tenant(s, "t-other")
        s.add(Comment(tenant_id="t-corvanta", idea_id="IDEA-001", revision=1, author="x", role="x", body="x"))
        with pytest.raises(TenantContextError):
            s.flush()


def test_inactive_tenant_cannot_sign_in(two):
    from app.db import engine
    from app.models import Tenant
    with Session(engine) as s:
        t = s.get(Tenant, "t-other"); t.status = "suspended"; s.add(t); s.commit()
    assert two.get("/api/me", headers=OTHER).status_code == 403
    assert two.get("/api/me", headers=EMP).status_code == 200
    assert ADMIN
