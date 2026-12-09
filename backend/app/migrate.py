"""Schema migrations (Alembic) applied safely on startup.

Rules (master prompt: no destructive database change without a backup and approval):
- A brand-new database is built by running every migration.
- A database created before migrations existed (by SQLModel create_all) is checked against the
  baseline schema. If it matches, it is stamped as baseline (no data is touched); if it does not,
  startup stops with the list of differences instead of guessing.
- Before applying pending migrations to a SQLite file, the file is copied to
  <name>.bak-<UTC timestamp>. Restoring = stop the backend and copy the backup back.
- On PostgreSQL, pending migrations are applied only with DB_AUTO_MIGRATE=true (take a pg_dump
  first); otherwise startup stops and says which revisions are pending.
- DB_MIGRATIONS=off skips Alembic and uses create_all (tests and throwaway databases only).
"""
from __future__ import annotations

import logging
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import inspect
from sqlmodel import SQLModel

log = logging.getLogger("innovexa.migrate")

BASELINE = "0001_baseline"
BACKEND_DIR = Path(__file__).resolve().parents[1]


class MigrationError(RuntimeError):
    pass


def register_all_tables() -> None:
    """Import every module that defines tables so SQLModel.metadata is complete."""
    from . import models  # noqa: F401
    for mod in ("overlap.store", "delivery.models"):
        try:
            __import__(mod)
        except ModuleNotFoundError as e:
            if e.name not in ("overlap", "delivery"):
                raise


def _config(connection=None):
    from alembic.config import Config
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    if connection is not None:
        cfg.attributes["connection"] = connection
    return cfg


def _heads() -> set[str]:
    from alembic.script import ScriptDirectory
    return set(ScriptDirectory.from_config(_config()).get_heads())


def _current(connection) -> set[str]:
    from alembic.runtime.migration import MigrationContext
    return set(MigrationContext.configure(connection).get_current_heads())


def _pending(connection) -> list[str]:
    from alembic.script import ScriptDirectory
    script = ScriptDirectory.from_config(_config())
    current = _current(connection)
    out = []
    for rev in script.walk_revisions():
        if rev.revision in current:
            break
        out.append(rev.revision)
    return list(reversed(out)) if current or out else []


def schema_diff(connection) -> list:
    """Differences between the live database and the models (empty list = in sync)."""
    from alembic.autogenerate import compare_metadata
    from alembic.runtime.migration import MigrationContext
    register_all_tables()
    ctx = MigrationContext.configure(connection, opts={"compare_type": False})
    return [d for d in compare_metadata(ctx, SQLModel.metadata) if not _ignorable(d)]


def _ignorable(diff) -> bool:
    # Index differences on SQLite come and go with create_all vs migrations; they hold no data.
    kind = diff[0] if isinstance(diff, tuple) else diff[0][0]
    return kind in ("add_index", "remove_index")


def backup_sqlite(url: str) -> Path | None:
    path = url.split("sqlite:///", 1)[-1]
    if not path or path == ":memory:" or not os.path.exists(path):
        return None
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest = Path(f"{path}.bak-{stamp}")
    shutil.copy2(path, dest)
    log.warning("Database backed up to %s before applying migrations", dest)
    return dest


def migrate(engine, url: str) -> list[str]:
    """Bring the database to the latest schema. Returns the revisions applied."""
    from alembic import command
    mode = os.getenv("DB_MIGRATIONS", "auto").lower()
    if mode == "off":
        register_all_tables()
        SQLModel.metadata.create_all(engine)
        return []

    with engine.connect() as conn:
        tables = set(inspect(conn).get_table_names())
        legacy = bool(tables - {"alembic_version"}) and "alembic_version" not in tables
        if legacy:
            # Built by create_all before migrations existed. Stamp the revision it matches; never guess.
            if not schema_diff(conn):
                target = "head"  # already the current schema
            else:
                diff = _baseline_diff(engine)
                if diff:
                    raise MigrationError(
                        "This database was created before migrations and does not match the baseline schema, "
                        "so it was not changed. Differences: " + "; ".join(map(str, diff[:10])))
                target = BASELINE
            command.stamp(_config(conn), target)
            conn.commit()
            log.warning("Existing database stamped as %s (no data changed)", target)
        pending = _pending(conn)

    if not pending:
        return []
    if url.startswith("sqlite"):
        if tables - {"alembic_version"}:
            backup_sqlite(url)
    elif os.getenv("DB_AUTO_MIGRATE", "false").lower() != "true":
        raise MigrationError(
            f"Pending database migrations {pending}. Take a backup (pg_dump), then run "
            "`alembic upgrade head` from the backend folder or set DB_AUTO_MIGRATE=true.")
    with engine.begin() as conn:
        command.upgrade(_config(conn), "head")
    log.warning("Applied migrations: %s", ", ".join(pending))
    return pending


def _baseline_diff(engine) -> list:
    """Compare a legacy database with the schema the baseline migration builds."""
    from alembic import command
    from sqlalchemy import create_engine
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        ref = create_engine(f"sqlite:///{d}/ref.db")
        with ref.begin() as rc:
            command.upgrade(_config(rc), BASELINE)
        ref_tables = _describe(ref)
        ref.dispose()
    live = _describe(engine)
    diff = []
    for t, cols in ref_tables.items():
        if t == "alembic_version":
            continue
        if t not in live:
            diff.append(f"missing table {t}")
            continue
        missing = cols - live[t]
        if missing:
            diff.append(f"{t} missing columns {sorted(missing)}")
    return diff


def _describe(engine) -> dict[str, set[str]]:
    with engine.connect() as c:
        insp = inspect(c)
        return {t: {col["name"] for col in insp.get_columns(t)} for t in insp.get_table_names()}
