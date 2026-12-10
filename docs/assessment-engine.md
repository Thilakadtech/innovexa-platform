# AI assessment engine v2 (prompt-v5, rules-v4)

AI recommends. Evidence supports. People validate. Authorised humans decide.

## What one assessment run uses
`backend/app/evaluation/context.py` builds a frozen, per-run context from ids stored on the `evaluation` row:
tenant, idea, **revision** (the `idearevision` snapshot, never the live idea), company profile version (pinned when
the run is requested), rubric version, prompt version. Sources, each with an id the model may cite:

| Kind | Id | Meaning |
|---|---|---|
| Idea evidence | `IDEA-012.description`, `IDEA-012.att-…` | The selected revision's fields and the documents attached up to that revision (employee-supplied, unverified) |
| Company context | `PROFILE-v3.company`, `PROFILE-v3.priority-01` | What the company is and wants. Not proof that a problem exists |
| Company evidence | `EVIDENCE.att-…` | Company documents an admin classified as evidence (`PATCH /api/files/{id}/evidence`), with verified/unverified status |
| Validation evidence | `VALIDATION.7` | Checks recorded by authorised people (`POST /api/ideas/{id}/validation`; not the contributor). Recording one automatically starts a new assessment with the default provider |

Related or duplicate ideas are never included. Missing inputs are listed, never substituted.

## Report sections
`idea_understanding`, `strategic_alignment` (strong / moderate / weak / none / insufficient_context, per-priority
direct / indirect / weak), `problem_validation` (evidence labelled employee claim / AI inference / supporting /
company-verified / contradictory, missing evidence, advisory validators, next steps). The problem-validation
**status is set by the backend from human records only** (default "Not validated by company").

## Evidence confidence (user decision, 10 Dec)

Each criterion's low / medium / high is computed by `validate.set_evidence_confidence` from the sources its
rating cites, never the model's own opinion: **high** = verified company evidence or a validation record (for
alignment: a priority the idea directly supports); **medium** = an attached document, company evidence awaiting
verification or the company profile; **low** = only the employee's description, or nothing cited. Unknown
ratings are low. It describes the evidence, not the rating.

## Validation (`validate.py`)
Rejected (one retry, then labelled offline fallback): missing/duplicate/unknown criteria, ratings outside 1-5,
malformed JSON, missing sections, any other idea id. Repaired and recorded: unresolvable references, raw ids in
prose, unknown priorities, alignment class not supported by the links, self-declared "company-verified" claims,
figures found in no source. The weighted score is computed by the backend: sum(rating x weight) / 5, only when
every criterion is rated.

## Repeatability and audit
Temperature 0 and a fixed seed where accepted; JSON schema output where supported (OpenAI-compatible servers
such as Groq fall back step by step and the mode used is recorded). Each run stores `input_manifest`,
`input_hash`, `generation_settings`, `validation_status`, `validation_issues`, `fallback`, `alignment_class`,
`problem_status`, `missing_criteria`. `GET /api/ideas/{id}/evaluations/compare?a=&b=` explains differences.
Migration `0010_assessment_engine` is additive only.
