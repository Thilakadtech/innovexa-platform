"""Core overlap logic: similarity search, clustering, explanations, merge and link.

`find_similar` is the function the submission flow calls before or after an idea
is saved. Everything else backs the /api/overlap routes."""
from __future__ import annotations

import itertools
import json
import logging
import math
from dataclasses import replace
from typing import Optional

from sqlalchemy import text

from sqlmodel import Session

from . import dimensions, store
from .config import Settings, get_settings
from .providers import ProviderError, get_embedder, llm_json
from .textutil import TfidfEmbedder, facets_of, key_terms, sparse_cos

log = logging.getLogger("overlap")

QUERY_ID = "__query__"


class OverlapError(ValueError):
    pass


def settings_for(session: Session) -> Settings:
    """Env settings, overridden by the manager's AI choice in the app's `appsetting`
    table (keys llm_provider, llm_model) when present."""
    s = get_settings()
    t = store._tenant(session)  # outside the try: a missing tenant must fail, not fall back
    try:
        where = " AND tenant_id = :tenant" if t else ""
        rows = dict(session.exec(text(
            "SELECT key, value FROM appsetting WHERE key IN ('llm_provider', 'llm_model')" + where
        ).bindparams(**({"tenant": t} if t else {}))).all())
    except Exception:  # table missing (stand-alone demo) or unreadable
        session.rollback()
        return s
    provider = (rows.get("llm_provider") or "").strip().lower()
    model = (rows.get("llm_model") or "").strip()
    if provider:
        s = replace(s, llm_provider=provider)
    if model:
        field_name = {"gemini": "gemini_model", "openai": "openai_model",
                      "anthropic": "anthropic_model"}.get(s.resolved_llm_provider())
        if field_name:
            s = replace(s, **{field_name: model})
    return s


