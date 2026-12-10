"""Fictional delivery data built on the organizer sample ideas (demo seed only).

Every name, date, cost, measurement and evidence id here is invented (labelled simulated
in the UI). Dates are relative to today so the dashboard always looks current.
"""
from datetime import date, datetime, timedelta, timezone

from sqlmodel import Session

from .models import (
    Direction, Health, ImpactMetric, Initiative, InitiativeOutcome, Measurement, MetricKind, Milestone,
    MilestoneStatus as S, StatusUpdate, Verification,
)


def seed(session: Session, today: date | None = None) -> None:
    from .router import today as tracking_today
    t = today or tracking_today()
    d = lambda days: t + timedelta(days=days)  # noqa: E731
    now = datetime.now(timezone.utc)

    def initiative(milestones, updates, metrics, stage="in_implementation", outcomes=(), **kw):
        i = Initiative(stage=stage, started_at=now - timedelta(days=40), assigned_by="Sunita Rao", **kw)
        i.milestones = [Milestone(title=a, owner=b, due_date=d(c), status=st,
                                  completed_on=d(c) if st == S.done else None)
                        for a, b, c, st in milestones]
        i.updates = [StatusUpdate(on=d(c), author=a, health=h, note=n) for c, a, h, n in updates]
        i.health = i.updates[-1].health if i.updates else Health.not_started
        for n, (spec, points) in enumerate(metrics):
            m = ImpactMetric(**{"is_primary": n == 0, **spec})
            m.measurements = [Measurement(on=d(c), value=v, period=per, evidence_ref=ev, reported_by=kw["owner"],
                                          reported_by_id=kw["owner_id"], verification=ver,
                                          verified_by=vb, verified_at=now if vb else None)
                              for c, v, per, ev, ver, vb in points]
            i.metrics.append(m)
        i.outcomes = [InitiativeOutcome(**o, reported_by=kw["owner"], reported_by_id=kw["owner_id"],
                                        verified_at=now if o.get("verified_by") else None) for o in outcomes]
        session.add(i)

    V, U = Verification.verified, Verification.unverified
    initiative(
        title="Unified staging environment coordination",
        summary="Linked IDEA-001/002/003: booking bot, Teams calendar view, CI/CD deploy lock and nightly idle "
                "teardown as one initiative. Each original idea and contributor is kept.",
        source_idea_ids="IDEA-001,IDEA-002,IDEA-003",
        business_objective="Stop QA and Dev squads blocking each other on shared staging, and cut idle staging cost.",
        expected_outcome="No blocked testing time and no deployment collisions; staging cost down by a quarter.",
        owner="Anika Rao", owner_id="u-anika", contributors="Priya Nair, Rahul Mehta, Arjun Rao",
        resource_note="2 DevOps engineers at 50% for 8 weeks (fictional)", sponsor="Sunita Rao (COO)",
        start_date=d(-70), target_date=d(50),
        cost_per_hour=1000, initial_cost=50000, annual_maintenance=10000,
        milestones=[
            ("Lock manager API and booking rules agreed", "Anika Rao", -56, S.done),
            ("Slack/Teams booking bot pilot with 1 squad", "Priya Nair", -28, S.done),
            ("CI/CD pipeline blocks deploys during active tests", "Anika Rao", 7, S.in_progress),
            ("Nightly idle container teardown", "Arjun Rao", 21, S.planned),
            ("Roll out to all 4 squads", "Anika Rao", 45, S.planned),
        ],
        updates=[
            (-56, "Anika Rao", Health.on_track, "Booking rules signed off by QA and Dev leads."),
            (-27, "Anika Rao", Health.on_track, "Pilot squad booked 31 slots; no overwrites reported."),
            (-6, "Anika Rao", Health.on_track, "Pipeline lock in code review; teardown scripts drafted."),
        ],
        metrics=[
            (dict(name="Blocked testing time", unit="hours/week", direction=Direction.decrease, baseline=5,
                  baseline_period="per week (pilot squad, 4-week average)", planned=0, target_period="per week",
                  contributor_estimate="Saves ~5 hours/week across 4 squads (IDEA-001, unverified)",
                  evidence_ref="E-001-A (fictional booking log)", drives_roi=True,
                  planned_source="Agreed with leadership", outcome_category="operational",
                  measurement_method="Weekly sum of 'blocked' status time per squad from the booking log",
                  evidence_required="Booking-log export for the week", verifier_id="u-ravi", verifier="Ravi Kumar"),
             [(-28, 3.5, "Week -4", "E-001-B", V, "Ravi Kumar"), (-3, 1.9, "Week 0", "E-001-C", U, None)]),
            (dict(name="Staging cloud cost", unit="INR/month", kind=MetricKind.financial,
                  direction=Direction.decrease, baseline=400000, baseline_period="per month (Sep 2026)",
                  planned=300000, target_period="per month",
                  contributor_estimate="-25% (IDEA-003, unverified)", evidence_ref="E-003-A (fictional bill)",
                  outcome_category="financial", measurement_method="Monthly cloud bill, staging cost centre only",
                  evidence_required="Cloud bill for the month", verifier_id="u-kavya", verifier="Kavya Menon"),
             [(-30, 392000, "Oct 2026", "E-003-B", V, "Kavya Menon"), (-3, 381000, "Nov 2026", "E-003-C", U, None)]),
            (dict(name="Deployment collisions", unit="per month", direction=Direction.decrease,
                  baseline=6, baseline_period="per month (Sep 2026)", planned=0, target_period="per month",
                  contributor_estimate="Eliminates collisions (IDEA-002)", evidence_ref="E-002-A",
                  outcome_category="technical", measurement_method="Count of deploys overwritten during an active test run"),
             [(-30, 4, "Oct 2026", "E-002-B", V, "Ravi Kumar"), (-3, 2, "Nov 2026", "E-002-C", U, None)]),
        ],
    )
    initiative(
        title="AI-assisted database migration reviewer",
        summary="IDEA-004: flag missing indexes, locking ALTERs and rollback risks in migration PRs.",
        source_idea_ids="IDEA-004",
        business_objective="Catch risky database migrations before they reach production.",
        expected_outcome="Faster, safer migration reviews; fewer migration hotfixes.",
        achievement_stage="working_poc",  # confirmed by the verified POC outcome below
        outcomes=[
            dict(category="technical", title="Working POC: reviewer flags locking ALTERs on 40 past PRs",
                 description="Replayed 40 historical migration PRs; 9 of 11 known risky ones flagged. No production "
                             "use yet, so no business impact is claimed.",
                 evidence_ref="E-004-POC (fictional test report)", achievement_stage="working_poc",
                 on=d(-20), status="verified", verified_by="Farhan Sheikh", verified_by_id="u-farhan",
                 verification_note="Re-ran the replay on 10 PRs myself; results match."),
            dict(category="learning", title="Lesson: rollback scripts are missing in a third of PRs",
                 description="Found while building the POC; feeds the PR template.", evidence_ref="",
                 on=d(-8)),
        ],
        owner="Ravi Kumar", owner_id="u-ravi", contributors="Sneha Kulkarni",
        resource_note="1 developer + 0.5 DBA for 6 weeks (fictional)", sponsor="Sunita Rao (COO)",
        start_date=d(-45), target_date=d(30),
        cost_per_hour=1200, initial_cost=80000, annual_maintenance=15000,
        milestones=[
            ("Rule set for risky migration patterns", "Sneha Kulkarni", -30, S.done),
            ("PR bot posts findings on migration PRs", "Ravi Kumar", -5, S.in_progress),
            ("Pilot on 2 repositories", "Ravi Kumar", 14, S.planned),
            ("Measure review turnaround for one month", "Ravi Kumar", 30, S.planned),
        ],
        updates=[
            (-30, "Ravi Kumar", Health.on_track, "18 risk rules written and tested on past incidents."),
            (-2, "Ravi Kumar", Health.at_risk, "PR bot slipped: repo permissions still pending from IT."),
        ],
        metrics=[
            (dict(name="Migration PR review turnaround", unit="hours", direction=Direction.decrease,
                  baseline=20, baseline_period="median per PR (Q3 2026)", planned=12, target_period="median per PR",
                  contributor_estimate="-40% (IDEA-004, unverified)", evidence_ref="E-004-A",
                  outcome_category="operational", measurement_method="Median hours from PR opened to DBA approval (Git host)"),
             [(-10, 18, "Nov 2026", "E-004-B", U, None)]),
            (dict(name="Production hotfixes from migrations", unit="per quarter",
                  direction=Direction.decrease, baseline=None,
                  baseline_unavailable_reason="Hotfixes were not tagged by cause before Q4 2026",
                  planned=2, target_period="per quarter", contributor_estimate="Fewer hotfixes (IDEA-004)",
                  outcome_category="technical"),
             []),
        ],
    )
    initiative(
        title="Automated PII masking for lower environments",
        summary="IDEA-007: mask emails, phones and PAN/Aadhaar when production snapshots are cloned to QA.",
        source_idea_ids="IDEA-007", stage="implemented",
        business_objective="Keep customer PII out of QA environments to meet the data-protection audit.",
        expected_outcome="Every QA clone fully masked; faster QA data refresh.",
        owner="Lakshmi Rao", owner_id="u-lakshmi", contributors="Sneha Kulkarni, Farhan Sheikh",
        resource_note="1 DBA for 10 weeks; security review by Farhan Sheikh (fictional)",
        sponsor="Sunita Rao (COO)", start_date=d(-90), target_date=d(-5),
        completion_note="All five PII field types masked on every clone; manual scrub scripts retired.",
        milestones=[
            ("Inventory of PII columns", "Lakshmi Rao", -75, S.done),
            ("Masking pipeline on snapshot clone", "Lakshmi Rao", -40, S.done),
            ("Audit dry run with compliance", "Farhan Sheikh", -12, S.done),
            ("Retire manual scrub scripts", "Lakshmi Rao", -5, S.done),
        ],
        updates=[
            (-40, "Lakshmi Rao", Health.on_track, "Pipeline masks 4 of 5 PII field types."),
            (-5, "Lakshmi Rao", Health.completed, "Audit dry run passed; scrub scripts retired."),
        ],
        metrics=[
            (dict(name="QA clones fully masked", unit="%", direction=Direction.increase,
                  baseline=0, baseline_period="Sep 2026", planned=100, target_period="per month",
                  contributor_estimate="100% compliance (IDEA-007, unverified)", evidence_ref="E-007-A",
                  outcome_category="technical", measurement_method="Masking report: masked PII columns / all PII columns per clone"),
             [(-4, 100, "Nov 2026", "E-007-B (fictional masking report)", U, None)]),
            (dict(name="QA data refresh time", unit="hours", direction=Direction.decrease,
                  baseline=48, baseline_period="per refresh (Sep 2026)", planned=8, target_period="per refresh",
                  contributor_estimate="Faster refresh (IDEA-007, no number)", evidence_ref="E-007-C",
                  outcome_category="operational", measurement_method="Job log duration of the refresh pipeline"),
             [(-4, 9, "Nov 2026", "E-007-D (fictional job log)", U, None)]),
        ],
    )
    session.commit()
