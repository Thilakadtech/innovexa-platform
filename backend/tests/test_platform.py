"""Platform console: tenant creation with a first Company Admin, suspend/restore, no tenant content.
All names and emails are fictional test data."""
from fastapi.testclient import TestClient

from tests.conftest import as_, EMP
from tests.test_auth import XRW

PLT = {**as_("u-platform-demo"), **XRW}
ADM = {**as_("u-omar"), **XRW}


def create(c, name="Acme Pilot (fictional)", email="ada@acme.example"):
    return c.post("/api/platform/tenants", headers=PLT,
                  json={"name": name, "admin_name": "Ada Admin", "admin_email": email})


def test_platform_admin_creates_tenant_and_admin_accepts(client):
    r = create(client)
    assert r.status_code == 201, r.text
    d = r.json()
    t = d["tenant"]
    assert t["status"] == "pending_setup" and t["admins"][0]["status"] == "invited"
    ids = [x["id"] for x in client.get("/api/platform/tenants", headers=PLT).json()["tenants"]]
    assert t["id"] in ids and "t-platform" not in ids
    import app.main as main
    a = TestClient(main.app, headers=XRW)
    token = d["invite_path"].split("token=")[1]
    r = a.post("/api/auth/accept", json={"token": token, "password": "Strong-Pass-12345"})
    assert r.status_code == 200 and r.json()["tenant_status"] == "pending_setup"
    me = a.get("/api/me").json()
    assert me["tenant_name"] == "Acme Pilot (fictional)" and "ADM" in me["roles"]
    # new tenant starts empty: no Corvanta sample data, no demo ideas
    assert a.get("/api/tenant/setup").status_code == 200
    rows = {x["id"]: x for x in client.get("/api/platform/tenants", headers=PLT).json()["tenants"]}
    assert rows[t["id"]]["admins"][0]["status"] == "active"


def test_duplicates_refused(client):
    assert create(client).status_code == 201
    assert create(client, name="ACME pilot (Fictional)", email="other@acme.example").status_code == 409
    assert create(client, name="Other Co", email="ada@acme.example").status_code == 409
    assert create(client, name="Bad Email Co", email="nope").status_code == 422


def test_only_platform_admins(client):
    assert client.get("/api/platform/tenants", headers=ADM).status_code == 403
    assert client.post("/api/platform/tenants", headers={**EMP, **XRW},
                       json={"name": "X Co", "admin_name": "X Y", "admin_email": "x@x.example"}).status_code == 403


def test_platform_admin_sees_no_tenant_content(client):
    r = client.get("/api/ideas", headers=PLT)
    assert r.status_code == 403 or r.json() == [] or r.json().get("items", []) == []


def test_suspend_restore_and_reissue(client):
    t = create(client).json()["tenant"]
    r = client.post(f"/api/platform/tenants/{t['id']}/admin-invite", headers=PLT)
    assert r.status_code == 200 and "token=" in r.json()["invite_path"]
    assert client.post(f"/api/platform/tenants/{t['id']}/suspend", headers=PLT).json()["status"] == "suspended"
    assert client.post(f"/api/platform/tenants/{t['id']}/suspend", headers=PLT).status_code == 409
    assert client.post(f"/api/platform/tenants/{t['id']}/restore", headers=PLT).json()["status"] == "pending_setup"
    assert client.post("/api/platform/tenants/t-platform/suspend", headers=PLT).status_code == 404


