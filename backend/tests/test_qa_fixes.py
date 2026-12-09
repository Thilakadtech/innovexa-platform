"""Regressions for bugs found in end-to-end QA on the live site (10 Dec 2026)."""
import base64

from tests.conftest import EMP
from tests.test_manager_flow import RAVI, go, route
from tests.test_manager_flow import submit as submit_mgr


def test_consult_without_a_specialist_is_refused_and_deselected_consults_are_dropped(client):
    iid = submit_mgr(client)["idea"]["id"]
    r = client.post(f"/api/ideas/{iid}/routing", headers=RAVI, json={
        "departments": ["Dev"], "sme_areas": ["technical"], "investment_inr": 20000,
        "risk_level": "low", "sensitive_data": False})
    assert r.status_code == 422 and "No technical specialist" in r.json()["detail"]
    d = route(client, iid, sme_areas=["security"])
    assert [a["sme_area"] for a in d["reviews"]] == ["security"]
    d = route(client, iid, sme_areas=["financial"])  # the manager changes their mind
    assert [a["sme_area"] for a in d["reviews"]] == ["financial"]
    go(client, iid, RAVI, "Under Review")
    assert "financial SME review is pending" in go(client, iid, RAVI, "Approved", code=409)["detail"]


def test_blank_ai_draft_falls_back_to_text_from_the_files(client, monkeypatch):
    from app.evaluation import providers
    from app.routers import files
    monkeypatch.setattr(files, "ai_defaults", lambda s: ("gemini", "m"))
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    monkeypatch.setattr(providers.GeminiProvider, "generate", lambda self, system, user, schema, model=None: schema())
    doc = b"Shared test data generator\nQA teams wait 3 hours a week for test data. A generator cuts that by 80%."
    att = client.post("/api/files", headers=EMP, json={"filename": "p.txt", "content_type": "text/plain",
                                                       "data_base64": base64.b64encode(doc).decode()}).json()
    dr = client.post("/api/ideas/draft", headers=EMP, json={"file_ids": [att["id"]]}).json()
    assert dr["ai"] is False and "empty draft" in dr["note"]
    assert dr["draft"]["title"] == "Shared test data generator"
