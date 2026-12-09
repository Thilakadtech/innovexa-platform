# Innovation-to-Impact (P0)

> **Direction change (product owner, 10 Dec 2026): value first, not a league.** The Innovation League rulebook is
> inspiration only. Innovexa keeps its original core (submit, AI assessment, reviewer and manager decision,
> delivery and impact), centred on **what value the idea brings to the company**. What stays from the rulebook:
> maturity stages 1-7, the fast track for work that is already built, team contributors and stage-aware AI.
>
> - Every AI assessment now has a `value_assessment` (prompt-v7): value types (revenue, cost, time, risk,
>   customer, quality, ...), who benefits, scale, realisation and the evidence that would prove it. The idea page
>   shows **Value to the company** in three separate columns: Expected (claims and AI reading, potential),
>   Measured (delivery results, unverified) and Verified (checked by an authorised person). Values are never summed.
> - The league layer (programmes, panel, panel decisions, rewards, vouchers) is **switched off by default**. Its
>   code and tables stay (no destructive migration); set `INNOVATION_PROGRAMMES=true` on the API to turn it back on.
>   When off, its API answers 404 and its screens and menu items are hidden.
>
> The rest of this document describes the P0 build as first delivered.

Innovexa now accepts an innovation at any maturity stage, and a company can run an **innovation programme**
(the first one is AdTech's Innovation League) with its own categories, rubric, validity threshold, fair-play
rules, rewards, review panel and decision SLA. The architecture is unchanged: same Next.js app, same FastAPI
modular monolith, same AI provider abstraction and offline fallback, one additive Alembic migration.

**AI recommends. Employees create. Panels decide.** The backend computes every score; the AI never decides
validity, never awards a reward and never verifies its own claims.

## Gap analysis (before this change)

| Requirement | Before | Now (P0) |
|---|---|---|
| Two submission pathways | One idea form | "What are you bringing?" (6 choices). Stages 1-3 = new idea journey, 4-6 = fast track. Same Idea record. |
| Maturity stages 1-7 | None | `Idea.maturity_stage` + `pathway`, kept in each revision snapshot. Stage 7 only through verification. |
| Stage-aware form | Fixed fields | Extra optional fields appear by stage (POC, demo/repo link, tests, adoption, measured results...). |
| Programme configuration | Company rubric + approval policy only | `InnovationProgramme` (versioned, tenant-scoped). Admin screen Settings > Innovation programme. |
| AdTech five-criterion rubric | Six-criterion rubric (company-editable) | Programme rubric `prog-<key>-v<n>`, pinned on each assessment. The company rubric is untouched. |
| 60-point validity threshold | n/a | Programme setting. AI score shown as advisory; "Valid" needs the panel's own complete ratings ≥ threshold. |
| Problem validation / evidence separation | Done by the assessment engine v2 | Unchanged; the prompt now also gets maturity-stage guidance. |
| Panel decisions | Manager / leadership approval states only | `PanelDecision` with 14 stage-specific outcomes, actor, time, reason, programme version, revision, ratings, AI run, eligibility snapshot, conflicts. |
| Duplicate / backlog eligibility | Overlap detection, merge | Recorded backlog check (new ideas only) and duplicate check (first in wins, by submission time). Nothing auto-merged. |
| Contributors | Submitter (merged ideas list names) | `InnovationContributor` (lead + named team, soft removal). |
| Rewards | None | `InnovationReward` + `RewardAllocation`: panel-approved milestones, stacking, equal team split, panel members excluded, monthly voucher limit, fulfilment reference. |
| Customer confidentiality | Sensitive-idea visibility | Confirmation checkbox, credential-pattern block, customer-name flag (Breg, Daikin) and a customer-approval gate before POC/pilot/rollout. |
| Decision SLA | n/a | Working-day due date (weekends + configured holidays), overdue flag in the panel queue. |

## Conflicts and how they were resolved

- **Six vs five criteria.** The six-criterion rubric stays the company default. Programme ideas are assessed with
  the programme's rubric (pinned per assessment). Other companies are unaffected.
- **Approval workflow vs panel.** Panel decisions are a programme layer. "Needs clarification/revision", "Parked" and
  "Rejected" also move the idea status (before approval). "Approved for POC/pilot/rollout" do **not** approve
  spending: the reporting-manager / leadership budget policy still applies. (Product decision to confirm.)
- **Lifecycle.** Maturity is separate from the idea status, so the existing lifecycle and delivery module keep working.
- **Rewards.** New capability; no existing behaviour changed.
- **SLA 7 vs 10 working days.** The rulebook says 7 on page 8 (How to submit) and shows "[10]" on page 4. AdTech's
  programme is configured with **7, marked "not confirmed"** until the product owner decides.

## Assumptions (to confirm)

- The monthly voucher limit is counted by the **month the idea was submitted**, per person (configurable).
- Team split: equal shares over all named members; an excluded member's share is **not** redistributed (configurable).
- The panel's own ratings decide the score used for validity; the AI's ratings are shown as suggestions.
- Each reward milestone needs a panel decision first: valid idea → "Valid"; successful POC → "POC validated";
  rolled out → "Implementation confirmed"; business impact → "New scope or billing confirmed"; annual award → "Valid".
- Higher-stage reward amounts are empty ("not yet disclosed") until an administrator enters them.

## APIs

- `GET /api/programmes`, `GET /api/programmes/{key}/versions`, `GET /api/programmes/templates/{name}` (admin)
- `POST /api/programmes`, `POST /api/programmes/from-template`, `PUT /api/programmes/{key}` (admin; each save = new version)
- `GET /api/programme/queue` (panel members; leadership/admin read)
- `POST /api/ideas/{id}/contributors`, `DELETE /api/ideas/{id}/contributors/{cid}` (submitter)
- `POST /api/ideas/{id}/eligibility` (panel: backlog | duplicate | customer)
- `POST /api/ideas/{id}/panel-decision` (panel, not on the team)
- `POST /api/ideas/{id}/rewards`, `POST /api/rewards/{rid}/fulfil` (panel)
- `POST /api/ideas` accepts `maturity_stage`, `categories`, `contributor_ids`, `programme_key`, `confidentiality_ack`,
  `touches_customer_systems` and the new detail fields. `GET /api/ideas/{id}` returns `innovation`.
- `GET /api/me` returns `is_panel`, `programmes_open`. `GET /api/rubric` also returns `programme_versions`.

## Database (migration 0011_innovation_programme)

Additive: seven nullable columns on `idea`; new tables `innovationprogramme`, `innovationcontributor`,
`paneldecision`, `innovationreward`, `rewardallocation` (all with `tenant_id`). Existing rows are not changed.
Rollback: `alembic downgrade 0010_assessment_engine` drops them (programme data is lost; back up first).

## Setting up AdTech's programme

Sign in as AdTech's administrator → Settings → Innovation programme → add panel members → "Start from: AdTech
Innovation League Rulebook". Then confirm the SLA and save. The template is only a starting point; once created
the programme is AdTech's own data.

## Not in P0 (next phases)

P1: POC/experiment records with mentors and milestones, pilot management, learning records, rollout linking,
showcase scheduling. P2: annual awards workflow, programme analytics and contribution dashboards, extended impact
reporting, SLA escalation notifications (the escalation list is stored but nothing is sent yet).
