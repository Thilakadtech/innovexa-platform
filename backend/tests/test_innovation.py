"""Innovation-to-Impact P0: submission pathways and maturity, programme configuration (AdTech Innovation League
template as tenant data), programme rubric and threshold, panel decisions, fair-play checks, contributors and
reward milestones. AI runs use the deterministic offline engine (conftest sets LLM_PROVIDER=offline)."""
from datetime import date

import pytest
from sqlmodel import Session, select

from tests.conftest import ADMIN, EMP, KAVYA, SNEHA, SUNITA, VIKRAM, as_

PANEL = ["u-sunita", "u-kavya"]
RAHUL_ID = "u-rahul"


def league(c, panel=PANEL):
    r = c.post("/api/programmes/from-template", headers=ADMIN,
               json={"template": "adtech-innovation-league", "panel_member_ids": panel})
    assert r.status_code == 201, r.text
    return r.json()


def submit(c, who=EMP, **extra):
    body = {"title": "Automate the weekly status report",
            "description": "Every Friday each squad lead spends two hours copying Jira numbers into the status deck. "
                           "A Python script can pull them and build the deck in ten minutes for all teams.",
            "expected_impact": "About 2 hours saved per squad lead per week across 6 squads; fewer copy errors.",
            "confidentiality_ack": True}
    body.update(extra)
    r = c.post("/api/ideas", headers=who, json=body)
    assert r.status_code == 201, r.text
    return r.json()["idea"]["id"]


def detail(c, iid, who=EMP):
    r = c.get(f"/api/ideas/{iid}", headers=who)
    assert r.status_code == 200, r.text
    return r.json()


def checks_clear(c, iid, who=SUNITA):
    for check, status in (("backlog", "clear"), ("duplicate", "none")):
        r = c.post(f"/api/ideas/{iid}/eligibility", headers=who, json={"check": check, "status": status,
                                                                        "note": "Checked the backlog and the idea list."})
        assert r.status_code == 200, r.text


ALL4 = {"impact": 4, "business_value": 3, "feasibility": 4, "reusability": 3, "clarity": 4}  # 24+15+16+9+8 = 72


# ------------------------------------------------------------------ submission pathways

def test_problem_only_submission_keeps_stage_one_and_new_idea_pathway(client):
    league(client)
    iid = submit(client, maturity_stage=1, categories=["improve"],
                 details={"problem": "Status decks are rebuilt by hand every week."})
    d = detail(client, iid)
    inv = d["innovation"]
    assert inv["maturity_stage"] == 1 and inv["pathway"] == "new_idea"
    assert inv["categories"] == ["improve"]
    assert d["revisions"][0]["details"]["maturity_stage"] == 1  # pinned in the revision snapshot
    assert inv["programme"]["name"] == "Innovation League" and inv["programme"]["status"] == "submitted"
    assert [c["role"] for c in inv["contributors"]] == ["lead"]


def test_existing_poc_goes_fast_track_without_restart_and_is_assessed_on_programme_rubric(client):
    league(client)
    iid = submit(client, maturity_stage=4, categories=["automate"],
                 details={"poc_description": "A working Python script that builds the deck from the Jira API.",
                          "what_works": "Generates the full deck for two squads.",
                          "demo_link": "https://example.invalid/demo", "technologies": "Python, Jira REST API"})
    d = detail(client, iid)
    assert d["idea"]["maturity_stage"] == 4 and d["idea"]["pathway"] == "fast_track"
    assert d["idea"]["status"] == "Submitted"  # same record and lifecycle as any idea; no forced idea stage
    ev = d["evaluation"]
    assert ev["status"] == "done" and ev["rubric_version"] == "prog-innovation-league-v1"
    keys = [c["key"] for c in ev["report"]["criteria"]]
    assert keys == ["impact", "business_value", "feasibility", "reusability", "clarity"]
    # backend computes the weighted score from the ratings: SUM(rating x weight) / 5
    w = {"impact": 30, "business_value": 25, "feasibility": 20, "reusability": 15, "clarity": 10}
    if ev["complete"]:
        expect = round(sum(w[c["key"]] * c["rating"] / 5 for c in ev["report"]["criteria"]), 1)
        assert ev["weighted_score"] == expect
    feas = next(c for c in ev["report"]["criteria"] if c["key"] == "feasibility")
    assert "employee claim" in feas["rationale"]
    assert d["innovation"]["programme"]["ai"]["state"] in ("meets", "below", "incomplete")


