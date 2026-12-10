"""Initiatives & impact measurement: measurement plan per metric, baseline status and task, proposed / provisional /
approved targets, non-metric outcomes (POC, feasibility, learning), achievement stage and an append-only review
history. Additive only: new columns (with defaults so existing rows stay valid) and two new tables.

Existing rows: metrics keep their values. Their baseline and target statuses stay NULL and are derived at read time
(baseline value -> established, reason -> unavailable; approved_by -> approved, else proposed). Metrics whose kind is
financial get the 'financial' outcome category; all others default to 'operational'. The first metric of each
initiative becomes its primary metric.

PostgreSQL: the native enum types 'direction' and 'verification' gain new values (target; rejected, needs_evidence).
Enum values cannot be dropped again, so downgrade leaves them (unused values are harmless).

Rollback: downgrade() drops the two new tables and the new columns (outcome and review history would be lost; take a
database backup first).

Revision ID: 0012_impact_measurement
Revises: 0011_innovation_programme
Create Date: 2026-12-10 06:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0012_impact_measurement'
down_revision = '0011_innovation_programme'
branch_labels = None
depends_on = None

S = sa.String()
def METRIC_COLS(): return [
    sa.Column('outcome_category', S, nullable=False, server_default='operational'),
    sa.Column('expected_outcome', S, nullable=False, server_default=''),
    sa.Column('measurement_method', S, nullable=False, server_default=''),
    sa.Column('evidence_required', S, nullable=False, server_default=''),
    sa.Column('target_max', sa.Float(), nullable=True),
    sa.Column('target_date', sa.Date(), nullable=True),
    sa.Column('verifier_id', S, nullable=True),
    sa.Column('is_primary', sa.Boolean(), nullable=False, server_default=sa.false()),
    sa.Column('baseline_status', S, nullable=True),
    sa.Column('baseline_task', S, nullable=False, server_default=''),
    sa.Column('baseline_note', S, nullable=False, server_default=''),
    sa.Column('baseline_task_due', sa.Date(), nullable=True),
    sa.Column('target_status', S, nullable=True),
    sa.Column('target_review_note', S, nullable=True),
    sa.Column('verifier', S, nullable=False, server_default=''),
]
def INITIATIVE_COLS(): return [
    sa.Column('business_objective', S, nullable=False, server_default=''),
    sa.Column('expected_outcome', S, nullable=False, server_default=''),
    sa.Column('achievement_stage', S, nullable=True),
]


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == 'postgresql':
        for typ, val in (('direction', 'target'), ('verification', 'rejected'), ('verification', 'needs_evidence')):
            op.execute(f"ALTER TYPE {typ} ADD VALUE IF NOT EXISTS '{val}'")

    with op.batch_alter_table('impactmetric', schema=None) as b:
        for c in METRIC_COLS():
            b.add_column(c)
    with op.batch_alter_table('initiative', schema=None) as b:
        for c in INITIATIVE_COLS():
            b.add_column(c)

    op.execute("UPDATE impactmetric SET outcome_category = 'financial' WHERE kind = 'financial'")
    true = 'TRUE' if bind.dialect.name == 'postgresql' else '1'
    op.execute(f"UPDATE impactmetric SET is_primary = {true} WHERE id IN "
               "(SELECT MIN(id) FROM impactmetric GROUP BY initiative_id)")

    op.create_table(
        'initiativeoutcome',
        sa.Column('category', S, nullable=False),
        sa.Column('title', S, nullable=False),
        sa.Column('description', S, nullable=False),
        sa.Column('evidence_ref', S, nullable=False),
        sa.Column('achievement_stage', S, nullable=True),
        sa.Column('on', sa.Date(), nullable=False),
        sa.Column('tenant_id', S, nullable=False),
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('initiative_id', sa.Integer(), nullable=False),
        sa.Column('status', S, nullable=False),
        sa.Column('reported_by', S, nullable=False),
        sa.Column('reported_by_id', S, nullable=True),
        sa.Column('verified_by', S, nullable=True),
        sa.Column('verified_by_id', S, nullable=True),
        sa.Column('verified_at', sa.DateTime(), nullable=True),
        sa.Column('verification_note', S, nullable=True),
        sa.ForeignKeyConstraint(['initiative_id'], ['initiative.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('initiativeoutcome', schema=None) as b:
        b.create_index(b.f('ix_initiativeoutcome_tenant_id'), ['tenant_id'], unique=False)

    op.create_table(
        'reviewevent',
        sa.Column('tenant_id', S, nullable=False),
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('initiative_id', sa.Integer(), nullable=False),
        sa.Column('subject', S, nullable=False),
        sa.Column('subject_id', sa.Integer(), nullable=False),
        sa.Column('action', S, nullable=False),
        sa.Column('comment', S, nullable=False),
        sa.Column('evidence_ref', S, nullable=False),
        sa.Column('actor', S, nullable=False),
        sa.Column('actor_id', S, nullable=True),
        sa.Column('at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('reviewevent', schema=None) as b:
        for c in ('tenant_id', 'initiative_id', 'subject_id'):
            b.create_index(b.f(f'ix_reviewevent_{c}'), [c], unique=False)


def downgrade() -> None:
    op.drop_table('reviewevent')
    op.drop_table('initiativeoutcome')
    with op.batch_alter_table('initiative', schema=None) as b:
        for c in reversed(INITIATIVE_COLS()):
            b.drop_column(c.name)
    with op.batch_alter_table('impactmetric', schema=None) as b:
        for c in reversed(METRIC_COLS()):
            b.drop_column(c.name)
