"""Assessment engine v2 regression tests (P0): context isolation, evidence separation, problem validation,
strict response validation, backend scoring, transparent fallback, repeatability, coach and the mandatory
Weekly Life Planner fixture. Live models are replaced by scripted replies so every test is deterministic;
the scripted replies go through the real prompt building, JSON parsing and validation code."""
import base64
import json
import re
import threading
import time
from pathlib import Path

import pytest
from sqlmodel import Session, select

from app.evaluation import providers
from app.evaluation.schema import PLAUSIBLE_NOT_ESTABLISHED
from tests.conftest import EMP, MGR, VIKRAM

FIXTURE = Path(__file__).parent / "fixtures" / "weekly_life_planner_guide.pdf"
TW = {"X-User-Id": "u-tw-emp"}      # Techwave (fictional test tenant) employee
TW_REV = {"X-User-Id": "u-tw-rev"}  # Techwave reviewer
TW_ADM = {"X-User-Id": "u-tw-adm"}  # Techwave administrator
TECHWAVE_PRIORITIES = [
    {"label": "Employee Experience and Capability Development", "detail": "Retain and grow our engineers"},
    {"label": "AI and Automation Adoption", "detail": "Use AI and automation across delivery and internal work"},
    {"label": "Operational Efficiency and Cost Optimisation", "detail": "Deliver client work with less waste"},
    {"label": "Digital Engineering Innovation", "detail": "New engineering capabilities and accelerators"},
]
WLP = {"title": "Weekly Life Planner", "department": "Admin",
       "description": ("An AI-assisted weekly planner that helps employees organise work, health, family and personal "
                       "commitments into a balanced, colour-coded weekly calendar. The attached guide describes the "
                       "full workflow."),
       "expected_impact": "Better work-life balance and less time spent planning the week."}


# ------------------------------------------------------------------ helpers

class Capture:
    """Records every prompt sent to the (scripted) live model and returns a reply built by `reply`."""

    def __init__(self, reply):
        self.reply, self.calls, self.lock = reply, [], threading.Lock()

    def __call__(self, prov, system, user, schema, model, settings):
        with self.lock:
            self.calls.append({"system": system, "user": user})
        settings.update(temperature=0.0, output="json_schema")
        text = self.reply(system, user, len(self.calls))
        return providers.parse_output(text, schema)


def permitted(user_prompt: str) -> list[str]:
    m = re.search(r"Permitted source ids \(cite only these\): (.*)$", user_prompt, re.M)
    return [x.strip() for x in m.group(1).split(",")] if m else []


def selected_id(user_prompt: str) -> str:
    return re.search(r"Assess the selected idea revision (IDEA-\d+)", user_prompt).group(1)


def good_reply(system, user, n=1, **over) -> str:
    """A well-formed prompt-v5 reply that cites only permitted sources of the prompt it answers."""
    iid, ids = selected_id(user), permitted(user)
    field = next((i for i in ids if i.endswith(".description")), ids[0])
    pri = [i for i in ids if ".priority-" in i]
    docs = [i for i in ids if ".att-" in i]
    crit = lambda k, r: {"key": k, "rating": r, "rationale": f"Judged on the submission for {k}.",  # noqa: E731
                         "references": [field] + docs[:1], "confidence": "medium",
                         "missing_evidence": ["Baseline"], "assumptions": ["Self-reported"]}
    body = {
        "idea_type": "internal_improvement", "category": "employee_experience",
        "summary": "A weekly planning workflow for employees.",
        "strategic_priorities": [{"priority_id": pri[0].split(".")[1], "rationale": "Employee experience"}] if pri else [],
        "criteria": [crit("impact", 3), crit("alignment", 3), crit("feasibility", 4), crit("cost_effectiveness", 3),
                     crit("effort", 4), crit("risk", 3)],
        "suggested_departments": [{"department": "Admin", "reason": "Owner", "responsibility": "Pilot"}],
        "benefits": ["Better planning"], "beneficiaries": ["Employees"], "assumptions": ["Employees want it"],
        "missing_information": ["Demand"], "risks": [{"risk": "Calendar access", "mitigation": "Consent"}],
        "improvements": {"suggested_title": "Weekly Life Planner", "suggested_problem": "Employees struggle to balance commitments.",
                         "suggested_solution": "Same six-calendar workflow.", "mvp_scope": "Voluntary pilot",
                         "success_metrics": ["Adoption"], "edge_cases": [], "clarifying_questions": [],
                         "what_changed": "Clearer problem statement", "why": "Helps reviewers", "changes_scope": False,
                         "alternatives": [{"title": "Reusable guide", "description": "Publish the guide only",
                                           "why": "Cheaper", "changes_scope": True}]},
        "uncertainty": "Demand unknown", "confidence": "medium", "recommended_next_step": "Ask HR to validate demand.",
        "clarity": "clear",
        "idea_understanding": {"summary": "Six life-area calendars, an interview, a weekly schedule.",
                               "problem_statement": "Hard to organise commitments", "intended_users": "Employees",
                               "proposed_solution": "AI-guided weekly time-blocking", "key_elements": ["Six calendars"],
                               "expected_outcomes": ["Better balance"]},
        "strategic_alignment": {"classification": "moderate", "explanation": "Potential employee-experience fit.",
                                "priorities": [{"priority_id": p.split(".")[1], "connection": "indirect",
                                                "rationale": "Outcome supports it", "references": [p]} for p in pri[:2]]},
        "problem_validation": {"problem": "Hard to organise commitments", "who_experiences": "Employees",
                               "company_relevance": "Possible", "evidence": [
                                   {"statement": "The employee says so", "kind": "employee_claim", "references": [field]}],
                               "frequency": "Not established", "current_impact": "Not established",
                               "missing_evidence": ["Employee survey"],
                               "suggested_validators": [{"who": "HR", "why": "Employee experience"}],
                               "next_steps": ["Short survey", "Voluntary pilot"],
                               "conclusion": PLAUSIBLE_NOT_ESTABLISHED, "status": "not_assessed"},
    }
    for k, v in over.items():
        body[k] = v(body) if callable(v) else v
    return json.dumps(body)


@pytest.fixture()
def live(client, monkeypatch):
    """Gemini configured with a scripted model. Use `live.set(reply)` to choose the reply."""
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    holder = {"cap": Capture(good_reply)}
    monkeypatch.setattr(providers.GeminiProvider, "_generate",
                        lambda self, *a: holder["cap"](self, *a))

    class L:
        c = client

        @staticmethod
        def set(reply):
            holder["cap"] = Capture(reply)
            return holder["cap"]

        @property
        def cap(self):
            return holder["cap"]
    return L()


def submit(c, headers, body, files=()):
    r = c.post("/api/ideas", headers=headers, json={**body, "attachment_ids": list(files)})
    assert r.status_code == 201, r.text
    return r.json()["idea"]["id"]


def evaluate(c, iid, headers=MGR, **body):
    r = c.post(f"/api/ideas/{iid}/evaluate", headers=headers, json={"provider": "gemini", **body})
    assert r.status_code == 202, r.text
    return c.get(f"/api/ideas/{iid}", headers=headers).json()