def test_implemented_innovation_submission(client):
    league(client)
    iid = submit(client, maturity_stage=6, categories=["automate", "create"],
                 details={"poc_description": "Script in use by all squads", "adoption": "6 squads use it weekly",
                          "deployment_status": "Runs on the team build server"})
    d = detail(client, iid)
    assert d["idea"]["maturity_stage"] == 6 and d["idea"]["pathway"] == "fast_track"
    assert set(d["idea"]["categories"]) == {"automate", "create"}


def test_stage_seven_cannot_be_claimed_and_links_must_be_web_links(client):
    league(client)
    base = {"description": "A script that builds the weekly deck for every squad in minutes.", "confidentiality_ack": True}
    assert client.post("/api/ideas", headers=EMP, json={**base, "maturity_stage": 7}).status_code == 422
    assert client.post("/api/ideas", headers=EMP, json={**base, "maturity_stage": 4,
                                                         "details": {"demo_link": "file:///c:/secret"}}).status_code == 422


def test_ideas_without_a_programme_are_unchanged(client):
    r = client.post("/api/ideas", headers=EMP, json={"description": "Shared rota so meeting rooms are booked fairly."})
    assert r.status_code == 201
    d = detail(client, r.json()["idea"]["id"])
    assert d["innovation"]["programme"] is None and d["idea"]["maturity_stage"] is None
    assert d["evaluation"]["rubric_version"] == "rubric-v1"


# ------------------------------------------------------------------ programme configuration

def test_template_is_tenant_data_with_rulebook_values_and_no_invented_amounts(client):
    p = league(client)
    cfg = p["config"]
    assert [c["key"] for c in cfg["categories"]] == ["improve", "automate", "customer", "create"]
    assert {r["key"]: r["weight"] for r in cfg["rubric"]} == {
        "impact": 30, "business_value": 25, "feasibility": 20, "reusability": 15, "clarity": 10}
    assert sum(r["weight"] for r in cfg["rubric"]) == 100 and cfg["validity_threshold"] == 60
    amounts = {r["key"]: r["amount_inr"] for r in cfg["rewards"]}
    assert amounts == {"valid_idea": 1000, "successful_poc": None, "rolled_out": None, "business_impact": None,
                       "annual_award": None}
    assert cfg["sla"]["working_days"] == 7 and cfg["sla"]["confirmed"] is False and "10" in cfg["sla"]["note"]
    assert cfg["rules"]["monthly_limits"] == [{"group": "idea_voucher", "limit": 2, "basis": "submission_month"}]
    # the company's own rubric (other ideas) is untouched
    assert client.get("/api/rubric", headers=ADMIN).json()["active"]["version"] == "rubric-v1"


def test_only_admins_configure_and_edits_create_versions(client):
    assert client.post("/api/programmes/from-template", headers=EMP,
                       json={"template": "adtech-innovation-league"}).status_code == 403
    p = league(client)
    cfg = p["config"]
    cfg["sla"]["working_days"], cfg["sla"]["confirmed"] = 10, True
    r = client.put("/api/programmes/innovation-league", headers=ADMIN, json={"config": cfg, "note": "PO confirmed 10"})
    assert r.status_code == 200 and r.json()["version"] == 2
    bad = {**cfg, "rubric": [{**x, "weight": 10} for x in cfg["rubric"]]}
    r = client.put("/api/programmes/innovation-league", headers=ADMIN, json={"config": bad})
    assert r.status_code == 422 and "add up to 100" in r.text
    assert len(client.get("/api/programmes/innovation-league/versions", headers=ADMIN).json()) == 2


