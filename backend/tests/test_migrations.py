"""Alembic migrations: fresh build, legacy stamping with backup, and no drift from the models."""
import sqlite3

import pytest
from sqlalchemy import create_engine, inspect
from sqlmodel import SQLModel


@pytest.fixture()
def mig(monkeypatch):
    monkeypatch.setenv("DB_MIGRATIONS", "auto")
    from app import migrate
    return migrate


def test_fresh_database_built_by_migrations_matches_models(tmp_path, mig):
    url = f"sqlite:///{tmp_path}/fresh.db"
    eng = create_engine(url)
    applied = mig.migrate(eng, url)
    assert applied and applied[0] == mig.BASELINE
    with eng.connect() as c:
        assert mig.schema_diff(c) == []
    assert not list(tmp_path.glob("*.bak-*"))  # nothing to back up on an empty database
    assert mig.migrate(eng, url) == []  # idempotent


def test_legacy_create_all_database_is_stamped_without_data_loss(tmp_path, mig):
    url = f"sqlite:///{tmp_path}/legacy.db"
    eng = create_engine(url)
    mig.register_all_tables()
    SQLModel.metadata.create_all(eng)
    with eng.begin() as c:
        c.exec_driver_sql("INSERT INTO appsetting (key, value) VALUES ('marker', 'keep-me')")
    mig.migrate(eng, url)
    with eng.connect() as c:
        assert "alembic_version" in inspect(c).get_table_names()
        assert c.exec_driver_sql("SELECT value FROM appsetting WHERE key='marker'").scalar() == "keep-me"
        assert mig.schema_diff(c) == []


def test_legacy_database_that_does_not_match_is_left_untouched(tmp_path, mig):
    path = tmp_path / "odd.db"
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE idea (id TEXT PRIMARY KEY)")
    con.commit(); con.close()
    url = f"sqlite:///{path}"
    with pytest.raises(mig.MigrationError, match="does not match the baseline"):
        mig.migrate(create_engine(url), url)
    con = sqlite3.connect(path)
    assert [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")] == ["idea"]
