"""Innovation-to-Impact P0: maturity stage, pathway, programme pin and eligibility on ideas; programmes, contributors,
panel decisions, rewards and reward allocations. Additive only: new nullable columns and new tables. No existing row
is changed; existing ideas simply have no stage, pathway or programme.

Rollback: downgrade() drops the five new tables and the new idea columns (programme data would be lost; take a
database backup first).

Revision ID: 0011_innovation_programme
Revises: 0010_assessment_engine
Create Date: 2026-12-09 20:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0011_innovation_programme'
down_revision = '0010_assessment_engine'
branch_labels = None
depends_on = None

IDEA_COLS = [
    ('pathway', sa.String(), True), ('maturity_stage', sa.Integer(), True), ('categories', sa.JSON(), False),
    ('programme_key', sa.String(), True), ('programme_version', sa.Integer(), False),
    ('programme_status', sa.String(), True), ('eligibility', sa.JSON(), False),
]


def _tenant_cols():
    return [sa.Column('tenant_id', sa.String(), nullable=False), sa.Column('id', sa.Integer(), nullable=False)]


def _indexes(table, cols):
    with op.batch_alter_table(table, schema=None) as b:
        for c in cols:
            b.create_index(b.f(f'ix_{table}_{c}'), [c], unique=False)


def upgrade() -> None:
    with op.batch_alter_table('idea', schema=None) as b:
        for name, typ, _ in IDEA_COLS:
            b.add_column(sa.Column(name, typ, nullable=True))
    _indexes('idea', [n for n, _, ix in IDEA_COLS if ix])

    op.create_table(
        'innovationprogramme', *_tenant_cols(),
        sa.Column('key', sa.String(), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('config', sa.JSON(), nullable=False),
        sa.Column('note', sa.String(), nullable=True),
        sa.Column('created_by', sa.String(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    _indexes('innovationprogramme', ['tenant_id', 'key'])

    op.create_table(
        'innovationcontributor', *_tenant_cols(),
        sa.Column('idea_id', sa.String(), nullable=False),
        sa.Column('user_id', sa.String(), nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('role', sa.String(), nullable=False),
        sa.Column('contribution', sa.String(), nullable=True),
        sa.Column('added_by', sa.String(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('removed_at', sa.DateTime(), nullable=True),
        sa.Column('removed_by', sa.String(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )
    _indexes('innovationcontributor', ['tenant_id', 'idea_id', 'user_id'])

    op.create_table(
        'paneldecision', *_tenant_cols(),
        sa.Column('idea_id', sa.String(), nullable=False),
        sa.Column('revision', sa.Integer(), nullable=False),
        sa.Column('outcome', sa.String(), nullable=False),
        sa.Column('reason', sa.Text(), nullable=False),
        sa.Column('actor_id', sa.String(), nullable=False),
        sa.Column('actor_name', sa.String(), nullable=False),
        sa.Column('programme_key', sa.String(), nullable=False),
        sa.Column('programme_version', sa.Integer(), nullable=False),
        sa.Column('ratings', sa.JSON(), nullable=True),
        sa.Column('panel_score', sa.Float(), nullable=True),
        sa.Column('threshold', sa.Float(), nullable=True),
        sa.Column('evaluation_id', sa.Integer(), nullable=True),
        sa.Column('ai_score', sa.Float(), nullable=True),
        sa.Column('eligibility', sa.JSON(), nullable=True),
        sa.Column('evidence', sa.Text(), nullable=True),
        sa.Column('conflict_note', sa.String(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    _indexes('paneldecision', ['tenant_id', 'idea_id'])

    op.create_table(
        'innovationreward', *_tenant_cols(),
        sa.Column('idea_id', sa.String(), nullable=False),
        sa.Column('milestone', sa.String(), nullable=False),
        sa.Column('programme_key', sa.String(), nullable=False),
        sa.Column('programme_version', sa.Integer(), nullable=False),
        sa.Column('rule', sa.JSON(), nullable=False),
        sa.Column('reward_label', sa.String(), nullable=False),
        sa.Column('amount_inr', sa.Float(), nullable=True),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('reason', sa.Text(), nullable=False),
        sa.Column('decided_by', sa.String(), nullable=False),
        sa.Column('decided_by_name', sa.String(), nullable=False),
        sa.Column('decided_at', sa.DateTime(), nullable=False),
        sa.Column('panel_decision_id', sa.Integer(), nullable=True),
        sa.Column('fulfilment_ref', sa.String(), nullable=True),
        sa.Column('fulfilled_at', sa.DateTime(), nullable=True),
        sa.Column('fulfilled_by', sa.String(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )
    _indexes('innovationreward', ['tenant_id', 'idea_id'])

    op.create_table(
        'rewardallocation', *_tenant_cols(),
        sa.Column('reward_id', sa.Integer(), nullable=False),
        sa.Column('idea_id', sa.String(), nullable=False),
        sa.Column('milestone', sa.String(), nullable=False),
        sa.Column('user_id', sa.String(), nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('share', sa.Float(), nullable=False),
        sa.Column('amount_inr', sa.Float(), nullable=True),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('excluded_reason', sa.String(), nullable=True),
        sa.Column('period', sa.String(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    _indexes('rewardallocation', ['tenant_id', 'reward_id', 'idea_id', 'user_id'])


def downgrade() -> None:
    for t in ('rewardallocation', 'innovationreward', 'paneldecision', 'innovationcontributor', 'innovationprogramme'):
        op.drop_table(t)
    with op.batch_alter_table('idea', schema=None) as b:
        for name, _, ix in reversed(IDEA_COLS):
            if ix:
                b.drop_index(b.f(f'ix_idea_{name}'))
            b.drop_column(name)