@pytest.fixture()
def other_tenant(client):
    from app.db import engine
    from app.models import Role, Tenant, User
    from app.tenancy import bind_tenant
    with Session(engine) as s:
        s.add(Tenant(id="t-other", name="Other Co (fictional test tenant)", is_demo=True))
        s.commit()
        bind_tenant(s, "t-other")
        s.add(User(id="u-zed", name="Zed Test", department="Admin", roles=[Role.EMP, Role.REV, Role.ADM]))
        s.commit()
    from tests.conftest import set_departments
    set_departments("t-other")
    return client


def test_programmes_and_rubrics_are_tenant_isolated(other_tenant):
    c = other_tenant
    league(c)
    zed = as_("u-zed")
    assert c.get("/api/programmes", headers=zed).json()["programmes"] == []
    r = c.post("/api/ideas", headers=zed, json={"description": "A fair rota for shared parking spaces each week."})
    d = c.get(f"/api/ideas/{r.json()['idea']['id']}", headers=zed).json()
    assert d["idea"]["programme_key"] is None and d["evaluation"]["rubric_version"] == "rubric-v1"
    # another company cannot read, decide on or reward the first company's programme ideas
    iid = submit(c)
    assert c.get(f"/api/ideas/{iid}", headers=zed).status_code == 404
    assert c.post(f"/api/ideas/{iid}/panel-decision", headers=zed,
                  json={"outcome": "valid", "reason": "x" * 5, "ratings": ALL4}).status_code == 404
    # its own programme with different rules does not touch the first company's
    cfg = c.get("/api/programmes", headers=ADMIN).json()["programmes"][0]["config"]
    cfg = {**cfg, "name": "Ideas Cup", "validity_threshold": 50, "panel_member_ids": ["u-zed"]}
    assert c.post("/api/programmes", headers=zed, json={"config": cfg}).status_code == 201
    assert c.get("/api/programmes", headers=ADMIN).json()["programmes"][0]["config"]["validity_threshold"] == 60


def test_platform_and_admin_only_accounts_cannot_read_programme_ideas(client):
    league(client)
    iid = submit(client)
    assert client.get(f"/api/ideas/{iid}", headers=ADMIN).status_code == 404  # admin-only account
    assert client.get(f"/api/ideas/{iid}", headers=as_("u-platform-demo")).status_code in (403, 404)


# ------------------------------------------------------------------ fair play and confidentiality

def test_confidentiality_ack_and_credentials(client):
    league(client)
    base = {"description": "Automate the weekly status deck for every squad with a small script."}
    r = client.post("/api/ideas", headers=EMP, json=base)
    assert r.status_code == 422 and "customer data" in r.text
    r = client.post("/api/ideas", headers=EMP, json={**base, "confidentiality_ack": True,
                                                     "details": {"technical_approach": "uses password: Hunter2Secret!"}})
    assert r.status_code == 422 and "password" in r.text


def test_customer_ideas_need_customer_approval_before_a_poc(client):
    league(client)
    iid = submit(client, description="Daikin's support team re-keys warranty claims by hand; a small parser could "
                                     "read the claim emails and fill the form, saving the team hours every week.")
    elig = detail(client, iid)["innovation"]["programme"]["eligibility"]
    assert elig["customer"]["required"] and elig["customer"]["status"] == "pending" and "Daikin" in elig["customer"]["customers"]
    checks_clear(client, iid)
    assert client.post(f"/api/ideas/{iid}/panel-decision", headers=SUNITA,
                       json={"outcome": "valid", "reason": "Specific problem, workable fix.", "ratings": ALL4}).status_code == 201
    r = client.post(f"/api/ideas/{iid}/panel-decision", headers=SUNITA,
                    json={"outcome": "approved_for_poc", "reason": "Worth a time-boxed build."})
    assert r.status_code == 409 and "customer" in r.text
    client.post(f"/api/ideas/{iid}/eligibility", headers=KAVYA,
                json={"check": "customer", "status": "approved", "note": "Account owner confirmed Daikin agreed by email."})
    assert client.post(f"/api/ideas/{iid}/panel-decision", headers=SUNITA,
                       json={"outcome": "approved_for_poc", "reason": "Customer agreed."}).status_code == 201


