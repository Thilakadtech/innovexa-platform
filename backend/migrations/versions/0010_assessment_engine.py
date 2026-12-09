"""Assessment engine v2: auditable inputs on evaluations, evidence type on attachments, problem validation
records. Additive only (nullable columns and one new table); no existing data is changed.

Revision ID: 0010_assessment_engine
Revises: 0009_reporting_manager
Create Date: 2026-12-10 00:30:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0010_assessment_engine'
down_revision = '0009_reporting_manager'
branch_labels = None
depends_on = None

EVAL_COLS = [
    ('revision_id', sa.Integer()), ('input_hash', sa.String()), ('input_manifest', sa.JSON()),
    ('generation_settings', sa.JSON()), ('validation_status', sa.String()), ('validation_issues', sa.JSON()),
    ('fallback', sa.Boolean()), ('alignment_class', sa.String()), ('problem_status', sa.String()),
    ('missing_criteria', sa.JSON()),
]
ATT_COLS = [
    ('linked_revision', sa.Integer()), ('evidence_kind', sa.String()), ('validation_status', sa.String()),
    ('verified_by', sa.String()), ('verified_at', sa.DateTime()),
]


def upgrade() -> None:
    with op.batch_alter_table('evaluation', schema=None) as b:
        for name, typ in EVAL_COLS:
            b.add_column(sa.Column(name, typ, nullable=True))
    with op.batch_alter_table('attachment', schema=None) as b:
        for name, typ in ATT_COLS:
            b.add_column(sa.Column(name, typ, nullable=True))
    op.create_table(
        'problemvalidation',
        sa.Column('tenant_id', sa.String(), nullable=False),
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('idea_id', sa.String(), nullable=False),
        sa.Column('revision', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('source', sa.String(), nullable=False),
        sa.Column('note', sa.Text(), nullable=False),
        sa.Column('actor_id', sa.String(), nullable=False),
        sa.Column('actor_name', sa.String(), nullable=False),
        sa.Column('actor_role', sa.String(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('problemvalidation', schema=None) as b:
        b.create_index(b.f('ix_problemvalidation_tenant_id'), ['tenant_id'], unique=False)
        b.create_index(b.f('ix_problemvalidation_idea_id'), ['idea_id'], unique=False)


def downgrade() -> None:
    op.drop_table('problemvalidation')
    with op.batch_alter_table('attachment', schema=None) as b:
        for name, _ in reversed(ATT_COLS):
            b.drop_column(name)
    with op.batch_alter_table('evaluation', schema=None) as b:
        for name, _ in reversed(EVAL_COLS):
            b.drop_column(name)
