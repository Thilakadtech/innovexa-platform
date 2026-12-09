# PRD v2.0 build notes

## People (all fictional) and roles
| Person | Department | Roles |
|---|---|---|
| Priya Nair, Rahul Mehta, Arjun Rao, Sneha Kulkarni, Vikram Shah, Meera Iyer | QA, Dev, DevOps, DBA, PMO, Admin | Employee |
| Karan Malhotra (product manager), Isha Banerjee (account manager) | Product, Sales | Employee (growth ideas 009-011) |
| Anita Desai | PMO | Reviewer, triage (sees new sensitive ideas) |
| Kavya Menon | Finance | Reviewer + financial specialist |
| Farhan Sheikh | Security | Reviewer + security/privacy specialist |
| Ravi Kumar | Dev | Reviewer + implementation owner |
| Lakshmi Rao | DBA | Reviewer + department head + owner |
| Leela Pillai | Admin | Reviewer |
| Nisha Verma / Deepak Joshi | PMO / Admin | Department heads |
| Sunita Rao | Leadership | Leadership approver |
| Anika Rao, Neha Joshi | DevOps, PMO | Implementation owners |
| Omar Siddiqui | IT Admin | Platform admin (policy, company profile, AI settings) |

Identity is a seeded user picked on the start page (`X-User-Id` header); every role and record check is server-side.

## Approval policy v1 (versioned, admin-editable)
- Any policy input unconfirmed: On hold.
- High risk or security/privacy-sensitive: specialist review + leadership.
- Several departments or company-wide: all department reviews + leadership.
- Investment above the threshold (INR 50,000 default): leadership.
- Otherwise: that department's head (or leadership).

## Demo script (SEED_MODE=demo)
- C1/C3 Submit as Rahul with only a description; see the AI coach and accept suggestions as a revision.
- Growth: open IDEA-009 (new product), 010 (client's product), 011 (our product): idea type badge, business case,
  `PROFILE-v1` references. Explore ideas filters "All business-growth ideas".
- Company context: Omar edits the company profile (Admin settings); re-run an assessment and see profile v2.
- C2 Overlaps (Anita): IDEA-001/002/003 are linked, each keeps its credit. Merging creates a new idea that gets its
  own revision, history and AI assessment.
- C4/C5 IDEA-005 full journey: Anita routes it, departments review, Sunita or Nisha decides, an owner delivers,
  actuals are recorded and independently verified.
- T06 IDEA-006 is Under Review: Deepak (Admin head) can decide it after the Admin review.
- T07 IDEA-007 is sensitive and high risk: needs Farhan's review and leadership; hidden from others (T08).
- T09 Omar changes the threshold: pending ideas re-route, past decisions keep their policy version.

## Assumptions taken (marked GUESS in code; confirm or change)
- IDEA-007 is treated as sensitive. Anita is the triage reviewer for sensitive ideas.
- A security specialist review is auto-added when an idea is high risk or sensitive.
- Idea types and the business case are an extension to PRD v2.0 (user request); the rubric and weights are unchanged.
- Growth ideas are not routed differently by the policy; the AI suggests Product, Sales and Finance reviews and
  the triage reviewer decides.
- The company profile replaces the earlier fixed strategic priorities (same ids, priority-01..07).