def test_first_in_wins_and_backlog(client):
    league(client)
    first = submit(client, who=SNEHA)
    later = submit(client)
    r = client.post(f"/api/ideas/{later}/eligibility", headers=SUNITA,
                    json={"check": "duplicate", "status": "duplicate_of", "other_idea_id": first, "note": "Same deck script."})
    assert r.json()["eligibility"]["duplicate"]["status"] == "later_duplicate"
    client.post(f"/api/ideas/{later}/eligibility", headers=SUNITA, json={"check": "backlog", "status": "clear", "note": "Not planned."})
    r = client.post(f"/api/ideas/{later}/panel-decision", headers=SUNITA,
                    json={"outcome": "valid", "reason": "Good", "ratings": ALL4})
    assert r.status_code == 409 and "earlier submission" in r.text
    assert client.post(f"/api/ideas/{later}/panel-decision", headers=SUNITA,
                       json={"outcome": "duplicate", "reason": "Referred to the earlier submission."}).status_code == 201
    # marking the earlier one as a duplicate of the later one keeps the earlier one's place
    third = submit(client, who=VIKRAM)
    r = client.post(f"/api/ideas/{first}/eligibility", headers=SUNITA,
                    json={"check": "duplicate", "status": "duplicate_of", "other_idea_id": third, "note": "Same idea."})
    assert r.json()["eligibility"]["duplicate"]["status"] == "earliest"
    assert detail(client, third, VIKRAM)["idea"]["eligibility"]["duplicate"]["status"] == "later_duplicate"
    # an item already in the backlog does not qualify
    client.post(f"/api/ideas/{third}/eligibility", headers=SUNITA,
                json={"check": "backlog", "status": "in_backlog", "reference": "PMO-142", "note": "Planned for Q1."})
    d = detail(client, third, VIKRAM)["innovation"]["programme"]["eligibility"]
    assert d["backlog"]["status"] == "in_backlog" and d["backlog"]["reference"] == "PMO-142"


# ------------------------------------------------------------------ panel decisions and scoring

def test_panel_authority_conflicts_threshold_and_incomplete_ratings(client):
    league(client)
    iid = submit(client, contributor_ids=["u-kavya"])  # a panel member on the team
    assert client.post(f"/api/ideas/{iid}/panel-decision", headers=SNEHA,
                       json={"outcome": "valid", "reason": "ok ok", "ratings": ALL4}).status_code == 403
    r = client.post(f"/api/ideas/{iid}/panel-decision", headers=KAVYA,
                    json={"outcome": "valid", "reason": "ok ok", "ratings": ALL4})
    assert r.status_code == 403 and "conflict" in r.text
    checks_clear(client, iid)
    r = client.post(f"/api/ideas/{iid}/panel-decision", headers=SUNITA,
                    json={"outcome": "valid", "reason": "ok ok", "ratings": {**ALL4, "clarity": None}})
    assert r.status_code == 409 and "clarity" in r.text  # unknown is missing, not a low rating
    low = {k: 2 for k in ALL4}  # 40/100
    r = client.post(f"/api/ideas/{iid}/panel-decision", headers=SUNITA,
                    json={"outcome": "valid", "reason": "ok ok", "ratings": low})
    assert r.status_code == 409 and "below the validity threshold 60" in r.text
    # below the threshold is not an automatic rejection: the panel records its own outcome
    r = client.post(f"/api/ideas/{iid}/panel-decision", headers=SUNITA,
                    json={"outcome": "needs_revision", "reason": "Say which squads and how long it takes today.",
                          "ratings": low})
    assert r.status_code == 201 and r.json()["panel_score"] == 40.0
    d = detail(client, iid)
    assert d["idea"]["status"] == "Needs Revision" and d["idea"]["programme_status"] == "needs_revision"
    r = client.post(f"/api/ideas/{iid}/panel-decision", headers=SUNITA,
                    json={"outcome": "valid", "reason": "Clear problem, workable fix.", "ratings": ALL4})
    assert r.status_code == 201
    dec = r.json()
    assert dec["panel_score"] == 72.0 and dec["threshold"] == 60 and dec["programme_version"] == 1
    assert dec["revision"] == d["idea"]["revision"] and dec["actor_id"] == "u-sunita"


