# Core loop: submit, evaluate, review, decide (PRD v2.0)

See `prd-v2.md` for roles, people, policy and the demo script.

## Flow
1. Anyone submits. Only the description is required; title is derived, department defaults to the
   contributor's. Optional: idea type, extra detail, business case (growth ideas), "sensitive" flag.
2. AI assessment runs in the background on that revision, judged against the company profile.
3. Triage reviewer confirms routing inputs (departments, investment, risk, sensitivity) and starts review.
4. Each participating department (and a specialist if required) gives an independent recommendation.
5. Decision Pending: the eligible approver under the active policy decides (Approved, Rejected, Parked,
   Needs Revision), with a reason. Self-approval is blocked. The decision stores policy version and route.
6. Needs Revision: the contributor revises; earlier reviews become stale and must be re-confirmed.
7. Approved: an approver assigns an owner; delivery tracks In Implementation, Implemented and an
   independent Impact Verified, then Closed.

## Statuses
Submitted, Under Review, Needs Revision, Decision Pending, Approved, Rejected, Parked, Withdrawn,
In Implementation, Implemented, Impact Verified, Closed. Allowed moves are in `backend/app/workflow.py`.

## Idea types (extension to PRD v2.0)
Internal improvement, New product or service, New revenue or market, Improve our product, Improve a
client's product. The contributor may pick one; otherwise the AI suggests one. The rubric stays the same
six criteria, read through the type: growth ideas are judged on revenue, market and client value, and get
an AI-drafted business case (target customer, market opportunity, revenue potential, client impact,
company fit, assumptions to test, cheap validation steps). No market data or revenue is ever invented:
without pricing or demand evidence, cost effectiveness is Unknown and the AI asks for it.

## AI assessment (rubric v1, prompt v3)
Six criteria rated 1-5 or Unknown: Impact 25, Strategic alignment 20, Feasibility 20, Cost effectiveness 15,
Effort 10, Risk 10. Score = sum(weight x rating / 5), computed by the backend, only when nothing is Unknown
("Incomplete assessment" otherwise). Every rationale cites its sources: idea fields (`IDEA-009.description`),
the company profile (`PROFILE-v1.company`) or a priority (`PROFILE-v1.priority-07`).

## Company profile
Admin-editable under Admin settings, versioned, readable by everyone under "About the company".
It goes into the system prompt of every provider (trusted configuration; the submission stays untrusted)
and into the offline rubric (domains, own products, priorities and constraints). The seeded profile is a
fictional 2,000-person IT services company with two own SaaS products.
