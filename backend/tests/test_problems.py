"""Problem-first flow: problems are filed with evidence, ideas link to one or more problems, validation is done by
authorised people only, and the assessment of an idea uses its linked problems and their evidence."""
import pytest

from conftest import ADMIN, EMP, MEERA, REV, SUNITA, VIKRAM, as_

RAVI = as_("u-ravi")  # Rahul's reporting manager

PROBLEM = {
    "title": "Release sign-off collisions",
    "department": "Dev",
    "statement": "Two teams often deploy to the shared staging server at the same time and overwrite each other.",
    "affected": "About 40 developers in three delivery teams",
    "frequency": "Twice a week",
    "impact": "Each collision costs half a day of re-testing and has delayed 3 client releases this quarter",
    "evidence": "Jira shows 26 'staging overwritten' incidents in the last 90 days; retro notes from 4 sprints.",
}
IDEA = {"description": "A booking calendar for the shared staging server so teams reserve slots before deploying.",
        "expected_impact": "No more overwritten deployments", "maturity_stage": 2}


@pytest.fixture()
def pf(client, monkeypatch):
    monkeypatch.setenv("PROBLEM_FIRST", "true")
    return client


def file(c, who=EMP, **kw):
    r = c.post("/api/problems", headers=who, json={**PROBLEM, **kw})
    assert r.status_code == 201, r.text
    return r.json()["problem"]["id"]


def test_problem_needs_evidence_and_gets_an_ai_check(pf):
    r = pf.post("/api/problems", headers=EMP, json={**PROBLEM, "evidence": ""})
    assert r.status_code == 422
    pid = file(pf)
    d = pf.get(f"/api/problems/{pid}", headers=EMP).json()
    p = d["problem"]
    assert p["id"].startswith("PRB-") and p["validation_status"] == "not_validated"
    chk = p["ai_check"]
    assert chk["severity"] in ("high", "medium") and chk["evidence_strength"] == "claim_only"
    assert chk["value_level"] in ("high", "medium", "low", "unknown") and chk["value_to_company"]
    assert d["is_filer"] and not d["can_validate"]  # the filer can never validate their own problem


def test_new_ideas_must_start_from_a_problem(pf):
    r = pf.post("/api/ideas", headers=EMP, json=IDEA)
    assert r.status_code == 422 and "problem" in r.json()["detail"].lower()
    r = pf.post("/api/ideas", headers=EMP, json={**IDEA, "problem_ids": ["PRB-999"]})
    assert r.status_code == 422


def test_idea_links_to_several_problems_and_both_sides_show_it(pf):
    a = file(pf)
    b = file(pf, VIKRAM, title="Manual release notes", department="PMO",
             statement="Release notes are written by hand from Jira and are often incomplete for clients.")
    r = pf.post("/api/ideas", headers=EMP, json={**IDEA, "problem_ids": [a, b]})
    assert r.status_code == 201, r.text
    iid = r.json()["idea"]["id"]
    d = pf.get(f"/api/ideas/{iid}", headers=EMP).json()
    assert [p["id"] for p in d["problems"]["items"]] == [a, b]
    for pid in (a, b):
        pd = pf.get(f"/api/problems/{pid}", headers=EMP).json()
        assert [i["id"] for i in pd["ideas"]] == [iid]
        assert pf.get("/api/problems", headers=EMP).json()["problems"][0]["idea_count"] == 1
    # the assessment saw both problems and the filed evidence, as the filer's (unverified) claim
    ev = d["evaluation"]
    srcs = {s["id"]: s for s in ev["input_manifest"]["sources"]}
    assert f"PROBLEM.{a}" in srcs and f"PROBLEM.{a}.evidence" in srcs and f"PROBLEM.{b}" in srcs
    assert srcs[f"PROBLEM.{a}.evidence"]["status"] == "supplied by the filer, not verified"
    assert ev["problem_status"] == "not_validated"
    assert "Release sign-off collisions" in ev["report"]["problem_validation"]["problem"] or \
        "overwrite" in ev["report"]["problem_validation"]["problem"]