def test_ai_score_never_creates_a_reward_or_validity(client):
    league(client)
    iid = submit(client, maturity_stage=4, details={"what_works": "Builds the deck", "demo_link": "https://example.invalid/d"})
    d = detail(client, iid)
    assert d["evaluation"]["status"] == "done"
    p = d["innovation"]["programme"]
    assert p["rewards_awarded"] == [] and p["valid"] is False and p["decisions"] == []
    assert p["status"] == "submitted"


def test_score_and_rubric_helpers():
    from app.programme import ADTECH_TEMPLATE, add_working_days, panel_score
    from app.models import InnovationProgramme
    p = InnovationProgramme(key="x", name="x", config=ADTECH_TEMPLATE)
    assert panel_score(p, {k: 5 for k in ALL4}) == (100.0, [])
    assert panel_score(p, ALL4) == (72.0, [])
    assert panel_score(p, {"impact": 3}) == (None, ["business_value", "feasibility", "reusability", "clarity"])
    # Fri 2026-12-04 + 7 working days, skipping a holiday on Tue 2026-12-08 -> Wed 2026-12-16
    assert add_working_days(date(2026, 12, 4), 7, {"2026-12-08"}) == date(2026, 12, 16)


def test_programme_rubric_versions_resolve_alongside_company_rubrics(client):
    league(client)
    from app.db import engine
    from app.rubric import find_version
    from app.tenancy import bind_tenant
    with Session(engine) as s:
        bind_tenant(s, "t-corvanta")
        assert find_version(s, "rubric-v1")["version"] == "rubric-v1"
        v = find_version(s, "prog-innovation-league-v1")
        assert [c["key"] for c in v["criteria"]][0] == "impact" and sum(c["weight"] for c in v["criteria"]) == 100
        assert find_version(s, "prog-nope-v1") is None


def test_sla_is_shown_and_unconfirmed(client):
    league(client)
    iid = submit(client)
    sla = detail(client, iid)["innovation"]["programme"]["sla"]
    assert sla["working_days"] == 7 and sla["confirmed"] is False and sla["due_on"] and sla["decided_on"] is None
    q = client.get("/api/programme/queue", headers=SUNITA).json()
    assert [i["id"] for i in q["items"]] == [iid] and q["items"][0]["sla"]["due_on"] == sla["due_on"]
    assert client.get("/api/programme/queue", headers=SNEHA).status_code == 403


# ------------------------------------------------------------------ rewards

def _valid(c, iid):
    checks_clear(c, iid)
    r = c.post(f"/api/ideas/{iid}/panel-decision", headers=SUNITA,
               json={"outcome": "valid", "reason": "Specific problem, workable fix, believable impact.", "ratings": ALL4})
    assert r.status_code == 201, r.text


