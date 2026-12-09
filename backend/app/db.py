from sqlmodel import Session, SQLModel, create_engine

from . import tenancy  # noqa: F401  (registers the tenant isolation hooks)
from .config import DATABASE_URL

_connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=_connect_args)


def create_db() -> None:
    from . import models  # noqa: F401  (register tables)
    SQLModel.metadata.create_all(engine)


def get_session():
    """Request session. Tenant-scoped queries are refused until current_user() binds the caller's tenant."""
    with Session(engine) as session:
        session.info["tenant_required"] = True
        yield session
