"""Clean demo dataset: wipes only the demo company's content, reloads a coherent problem-first story, once."""
from sqlmodel import Session, select

from tests.conftest import ADMIN, SUNITA, as_


def _other_tenant_with_content(demo):
    """A second company with its own idea, problem and setting, which the reset must not touch."""
    from app.db import engine
    from app.models import AppSetting, Idea, ProblemStatement, Tenant, User
    from app.tenancy import bind_tenant
    with Session(engine) as s:
        s.add(Tenant(id="t-keep", name="Keep Co (fictional test tenant)", is_demo=False))
        s.commit()
        bind_tenant(s, "t-keep")
        s.add(User(id="u-keep", name="Keep Person", department="Dev", roles=["EMP"]))
        s.add(Idea(id="IDEA-900", title="Keep me", department="Dev", description="x" * 30, expected_impact="y",
                   submitter="Keep Person", submitter_id="u-keep"))
        s.add(ProblemStatement(id="PRB-900", title="Keep this problem", department="Dev", statement="s" * 30,
                               evidence="e" * 30, submitter="Keep Person"))
        s.add(AppSetting(key="llm_provider", value="offline"))
        s.commit()


def test_reset_replaces_demo_content_only_and_runs_once(demo):
    from app.db import engine
    from app.demo_dataset import DEMO_DATASET_VERSION, apply_demo_dataset
    from app.models import Idea, ProblemStatement
    _other_tenant_with_content(demo)
    old = {i["id"] for i in demo.get("/api/ideas", headers=SUNITA).json()}
    assert "IDEA-001" in old
    counts = apply_demo_dataset(engine, force=True)
    assert counts["idea"] >= 11 and counts["initiative"] == 3
    with Session(engine) as s:  # system session: sees every tenant
        keep = s.get(Idea, "IDEA-900")
        assert keep and keep.tenant_id == "t-keep"
        assert s.get(ProblemStatement, "PRB-900").tenant_id == "t-keep"
        demo_ideas = s.exec(select(Idea).where(Idea.tenant_id == "t-corvanta")).all()
    titles = {i.title for i in demo_ideas}
    assert "App Idea" not in titles and not any(t.startswith("[QA]") for t in titles)
    assert len(demo_ideas) == 9
    # Same version again: nothing happens.
    assert apply_demo_dataset(engine) is None
    assert DEMO_DATASET_VERSION


def test_demo_story_is_consistent_through_the_api(demo):
    from app.db import engine
    from app.demo_dataset import apply_demo_dataset
    apply_demo_dataset(engine, force=True)
    probs = demo.get("/api/problems", headers=SUNITA).json()["problems"]
    assert len(probs) == 8
    ideas = demo.get("/api/ideas", headers=SUNITA).json()
    statuses = {i["title"]: i["status"] for i in ideas}
    assert statuses["Automatic PII masking when production is cloned to QA"] == "Impact Verified"
    assert statuses["Check leave against billing sheets before invoices go out"] == "Under Review"
    assert statuses["Build our own project tracker to replace Jira"] == "Rejected"
    assert statuses["Low-stock WhatsApp alerts in ShopLens"] == "Needs Revision"
    assert statuses["One-page checkout for the retail client's app"] == "Submitted"
    for i in ideas:  # every idea starts from a problem and has a finished AI assessment
        d = demo.get(f"/api/ideas/{i['id']}", headers=SUNITA).json()
        assert d.get("problems") or d.get("linked_problems"), i["id"]
        evs = d.get("evaluations") or [d.get("evaluation")]
        assert evs and evs[0] and evs[0]["status"] == "done", i["id"]
    inits = demo.get("/api/delivery/initiatives", headers=SUNITA).json()
    assert len(inits) == 4
    # The manager can act on the pending idea (live demo step).
    leave = next(i for i in ideas if i["title"].startswith("Check leave"))
    r = demo.post(f"/api/ideas/{leave['id']}/transition", headers=as_("u-nisha"),
                  json={"to_status": "Approved", "reason": "Small, clear fix. Go ahead."})
    assert r.status_code == 200, r.text
    assert demo.get("/api/tenant/people", headers=ADMIN).status_code == 200
