"""Pilot sign-in (D-02): password login, cookie sessions, demo-mode limits, CSRF guard, lockout."""
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from tests.conftest import EMP

PW = "Pilot-Test-Pass-2026"
XRW = {"X-Requested-With": "fetch"}


@pytest.fixture()
def pilot(client):
    """A non-demo tenant with one admin who signs in with a password (all fictional)."""
    from app.db import engine
    from app.models import Role, Tenant, User
    from app.security import hash_password
    from app.tenancy import bind_tenant
    with Session(engine) as s:
        s.add(Tenant(id="t-pilot", name="Pilot Co (fictional)"))
        s.commit()
        bind_tenant(s, "t-pilot")
        s.add(User(id="u-pat", name="Pat Pilot", department="Admin", roles=[Role.EMP, Role.ADM],
                   email="pat@pilot.example", password_hash=hash_password(PW)))
        s.commit()
    from tests.conftest import set_departments
    set_departments("t-pilot")
    import app.routers.auth as auth
    auth._failures.clear()
    import app.main as main
    return TestClient(main.app)  # separate cookie jar from the demo client


def login(c, pw=PW, email="pat@pilot.example"):
    return c.post("/api/auth/login", json={"email": email, "password": pw}, headers=XRW)


def test_password_login_sets_httponly_cookie_and_scopes_to_tenant(pilot):
    r = login(pilot)
    assert r.status_code == 200 and r.json()["tenant_name"] == "Pilot Co (fictional)"
    cookie = r.headers["set-cookie"]
    assert "HttpOnly" in cookie and "samesite=lax" in cookie.lower()
    me = pilot.get("/api/me").json()
    assert me["id"] == "u-pat" and me["tenant_is_demo"] is False
    assert pilot.get("/api/ideas").json() == []
    prof = pilot.get("/api/company-profile").json()["active"]
    assert prof["industry"] == "Not set yet"  # a real tenant starts empty: nothing invented
    assert "UNCONFIRMED" in str(pilot.get("/api/policy").json())
    users = pilot.get("/api/users").json()
    assert [u["id"] for u in users] == ["u-pat"] and "password_hash" not in users[0]


def test_wrong_password_is_generic_and_locks_out(pilot):
    assert login(pilot, "nope").json()["detail"] == "Email or password is incorrect"
    assert login(pilot, "x", "nobody@x.example").json()["detail"] == "Email or password is incorrect"
    for _ in range(4):
        login(pilot, "nope")
    assert login(pilot).status_code == 429  # locked even with the right password


def test_password_accounts_cannot_be_impersonated_with_demo_header(pilot):
    assert pilot.get("/api/me", headers={"X-User-Id": "u-pat"}).status_code == 401


def test_non_demo_tenant_rejects_demo_header_even_without_password(pilot):
    from app.db import engine
    from app.models import User
    from app.tenancy import bind_tenant
    with Session(engine) as s:
        bind_tenant(s, "t-pilot")
        s.add(User(id="u-nopw", name="No Password", department="Dev", roles=["EMP"]))
        s.commit()
    assert pilot.get("/api/me", headers={"X-User-Id": "u-nopw"}).status_code == 401


def test_csrf_header_required_for_cookie_writes(pilot):
    login(pilot)
    body = {"title": "Pilot idea", "department": "Admin",
            "description": "A description long enough to pass the idea validation rules.",
            "expected_impact": "Saves a few hours every month for the admin team."}
    assert pilot.post("/api/ideas", json=body).status_code == 403
    assert pilot.post("/api/ideas", json=body, headers=XRW).status_code == 201


def test_logout_revokes_session(pilot):
    login(pilot)
    assert pilot.get("/api/me").status_code == 200
    pilot.post("/api/auth/logout", headers=XRW)
    pilot.cookies.clear()
    assert pilot.get("/api/me").status_code == 401


def test_password_change_validates_strength(pilot):
    login(pilot)
    r = pilot.post("/api/auth/password", json={"current_password": PW, "new_password": "short"}, headers=XRW)
    assert r.status_code == 422
    r = pilot.post("/api/auth/password", json={"current_password": PW, "new_password": "Another-Strong-Pass-9"},
                   headers=XRW)
    assert r.status_code == 200
    pilot.cookies.clear()
    assert login(pilot).status_code == 401 and login(pilot, "Another-Strong-Pass-9").status_code == 200


def test_demo_mode_off_disables_header_identities(client, monkeypatch):
    import app.auth as auth
    monkeypatch.setattr(auth, "DEMO_MODE", False)
    assert client.get("/api/me", headers=EMP).status_code == 401


def test_password_hashing_roundtrip():
    from app.security import hash_password, verify_password
    h = hash_password("Abc-12345678")
    assert h.startswith("scrypt$") and verify_password("Abc-12345678", h) and not verify_password("abc", h)
    assert not verify_password("x", None) and not verify_password("x", "garbage")
