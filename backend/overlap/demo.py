"""Stand-alone demo: SQLite seeded with the 8 sample ideas, overlap routes and UI.

    cd backend && uvicorn overlap.demo:app --reload     -> http://localhost:8000/api/overlap/ui
    cd backend && python -m overlap.demo                -> prints the IDEA-001..003 walkthrough

The real app mounts `overlap.router` itself; this file only exists to demo and
calibrate thresholds before the main backend is wired up."""
from __future__ import annotations

import json
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from sqlalchemy import text
from sqlmodel import Session, create_engine

from . import create_tables, get_session, router, service
from .sample_ideas import SAMPLE_IDEAS

DB_URL = os.getenv("OVERLAP_DEMO_DB", "sqlite:///./overlap_demo.db")
engine = create_engine(DB_URL, connect_args={"check_same_thread": False} if DB_URL.startswith("sqlite") else {})


def seed(engine, reset: bool = False) -> None:
    with Session(engine) as s:
        if reset:
            s.exec(text("DROP TABLE IF EXISTS idea"))
            s.exec(text("DROP TABLE IF EXISTS idea_link"))
            s.exec(text("DROP TABLE IF EXISTS idea_embedding"))
        # Mirrors the main app's "idea" table columns.
        s.exec(text("""CREATE TABLE IF NOT EXISTS idea (id VARCHAR PRIMARY KEY, title VARCHAR, department VARCHAR,
            description TEXT, expected_impact TEXT, status VARCHAR, revision INTEGER, submitter VARCHAR,
            created_at TIMESTAMP, updated_at TIMESTAMP)"""))
        if not s.exec(text("SELECT COUNT(*) FROM idea")).one()[0]:
            now = datetime.now(timezone.utc)
            for i in SAMPLE_IDEAS:
                s.exec(text("INSERT INTO idea VALUES (:id,:title,:department,:description,:expected_impact,"
                            "'Submitted',1,NULL,:now,:now)").bindparams(**i, now=now))
        s.commit()
    create_tables(engine)


def _session():
    with Session(engine) as s:
        yield s


@asynccontextmanager
async def lifespan(_app):
    seed(engine)
    yield


app = FastAPI(title="IdeaLoop overlap demo", lifespan=lifespan)
app.include_router(router, prefix="/api/overlap")
app.dependency_overrides[get_session] = _session




@app.get("/api/ideas")
def ideas():
    with Session(engine) as s:
        return [r._asdict() for r in s.exec(text("SELECT id, title, department, description, expected_impact, status, submitter FROM idea ORDER BY id")).all()]


@app.post("/api/overlap/demo/reset", include_in_schema=False)
def reset():
    seed(engine, reset=True)
    return {"ok": True}


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/api/overlap/ui")


if __name__ == "__main__":
    seed(engine, reset=True)
    with Session(engine) as s:
        ideas = service.store.load_ideas(s)
        idx = service.SimilarityIndex(s, ideas, service.get_settings())
        print(f"== Similarity matrix ({idx.provider}); use it to calibrate thresholds ==")
        print("         " + " ".join(i.id[-3:].rjust(5) for i in ideas))
        for a in ideas:
            print(a.id.ljust(9) + " ".join(f"{idx.sim(a.id, b.id):5.2f}" for b in ideas))
        print("\n== Portfolio clusters ==")
        print(json.dumps(service.clusters(s), indent=2))
        print("\n== Pre-submission check: a new idea about booking test servers ==")
        print(json.dumps(service.find_similar(s, "Book test servers from chat", "QA",
              "Let testers reserve a staging environment for a time slot so nobody deploys over their test run.",
              "Fewer broken regression runs."), indent=2))
        print("\n== Explain IDEA-001/002/003 ==")
        print(json.dumps(service.explain(s, ["IDEA-001", "IDEA-002", "IDEA-003"]), indent=2))
        print("\n== Merge preview ==")
        print(json.dumps(service.merge_preview(s, ["IDEA-001", "IDEA-002", "IDEA-003"]), indent=2))
