# Delivery tracking & impact dashboard (hackathon requirement 5)

Tracks approved ideas into execution: owners, milestones, status updates and
planned vs realised impact, with a dashboard.

## Where the code is
- `backend/delivery/` – FastAPI router + SQLModel tables (initiative, milestone, statusupdate, impactmetric, measurement)
- `backend/tests/test_delivery.py` – run `pytest -q` from `backend/`
- `frontend/app/delivery/` – dashboard (`/delivery`) and initiative page (`/delivery/[id]`), shadcn/ui
- `frontend/components/delivery/`, `frontend/lib/delivery.ts`

## Wiring (core app)
    import delivery
    delivery.create_tables(engine)
    app.include_router(delivery.router, prefix="/api/delivery")
    app.dependency_overrides[delivery.get_session] = get_session
    delivery.seed(session)   # demo mode only
Reads the core `idea` table: only ideas with status "Approved" can start an initiative.
shadcn components used: badge button card checkbox dialog input label progress select table textarea.

## Concepts
- Initiative: one or more approved ideas (merged ideas share one), owner, sponsor, dates, ROI assumptions.
- Milestone: owner, due date, planned / in_progress / done. Overdue = not done and past due.
- Status update: author, health, note. Posting one sets the reported health. A rule-based
  system hint from milestone dates shows beside it and never overrides it.
- Impact metric: baseline, planned target (with its source), direction, dated measurements.
  Realised % = (latest − baseline) / (planned − baseline).
- ROI from an hours-saved/week metric, using the context doc formula; planned vs current run-rate.

## Guesses to confirm
- All seed names, dates, costs and measurements are invented (dates relative to today).
- Demo approves 001–005 and 007; 005 is left without an initiative to demo kickoff.
- Health values: not_started, on_track, at_risk, blocked, completed.
- IDEA-004 target hours and hotfix numbers are invented.
