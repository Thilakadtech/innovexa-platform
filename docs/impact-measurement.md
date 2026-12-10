# Initiatives & impact measurement (10 Dec 2026)

Targeted enhancement of the delivery module (`backend/delivery`, `frontend/app/delivery`). Nothing outside it changed
except one test expectation (unapproved targets now read "proposed" instead of "provisional").

## What an initiative now records
- **Business objective / expected outcome** on the initiative.
- **Measurement plan per metric** (several per initiative, one primary): outcome category (financial, operational,
  customer, employee, technical, learning), expected outcome, measurement method, evidence required, responsible
  verifier (must be authorised and not the owner), target value or range, target date.
- **Baseline situations**: A established (value + evidence), B measuring (baseline task + due date), C new metric
  (zero, with a reason), D unavailable (reason; improvement shown as not verifiable). A missing baseline is never zero.
  Implementation cannot start while a baseline is still being measured. A baseline is locked once a result has been
  verified against it.
- **Targets**: proposed (owner) -> provisional (reviewer accepts while data is missing) -> approved (committed).
  Approval needs an established, zero or unavailable baseline; editing target/method/direction/unit re-opens it.
- **Results**: owner reports value, unit, period, date, evidence and explanation. History is never overwritten.
- **Verification** (authorised, independent of owner and reporter): verify, reject, request more evidence (owner adds
  evidence, earlier references kept), return for correction. Every decision goes into `reviewevent` (append-only).
- **Outcomes** that are not metrics (working POC, feasibility, hypothesis tested, lessons learned): recorded with
  evidence, verified independently, never counted as money.
- **Achievement stages** (Validated idea, Working POC, Pilot completed, Implemented, Business impact verified): only
  confirmed when a reviewer verifies an outcome that claims the stage. Implemented needs the lifecycle stage
  implemented; Business impact verified needs a verified metric result. The idea lifecycle is unchanged.

## Calculations
- Attainment = (result - baseline) / (target - baseline) (higher is better) or the mirror (lower is better), only
  with an established baseline and a positive planned improvement, so a zero baseline is safe and nothing divides by
  zero. "Hit a value or range" metrics show met / not met, no percentage. Each metric shows its calculation basis.
- `avg_verified_attainment_pct` (kept for API compatibility) is now the primary metric's verified attainment, not an
  average of unlike metrics. No company-wide percentage is computed.
- Company summary (`dashboard.impact_summary`): verified results per category, summed only for the same metric,
  unit and period; results without a usable baseline are listed, never summed; hours are never converted to money.

## API (all under /api/delivery)
New: `PATCH /metrics/{id}`, `POST /metrics/{id}/baseline`, `POST /measurements/{id}/evidence`,
`POST /initiatives/{id}/outcomes`, `POST /outcomes/{id}/verify`, `POST /outcomes/{id}/evidence`,
`GET /initiatives/{id}/measurement-suggestions`. Extended (backwards compatible): `POST .../metrics` (new plan
fields), `POST /measurements/{id}/verify` (`decision`, legacy `accept` still works), `POST /metrics/{id}/approve-target`
(optional `decision: approve|provisional`, `note`), `GET /dashboard` (`impact_summary`).

## AI suggestions
Suggestions reuse the idea's existing AI assessment (value types, evidence needed) plus built-in templates. No new AI
call and no change to the assessment engine. They are labelled as suggestions and nothing is saved.

## Migration
`0012_impact_measurement` (additive). On PostgreSQL it adds enum values `direction.target`,
`verification.rejected`, `verification.needs_evidence`. Existing metrics: financial kind -> financial category,
first metric per initiative becomes primary; baseline/target statuses are derived at read time.

## Known limits / follow-ups (not done, out of scope)
- Live data already on Render keeps its old rows: no business objectives or outcomes until owners add them (the
  enriched demo seed only applies to a freshly seeded database).
- Evidence is a reference (text). Attaching files to measurements would reuse the attachments store; not built.
- Pilot completed / Implemented stage claims are recorded as outcomes; there is no separate pilot entity.
