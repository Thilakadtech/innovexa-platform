"""Package 1 (foundation hygiene): demo gates, removed demo UI, stale AI jobs, branding."""
from datetime import timedelta

from sqlmodel import Session

from tests.conftest import EMP


def test_health_reports_name_and_demo_mode(client):
    h = client.get("/api/health").json()
    assert h["name"] == "Innovexa" and h["demo_mode"] is True


def test_meta_and_overlap_config_need_sign_in(client):
    assert client.get("/api/meta").status_code == 401
    assert client.get("/api/meta", headers=EMP).status_code == 200
    assert client.get("/api/overlap/config").status_code == 401
    assert client.get("/api/overlap/config", headers=EMP).status_code == 200


def test_standalone_overlap_demo_page_removed(client):
    assert client.get("/api/overlap/ui").status_code == 404


def test_user_list_open_only_in_demo_mode(client, monkeypatch):
    import app.routers.admin as admin
    assert client.get("/api/users").status_code == 200
    monkeypatch.setattr(admin, "DEMO_MODE", False)
    assert client.get("/api/users").status_code == 401
    assert client.get("/api/users", headers=EMP).status_code == 200


def test_stale_pending_evaluations_marked_failed(client):
    from app.db import engine
    from app.evaluation.service import sweep_stale_pending
    from app.models import Evaluation, utcnow
    r = client.post("/api/ideas", headers=EMP, json={"title": "Stale job test idea", "department": "Dev",
                    "description": "A description long enough for validation of the idea form.",
                    "expected_impact": "Saves time for the team every week."})
    assert r.status_code in (200, 201), r.text
    iid = r.json()["idea"]["id"]
    with Session(engine) as s:
        ev = Evaluation(idea_id=iid, revision=1, requested_provider="auto", status="pending", tenant_id="t-corvanta",
                        created_at=utcnow() - timedelta(minutes=30))
        fresh = Evaluation(idea_id=iid, revision=1, requested_provider="auto", status="pending", tenant_id="t-corvanta")
        s.add(ev); s.add(fresh); s.commit(); s.refresh(ev); s.refresh(fresh)
        assert sweep_stale_pending(s, 10) == 1
        s.refresh(ev); s.refresh(fresh)
        assert ev.status == "failed" and "restart" in ev.error
        assert fresh.status == "pending"
