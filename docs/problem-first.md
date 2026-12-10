# Problem-first flow (migration 0013, prompt-v8)

Everything starts from a Problem Statement. Ideas are linked to one or more problems, and the rest of the flow is
unchanged (AI assessment, duplicates, manager approval, Leadership above the budget, initiative and impact).

## Flow
1. Anyone with an idea role files a problem: what hurts, who is affected, how often, what it costs today, and
   **evidence** (required text, optional files). They can submit their own idea in the same filing.
2. Colleagues say "me too". A reviewer, specialist, department head, leadership or the filer's reporting manager
   records validation (never the filer, never the AI). Linked ideas still before a decision are re-assessed.
3. Employees propose ideas from a problem page, or pick problems at the top of "Share an idea". With
   `PROBLEM_FIRST` on (default) a new idea needs at least one problem.
4. The AI checks each problem (clarity, severity, evidence strength, value to the company of solving it). It is
   advisory and runs with the company's default model (offline rules first, then the live model in the background).
5. The idea assessment receives the linked problems as sources (`PROBLEM.<id>`, `PROBLEM.<id>.evidence`,
   `PROBLEM.<id>.att-...`) plus the problem's validation records. Problem evidence raises confidence only once the
   problem is validated; the idea's problem-validation status is inherited from linked problems when the idea has
   no records of its own. The Value to the company section starts from the problem it solves.

## Visibility (admin: Settings > Company profile > Who sees problem statements)
- Whole company (default, small companies).
- Each department (large companies): own department, own or supported problems, leadership, and the manager
  handling a linked idea.

## Existing ideas
Ideas from before this change have no linked problem. Their page says so, the AI keeps judging the problem from the
idea's own words, and the contributor, their manager, a reviewer, department head or leadership can link problems.

## API
`GET/POST /api/problems`, `GET /api/problems/{id}`, `POST /api/problems/{id}/support|validation|status`,
`GET/PUT /api/problems/settings`, `POST /api/ideas/{id}/problems`, `DELETE /api/ideas/{id}/problems/{pid}`,
`POST /api/ideas` takes `problem_ids`. Files: `POST /api/files` with `purpose: "problem"`.
