import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("DB_MIGRATIONS", "off")  # tests build tables with create_all; test_migrations covers Alembic
os.environ.setdefault("TEST_DATABASE_URL", "sqlite:///./test_idealoop.db")
os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]  # never the dev database
os.environ["SEED_MODE"] = "fresh"
os.environ.setdefault("DEMO_DATASET", "off")  # suites use the legacy fixture seed; test_demo_dataset loads it
os.environ["LLM_PROVIDER"] = "offline"
os.environ.setdefault("INNOVATION_PROGRAMMES", "true")  # the switched-off programme layer keeps its tests
os.environ.setdefault("PROBLEM_FIRST", "false")  # older suites submit ideas directly; test_problems turns it on
os.environ.setdefault("TRACKING_TODAY", "2027-01-15")
os.environ.setdefault("SECRET_KEY", "test-secret-key-not-for-production")
import tempfile  # noqa: E402
os.environ.setdefault("UPLOAD_DIR", tempfile.mkdtemp(prefix="innovexa-uploads-"))
for k in ("GEMINI_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_API_KEY"):
    os.environ[k] = ""  # blank (not unset) so backend/.env cannot re-add real keys in tests

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlmodel import SQLModel  # noqa: E402


def _client(mode: str):
    import app.main as main
    from app.db import engine
    old = main.SEED_MODE
    main.SEED_MODE = mode
    SQLModel.metadata.drop_all(engine)
    try:
        with TestClient(main.app) as c:
            yield c
    finally:
        main.SEED_MODE = old
        SQLModel.metadata.drop_all(engine)


@pytest.fixture()
def client():
    yield from _client("fresh")


@pytest.fixture()
def demo():
    """App seeded in demo mode (delivery initiatives, linked trio, IDEA-006 Under Review)."""
    yield from _client("demo")


def as_(uid: str) -> dict:
    return {"X-User-Id": uid}


# Seeded fictional identities (app/seed.py)
EMP = as_("u-rahul")      # employee, Dev (IDEA-002, IDEA-008)
VIKRAM = as_("u-vikram")  # employee, PMO (IDEA-005)
MEERA = as_("u-meera")    # employee, Admin (IDEA-006)
SNEHA = as_("u-sneha")    # employee, DBA (IDEA-004, IDEA-007)
MGR = REV = as_("u-anita")  # reviewer, PMO (triage)
KAVYA = as_("u-kavya")    # reviewer + financial SME, Finance
FARHAN = as_("u-farhan")  # reviewer + security SME
LEELA = as_("u-leela")    # reviewer, Admin
DEEPAK = as_("u-deepak")  # department head, Admin
NISHA = as_("u-nisha")    # department head, PMO
SUNITA = as_("u-sunita")  # leadership
NEHA = as_("u-neha")      # implementation owner
LAKSHMI = as_("u-lakshmi")  # DBA reviewer, DBA head, owner (IDEA-007 initiative)
ADMIN = as_("u-omar")     # administrator


def set_departments(tenant_id: str, names=("Admin", "Dev", "Finance", "Operations")) -> None:
    """New companies start with no departments; tests give them a fictional list."""
    from sqlmodel import Session as _S
    from app.db import engine
    from app.departments import save_departments
    from app.tenancy import bind_tenant
    with _S(engine) as s:
        bind_tenant(s, tenant_id)
        save_departments(s, list(names))
        s.commit()