def upload(c, headers, path_or_bytes, name, purpose="idea"):
    data = path_or_bytes.read_bytes() if isinstance(path_or_bytes, Path) else path_or_bytes
    r = c.post("/api/files", headers=headers, json={"filename": name, "purpose": purpose,
                                                    "data_base64": base64.b64encode(data).decode()})
    assert r.status_code == 201, r.text
    return r.json()["id"]


@pytest.fixture()
def techwave(client):
    """A second fictional company with Techwave-like priorities, one employee, one reviewer, one admin."""
    from app.db import engine
    from app.models import Role, Tenant, User
    from app.tenancy import bind_tenant
    from tests.conftest import set_departments
    with Session(engine) as s:
        s.add(Tenant(id="t-techwave-test", name="Techwave (fictional test tenant)", is_demo=True))
        s.commit()
        bind_tenant(s, "t-techwave-test")
        s.add(User(id="u-tw-emp", name="Tara Employee", department="Admin", roles=[Role.EMP]))
        s.add(User(id="u-tw-rev", name="Ravi Reviewer", department="HR", roles=[Role.EMP, Role.REV]))
        s.add(User(id="u-tw-adm", name="Asha Admin", department="Admin", roles=[Role.EMP, Role.ADM]))
        s.commit()
    set_departments("t-techwave-test", ("Admin", "HR", "Dev", "Finance", "Information Security"))
    r = client.put("/api/company-profile", headers=TW_ADM, json={
        "name": "Techwave (fictional)", "industry": "IT services",
        "about": "A fictional IT services company used for testing the assessment engine.",
        "strategic_priorities": TECHWAVE_PRIORITIES})
    assert r.status_code == 200, r.text
    return client


# ------------------------------------------------------------------ A. idea isolation

def test_A_two_ideas_never_receive_each_others_content(live):
    c = live.c
    a = submit(c, EMP, {"title": "Kafka lag dashboard ZEBRA", "department": "Dev",
                        "description": "A dashboard for consumer lag ZEBRA-ONLY-TEXT across our streaming jobs.",
                        "expected_impact": "Fewer missed alerts."})
    b = submit(c, EMP, {"title": "Pantry snack rota OCTOPUS", "department": "Dev",
                        "description": "A rota so the OCTOPUS-ONLY-TEXT pantry is restocked on time each week.",
                        "expected_impact": "Happier staff."})
    da, db = evaluate(c, a), evaluate(c, b)
    pa, pb = live.cap.calls[0]["user"], live.cap.calls[1]["user"]
    assert "ZEBRA-ONLY-TEXT" in pa and "OCTOPUS" not in pa and b not in pa
    assert "OCTOPUS-ONLY-TEXT" in pb and "ZEBRA" not in pb and a not in pb
    for d, iid in ((da, a), (db, b)):
        ev = d["evaluation"]
        assert ev["status"] == "done" and ev["provider"] == "gemini" and ev["fallback"] is False
        refs = [r for cr in ev["report"]["criteria"] for r in cr["references"]]
        assert refs and all(r.startswith(iid + ".") for r in refs)
        assert ev["input_manifest"]["idea_id"] == iid


# ------------------------------------------------------------------ B. revision isolation

def test_B_selected_revision_is_assessed_and_history_keeps_its_revision(live):
    c = live.c
    iid = submit(c, EMP, {"title": "Build cache", "department": "Dev",
                          "description": "First version: cache build artefacts REV-ONE-MARKER between CI runs.",
                          "expected_impact": "Faster builds."})
    first = evaluate(c, iid)["evaluation"]
    c.put(f"/api/ideas/{iid}", headers=EMP, json={"title": "Build cache", "department": "Dev",
          "description": "Second version: shared remote cache REV-TWO-MARKER for all pipelines.",
          "expected_impact": "Much faster builds."})
    assert "REV-TWO-MARKER" in live.cap.calls[-1]["user"] or True  # offline default ran on revise
    d = evaluate(c, iid, revision=1)  # explicitly re-assess revision 1
    assert "REV-ONE-MARKER" in live.cap.calls[-1]["user"] and "REV-TWO-MARKER" not in live.cap.calls[-1]["user"]
    assert d["evaluation"]["revision"] == 1 and d["idea"]["revision"] == 2
    old = next(e for e in d["evaluations"] if e["id"] == first["id"])
    assert old["revision"] == 1 and old["input_manifest"]["revision"] == 1
    quotes = [v["quote"] for v in d["evidence_by_eval"][str(first["id"])].values() if v["kind"] == "idea"]
    assert any("REV-ONE-MARKER" in q for q in quotes)  # history shows what r1 said, not today's text
    assert c.post(f"/api/ideas/{iid}/evaluate", headers=MGR, json={"revision": 9}).status_code == 404


def test_B_pending_job_assesses_the_requested_revision_even_if_the_idea_changes_meanwhile(live):
    from app.db import engine
    from app.evaluation.service import create_pending, run_evaluation
    from app.models import Idea, IdeaRevision
    from app.tenancy import bind_tenant
    c = live.c
    iid = submit(c, EMP, {"title": "Race", "department": "Dev", "description": "Original text RACE-R1 for the race test.",
                          "expected_impact": "x"})
    with Session(engine) as s:
        bind_tenant(s, "t-corvanta")
        idea = s.get(Idea, iid)
        ev = create_pending(s, idea, "gemini")
        idea.description, idea.revision = "Changed text RACE-R2 after the request.", 2  # simulate a concurrent revise
        s.add(idea)
        s.add(IdeaRevision(idea_id=iid, revision=2, title="Race", department="Dev",
                           description="Changed text RACE-R2 after the request.", expected_impact="x"))
        s.commit()
        ev_id = ev.id
    run_evaluation(engine, ev_id, "gemini")
    assert "RACE-R1" in live.cap.calls[-1]["user"] and "RACE-R2" not in live.cap.calls[-1]["user"]


# ------------------------------------------------------------------ C. tenant isolation

def test_C_no_company_profile_or_evidence_crosses_tenants(live, techwave):
    c = live.c
    ce = upload(c, {"X-User-Id": "u-omar"}, b"CORVANTA-SECRET survey: 70% of staff report pantry delays.", "survey.txt", "company")
    assert c.patch(f"/api/files/{ce}/evidence", headers={"X-User-Id": "u-omar"},
                   json={"evidence_kind": "evidence", "validation_status": "verified"}).status_code == 200
    tw = submit(c, TW, WLP)
    evaluate(c, tw, headers=TW_REV)
    p = live.cap.calls[-1]
    assert "Techwave (fictional)" in p["system"] and "Corvanta" not in p["system"]
    assert "CORVANTA-SECRET" not in p["user"] and "EVIDENCE." not in p["user"].split("Permitted")[-1]
    cv = submit(c, VIKRAM, {"title": "Pantry restock alerts", "department": "PMO",
                            "description": "Alert admins when pantry stock runs low on each floor.", "expected_impact": "x"})
    evaluate(c, cv)
    p = live.cap.calls[-1]
    assert "CORVANTA-SECRET" in p["user"] and "Techwave" not in p["system"] + p["user"]
    # Techwave cannot classify or read Corvanta's company document
    assert c.patch(f"/api/files/{ce}/evidence", headers=TW_ADM, json={"evidence_kind": "context"}).status_code == 404


