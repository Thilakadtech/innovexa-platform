"""Tenant isolation, enforced server-side for every ORM query and write (release-blocking).

How it works:
- A request session (app.db.get_session) is marked tenant_required. current_user() then binds the
  caller's tenant to it (session.info["tenant_id"]).
- Every ORM SELECT on a table with a tenant_id column gets "WHERE tenant_id = <bound tenant>"
  added automatically (SQLAlchemy with_loader_criteria), including session.get() and joins.
- A tenant_required session with no tenant bound refuses such queries (fail closed) unless the
  statement opts out with execution_options(skip_tenant=True), used only for sign-in lookups,
  the demo identity picker and global id counters.
- On flush, new rows get the bound tenant; a row for another tenant, or a row with no tenant,
  is refused. tenant_id can never be changed on an existing row.
- Background jobs and seeding open plain sessions and bind the tenant of the record they work on.
- Raw SQL (text()) is not covered by these hooks; the few raw queries (overlap package) filter
  by tenant_id explicitly via current_tenant().
"""
from __future__ import annotations

from typing import Optional

from sqlalchemy import event
from sqlalchemy.orm import Session as OrmSession, with_loader_criteria


class TenantContextError(RuntimeError):
    """A query or write was attempted without (or across) a tenant context."""


def bind_tenant(session, tenant_id: str) -> None:
    current = session.info.get("tenant_id")
    if current and current != tenant_id:
        raise TenantContextError("Session already bound to a different tenant")
    session.info["tenant_id"] = tenant_id


def current_tenant(session) -> Optional[str]:
    t = session.info.get("tenant_id")
    if not t and session.info.get("tenant_required"):
        raise TenantContextError("No tenant bound to this request")
    return t


def _tenant_classes():
    from sqlmodel import SQLModel
    out = []
    for mapper in SQLModel._sa_registry.mappers:  # noqa: SLF001
        cls = mapper.class_
        if "tenant_id" in mapper.columns:
            out.append(cls)
    return out


_CLASSES_CACHE: dict[int, list] = {}


def tenant_classes():
    from sqlmodel import SQLModel
    n = len(SQLModel._sa_registry.mappers)  # noqa: SLF001
    if n not in _CLASSES_CACHE:
        _CLASSES_CACHE.clear()
        _CLASSES_CACHE[n] = _tenant_classes()
    return _CLASSES_CACHE[n]


@event.listens_for(OrmSession, "do_orm_execute")
def _filter_by_tenant(state):
    if not (state.is_select or state.is_update or state.is_delete):
        return
    if state.execution_options.get("skip_tenant"):
        return
    classes = tenant_classes()
    tenant = state.session.info.get("tenant_id")
    if not tenant:
        if state.session.info.get("tenant_required"):
            touched = {m.class_ for m in state.all_mappers}
            if touched & set(classes):
                raise TenantContextError("Refused a tenant-scoped query with no tenant bound")
        return
    # Plain expressions, not lambdas: lambda criteria are cached and could reuse another tenant's value.
    opts = [with_loader_criteria(cls, cls.tenant_id == tenant, include_aliases=True) for cls in classes]
    state.statement = state.statement.options(*opts)


@event.listens_for(OrmSession, "before_flush")
def _stamp_and_check(session, _ctx, _instances):
    tenant = session.info.get("tenant_id")
    if not tenant and not session.info.get("tenant_required"):
        return  # system session with no tenant (migrations, stand-alone tools): NOT NULL columns still apply
    for obj in session.new:
        if not hasattr(obj, "tenant_id") or type(obj) not in tenant_classes():
            continue
        if obj.tenant_id is None:
            if not tenant:
                raise TenantContextError(f"Refused to save {type(obj).__name__} without a tenant")
            obj.tenant_id = tenant
        elif tenant and obj.tenant_id != tenant:
            raise TenantContextError(f"Refused to save {type(obj).__name__} into another tenant")
    from sqlalchemy import inspect as sa_inspect
    for obj in session.dirty:
        if type(obj) not in tenant_classes():
            continue
        hist = sa_inspect(obj).attrs.tenant_id.history
        if hist.deleted and hist.deleted[0] is not None:
            raise TenantContextError("tenant_id cannot be changed")
        if tenant and obj.tenant_id != tenant:
            raise TenantContextError(f"Refused to change a {type(obj).__name__} from another tenant")
    for obj in session.deleted:
        if type(obj) in tenant_classes() and tenant and obj.tenant_id != tenant:
            raise TenantContextError(f"Refused to delete a {type(obj).__name__} from another tenant")