def test_voucher_split_equally_and_panel_members_sit_out(client):
    league(client)
    iid = submit(client, contributor_ids=["u-sneha", "u-kavya"])
    assert client.post(f"/api/ideas/{iid}/rewards", headers=SUNITA,
                       json={"milestone": "valid_idea", "reason": "Too early"}).status_code == 409  # not valid yet
    _valid(client, iid)
    r = client.post(f"/api/ideas/{iid}/rewards", headers=SUNITA, json={"milestone": "valid_idea", "reason": "Valid idea."})
    assert r.status_code == 201, r.text
    rw = r.json()
    assert rw["amount_inr"] == 1000 and rw["reward_label"] == "₹1,000 gift voucher" and rw["programme_version"] == 1
    a = {x["user_id"]: x for x in rw["allocations"]}
    assert a["u-kavya"]["status"] == "excluded" and "Panel members" in a["u-kavya"]["excluded_reason"]
    assert a[RAHUL_ID]["share"] == pytest.approx(1 / 3, abs=1e-3) and a["u-sneha"]["status"] == "allocated"
    assert a[RAHUL_ID]["amount_inr"] == pytest.approx(333.33, abs=0.01)
    assert client.post(f"/api/ideas/{iid}/rewards", headers=SUNITA,
                       json={"milestone": "valid_idea", "reason": "Again"}).status_code == 409


def test_two_vouchers_per_person_per_month(client):
    league(client)
    ids = [submit(client) for _ in range(3)]
    for iid in ids:
        _valid(client, iid)
    got = [client.post(f"/api/ideas/{iid}/rewards", headers=SUNITA,
                       json={"milestone": "valid_idea", "reason": "Valid."}).json()["allocations"][0] for iid in ids]
    assert [g["status"] for g in got] == ["allocated", "allocated", "excluded"]
    assert "Monthly limit" in got[2]["excluded_reason"]


def test_higher_stage_rewards_stack_without_invented_amounts(client):
    league(client)
    iid = submit(client, maturity_stage=4, details={"what_works": "Builds the deck", "demo_link": "https://example.invalid/d"})
    _valid(client, iid)
    client.post(f"/api/ideas/{iid}/rewards", headers=SUNITA, json={"milestone": "valid_idea", "reason": "Valid."})
    r = client.post(f"/api/ideas/{iid}/rewards", headers=SUNITA, json={"milestone": "successful_poc", "reason": "POC"})
    assert r.status_code == 409 and "POC / prototype validated" in r.text
    assert client.post(f"/api/ideas/{iid}/panel-decision", headers=SUNITA,
                       json={"outcome": "poc_validated", "reason": "Demo seen; works for two squads."}).status_code == 201
    r = client.post(f"/api/ideas/{iid}/rewards", headers=SUNITA, json={"milestone": "successful_poc", "reason": "Demo works."})
    assert r.status_code == 201
    assert r.json()["amount_inr"] is None and r.json()["allocations"][0]["amount_inr"] is None
    awarded = detail(client, iid)["innovation"]["programme"]["rewards_awarded"]
    assert [x["milestone"] for x in awarded] == ["valid_idea", "successful_poc"]
    # fulfilment reference recorded by a panel member
    r = client.post(f"/api/rewards/{awarded[0]['id']}/fulfil", headers=KAVYA, json={"reference": "VOUCHER-2026-001"})
    assert r.status_code == 200 and r.json()["status"] == "fulfilled"


def test_team_management_keeps_history(client):
    league(client)
    iid = submit(client)
    r = client.post(f"/api/ideas/{iid}/contributors", headers=EMP, json={"user_id": "u-sneha", "contribution": "Testing"})
    assert r.status_code == 201
    assert client.post(f"/api/ideas/{iid}/contributors", headers=SNEHA, json={"user_id": "u-vikram"}).status_code == 403
    assert client.delete(f"/api/ideas/{iid}/contributors/{r.json()['id']}", headers=EMP).status_code == 200
    team = detail(client, iid)["innovation"]["contributors"]
    assert [c["user_id"] for c in team] == [RAHUL_ID]
    from app.db import engine
    from app.models import InnovationContributor
    from app.tenancy import bind_tenant
    with Session(engine) as s:
        bind_tenant(s, "t-corvanta")
        rows = s.exec(select(InnovationContributor).where(InnovationContributor.idea_id == iid)).all()
        assert len(rows) == 2 and rows[1].removed_at is not None