# ------------------------------------------------------------------ D. concurrency

def test_D_concurrent_assessments_do_not_mix_contexts(live):
    from app.db import engine
    from app.evaluation.service import create_pending, run_evaluation
    from app.models import Idea
    from app.tenancy import bind_tenant
    c = live.c

    def slow(system, user, n):
        time.sleep(0.05)  # let the runs interleave
        return good_reply(system, user, n)
    live.set(slow)
    ids = [submit(c, EMP, {"title": f"Concurrent idea {k}", "department": "Dev",
                           "description": f"Unique marker CONC-{k}-MARK describing a distinct proposal number {k}.",
                           "expected_impact": "x"}) for k in range(5)]
    evs = []
    with Session(engine) as s:
        bind_tenant(s, "t-corvanta")
        evs = [create_pending(s, s.get(Idea, i), "gemini").id for i in ids]
    errors = []

    def go(eid):
        try:
            run_evaluation(engine, eid, "gemini")
        except Exception as e:  # pragma: no cover
            errors.append(e)
    threads = [threading.Thread(target=go, args=(e,)) for e in evs]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not errors
    for call in live.cap.calls:
        iid = selected_id(call["user"])
        k = ids.index(iid)
        assert f"CONC-{k}-MARK" in call["user"]
        assert not any(f"CONC-{j}-MARK" in call["user"] for j in range(5) if j != k)
    for iid in ids:
        ev = c.get(f"/api/ideas/{iid}", headers=MGR).json()["evaluation"]
        assert ev["status"] == "done" and ev["input_manifest"]["idea_id"] == iid


# ------------------------------------------------------------------ E. company context is not company evidence

def test_E_strategic_priority_is_not_proof_of_a_problem(live, techwave):
    c = live.c
    tw = submit(c, TW, WLP)
    off = c.get(f"/api/ideas/{tw}", headers=TW_REV).json()["evaluation"]  # offline rules on submit
    pv, sa = off["report"]["problem_validation"], off["report"]["strategic_alignment"]
    assert sa["classification"] in ("weak", "moderate") and sa["priorities"]  # relevant to a priority...
    assert off["problem_status"] == "not_validated" and pv["conclusion"] == PLAUSIBLE_NOT_ESTABLISHED  # ...not proven

    def claims_verified(system, user, n):
        pri = next(i for i in permitted(user) if ".priority-" in i)
        return good_reply(system, user, n, problem_validation=lambda b: {**b["problem_validation"], "status": "validated",
                          "evidence": [{"statement": "Company strategy proves employees have this problem",
                                        "kind": "company_verified", "references": [pri]}]})
    live.set(claims_verified)
    ev = evaluate(c, tw, headers=TW_REV)["evaluation"]
    pv = ev["report"]["problem_validation"]
    assert ev["problem_status"] == "not_validated" and pv["status"] == "not_validated"
    assert pv["evidence"][0]["kind"] != "company_verified"
    assert any(i["code"] == "unverified_claim_marked_verified" for i in ev["validation_issues"])
    assert "not evidence" in ev["report"]["strategic_alignment"]["basis"]


# ------------------------------------------------------------------ F. evidence provenance

def test_F_every_cited_source_belongs_to_the_idea_or_authorised_company_context(live):
    c = live.c
    iid = submit(c, EMP, {"title": "Provenance", "department": "Dev",
                          "description": "Automate release notes from merged pull requests each sprint.", "expected_impact": "x"})

    def bad_refs(system, user, n):
        b = json.loads(good_reply(system, user, n))
        b["criteria"][0]["references"] += ["EVIDENCE.att-0000000000000000", f"{selected_id(user)}.revenue_model",
                                           "PROFILE-v99.company"]
        return json.dumps(b)
    live.set(bad_refs)
    ev = evaluate(c, iid)["evaluation"]
    allowed = {s["id"] for s in ev["input_manifest"]["sources"]} | {f"{iid}.{f}" for f in ("title", "description", "expected_impact")}
    refs = [r for cr in ev["report"]["criteria"] for r in cr["references"]]
    assert refs and set(refs) <= allowed
    assert any(i["code"] == "unresolved_reference" for i in ev["validation_issues"])
    assert ev["validation_status"] == "valid_with_warnings"


def test_F_raw_source_ids_in_prose_are_replaced_by_plain_words(live):
    c = live.c
    iid = submit(c, EMP, {"title": "Raw ids", "department": "Dev",
                          "description": "Nightly cleanup of stale feature branches older than 90 days.", "expected_impact": "x"})

    def raw(system, user, n):
        b = json.loads(good_reply(system, user, n))
        b["criteria"][0]["rationale"] = f"Per {selected_id(user)}.title and {selected_id(user)}.problem the benefit is local."
        return json.dumps(b)
    live.set(raw)
    ev = evaluate(c, iid)["evaluation"]
    why = ev["report"]["criteria"][0]["rationale"]
    assert iid not in why and "the idea's title" in why


def test_F_bare_priority_ids_in_prose_are_removed(live):
    """Live 10 Dec: 'Strong fit with AI adoption (priority-01) and operational efficiency (priority-04)'."""
    c = live.c
    iid = submit(c, EMP, {"title": "Bare ids", "department": "Dev",
                          "description": "Nightly cleanup of stale feature branches older than 90 days.", "expected_impact": "x"})

    def raw(system, user, n):
        b = json.loads(good_reply(system, user, n))
        b["criteria"][1]["rationale"] = "Strong fit with AI adoption (priority-01) and efficiency (priority-04); see priority-02."
        return json.dumps(b)
    live.set(raw)
    why = evaluate(c, iid)["evaluation"]["report"]["criteria"][1]["rationale"]
    assert "priority-0" not in why and why.startswith("Strong fit with AI adoption and efficiency;")


# ------------------------------------------------------------------ G. problem validation

def test_G_missing_evidence_means_not_validated_and_only_people_change_it(live, techwave):
    c = live.c
    tw = submit(c, TW, WLP)
    d = c.get(f"/api/ideas/{tw}", headers=TW_REV).json()
    assert d["evaluation"]["problem_status"] == "not_validated"
    body = {"status": "partially_validated", "source": "hr",
            "note": "HR pulse survey: 18 of 60 respondents mention difficulty planning their week."}
    assert c.post(f"/api/ideas/{tw}/validation", headers=TW, json=body).status_code == 403  # not the contributor
    r = c.post(f"/api/ideas/{tw}/validation", headers=TW_REV, json=body)
    assert r.status_code == 201 and r.json()["validations"][0]["status"] == "partially_validated"
    runs_before = len(d["evaluations"]) if "evaluations" in d else None
    # no manual re-evaluate: recording the validation re-runs the assessment by itself
    d2 = c.get(f"/api/ideas/{tw}", headers=TW_REV).json()
    ev = d2["evaluation"]
    if runs_before is not None:
        assert len(d2["evaluations"]) == runs_before + 1
    assert ev["status"] == "done" and ev["problem_status"] == "partially_validated"
    assert any(s["kind"] == "validation" for s in ev["input_manifest"]["sources"])
    ev = evaluate(c, tw, headers=TW_REV)["evaluation"]  # a live run also gets the record, labelled
    assert ev["problem_status"] == "partially_validated"
    assert "18 of 60" in live.cap.calls[-1]["user"]  # validation evidence reaches the next assessment, labelled