# ---------------------------------------------------------------- similarity
def _cos(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


# How much of the final score comes from the whole-text embedding; the rest comes from the
# problem / solution / users / outcome comparison (dimensions.py).
SEMANTIC_WEIGHT = 0.5
# Raw cosine of two UNRELATED ideas for each embedding model, used when the portfolio is too small
# to measure it. Modern embedding models put almost every pair of business texts at 0.6-0.8.
# GUESS: typical for gemini-embedding-001 / text-embedding-3-small; the median of the portfolio
# replaces it as soon as there are 5 or more ideas.
EMBED_FLOOR = {"gemini": 0.70, "openai": 0.35}
MIN_FOR_BASELINE = 5


class SimilarityIndex:
    """Similarity for a set of ideas (plus an optional unsaved query idea).

    score = SEMANTIC_WEIGHT x semantic + (1 - SEMANTIC_WEIGHT) x dimensions, where
    - semantic is the embedding cosine re-scaled so that a typical unrelated pair in this
      portfolio scores 0 (raw cosines from embedding models are never near 0 for business text,
      which is how a personal planner once scored 80% against a regression-testing idea);
    - dimensions compares problem, solution, people affected and outcome on specific words.
    A pair with a clearly different problem AND solution (or different people) is capped below
    'overlapping', whatever the embedding says."""

    def __init__(self, session: Session, ideas: list[store.IdeaRow], s: Settings,
                 query_text: Optional[str] = None, query_view: Optional[dict] = None):
        self.s = s
        self._pairs: dict[tuple[str, str], dict] = {}
        texts = {i.id: i.text() for i in ideas}
        views = {i.id: dimensions.views(i.title, i.description, i.expected_impact, i.details) for i in ideas}
        if query_text is not None:
            texts[QUERY_ID] = query_text
            views[QUERY_ID] = query_view or dimensions.views("", query_text, "")
        self.dims = dimensions.DimensionScorer(views)
        embedder = get_embedder(s)
        if embedder is None:  # local TF-IDF
            self.provider = "local:tfidf"
            tf = TfidfEmbedder(list(texts.values()))
            self.vec = {k: tf.embed(t) for k, t in texts.items()}
            self.sim_fn = sparse_cos
            self.baseline = 0.0
            return
        self.provider = f"{embedder.name}:{embedder.model}"
        self.sim_fn = _cos
        cache = store.cached_vectors(session, self.provider)
        self.vec, todo = {}, []
        for k, t in texts.items():
            h = store.text_hash(t)
            if k != QUERY_ID and k in cache and cache[k][0] == h:
                self.vec[k] = cache[k][1]
            else:
                todo.append((k, t, h))
        if todo:
            vecs = embedder.embed_many([t for _, t, _ in todo])
            for (k, _, h), v in zip(todo, vecs):
                self.vec[k] = v
                if k != QUERY_ID:
                    store.save_vector(session, self.provider, k, h, v)
            session.commit()
        self.baseline = self._baseline(embedder.name)

    def _baseline(self, name: str) -> float:
        keys = list(self.vec)
        if len(keys) < MIN_FOR_BASELINE:
            return EMBED_FLOOR.get(name, 0.5)
        raw = sorted(self.sim_fn(self.vec[a], self.vec[b]) for a, b in itertools.combinations(keys, 2))
        return max(0.0, min(0.95, raw[len(raw) // 2]))

    def detail(self, a: str, b: str) -> dict:
        key = (a, b) if a <= b else (b, a)
        if key in self._pairs:
            return self._pairs[key]
        raw = self.sim_fn(self.vec[a], self.vec[b])
        sem = max(0.0, min(1.0, (raw - self.baseline) / (1.0 - self.baseline)))
        dims = self.dims.compare(a, b)
        score = SEMANTIC_WEIGHT * sem + (1 - SEMANTIC_WEIGHT) * dimensions.weighted(dims)
        different = dimensions.clearly_different(dims)
        if different:
            score = min(score, self.s.thresholds().overlapping - 0.01)
        out = {"score": round(max(0.0, min(1.0, score)), 3), "semantic": round(sem, 3),
               "raw_semantic": round(raw, 3), "dimensions": dims, "clearly_different": different}
        self._pairs[key] = out
        return out

    def sim(self, a: str, b: str) -> float:
        return self.detail(a, b)["score"]


def level_for(score: float, s: Settings) -> Optional[str]:
    t = s.thresholds()
    if score >= t.duplicate:
        return "duplicate"
    if score >= t.overlapping:
        return "overlapping"
    if score >= t.related:
        return "related"
    return None


DIM_LABEL = {"problem": "problem", "solution": "solution", "users": "people affected", "outcome": "outcome"}


def dimension_notes(dims: dict) -> tuple[list[str], list[str]]:
    """Plain-words summary of the four-dimension comparison: (alike, different)."""
    alike = [f"Similar {DIM_LABEL[k]}" for k, v in dims.items() if v is not None and v >= 0.25]
    diff = [f"Different {DIM_LABEL[k]}" for k, v in dims.items() if v is not None and v < 0.12]
    return alike, diff


def quick_reasons(a_text: str, b_text: str, dims: Optional[dict] = None) -> tuple[list[str], list[str]]:
    """Cheap, instant reasons shown next to each match (no LLM call)."""
    fa, fb = facets_of(a_text), facets_of(b_text)
    shared = [f for f in fa if f in fb]
    reasons = dimension_notes(dims)[0] if dims else []
    reasons += [f"Both cover {f}" for f in shared[:4]]
    terms = [t for t in key_terms(a_text, 12) if t in b_text.lower()][:5]
    if terms:
        reasons.append("Shared wording: " + ", ".join(terms))
    if not reasons:
        reasons.append("Semantically similar wording and intent")
    return reasons, shared


def _merged_map(session: Session) -> dict[str, str]:
    return {l.source_id: l.target_id for l in store.all_links(session) if l.kind == "merged_into"}


def _active(session: Session) -> tuple[list[store.IdeaRow], dict[str, str]]:
    merged = _merged_map(session)
    return [i for i in store.load_ideas(session) if i.id not in merged], merged


OVERLAP_TYPE = {"duplicate": "same_problem", "overlapping": "overlapping_solution", "related": "complementary"}
ACTION = {"duplicate": "Request a link and let a reviewer decide whether to consolidate",
          "overlapping": "Compare approaches; request a link if they should be reviewed together",
          "related": "Continue; mention the related idea in your description"}


def find_similar(session: Session, title: str, department: str, description: str,
                 expected_impact: str, exclude_id: Optional[str] = None,
                 limit: Optional[int] = None, settings: Optional[Settings] = None,
                 hidden: Optional[set] = None, details: Optional[dict] = None) -> list[dict]:
    """Ideas similar to the given 4 fields, best first. Ideas already merged into
    another one are skipped (the merged idea is returned instead).

    Each match: {idea_id, title, department, status, similarity, level, reasons, shared_aspects}
    level is "duplicate", "overlapping" or "related". `dimensions` scores problem, solution,
    users (people affected) and outcome separately (None = not stated on one side)."""
    s = settings or settings_for(session)
    ideas, _ = _active(session)
    hidden = hidden or set()  # restricted ideas never appear, not even as a count
    ideas = [i for i in ideas if i.id != exclude_id and i.id not in hidden]
    q = store.idea_text(title, description, expected_impact, details)
    qv = dimensions.views(title, description, expected_impact, details)
    idx = SimilarityIndex(session, ideas, s, query_text=q, query_view=qv)
    out = []
    for i in ideas:
        d = idx.detail(QUERY_ID, i.id)
        score = d["score"]
        lvl = level_for(score, s)
        if not lvl:
            continue
        reasons, shared = quick_reasons(q, i.text(), d["dimensions"])
        out.append({"idea_id": i.id, "title": i.title, "department": i.department, "status": i.status,
                    "similarity": score, "level": lvl, "overlap_type": OVERLAP_TYPE[lvl],
                    "strength": {"duplicate": "strong", "overlapping": "moderate", "related": "weak"}[lvl],
                    "suggested_action": ACTION[lvl], "reasons": reasons, "shared_aspects": shared,
                    "dimensions": d["dimensions"], "semantic": d["semantic"],
                    "differences": dimension_notes(d["dimensions"])[1] + _differences(q, i)})
    out.sort(key=lambda m: -m["similarity"])
    return out[: limit or s.max_matches]


def _differences(query_text: str, other: store.IdeaRow) -> list[str]:
    """What the other idea covers that the query does not (cheap, no LLM)."""
    fq, fo = facets_of(query_text), facets_of(other.text())
    only = [f for f in fo if f not in fq][:3]
    return [f"{other.id} also covers {f}" for f in only] or [f"Different approach: {other.title}"]


def similar_to_idea(session: Session, idea_id: str, settings: Optional[Settings] = None,
                    hidden: Optional[set] = None) -> list[dict]:
    i = store.load_idea(session, idea_id)
    if not i:
        raise OverlapError(f"Idea {idea_id} not found")
    return find_similar(session, i.title, i.department, i.description, i.expected_impact,
                        exclude_id=idea_id, settings=settings, hidden=hidden, details=i.details)


def clusters(session: Session, settings: Optional[Settings] = None, hidden: Optional[set] = None) -> dict:
    """Groups of overlapping ideas across the whole portfolio (connected
    components over pairs at or above the 'overlapping' threshold)."""
    s = settings or settings_for(session)
    ideas, _ = _active(session)
    ideas = [i for i in ideas if i.id not in (hidden or set())]
    if len(ideas) < 2:
        return {"provider": None, "thresholds": s.thresholds().__dict__, "clusters": []}
    idx = SimilarityIndex(session, ideas, s)
    by_id = {i.id: i for i in ideas}
    linked = {frozenset((l.source_id, l.target_id)) for l in store.all_links(session) if l.kind == "related"}
    t = s.thresholds()
    parent = {i.id: i.id for i in ideas}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    pairs = []
    for a, b in itertools.combinations(by_id, 2):
        d = idx.detail(a, b)
        sc = d["score"]
        if sc >= t.overlapping:
            parent[find(a)] = find(b)
            pairs.append({"a": a, "b": b, "similarity": sc, "level": level_for(sc, s),
                          "dimensions": d["dimensions"], "already_linked": frozenset((a, b)) in linked})
    groups: dict[str, list[str]] = {}
    for i in by_id:
        groups.setdefault(find(i), []).append(i)
    result = []
    for members in groups.values():
        if len(members) < 2:
            continue
        members.sort()
        mp = [p for p in pairs if p["a"] in members and p["b"] in members]
        facet_sets = [set(facets_of(by_id[m].text())) for m in members]
        shared = sorted({f for f in set().union(*facet_sets) if sum(f in fs for fs in facet_sets) >= 2})
        top = max(p["similarity"] for p in mp)
        all_linked = all(p["already_linked"] for p in mp)
        result.append({
            "idea_ids": members,
            "titles": {m: by_id[m].title for m in members},
            "details": {m: {"department": by_id[m].department, "description": by_id[m].description,
                            "status": by_id[m].status} for m in members},
            "max_similarity": top,
            "pairs": sorted(mp, key=lambda p: -p["similarity"]),
            "shared_aspects": shared,
            "suggested_action": "already linked" if all_linked else
                                ("merge" if top >= t.duplicate else "review: merge or link"),
        })
    result.sort(key=lambda c: -c["max_similarity"])
    return {"provider": idx.provider, "thresholds": t.__dict__, "clusters": result}


# ---------------------------------------------------------------- explanations
EXPLAIN_SYSTEM = """You analyse employee ideas on an enterprise innovation platform and explain how
they overlap. Be concrete and short. Never invent facts that are not in the ideas.
Return JSON with exactly these keys:
{"relationship": "duplicate" | "overlapping" | "complementary" | "distinct",
 "common_goal": "one sentence: the shared objective, or empty if none",
 "overlaps": [{"aspect": "short label", "detail": "one sentence", "idea_ids": ["IDEA-..."]}],
 "differences": [{"idea_id": "IDEA-...", "unique_contribution": "what only this idea adds"}],
 "conflicts": ["design choices that contradict each other, if any"],
 "recommendation": "merge" | "link" | "keep_separate",
 "rationale": "one or two sentences explaining the recommendation"}
Use "merge" when the ideas would be built as one initiative, "link" when they are separate
projects that should know about each other, "keep_separate" when the overlap is superficial."""


def _ideas_block(ideas: list[store.IdeaRow]) -> str:
    return "\n\n".join(
        f"{i.id} ({i.department}, status {i.status})\nTitle: {i.title}\nDescription: {i.description}\n"
        f"Expected impact: {i.expected_impact}" for i in ideas)


def _load_many(session: Session, ids: list[str]) -> list[store.IdeaRow]:
    ids = list(dict.fromkeys(ids))
    if len(ids) < 2:
        raise OverlapError("Pick at least two ideas")
    rows = [store.load_idea(session, i) for i in ids]
    missing = [i for i, r in zip(ids, rows) if r is None]
    if missing:
        raise OverlapError(f"Ideas not found: {', '.join(missing)}")
    return rows


def _pairwise(session: Session, ideas: list[store.IdeaRow], s: Settings) -> tuple[str, list[dict]]:
    idx = SimilarityIndex(session, ideas, s)
    return idx.provider, [{"a": a.id, "b": b.id, "similarity": (sc := idx.sim(a.id, b.id)),
                           "level": level_for(sc, s) or "unrelated",
                           "dimensions": idx.detail(a.id, b.id)["dimensions"]}
                          for a, b in itertools.combinations(ideas, 2)]


def _heuristic_explanation(ideas: list[store.IdeaRow], pairs: list[dict], s: Settings) -> dict:
    fac = {i.id: facets_of(i.text()) for i in ideas}
    all_f = list(dict.fromkeys(f for i in ideas for f in fac[i.id]))
    shared = [f for f in all_f if sum(f in fac[i.id] for i in ideas) >= 2]
    top = max(p["similarity"] for p in pairs)
    t = s.thresholds()
    rel = "duplicate" if top >= t.duplicate else "overlapping" if top >= t.overlapping else \
          "complementary" if shared else "distinct"
    differences = []
    for i in ideas:
        own = [f for f in fac[i.id] if f not in shared]
        differences.append({"idea_id": i.id, "unique_contribution":
                            ("Adds " + ", ".join(own)) if own else "No distinct aspect detected"})
    rec = "merge" if rel in ("duplicate", "overlapping") and len(shared) >= 2 else \
          "link" if shared else "keep_separate"
    return {
        "relationship": rel,
        "common_goal": f"All address {shared[0]}" + (f" and {shared[1]}" if len(shared) > 1 else "")
                       if shared else "",
        "overlaps": [{"aspect": f, "detail": f"Covered by {', '.join(i.id for i in ideas if f in fac[i.id])}",
                      "idea_ids": [i.id for i in ideas if f in fac[i.id]]} for f in shared],
        "differences": differences,
        "conflicts": [],
        "recommendation": rec,
        "rationale": "Heuristic: based on shared concepts and similarity scores. Set an LLM provider for a written analysis.",
    }


def explain(session: Session, idea_ids: list[str], settings: Optional[Settings] = None) -> dict:
    s = settings or settings_for(session)
    ideas = _load_many(session, idea_ids)
    provider, pairs = _pairwise(session, ideas, s)
    source, data = "heuristic", None
    try:
        data = llm_json(s, EXPLAIN_SYSTEM, "Explain how these ideas overlap:\n\n" + _ideas_block(ideas))
        if data is not None:
            source = f"llm:{s.resolved_llm_provider()}"
    except (ProviderError, json.JSONDecodeError, KeyError) as e:
        log.warning("LLM explanation failed, using heuristic: %s", e)
    if not data or "relationship" not in data:
        data, source = _heuristic_explanation(ideas, pairs, s), "heuristic"
    return {"idea_ids": [i.id for i in ideas], "explanation_source": source,
            "embedding_provider": provider, "pairwise": pairs, **data}


# ---------------------------------------------------------------- merge & link
MERGE_SYSTEM = """You combine overlapping employee ideas into ONE unified idea proposal for an
enterprise innovation platform. Keep every source idea's useful contribution, drop repetition,
and do not invent numbers. For expected impact, do not simply add the source impacts together
when they describe the same benefit; say which benefits overlap.
Return JSON with exactly these keys:
{"title": "max 80 chars", "department": "owning department(s), e.g. 'QA, Dev, DevOps'",
 "description": "3-6 sentences describing the unified initiative",
 "expected_impact": "combined impact, 1-3 sentences, no double counting",
 "kept_from": [{"idea_id": "IDEA-...", "contribution": "what this idea brings"}],
 "impact_note": "one sentence on overlapping benefits that must not be double counted"}"""


def _contributor(i: store.IdeaRow) -> str:
    return i.submitter or f"{i.department} team ({i.id})"


def merge_preview(session: Session, idea_ids: list[str], settings: Optional[Settings] = None) -> dict:
    s = settings or settings_for(session)
    ideas = _load_many(session, idea_ids)
    merged = _merged_map(session)
    already = [i.id for i in ideas if i.id in merged]
    if already:
        raise OverlapError(f"Already merged: {', '.join(f'{i} into {merged[i]}' for i in already)}")
    source, data = "heuristic", None
    try:
        data = llm_json(s, MERGE_SYSTEM, "Merge these ideas:\n\n" + _ideas_block(ideas))
        if data is not None:
            source = f"llm:{s.resolved_llm_provider()}"
    except (ProviderError, json.JSONDecodeError, KeyError) as e:
        log.warning("LLM merge draft failed, using template: %s", e)
    if not data or "title" not in data:
        source = "heuristic"
        shared = [f for f in facets_of(ideas[0].text()) if all(f in facets_of(i.text()) for i in ideas[1:])]
        theme = shared[0] if shared else ideas[0].title
        data = {
            "title": f"Unified initiative: {theme}"[:80],
            "department": ", ".join(dict.fromkeys(i.department for i in ideas)),
            "description": " ".join(f"From {i.id} ({i.title}): {i.description}" for i in ideas),
            "expected_impact": " ".join(f"{i.id}: {i.expected_impact}" for i in ideas),
            "kept_from": [{"idea_id": i.id, "contribution": i.title} for i in ideas],
            "impact_note": "Impacts were listed side by side; check for overlapping benefits before adding them up.",
        }
    warnings = [f"{i.id} is already {i.status}; merging moves its work into the new idea."
                for i in ideas if i.status not in ("Submitted", "Under Review", "Needs Revision")]
    return {"source_ids": [i.id for i in ideas], "draft_source": source,
            "contributors": [_contributor(i) for i in ideas], "warnings": warnings, **data}


def merge(session: Session, idea_ids: list[str], *, title: str, department: str, description: str,
          expected_impact: str, merged_by: Optional[str] = None,
          settings: Optional[Settings] = None) -> dict:
    """Create the combined idea (status Submitted, so it goes through normal AI
    evaluation and review) and mark each source as merged into it. Source ideas
    are kept unchanged for history and attribution."""
    s = settings or settings_for(session)
    ideas = _load_many(session, idea_ids)
    merged = _merged_map(session)
    already = [i.id for i in ideas if i.id in merged]
    if already:
        raise OverlapError(f"Already merged: {', '.join(already)}")
    if not all(v.strip() for v in (title, department, description, expected_impact)):
        raise OverlapError("title, department, description and expected_impact are required")
    contributors = ", ".join(dict.fromkeys(_contributor(i) for i in ideas))
    new_id = store.insert_idea(session, title=title.strip(), department=department.strip(),
                               description=description.strip(), expected_impact=expected_impact.strip(),
                               submitter=contributors)
    try:
        _, pairs = _pairwise(session, ideas, s)
        best = {i.id: max((p["similarity"] for p in pairs if i.id in (p["a"], p["b"])), default=None)
                for i in ideas}
    except ProviderError:
        best = {}
    for i in ideas:
        session.add(store.IdeaLink(source_id=i.id, target_id=new_id, kind="merged_into",
                                   similarity=best.get(i.id), created_by=merged_by,
                                   note=f"Merged with {', '.join(x.id for x in ideas if x.id != i.id)}"))
    session.commit()
    return {"merged_idea_id": new_id, "source_ids": [i.id for i in ideas], "contributors": contributors}


def link(session: Session, source_id: str, target_id: str, note: Optional[str] = None,
         created_by: Optional[str] = None, settings: Optional[Settings] = None,
         confirmed: bool = True) -> store.IdeaLink:
    """A related link keeps both records and their attribution. Requested by anyone, confirmed by a reviewer."""
    if source_id == target_id:
        raise OverlapError("Cannot link an idea to itself")
    ideas = _load_many(session, [source_id, target_id])
    for l in store.links_for(session, source_id):
        if l.kind == "related" and {l.source_id, l.target_id} == {source_id, target_id}:
            if confirmed and not l.confirmed_by:
                l.confirmed_by = created_by or "reviewer"
                session.add(l)
                session.commit()
                session.refresh(l)
            return l
    try:
        _, pairs = _pairwise(session, ideas, settings or settings_for(session))
        sim = pairs[0]["similarity"]
    except ProviderError:
        sim = None
    s = settings or settings_for(session)
    lvl = level_for(sim, s) if sim is not None else None
    row = store.IdeaLink(source_id=source_id, target_id=target_id, kind="related", similarity=sim, note=note,
                         created_by=created_by, confirmed_by=(created_by or "reviewer") if confirmed else None,
                         relation=OVERLAP_TYPE.get(lvl or "", "complementary"))
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def confirm_link(session: Session, link_id: int, confirmed_by: str) -> store.IdeaLink:
    row = session.get(store.IdeaLink, link_id)
    if not row or row.kind != "related":
        raise OverlapError(f"Link {link_id} not found")
    if not row.confirmed_by:
        row.confirmed_by = confirmed_by
        session.add(row)
        session.commit()
        session.refresh(row)
    return row


def unlink(session: Session, link_id: int) -> tuple[str, str]:
    row = session.get(store.IdeaLink, link_id)
    if not row:
        raise OverlapError(f"Link {link_id} not found")
    if row.kind != "related":
        raise OverlapError("Merges cannot be undone by unlinking")  # GUESS: keep merges permanent for audit
    pair = (row.source_id, row.target_id)
    session.delete(row)
    session.commit()
    return pair


def links_view(session: Session, idea_id: str) -> dict:
    if not store.load_idea(session, idea_id):
        raise OverlapError(f"Idea {idea_id} not found")
    out = {"idea_id": idea_id, "related": [], "merged_into": None, "merged_from": []}
    for l in store.links_for(session, idea_id):
        other = l.target_id if l.source_id == idea_id else l.source_id
        item = {"link_id": l.id, "idea_id": other, "similarity": l.similarity, "note": l.note,
                "created_by": l.created_by, "created_at": l.created_at.isoformat(),
                "status": "confirmed" if (l.confirmed_by or l.kind != "related") else "requested",
                "confirmed_by": l.confirmed_by, "relation": l.relation}
        if l.kind == "related":
            out["related"].append(item)
        elif l.source_id == idea_id:
            out["merged_into"] = item
        else:
            out["merged_from"].append(item)
    return out
