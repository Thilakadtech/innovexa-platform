# Duplicate & overlap detection (hackathon must-have #2)

Finds similar or overlapping ideas before and after submission, explains how they
overlap, and lets a manager **merge** them into one idea or **link** them as related.

## How it works
1. **Embed** each idea's `title + description + expected_impact` (department left out on purpose,
   so the same idea from two teams still matches). Vectors are cached in `idea_embedding` and
   recomputed only when the text changes.
2. **Score** pairs by cosine similarity and label them `duplicate` / `overlapping` / `related`
   using per-provider thresholds (`config.py`).
3. **Cluster** the whole portfolio (connected components at the "overlapping" level). Demo: IDEA-001/002/003.
4. **Explain** a group with the LLM: common goal, overlapping aspects, what each idea uniquely adds,
   conflicts, and a recommendation (merge / link / keep separate). The AI recommends; a human decides.
5. **Merge** creates a new idea (status Submitted, so it goes through normal evaluation and review),
   pre-filled by an AI draft the manager edits. Source ideas are kept unchanged, marked
   `merged_into` the new one, and their submitters are credited as contributors.
   **Link** records a `related` relationship; ideas stay separate. Links can be removed, merges cannot.

## Providers (model-agnostic)
| Env var | Values | Default |
|---|---|---|
| `OVERLAP_EMBED_PROVIDER` | `gemini`, `openai` (any OpenAI-compatible URL), `offline` | gemini if `GEMINI_API_KEY` set, else offline TF-IDF |
| `LLM_PROVIDER` | `gemini`, `openai`, `anthropic`, `offline`, `auto` | auto (first key found) |
| `GEMINI_EMBED_MODEL` / `GEMINI_MODEL` | model ids | `gemini-embedding-001` / `gemini-3.8-flash` |
| `OPENAI_*`, `ANTHROPIC_*` | key, base URL, model | see `config.py` |
| `OVERLAP_DUPLICATE_THRESHOLD`, `OVERLAP_OVERLAP_THRESHOLD`, `OVERLAP_RELATED_THRESHOLD` | 0-1 | per provider |

Without any key everything still runs: TF-IDF with a small concept lexicon, and template-based
explanations and merge drafts (`explanation_source: "heuristic"`).

## API (mounted at `/api/overlap`)
- `POST /check` 4 fields (+ `exclude_id`) → similar ideas with reasons (used live in the submit form)
- `GET /ideas/{id}/similar`, `GET /clusters`
- `POST /explain` `{idea_ids}`, `POST /merge/preview` `{idea_ids}`, `POST /merge` `{idea_ids, title, department, description, expected_impact, merged_by}`
- `POST /links`, `DELETE /links/{id}`, `GET /ideas/{id}/links`, `GET /config`
- `GET /ui` standalone demo screen (the real UI is `frontend/app/overlap/page.tsx`)

Python: `from overlap import find_similar` for the submit flow.

## Run
```
cd backend
python -m overlap.demo                 # (standalone DB) prints similarity matrix + 001-003 walkthrough
uvicorn overlap.demo:app --reload      # standalone demo at http://localhost:8000/api/overlap/ui
pytest overlap/tests
```

## Guesses to confirm
- Gemini/OpenAI thresholds are typical values, not yet calibrated. With a key, run `python -m overlap.demo`
  and set the thresholds so 001-003 cluster and the rest do not.
- Merged ideas get no special status; sources keep theirs and show "merged into IDEA-0xx".
- Merges are permanent (audit trail); only links can be undone.
