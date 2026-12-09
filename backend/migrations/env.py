"""Alembic environment: runs against the app's engine and the shared SQLModel metadata
(core app tables plus the overlap and delivery feature tables)."""
from alembic import context
from sqlmodel import SQLModel

from app.migrate import register_all_tables

register_all_tables()
target_metadata = SQLModel.metadata


def run_migrations_online() -> None:
    connection = context.config.attributes.get("connection")
    if connection is None:
        from app.db import engine
        with engine.connect() as conn:
            _run(conn)
            conn.commit()
    else:
        _run(connection)


def _run(connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata,
                      render_as_batch=connection.dialect.name == "sqlite", compare_type=False)
    with context.begin_transaction():
        context.run_migrations()


run_migrations_online()