def test_problem_validation_flows_into_linked_ideas(pf):
    pid = file(pf)
    iid = pf.post("/api/ideas", headers=EMP, json={**IDEA, "problem_ids": [pid]}).json()["idea"]["id"]
    before = len(pf.get(f"/api/ideas/{iid}", headers=EMP).json()["evaluations"])
    body = {"status": "validated", "source": "engineering", "note": "Checked Jira: 26 incidents confirmed, 3 delays."}
    assert pf.post(f"/api/problems/{pid}/validation", headers=EMP, json=body).status_code == 403  # filer
    assert pf.post(f"/api/problems/{pid}/validation", headers=VIKRAM, json=body).status_code == 403  # plain employee
    r = pf.post(f"/api/problems/{pid}/validation", headers=RAVI, json=body)  # the filer's manager
    assert r.status_code == 201 and r.json()["problem"]["validation_status"] == "validated"
    d = pf.get(f"/api/ideas/{iid}", headers=EMP).json()
    assert len(d["evaluations"]) == before + 1  # linked idea re-assessed automatically
    ev = d["evaluation"]
    assert ev["problem_status"] == "validated"
    assert "Inherited from problem statement" in ev["report"]["problem_validation"]["status_source"]
    srcs = {s["id"]: s for s in ev["input_manifest"]["sources"]}
    assert "validated by an authorised person" in srcs[f"PROBLEM.{pid}.evidence"]["status"]
    # the cited problem evidence resolves for the reader
    assert d["evidence"][f"PROBLEM.{pid}"]["kind"] == "problem"
    assert any(k.startswith("VALIDATION.") and v["label"].startswith(f"Validation of problem {pid}")
               for k, v in d["evidence"].items())


def test_unvalidated_problem_evidence_does_not_raise_confidence():
    from app.evaluation.context import Source
    from app.evaluation.validate import source_level
    claim = Source(id="PROBLEM.PRB-1.evidence", kind="problem_evidence", label="", text="",
                   status="supplied by the filer, not verified")
    ok = Source(id="PROBLEM.PRB-1.evidence", kind="problem_evidence", label="", text="",
                status="filed with evidence; validated by an authorised person")
    val = Source(id="VALIDATION.1", kind="validation", label="", text="", status="validated")
    assert source_level(claim, "impact", set()) == 0
    assert source_level(ok, "impact", set()) == 1
    assert source_level(val, "impact", set()) == 2


def test_visibility_department_mode(pf):
    pid = file(pf)  # Dev problem
    assert pf.get(f"/api/problems/{pid}", headers=MEERA).status_code == 200  # company mode by default
    assert pf.put("/api/problems/settings", headers=EMP, json={"visibility": "department"}).status_code == 403
    assert pf.put("/api/problems/settings", headers=ADMIN, json={"visibility": "department"}).status_code == 200
    assert pf.get(f"/api/problems/{pid}", headers=MEERA).status_code == 404  # Admin department
    assert pid not in [p["id"] for p in pf.get("/api/problems", headers=MEERA).json()["problems"]]
    assert pf.get(f"/api/problems/{pid}", headers=SUNITA).status_code == 200  # leadership sees all
    assert pf.get(f"/api/problems/{pid}", headers=RAVI).status_code == 200  # filer's manager
    r = pf.post("/api/ideas", headers=MEERA, json={**IDEA, "problem_ids": [pid]})
    assert r.status_code == 422  # can't link a problem you can't see
    assert pf.get("/api/problems/settings", headers=EMP).json()["visibility"] == "department"