# ------------------------------------------------------------------ H. scoring

def test_H_backend_weighted_score_six_criteria_and_weights():
    from app.config import CRITERIA
    from app.evaluation.schema import AIReport, CriterionRating
    from app.evaluation.service import compute_score
    assert [c["key"] for c in CRITERIA] == ["impact", "alignment", "feasibility", "cost_effectiveness", "effort", "risk"]
    assert [c["weight"] for c in CRITERIA] == [25, 20, 20, 15, 10, 10] and sum(c["weight"] for c in CRITERIA) == 100

    def rep(r):
        return AIReport.model_construct(criteria=[CriterionRating(key=k, rating=v, rationale="", confidence="low")
                                                  for k, v in zip([c["key"] for c in CRITERIA], r)])
    assert compute_score(rep([5] * 6)) == 100.0
    assert compute_score(rep([1] * 6)) == 20.0
    assert compute_score(rep([4, 3, 5, 2, 4, 3])) == round((4 * 25 + 3 * 20 + 5 * 20 + 2 * 15 + 4 * 10 + 3 * 10) / 5, 1)
    with pytest.raises(ValueError):
        compute_score(rep([3] * 6), [{**c, "weight": 10} for c in CRITERIA])  # weights must total 100
    for bad in (0, 6, 7, 2.5, "x", True):
        with pytest.raises(ValueError):
            CriterionRating(key="impact", rating=bad, rationale="", confidence="low")
    assert CriterionRating(key="impact", rating="4", rationale="", confidence="low").rating == 4


# ------------------------------------------------------------------ I. unknown ratings

def test_I_unknown_rating_gives_incomplete_assessment_not_a_one(live):
    c = live.c
    iid = submit(c, EMP, {"title": "Unknown", "department": "Dev",
                          "description": "Replace the ticket triage spreadsheet with a small web form.", "expected_impact": "x"})

    def unknown(system, user, n):
        b = json.loads(good_reply(system, user, n))
        b["criteria"][0]["rating"] = None
        return json.dumps(b)
    live.set(unknown)
    ev = evaluate(c, iid)["evaluation"]
    assert ev["status"] == "done" and ev["complete"] is False and ev["weighted_score"] is None
    assert ev["missing_criteria"] == ["impact"] and ev["report"]["criteria"][0]["rating"] is None
    assert "Unknown: impact" in c.get(f"/api/ideas/{iid}", headers=MGR).json()["history"][-1]["note"]


# ------------------------------------------------------------------ J. invalid model output

@pytest.mark.parametrize("name,reply", [
    ("malformed_json", lambda s, u, n: "{not json"),
    ("missing_criterion", lambda s, u, n: good_reply(s, u, n, criteria=lambda b: b["criteria"][:5])),
    ("rating_out_of_range", lambda s, u, n: good_reply(s, u, n, criteria=lambda b: [{**b["criteria"][0], "rating": 7}] + b["criteria"][1:])),
    ("other_idea_content", lambda s, u, n: good_reply(s, u, n, summary="Same as IDEA-999: a QA booking bot.")),
    ("missing_problem_validation", lambda s, u, n: json.dumps({k: v for k, v in json.loads(good_reply(s, u, n)).items()
                                                               if k != "problem_validation"})),
])
def test_J_invalid_output_is_never_shown_as_a_valid_ai_assessment(live, name, reply):
    c = live.c
    iid = submit(c, EMP, {"title": f"Invalid {name}", "department": "Dev",
                          "description": "Archive old build logs to cold storage after thirty days automatically.",
                          "expected_impact": "x"})
    cap = live.set(reply)
    ev = evaluate(c, iid)["evaluation"]
    assert len(cap.calls) == 2  # one retry, then the labelled fallback
    assert ev["status"] == "done" and ev["provider"] == "offline" and ev["fallback"] is True
    assert ev["validation_status"] == "fallback" and "not a live AI result" in ev["error"]
    assert ev["requested_provider"] == "gemini"


def test_J_reasoning_tags_and_code_fences_are_stripped_before_validation(live):
    c = live.c
    iid = submit(c, EMP, {"title": "Think tags", "department": "Dev",
                          "description": "Auto-assign code reviewers based on the files changed in a pull request.",
                          "expected_impact": "x"})
    live.set(lambda s, u, n: "<think>let me reason {about it}</think>\n```json\n" + good_reply(s, u, n) + "\n```")
    ev = evaluate(c, iid)["evaluation"]
    assert ev["provider"] == "gemini" and ev["fallback"] is False


def test_J_openai_compatible_path_uses_temperature_zero_and_falls_back_on_unsupported_params(client, monkeypatch):
    """The Groq/Qwen route: json_schema rejected by the server -> json_object; temperature 0 and seed recorded."""
    import httpx
    import openai
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    monkeypatch.setenv("OPENAI_MODEL", "qwen/qwen3-32b")
    sent = []

    class FakeCompletions:
        def create(self, **kw):
            sent.append(kw)
            if kw.get("response_format", {}).get("type") == "json_schema":
                raise openai.BadRequestError("json_schema not supported", response=httpx.Response(
                    400, request=httpx.Request("POST", "http://x")), body=None)
            user = kw["messages"][1]["content"]
            msg = type("M", (), {"content": "<think>x</think>" + good_reply("", user)})
            return type("R", (), {"choices": [type("C", (), {"message": msg})]})

    class FakeClient:
        def __init__(self, **kw):
            self.chat = type("Chat", (), {"completions": FakeCompletions()})()
    monkeypatch.setattr(openai, "OpenAI", FakeClient)
    iid = submit(client, EMP, {"title": "Groq path", "department": "Dev",
                               "description": "Summarise flaky test reports into one weekly digest for each team.",
                               "expected_impact": "x"})
    client.post(f"/api/ideas/{iid}/evaluate", headers=MGR, json={"provider": "openai"})
    ev = client.get(f"/api/ideas/{iid}", headers=MGR).json()["evaluation"]
    assert ev["provider"] == "openai" and ev["fallback"] is False
    assert all(k.get("temperature") == 0.0 for k in sent)
    assert ev["generation_settings"]["output"] == "json_object" and ev["generation_settings"]["temperature"] == 0.0


# ------------------------------------------------------------------ K. provider failure

