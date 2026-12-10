"""False duplicate regression in the full app (10 Dec 2026): the Weekly Life Planner (IDEA-013 on the live
demo) must not be listed as a duplicate of a regression-testing idea, while a true duplicate still is.
Structured fields (problem, solution, affected people) are read from the idea's details."""
from conftest import EMP, MGR, VIKRAM

PLANNER = {
    "title": "Weekly Life Planner", "department": "Admin",
    "description": ("An AI-assisted weekly planner that helps employees organise work, health, family and personal "
                    "commitments into a balanced, colour-coded weekly calendar. The attached guide describes the "
                    "full workflow."),
    "expected_impact": "Better work-life balance and less time spent planning the week.",
    "details": {"problem": "Manually organising and time-blocking different areas of personal life takes effort.",
                "solution": "Claude interviews the user and creates recurring, non-overlapping Google Calendar events "
                            "after approval.",
                "affected_people": "Individual Google Calendar users"},
}
REGRESSION = {
    "title": "Automate regression testing", "department": "QA",
    "description": ("QA engineers repeat the same manual regression tests before every release. Automate regression "
                    "test execution and integrate it with the CI/CD pipeline."),
    "expected_impact": "Reduce manual testing effort and release faster.",
    "details": {"problem": "Repetitive manual regression testing before each release.",
                "solution": "Automated regression test execution integrated with CI/CD.",
                "affected_people": "QA engineers, developers and delivery teams"},
}
REGRESSION_DUP = {
    "title": "Run the regression suite from the pipeline", "department": "Dev",
    "description": ("Testers re-run the regression checks by hand every sprint before release. Script the regression "
                    "suite and trigger it from the CI pipeline on every merge."),
    "expected_impact": "Less manual regression work and fewer broken releases.",
}


def _submit(c, headers, body):
    r = c.post("/api/ideas", headers=headers, json={**body, "confidentiality_ack": True})
    assert r.status_code == 201, r.text
    return r.json()["idea"]["id"]


def test_planner_vs_regression_testing_is_not_a_duplicate(demo):
    planner = _submit(demo, EMP, PLANNER)
    reg = _submit(demo, VIKRAM, REGRESSION)
    dup = _submit(demo, EMP, REGRESSION_DUP)

    m = {x["idea_id"]: x for x in demo.get(f"/api/overlap/ideas/{planner}/similar", headers=MGR).json()["matches"]}
    assert reg not in m and dup not in m

    m = {x["idea_id"]: x for x in demo.get(f"/api/overlap/ideas/{reg}/similar", headers=MGR).json()["matches"]}
    assert planner not in m
    assert m[dup]["level"] in ("overlapping", "duplicate")
    assert set(m[dup]["dimensions"]) == {"problem", "solution", "users", "outcome"}