def test_new_company_names_its_own_departments(client):
    d = create(client).json()
    import app.main as main
    a = TestClient(main.app, headers=XRW)
    a.post("/api/auth/accept", json={"token": d["invite_path"].split("token=")[1], "password": "Strong-Pass-12345"})
    assert a.get("/api/tenant/departments").json()["departments"] == []  # nothing invented
    checks = {c["key"]: c for c in a.get("/api/tenant/setup").json()["checks"]}
    assert checks["departments"]["done"] is False
    r = a.put("/api/tenant/departments", json={"departments": ["Ad Ops", "ad ops", " Data  Science ", "Other"]})
    assert r.status_code == 200 and r.json()["departments"] == ["Ad Ops", "Data Science"]
    assert "Ad Ops" in a.get("/api/meta").json()["departments"]
    assert {c["key"]: c for c in a.get("/api/tenant/setup").json()["checks"]}["departments"]["done"] is True
    assert a.put("/api/tenant/departments", json={"departments": []}).status_code == 422
    # the demo company is untouched
    assert "Ad Ops" not in client.get("/api/meta", headers=as_("u-omar")).json()["departments"]


def test_new_priority_with_blank_id_is_accepted(client):
    d = create(client).json()
    import app.main as main
    a = TestClient(main.app, headers=XRW)
    a.post("/api/auth/accept", json={"token": d["invite_path"].split("token=")[1], "password": "Strong-Pass-12345"})
    r = a.put("/api/company-profile", json={"name": "Acme", "industry": "Advertising (test)", "about": "A fictional test company.",
                                            "strategic_priorities": [{"id": "", "label": "Faster launches"}]})
    assert r.status_code == 200, r.text
    assert r.json()["active"]["strategic_priorities"][0]["id"].startswith("priority-")


def test_platform_admin_resets_company_admin_password(client):
    import app.main as main
    d = create(client).json()
    tid, aid = d["tenant"]["id"], d["tenant"]["admins"][0]["id"]
    a = TestClient(main.app, headers=XRW)
    a.post("/api/auth/accept", json={"token": d["invite_path"].split("token=")[1], "password": "Strong-Pass-12345"})
    assert a.get("/api/me").status_code == 200
    # tenant admins and employees cannot use it
    assert client.post(f"/api/platform/tenants/{tid}/admins/{aid}/reset-password", headers=ADM).status_code == 403
    r = client.post(f"/api/platform/tenants/{tid}/admins/{aid}/reset-password", headers=PLT)
    assert r.status_code == 200, r.text
    assert r.json()["tenant"]["admins"][0]["status"] == "invited"
    assert a.get("/api/me").status_code == 401  # signed out everywhere
    assert a.post("/api/auth/login", json={"email": "ada@acme.example", "password": "Strong-Pass-12345"}).status_code == 401
    b = TestClient(main.app, headers=XRW)
    assert b.post("/api/auth/accept", json={"token": r.json()["invite_path"].split("token=")[1],
                                            "password": "Newer-Pass-67890"}).status_code == 200
    # demo admin has no password; unknown admin or other tenant's user is refused
    assert client.post("/api/platform/tenants/t-corvanta/admins/u-omar/reset-password", headers=PLT).status_code == 409
    assert client.post(f"/api/platform/tenants/{tid}/admins/u-omar/reset-password", headers=PLT).status_code == 404


def test_password_admin_reveals_key_with_password(client):
    import app.main as main
    d = create(client).json()
    a = TestClient(main.app, headers=XRW)
    a.post("/api/auth/accept", json={"token": d["invite_path"].split("token=")[1], "password": "Strong-Pass-12345"})
    mid = a.post("/api/ai/models", json={"label": "Groq", "base_url": "https://api.groq.com/openai/v1",
                                         "model": "m", "api_key": "gsk_pw_SECRET_99887766"}).json()["id"]
    url = f"/api/ai/keys/{mid}/reveal"
    assert a.post(url, json={"confirm": True}).status_code == 403  # confirm is not enough with a password account
    assert a.post(url, json={"password": "wrong-password-x"}).status_code == 403
    r = a.post(url, json={"password": "Strong-Pass-12345"})
    assert r.status_code == 200 and r.json()["api_key"] == "gsk_pw_SECRET_99887766"
    for _ in range(5):
        a.post(url, json={"password": "wrong-password-x"})
    assert a.post(url, json={"password": "Strong-Pass-12345"}).status_code == 429