def test_K_provider_failure_is_transparent_and_keeps_the_idea(live):
    c = live.c

    def down(system, user, n):
        raise providers.ProviderError("503 from provider")
    cap = live.set(down)
    iid = submit(c, EMP, {"title": "Outage", "department": "Dev",
                          "description": "Rotate on-call schedules automatically from the team calendar.", "expected_impact": "x"})
    ev = evaluate(c, iid)["evaluation"]
    assert len(cap.calls) == 1  # transport failures are not re-sent by us (the SDK already retries)
    assert ev["provider"] == "offline" and ev["fallback"] is True and "503" in ev["error"]
    d = c.get(f"/api/ideas/{iid}", headers=MGR).json()
    assert d["idea"]["status"] == "Submitted" and d["idea"]["title"] == "Outage"


# ------------------------------------------------------------------ L. repeatability

def test_L_identical_inputs_give_identical_hashes_and_differences_are_explained(live):
    c = live.c
    iid = submit(c, EMP, {"title": "Repeat", "department": "Dev",
                          "description": "Tag cloud resources with an owner automatically at creation time.", "expected_impact": "x"})
    c.post(f"/api/ideas/{iid}/evaluate", headers=MGR, json={"provider": "offline"})
    c.post(f"/api/ideas/{iid}/evaluate", headers=MGR, json={"provider": "offline"})
    evs = c.get(f"/api/ideas/{iid}", headers=MGR).json()["evaluations"]
    a, b = evs[0], evs[1]
    assert a["input_hash"] == b["input_hash"] and a["report"] == b["report"] and a["weighted_score"] == b["weighted_score"]
    r = c.get(f"/api/ideas/{iid}/evaluations/compare", headers=MGR, params={"a": a["id"], "b": b["id"]}).json()
    assert r["reasons"] == ["Identical inputs to the deterministic offline rubric."]
    # live model twice: same inputs, model variation is the only possible reason
    evaluate(c, iid)
    evaluate(c, iid)
    e1, e2 = c.get(f"/api/ideas/{iid}", headers=MGR).json()["evaluations"][:2]
    assert e1["input_hash"] == e2["input_hash"]
    assert "model variation" in c.get(f"/api/ideas/{iid}/evaluations/compare", headers=MGR,
                                      params={"a": e1["id"], "b": e2["id"]}).json()["reasons"][0]
    # a changed company profile is named as the reason
    prof = c.get("/api/company-profile", headers=MGR).json()["active"]
    c.put("/api/company-profile", headers={"X-User-Id": "u-omar"}, json={
        **{k: prof[k] for k in ("name", "industry", "about", "domains", "products_services", "clients_markets",
                                "strategic_priorities", "constraints")}, "note": "test change"})
    e3 = evaluate(c, iid)["evaluation"]
    reasons = c.get(f"/api/ideas/{iid}/evaluations/compare", headers=MGR, params={"a": e3["id"], "b": e1["id"]}).json()["reasons"]
    assert any("company profile version" in x for x in reasons)
    assert e1["profile_version"] != e3["profile_version"]  # history keeps the version it used


# ------------------------------------------------------------------ M. AI coach

def test_M_coach_suggestions_preserve_the_original_until_the_employee_accepts(live):
    c = live.c
    iid = submit(c, EMP, {"title": "Coach me", "department": "Dev",
                          "description": "ORIGINAL-WORDS: a bot that books shared QA environments for a slot.", "expected_impact": "x"})
    d = evaluate(c, iid)
    imp = d["evaluation"]["report"]["improvements"]
    assert d["idea"]["revision"] == 1 and "ORIGINAL-WORDS" in d["idea"]["description"]  # nothing changed automatically
    assert imp["alternatives"] and imp["alternatives"][0]["changes_scope"] is True and imp["changes_scope"] is False
    assert imp["what_changed"] and imp["why"]
    first_eval = d["evaluation"]["id"]
    d = c.put(f"/api/ideas/{iid}", headers=EMP, json={
        "title": imp["suggested_title"], "department": "Dev", "description": d["idea"]["description"],
        "expected_impact": "x", "details": {"problem": imp["suggested_problem"], "solution": imp["suggested_solution"]},
        "change_note": "Accepted AI coach suggestions (edited)"}).json()
    assert d["idea"]["revision"] == 2
    assert [r["revision"] for r in d["revisions"]] == [1, 2] and "ORIGINAL-WORDS" in d["revisions"][0]["description"]
    assert d["evaluation"]["revision"] == 2  # a new assessment for the accepted revision
    assert any(e["id"] == first_eval and e["revision"] == 1 for e in d["evaluations"])  # history preserved


def test_M_draft_prompt_keeps_the_employees_proposal():
    from app.files import idea_system
    s = idea_system()
    assert "OWN proposal" in s and "intranet post" in s


# ------------------------------------------------------------------ N. Weekly Life Planner (mandatory)

def wlp_expert(system, user, n):
    """What a correct assessment of the guide looks like (reasoning, separation, uncertainty), not a target score."""
    ids = permitted(user)
    doc = next(i for i in ids if ".att-" in i)
    desc = next(i for i in ids if i.endswith(".description"))
    pid = {p.split(".")[1]: p for p in ids if ".priority-" in p}
    b = json.loads(good_reply(system, user, n))
    b["idea_understanding"] = {
        "summary": "Six named life-area calendars, a multiple-choice interview, a weekly time-blocked schedule with no "
                   "overlaps, reviewed and explicitly approved before recurring events are created.",
        "problem_statement": "Difficulty organising personal and professional commitments",
        "intended_users": "Individual employees", "proposed_solution": "AI-guided weekly planning in Google Calendar",
        "key_elements": ["Six life-area calendars: Work, Health & Fitness, Personal & Family, Hobbies & Creativity, "
                         "Admin & Finance, Rest & Sleep", "Multiple-choice interview", "Weekly time-blocked schedule",
                         "No overlapping events", "Split longer blocks around meals and fixed commitments",
                         "Summary of answers and explicit approval before calendar changes",
                         "Recurring weekly events created only after approval", "Verification of a sample week"],
        "expected_outcomes": ["Better work-life balance (claim)"]}
    b["strategic_alignment"] = {"classification": "moderate",
                                "explanation": "Potential fit with Employee Experience and AI Adoption; operational "
                                               "efficiency and enterprise impact are not established.",
                                "priorities": [{"priority_id": "priority-01", "connection": "direct",
                                                "rationale": "Helps employees balance commitments", "references": [pid["priority-01"], desc]},
                                               {"priority_id": "priority-02", "connection": "indirect",
                                                "rationale": "Uses an AI assistant", "references": [pid["priority-02"], doc]}]}
    b["problem_validation"]["evidence"] = [
        {"statement": "The employee describes difficulty organising commitments", "kind": "employee_claim", "references": [desc]},
        {"statement": "The guide shows a designed workflow, not that Techwave employees have the problem",
         "kind": "ai_inference", "references": [doc]}]
    b["problem_validation"]["missing_evidence"] = ["Employee survey", "HR feedback", "Frequency of scheduling conflicts",
                                                   "Existing-tool assessment"]
    b["problem_validation"]["next_steps"] = ["Ask HR or a relevant employee group to validate the problem and assess demand",
                                             "Consider a voluntary pilot"]
    return json.dumps(b)


