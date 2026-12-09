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
        c.exec_driver_sql("INSERT INTO appsetting (tenant_id, key, value) VALUES ('t-x', 'marker', 'keep-me')")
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


def test_pre_tenancy_database_upgrades_to_demo_tenant_with_backup(tmp_path, mig):
    """A database from before tenancy (baseline schema with data) gains tenant_id; every row
    goes to the demo tenant, nothing is lost, and a backup file is written first."""
    from alembic import command
    url = f"sqlite:///{tmp_path}/old.db"
    eng = create_engine(url)
    with eng.begin() as c:
        command.upgrade(mig._config(c), mig.BASELINE)
        c.exec_driver_sql("INSERT INTO user (id, name, department, title, roles) VALUES ('u-x', 'X', 'Dev', '', '[]')")
        c.exec_driver_sql("INSERT INTO appsetting (key, value) VALUES ('llm_provider', 'offline')")
        c.exec_driver_sql("INSERT INTO approvalpolicy (version, threshold_inr, created_by, created_at) "
                          "VALUES (1, 50000, 'system', '2026-01-01')")
    applied = mig.migrate(eng, url)
    assert applied[0] == "0002_tenancy"
    assert len(list(tmp_path.glob("old.db.bak-*"))) == 1
    with eng.connect() as c:
        assert c.exec_driver_sql("SELECT tenant_id FROM user WHERE id='u-x'").scalar() == "t-corvanta"
        assert c.exec_driver_sql("SELECT tenant_id, value FROM appsetting").one() == ("t-corvanta", "offline")
        assert c.exec_driver_sql("SELECT is_demo FROM tenant WHERE id='t-corvanta'").scalar() == 1
        assert sorted(inspect(c).get_pk_constraint("approvalpolicy")["constrained_columns"]) == ["tenant_id", "version"]
        assert mig.schema_diff(c) == []


def test_tenancy_downgrade_restores_single_tenant_schema(tmp_path, mig):
    from alembic import command
    url = f"sqlite:///{tmp_path}/down.db"
    eng = create_engine(url)
    mig.migrate(eng, url)
    with eng.begin() as c:
        command.downgrade(mig._config(c), mig.BASELINE)
    with eng.connect() as c:
        assert "tenant" not in inspect(c).get_table_names()
        assert "tenant_id" not in {col["name"] for col in inspect(c).get_columns("idea")}


def test_auth_migration_keeps_existing_users_active(tmp_path, mig):
    from alembic import command
    url = f"sqlite:///{tmp_path}/a.db"
    eng = create_engine(url)
    with eng.begin() as c:
        command.upgrade(mig._config(c), "0002_tenancy")
        c.exec_driver_sql("INSERT INTO tenant (id, name, status, is_demo, created_at) VALUES ('t-q','Q','active',0,'2026-01-01')")
        c.exec_driver_sql("INSERT INTO user (id, name, department, title, roles, tenant_id) VALUES ('u-q','Q','Dev','','[]','t-q')")
    mig.migrate(eng, url)
    with eng.connect() as c:
        assert c.exec_driver_sql("SELECT is_active, password_hash FROM user WHERE id='u-q'").one() == (1, None)
        assert mig.schema_diff(c) == []
