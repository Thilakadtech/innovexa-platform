"""Tenancy: tenant table and tenant_id on every business table (decision D-01: shared DB + tenant_id).

Revision ID: 0002_tenancy
Revises: 0001_baseline

Existing rows are not deleted or rewritten; they are assigned to the demo tenant
"t-corvanta" (the fictional Corvanta demo data that existing databases hold).
The backend copies a SQLite database to <file>.bak-<time> before running this.

Primary keys change on three per-tenant versioned tables:
  approvalpolicy (version) -> (tenant_id, version)
  companyprofile (version) -> (tenant_id, version)
  appsetting     (key)     -> (tenant_id, key)

Downgrade removes tenant_id again. It is only safe while the database holds a single tenant
(otherwise versions/keys from different tenants would collide); it refuses if there are more.
"""
from datetime import datetime, timezone

import sqlalchemy as sa
from alembic import op

revision = "0002_tenancy"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None

DEMO_TENANT = "t-corvanta"
DEMO_NAME = "Corvanta Technologies (fictional demo)"

# tables with an indexed tenant_id column; True = NOT NULL (app tables), False = nullable (overlap package)
INDEXED = {
    "user": True, "idea": True, "idearevision": True, "ideaaccess": True, "evaluation": True,
    "reviewassignment": True, "decision": True, "comment": True, "historyevent": True,
    "initiative": True, "milestone": True, "statusupdate": True, "impactmetric": True, "measurement": True,
    "idea_embedding": False, "idea_link": False,
}
# tables whose primary key gains tenant_id
COMPOSITE = {"approvalpolicy": "version", "companyprofile": "version", "appsetting": "key"}


def _existing(bind) -> set[str]:
    return set(sa.inspect(bind).get_table_names())


def upgrade() -> None:
    bind = op.get_bind()
    tables = _existing(bind)
    op.create_table(
        "tenant",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("is_demo", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    tenant = sa.table("tenant", sa.column("id", sa.String()), sa.column("name", sa.String()),
                      sa.column("status", sa.String()), sa.column("is_demo", sa.Boolean()),
                      sa.column("created_at", sa.DateTime()))
    op.bulk_insert(tenant, [{"id": DEMO_TENANT, "name": DEMO_NAME, "status": "active", "is_demo": True,
                             "created_at": datetime.now(timezone.utc).replace(tzinfo=None)}])

    for name, not_null in INDEXED.items():
        if name not in tables:
            continue
        with op.batch_alter_table(name) as b:
            b.add_column(sa.Column("tenant_id", sa.String(), nullable=True))
        op.execute(sa.text(f'UPDATE "{name}" SET tenant_id = :t').bindparams(t=DEMO_TENANT))
        with op.batch_alter_table(name) as b:
            if not_null:
                b.alter_column("tenant_id", existing_type=sa.String(), nullable=False)
            b.create_index(f"ix_{name}_tenant_id", ["tenant_id"])

    for name, key in COMPOSITE.items():
        if name not in tables:
            continue
        with op.batch_alter_table(name) as b:
            b.add_column(sa.Column("tenant_id", sa.String(), nullable=True))
        op.execute(sa.text(f'UPDATE "{name}" SET tenant_id = :t').bindparams(t=DEMO_TENANT))
        if bind.dialect.name == "sqlite":
            with op.batch_alter_table(name, recreate="always") as b:
                b.alter_column("tenant_id", existing_type=sa.String(), nullable=False)
                b.create_primary_key(f"pk_{name}", ["tenant_id", key])
        else:
            pk = sa.inspect(bind).get_pk_constraint(name).get("name") or f"{name}_pkey"
            op.alter_column(name, "tenant_id", existing_type=sa.String(), nullable=False)
            op.drop_constraint(pk, name, type_="primary")
            op.create_primary_key(f"pk_{name}", name, ["tenant_id", key])


def downgrade() -> None:
    bind = op.get_bind()
    n = bind.execute(sa.text("SELECT COUNT(*) FROM tenant")).scalar()
    if n and n > 1:
        raise RuntimeError("Downgrade refused: more than one tenant exists; their records would collide.")
    tables = _existing(bind)
    for name, key in COMPOSITE.items():
        if name not in tables:
            continue
        if bind.dialect.name == "sqlite":
            with op.batch_alter_table(name, recreate="always") as b:
                b.create_primary_key(f"pk_{name}", [key])
                b.drop_column("tenant_id")
        else:
            op.drop_constraint(f"pk_{name}", name, type_="primary")
            op.create_primary_key(f"{name}_pkey", name, [key])
            op.drop_column(name, "tenant_id")
    for name in INDEXED:
        if name not in tables:
            continue
        with op.batch_alter_table(name) as b:
            b.drop_index(f"ix_{name}_tenant_id")
            b.drop_column("tenant_id")
    op.drop_table("tenant")