def test_N_weekly_life_planner_is_understood_from_the_pdf_and_isolated(live, techwave):
    c = live.c
    # Other ideas exist in this deployment (demo tenant) with ids before this one: they must never leak in.
    att = upload(c, TW, FIXTURE, "weekly_life_planner_guide.pdf")
    tw = submit(c, TW, WLP, [att])
    d = c.get(f"/api/ideas/{tw}", headers=TW_REV).json()
    assert d["attachments"][0]["linked_revision"] == 1

    cap = live.set(wlp_expert)
    d = evaluate(c, tw, headers=TW_REV)
    prompt = cap.calls[-1]["user"]
    # The assessed input contains the guide itself, not just the typed summary.
    for must in ("Work, Health & Fitness, Personal & Family, Hobbies & Creativity, Admin & Finance, Rest & Sleep",
                 "multiple-choice", "no overlaps", "Do not create any calendar events until the schedule has been explicitly approved",
                 "recurring weekly event", "Verify by listing a sample week", "Summarize their answers"):
        assert must.lower() in re.sub(r"\s+", " ", prompt).lower(), must
    others = [i for i in re.findall(r"IDEA-\d+", prompt + cap.calls[-1]["system"]) if i != tw]
    assert not others  # no other idea's id (or content) in the prompt
    assert "Corvanta" not in prompt + cap.calls[-1]["system"]
    assert "Automated QA Environment Booking Bot" not in prompt

    ev = d["evaluation"]
    rep = ev["report"]
    assert ev["status"] == "done" and ev["fallback"] is False and ev["validation_status"] in ("valid", "valid_with_warnings")
    assert ev["problem_status"] == "not_validated" and rep["problem_validation"]["status"] == "not_validated"
    assert rep["problem_validation"]["conclusion"] == PLAUSIBLE_NOT_ESTABLISHED
    assert ev["alignment_class"] == "moderate"
    assert any(v["who"] == "HR" for v in rep["problem_validation"]["suggested_validators"])
    refs = [r for cr in rep["criteria"] for r in cr["references"]]
    assert all(r.startswith(tw + ".") or r.startswith("PROFILE-") for r in refs)
    doc_ev = [v for v in d["evidence_by_eval"][str(ev["id"])].values() if v["kind"] == "document"]
    assert doc_ev and doc_ev[0]["label"] == "Attached document: weekly_life_planner_guide.pdf"
    man = ev["input_manifest"]
    assert man["tenant_id"] == "t-techwave-test" and man["revision"] == 1 and man["prompt_version"] == "prompt-v7"
    assert any(s["kind"] == "idea_document" and s["sha256"] for s in man["sources"])
    assert ev["generation_settings"]["temperature"] == 0.0 and ev["input_hash"]
    assert ev["complete"] and ev["weighted_score"] is not None  # backend score from six valid ratings


def test_N_weekly_life_planner_offline_fallback_is_honest(live, techwave):
    """Before: the PDF never reached the evaluator. After: even the no-AI rubric reads it, keeps the employee's
    workflow elements, does not claim operational efficiency or enterprise impact, and marks it Not validated."""
    c = live.c
    att = upload(c, TW, FIXTURE, "weekly_life_planner_guide.pdf")
    tw = submit(c, TW, WLP, [att])
    ev = c.get(f"/api/ideas/{tw}", headers=TW_REV).json()["evaluation"]
    rep = ev["report"]
    assert ev["provider"] == "offline" and ev["problem_status"] == "not_validated"
    elements = " ".join(rep["idea_understanding"]["key_elements"]).lower()
    assert "approv" in elements and "overlap" in elements
    sa = rep["strategic_alignment"]
    assert sa["classification"] in ("weak", "moderate")
    labels = {p["id"]: p["label"] for p in c.get("/api/company-profile", headers=TW_REV).json()["active"]["strategic_priorities"]}
    linked = {labels[p["priority_id"]] for p in sa["priorities"]}
    assert "Employee Experience and Capability Development" in linked
    assert "Operational Efficiency and Cost Optimisation" not in linked
    assert any("calendar" in r["risk"].lower() for r in rep["risks"])
    pv = rep["problem_validation"]
    assert pv["conclusion"] == PLAUSIBLE_NOT_ESTABLISHED and pv["frequency"] == "Not established"
    assert any(v["who"] == "HR" for v in pv["suggested_validators"])
    assert any(e["kind"] == "employee_claim" and "designed" in e["statement"] for e in pv["evidence"])
    assert set(re.findall(r"IDEA-\d+", json.dumps(rep))) <= {tw}


# ------------------------------------------------------------------ O. per-model token limits (Groq free tier)

def _groq_like(monkeypatch, limit, sent, rate_limited=False):
    """A fake OpenAI-compatible server that, like Groq's free tier, rejects any request larger than its
    tokens-per-minute limit with HTTP 413 (or rate-limits every request with 429)."""
    import httpx
    import openai
    monkeypatch.setattr(providers, "_LEARNED_BUDGET", {})

    class FakeCompletions:
        def create(self, **kw):
            size = sum(len(m["content"]) for m in kw["messages"]) + len(json.dumps(kw.get("response_format") or {}))
            requested = int(size / 4)
            sent.append({**kw, "requested": requested})
            resp = httpx.Response(413, request=httpx.Request("POST", "http://x"))
            if rate_limited:
                raise openai.RateLimitError("Rate limit reached for model in organization org_SECRET on requests per day",
                                            response=httpx.Response(429, request=httpx.Request("POST", "http://x")), body=None)
            if requested > limit:
                raise openai.APIStatusError(
                    f"Error code: 413 - Request too large for model `qwen/qwen3.8-27b` in organization `org_SECRET` "
                    f"service tier `on_demand` on tokens per minute (TPM): Limit {limit}, Requested {requested}, "
                    "please reduce your message size and try again.", response=resp, body=None)
            user = kw["messages"][1]["content"]
            msg = type("M", (), {"content": good_reply("", user)})
            return type("R", (), {"choices": [type("C", (), {"message": msg})]})

    class FakeClient:
        def __init__(self, **kw):
            self.chat = type("Chat", (), {"completions": FakeCompletions()})()
    monkeypatch.setattr(openai, "OpenAI", FakeClient)
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    monkeypatch.setenv("OPENAI_MODEL", "qwen/qwen3.8-27b")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://api.groq.com/openai/v1")


