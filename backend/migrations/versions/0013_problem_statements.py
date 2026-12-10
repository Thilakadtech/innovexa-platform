"""Problem-first flow: Problem Statements, idea-to-problem links, evidence files on problems and validation records
for problems. Additive: two new tables and two nullable columns; problemvalidation.idea_id becomes nullable (a
record is about an idea OR a problem). Existing ideas keep working unchanged and simply have no linked problem.

Rollback: downgrade() drops the new tables and columns (problem statements and their links would be lost; take a
database backup first). It deletes problem validation records before making idea_id NOT NULL again.

Revision ID: 0013_problem_statements
Revises: 0012_impact_measurement
Create Date: 2026-12-10 07:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0013_problem_statements'
down_revision = '0012_impact_measurement'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'problemstatement',
        sa.Column('tenant_id', sa.String(), nullable=False),
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('title', sa.String(), nullable=False),
        sa.Column('department', sa.String(), nullable=False),
        sa.Column('statement', sa.Text(), nullable=False),
        sa.Column('affected', sa.Text(), nullable=False),
        sa.Column('frequency', sa.String(), nullable=False),
        sa.Column('impact', sa.Text(), nullable=False),
        sa.Column('evidence', sa.Text(), nullable=False),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('submitter', sa.String(), nullable=False),
        sa.Column('submitter_id', sa.String(), nullable=True),
        sa.Column('supporters', sa.JSON(), nullable=True),
        sa.Column('ai_check', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('problemstatement', schema=None) as b:
        for col in ('tenant_id', 'department', 'status', 'submitter_id'):
            b.create_index(b.f(f'ix_problemstatement_{col}'), [col], unique=False)
    op.create_table(
        'ideaproblem',
        sa.Column('tenant_id', sa.String(), nullable=False),
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('idea_id', sa.String(), nullable=False),
        sa.Column('problem_id', sa.String(), nullable=False),
        sa.Column('linked_by', sa.String(), nullable=False),
        sa.Column('linked_by_id', sa.String(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('ideaproblem', schema=None) as b:
        for col in ('tenant_id', 'idea_id', 'problem_id'):
            b.create_index(b.f(f'ix_ideaproblem_{col}'), [col], unique=False)
    with op.batch_alter_table('problemvalidation', schema=None) as b:
        b.add_column(sa.Column('problem_id', sa.String(), nullable=True))
        b.alter_column('idea_id', existing_type=sa.String(), nullable=True)
        b.create_index(b.f('ix_problemvalidation_problem_id'), ['problem_id'], unique=False)
    with op.batch_alter_table('attachment', schema=None) as b:
        b.add_column(sa.Column('problem_id', sa.String(), nullable=True))
        b.create_index(b.f('ix_attachment_problem_id'), ['problem_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('attachment', schema=None) as b:
        b.drop_index(b.f('ix_attachment_problem_id'))
        b.drop_column('problem_id')
    op.execute("DELETE FROM problemvalidation WHERE idea_id IS NULL")
    with op.batch_alter_table('problemvalidation', schema=None) as b:
        b.drop_index(b.f('ix_problemvalidation_problem_id'))
        b.alter_column('idea_id', existing_type=sa.String(), nullable=False)
        b.drop_column('problem_id')
    op.drop_table('ideaproblem')
    op.drop_table('problemstatement')
