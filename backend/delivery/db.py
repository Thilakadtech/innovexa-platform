"""Delivery tables live in the core app's database (one modular monolith).
`create_tables` is kept for the app's lifespan hook; `get_session` is the core one."""
from sqlmodel import SQLModel

from app.db import engine, get_session  # noqa: F401  (re-exported)

TABLES = {"initiative", "milestone", "statusupdate", "impactmetric", "measurement"}


def create_tables(eng=None) -> None:
    from . import models  # noqa: F401  (register tables)
    SQLModel.metadata.create_all(eng or engine, tables=[t for t in SQLModel.metadata.sorted_tables if t.name in TABLES])


init_db = create_tables