def test_support_and_legacy_idea_linking(pf, monkeypatch):
    pid = file(pf)
    assert pf.post(f"/api/problems/{pid}/support", headers=EMP).status_code == 409  # own problem
    r = pf.post(f"/api/problems/{pid}/support", headers=VIKRAM)
    assert r.json() == {"supporters": 1, "i_support": True}
    # an idea from before the problem-first flow shows no problems and can be linked later
    legacy = "IDEA-002"
    d = pf.get(f"/api/ideas/{legacy}", headers=EMP).json()
    assert d["problems"]["items"] == [] and d["problems"]["can_link"]
    d = pf.post(f"/api/ideas/{legacy}/problems", headers=EMP, json={"problem_ids": [pid]}).json()
    assert [p["id"] for p in d["problems"]["items"]] == [pid]
    assert pf.delete(f"/api/ideas/{legacy}/problems/{pid}", headers=EMP).status_code == 409  # keep at least one
    assert pf.post(f"/api/ideas/{legacy}/problems", headers=VIKRAM, json={"problem_ids": [pid]}).status_code == 403


def test_problem_evidence_files_follow_problem_visibility(pf):
    import base64
    up = pf.post("/api/files", headers=EMP, json={"filename": "incidents.txt", "purpose": "problem",
                                                   "data_base64": base64.b64encode(b"26 incidents in 90 days").decode()})
    assert up.status_code == 201
    att = up.json()["id"]
    pid = file(pf, attachment_ids=[att])
    d = pf.get(f"/api/problems/{pid}", headers=VIKRAM).json()
    assert [a["id"] for a in d["attachments"]] == [att]
    assert pf.get(f"/api/files/{att}/text", headers=VIKRAM).status_code == 200
    assert pf.delete(f"/api/files/{att}", headers=EMP).status_code == 409  # part of the record now
    pf.put("/api/problems/settings", headers=ADMIN, json={"visibility": "department"})
    assert pf.get(f"/api/files/{att}/text", headers=MEERA).status_code == 404
    iid = pf.post("/api/ideas", headers=EMP, json={**IDEA, "problem_ids": [pid]}).json()["idea"]["id"]
    ev = pf.get(f"/api/ideas/{iid}", headers=EMP).json()["evaluation"]
    assert f"PROBLEM.{pid}.{att}" in {s["id"] for s in ev["input_manifest"]["sources"]}


def test_live_prompt_carries_linked_problems():
    from app.evaluation.prompt import system_prompt, user_prompt
    idea = {"id": "IDEA-1", "revision": 1, "description": "x",
            "_problems": [{"id": "PROBLEM.PRB-1", "kind": "problem_statement", "label": "Problem statement PRB-1: T",
                           "text": "What hurts: slow builds", "status": "not_validated"}]}
    u = user_prompt(idea)
    assert "<linked_problems>" in u and "slow builds" in u and 'id="PROBLEM.PRB-1"' in u
    assert "LINKED PROBLEMS" in system_prompt()
    assert "no problem statement linked" in user_prompt({"id": "IDEA-2", "description": "x"})


def test_file_a_problem_with_an_idea_in_one_go(pf):
    r = pf.post("/api/problems", headers=EMP, json={**PROBLEM, "idea": IDEA})
    assert r.status_code == 201, r.text
    d = r.json()
    iid, pid = d["created_idea"], d["problem"]["id"]
    assert [i["id"] for i in d["ideas"]] == [iid]
    idea = pf.get(f"/api/ideas/{iid}", headers=EMP).json()
    assert [p["id"] for p in idea["problems"]["items"]] == [pid]
    assert idea["evaluation"]["status"] == "done"
    # people without the Employee role can file problems, but not ideas
    assert pf.post("/api/problems", headers=REV, json=PROBLEM).status_code == 201


def test_value_to_company_uses_the_linked_problem(pf):
    pid = file(pf)
    iid = pf.post("/api/ideas", headers=EMP, json={"description": "Staging calendar for teams.", "problem_ids": [pid]}).json()["idea"]["id"]
    va = pf.get(f"/api/ideas/{iid}", headers=EMP).json()["evaluation"]["report"]["value_assessment"]
    assert va["summary"].startswith('Solving "Release sign-off collisions" (not yet validated)')
    first = va["items"][0]
    assert "half a day of re-testing" in first["description"] and first["references"] == [f"PROBLEM.{pid}"]
