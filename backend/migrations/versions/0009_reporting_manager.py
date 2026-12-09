"""Reporting managers: who each person reports to, and the line manager each idea was submitted under.
Additive only (two nullable columns); existing ideas keep the reviewer-based flow until a manager is set.

Revision ID: 0009_reporting_manager
Revises: 0008_file_blobs
Create Date: 2026-12-09 23:55:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0009_reporting_manager'
down_revision = '0008_file_blobs'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('user', schema=None) as b:
        b.add_column(sa.Column('manager_id', sa.String(), nullable=True))
        b.create_index(b.f('ix_user_manager_id'), ['manager_id'], unique=False)
    with op.batch_alter_table('idea', schema=None) as b:
        b.add_column(sa.Column('manager_id', sa.String(), nullable=True))
        b.create_index(b.f('ix_idea_manager_id'), ['manager_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('idea', schema=None) as b:
        b.drop_index(b.f('ix_idea_manager_id'))
        b.drop_column('manager_id')
    with op.batch_alter_table('user', schema=None) as b:
        b.drop_index(b.f('ix_user_manager_id'))
        b.drop_column('manager_id')