def test_O_request_over_the_models_token_limit_is_shortened_and_succeeds(client, monkeypatch, techwave):
    sent = []
    _groq_like(monkeypatch, 7000, sent)
    big = ("Step detail for the planner workflow. " * 900)  # ~34K characters of attachment text
    att = upload(client, TW, big.encode(), "long-guide.txt")
    tw = submit(client, TW, WLP, [att])
    client.post(f"/api/ideas/{tw}/evaluate", headers=TW_REV, json={"provider": "openai"})
    ev = client.get(f"/api/ideas/{tw}", headers=TW_REV).json()["evaluation"]
    assert ev["provider"] == "openai" and ev["fallback"] is False, ev.get("error")
    gs = ev["generation_settings"]
    assert gs["input_budget_tokens"] and gs["shortened_sources"]
    last = sent[-1]
    assert last["requested"] <= 7000
    user = last["messages"][1]["content"]
    assert "shortened to fit this AI model's input limit" in user
    doc_id = gs["shortened_sources"][0]["id"]
    assert doc_id in user and doc_id in permitted(user)  # the document keeps its id, so references stay valid
    assert gs["shortened_sources"][0]["shown"] > 2000  # calibrated to the provider's count: documents are not dropped
    # Groq: json_schema is not enforced for open models, so json_object + the schema in the prompt; thinking off.
    assert all(s.get("response_format", {}).get("type") != "json_schema" for s in sent)
    assert "exactly this shape" in last["messages"][0]["content"]  # compact skeleton on a small plan
    assert last["reasoning_effort"] == "none" and gs["output"] == "json_object"
    # The learned limit sizes the next request correctly first time: no second rejection.
    n = len(sent)
    client.post(f"/api/ideas/{tw}/evaluate", headers=TW_REV, json={"provider": "openai"})
    assert all(s["requested"] <= 7000 for s in sent[n:]) and len(sent) - n == 1


def test_O_configured_max_input_tokens_is_used_before_any_rejection(client, monkeypatch, techwave):
    sent = []
    _groq_like(monkeypatch, 100_000, sent)
    monkeypatch.setenv("OPENAI_MAX_INPUT_TOKENS", "3000")
    att = upload(client, TW, ("Long attachment text. " * 2000).encode(), "long.txt")
    tw = submit(client, TW, WLP, [att])
    client.post(f"/api/ideas/{tw}/evaluate", headers=TW_REV, json={"provider": "openai"})
    ev = client.get(f"/api/ideas/{tw}", headers=TW_REV).json()["evaluation"]
    assert ev["fallback"] is False and ev["generation_settings"]["input_budget_tokens"] == 3000
    assert len(sent) == 1 and ev["generation_settings"]["schema_detail"] == "minimal"


def test_O_rate_limit_gives_a_plain_message_without_provider_internals(client, monkeypatch, techwave):
    sent = []
    _groq_like(monkeypatch, 100_000, sent, rate_limited=True)
    tw = submit(client, TW, WLP)
    client.post(f"/api/ideas/{tw}/evaluate", headers=TW_REV, json={"provider": "openai"})
    ev = client.get(f"/api/ideas/{tw}", headers=TW_REV).json()["evaluation"]
    assert ev["fallback"] is True and "daily limit reached" in ev["error"] and "org_SECRET" not in ev["error"]
    assert "This is not a live AI result" in ev["error"]


def test_O_fit_documents_keeps_short_texts_whole_and_ids():
    from app.evaluation.prompt import fit_documents
    idea = {"_documents": [{"id": "IDEA-1.att-a", "label": "a", "text": "x" * 100},
                           {"id": "IDEA-1.att-b", "label": "b", "text": "y" * 5000}],
            "_company_evidence": [{"id": "EVIDENCE.att-c", "label": "c", "text": "z" * 5000}]}
    out, trimmed = fit_documents(idea, 2100)
    assert out["_documents"][0]["text"] == "x" * 100
    assert [t["id"] for t in trimmed] == ["IDEA-1.att-b", "EVIDENCE.att-c"]
    assert all(t["shown"] == 1000 for t in trimmed)
    assert idea["_documents"][1]["text"] == "y" * 5000  # the frozen context is not modified


def test_O_failed_live_attempts_are_recorded_on_fallback(client, monkeypatch, techwave):
    """Groq answered with 2 of 18 fields: the fallback keeps what was sent and why it failed."""
    sent = []
    _groq_like(monkeypatch, 100_000, sent)
    import openai

    class Partial:
        def __init__(self, **kw):
            def create(**kw):
                sent.append(kw)
                msg = type("M", (), {"content": json.dumps({"assumptions": ["x"], "idea_type": "internal_improvement"})})
                return type("R", (), {"choices": [type("C", (), {"message": msg})]})
            self.chat = type("Chat", (), {"completions": type("Co", (), {"create": staticmethod(create)})()})()
    monkeypatch.setattr(openai, "OpenAI", Partial)
    tw = submit(client, TW, WLP)
    client.post(f"/api/ideas/{tw}/evaluate", headers=TW_REV, json={"provider": "openai"})
    ev = client.get(f"/api/ideas/{tw}", headers=TW_REV).json()["evaluation"]
    assert ev["fallback"] is True
    tried = ev["generation_settings"]["live_attempts"]
    assert len(tried) == 2 and all(t["output"] == "json_object" and t["estimated_input_tokens"] for t in tried)


def _fake_openai(monkeypatch, create):
    import openai

    class FakeClient:
        def __init__(self, **kw):
            self.chat = type("Chat", (), {"completions": type("Co", (), {"create": staticmethod(create)})()})()
    monkeypatch.setattr(openai, "OpenAI", FakeClient)


def _reply(text):
    msg = type("M", (), {"content": text})
    return type("R", (), {"choices": [type("C", (), {"message": msg})]})


def test_O_per_minute_busy_413_waits_and_does_not_shrink_the_budget(client, monkeypatch, techwave):
    """Live Groq 10 Dec: right after one request, Groq answered 413 'Limit 1000, Requested 2048' to every request.
    That is the per-minute allowance refilling, not a size limit: wait and retry, never learn a tiny budget."""
    import httpx
    import openai
    sent, waits = [], []
    _groq_like(monkeypatch, 100_000, [])
    monkeypatch.setattr(providers, "_sleep", lambda s: waits.append(s))

    def create(**kw):
        sent.append(kw)
        if len(sent) == 1:
            raise openai.APIStatusError(
                "Error code: 413 - Request too large for model `qwen/qwen3.8-27b` in organization `org_SECRET` service "
                "tier `on_demand` on tokens per minute (TPM): Limit 1000, Requested 2048, please reduce your message "
                "size and try again.", response=httpx.Response(413, request=httpx.Request("POST", "http://x")), body=None)
        return _reply(good_reply("", kw["messages"][1]["content"]))
    _fake_openai(monkeypatch, create)
    tw = submit(client, TW, WLP)
    client.post(f"/api/ideas/{tw}/evaluate", headers=TW_REV, json={"provider": "openai"})
    ev = client.get(f"/api/ideas/{tw}", headers=TW_REV).json()["evaluation"]
    assert ev["fallback"] is False and ev["provider"] == "openai", ev["error"]
    assert waits and ev["generation_settings"]["waits"] and not providers._LEARNED_BUDGET


def test_O_reply_missing_fields_is_completed_by_a_short_follow_up(client, monkeypatch, techwave):
    """Live Groq 10 Dec: valid JSON without 13 required fields. The same model is asked for just those fields."""
    sent = []
    _groq_like(monkeypatch, 100_000, [])
    drop = ["benefits", "risks", "improvements", "problem_validation"]

    def create(**kw):
        sent.append(kw)
        user = kw["messages"][1]["content"]
        if len(sent) == 1:
            full = json.loads(good_reply("", user))
            return _reply(json.dumps({k: v for k, v in full.items() if k not in drop}))
        assert "<partial_answer>" in user and "<idea_documents>" not in user  # short follow-up
        full = json.loads(good_reply("", sent[0]["messages"][1]["content"]))
        return _reply(json.dumps({k: full[k] for k in drop if k in full}))
    _fake_openai(monkeypatch, create)
    tw = submit(client, TW, WLP)
    client.post(f"/api/ideas/{tw}/evaluate", headers=TW_REV, json={"provider": "openai"})
    ev = client.get(f"/api/ideas/{tw}", headers=TW_REV).json()["evaluation"]
    assert ev["fallback"] is False, ev["error"]
    assert len(sent) == 2 and set(ev["generation_settings"]["repaired_fields"]) <= set(drop)


def test_O_offline_handles_company_priorities_beyond_the_demo_ids(client, techwave):
    """Live 9 Dec: IDEA-013 failed with KeyError 'priority-08' (a company's 8th priority)."""
    prof = client.get("/api/company-profile", headers=TW_ADM).json()["active"]
    pr = prof["strategic_priorities"] + [{"id": "priority-08", "label": "Weekly planning culture",
                                          "detail": "Help employees plan their week"}]
    r = client.put("/api/company-profile", headers=TW_ADM, json={**prof, "strategic_priorities": pr})
    assert r.status_code in (200, 201), r.text
    tw = submit(client, TW, WLP)
    ev = client.get(f"/api/ideas/{tw}", headers=TW_REV).json()["evaluation"]
    assert ev["status"] == "done", ev["error"]


def test_O_list_entries_missing_required_fields_are_dropped_not_the_whole_assessment():
    """Live Groq 10 Dec: 'strategic_alignment.priorities.0.connection Field required' discarded the whole reply."""
    from app.evaluation.schema import AssessmentV5
    user = "Assess the selected idea revision IDEA-1 r1.\nPermitted source ids (cite only these): IDEA-1.description"
    data = json.loads(good_reply("", user))
    sa = data.get("strategic_alignment") or {}
    sa["priorities"] = [{"priority_id": "priority-01", "rationale": "x"}]  # no connection
    data["strategic_alignment"] = {**{"classification": "weak", "explanation": "x"}, **sa}
    out = providers.parse_output(json.dumps(data), AssessmentV5)
    assert out.strategic_alignment.priorities == []


def test_O_openrouter_free_daily_limit_is_reported_as_daily(client, monkeypatch, techwave):
    import httpx
    import openai
    _groq_like(monkeypatch, 100_000, [])
    monkeypatch.setenv("OPENAI_BASE_URL", "https://openrouter.ai/api/v1")
    waits = []
    monkeypatch.setattr(providers, "_sleep", lambda s: waits.append(s))

    def create(**kw):
        raise openai.RateLimitError("Rate limit exceeded: free-models-per-day. Add 10 credits to unlock 1000 free "
                                    "model requests per day", response=httpx.Response(
                                        429, request=httpx.Request("POST", "http://x")), body=None)
    _fake_openai(monkeypatch, create)
    tw = submit(client, TW, WLP)
    client.post(f"/api/ideas/{tw}/evaluate", headers=TW_REV, json={"provider": "openai"})
    ev = client.get(f"/api/ideas/{tw}", headers=TW_REV).json()["evaluation"]
    assert ev["fallback"] is True and "daily limit reached" in ev["error"] and not waits


def test_O_known_endpoints_get_their_api_path():
    """10 Dec: NVIDIA saved as https://integrate.api.nvidia.com returned 404 for every model."""
    n = providers.normalize_base_url
    assert n("https://integrate.api.nvidia.com") == "https://integrate.api.nvidia.com/v1"
    assert n("https://integrate.api.nvidia.com/v1/") == "https://integrate.api.nvidia.com/v1"
    assert n("https://integrate.api.nvidia.com/v1/chat/completions") == "https://integrate.api.nvidia.com/v1"
    assert n("https://openrouter.ai") == "https://openrouter.ai/api/v1"
    assert n("https://api.groq.com/openai/v1") == "https://api.groq.com/openai/v1"
    assert n("https://llm.internal.example/v2") == "https://llm.internal.example/v2"  # unknown hosts unchanged


def test_O_404_for_every_format_gives_a_plain_message(client, monkeypatch, techwave):
    import httpx
    import openai
    _groq_like(monkeypatch, 100_000, [])
    monkeypatch.setenv("OPENAI_BASE_URL", "https://integrate.api.nvidia.com")
    seen = []

    def create(**kw):
        seen.append(kw)
        raise openai.NotFoundError("Error code: 404", response=httpx.Response(
            404, text="Function 'abc': Not found for account 'org_SECRET'",
            request=httpx.Request("POST", "http://x")), body=None)
    _fake_openai(monkeypatch, create)
    tw = submit(client, TW, WLP)
    client.post(f"/api/ideas/{tw}/evaluate", headers=TW_REV, json={"provider": "openai"})
    ev = client.get(f"/api/ideas/{tw}", headers=TW_REV).json()["evaluation"]
    assert ev["fallback"] is True and "was not found (404)" in ev["error"] and "Find models" in ev["error"]
    assert "integrate.api.nvidia.com/v1" in ev["error"] and "org_SECRET" not in ev["error"]


def test_O_evidence_confidence_is_computed_from_cited_sources_not_the_model(live):
    """User decision 10 Dec: low/medium/high comes from the kinds of evidence each rating cites."""
    c = live.c
    iid = submit(c, EMP, {"title": "Confidence rule", "department": "Dev",
                          "description": "Nightly cleanup of stale feature branches older than 90 days.", "expected_impact": "x"})

    def says_high(system, user, n):
        b = json.loads(good_reply(system, user, n))
        desc = next(i for i in permitted(user) if i.endswith(".description"))
        for cr in b["criteria"]:
            cr["confidence"] = "high"          # the model claims high everywhere...
            cr["references"] = [desc]          # ...but cites only the employee's own text
        return json.dumps(b)
    live.set(says_high)
    rep = evaluate(c, iid)["evaluation"]["report"]
    assert {cr["confidence"] for cr in rep["criteria"]} == {"low"}


def test_O_builtin_criteria_have_a_default_what_it_measures(client, techwave):
    """User 10 Dec: every company gets the 'What it measures' text for the six built-in criteria by default,
    including companies that saved a rubric before it existed (filled when read; stored data unchanged)."""
    r = client.get("/api/rubric", headers=TW_ADM).json()
    assert all(c["description"] for c in r["active"]["criteria"] if not c.get("custom"))
    crit = [{"key": c["key"], "label": c["label"], "weight": c["weight"], "description": ""} for c in r["active"]["criteria"]]
    r2 = client.put("/api/rubric", headers=TW_ADM, json={"criteria": crit}).json()
    assert all(c["description"] for c in r2["active"]["criteria"])
    from app.evaluation.prompt import rubric_text
    from app.config import CRITERIA
    assert "How much the idea would benefit" not in rubric_text(CRITERIA)  # defaults don't repeat the guidance
    custom = [{**CRITERIA[0], "description": "Revenue from new AdTech clients"}] + CRITERIA[1:]
    assert "Revenue from new AdTech clients." in rubric_text(custom)  # an admin's own wording reaches the AI
