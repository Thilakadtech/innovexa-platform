"""Attachments: files on ideas and company documents. Additive only (new table).

Revision ID: 0007_attachments
Revises: 0006_target_approval
Create Date: 2026-12-09 18:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0007_attachments'
down_revision = '0006_target_approval'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'attachment',
        sa.Column('tenant_id', sa.String(), nullable=False),
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('purpose', sa.String(), nullable=False),
        sa.Column('idea_id', sa.String(), nullable=True),
        sa.Column('filename', sa.String(), nullable=False),
        sa.Column('content_type', sa.String(), nullable=False),
        sa.Column('size', sa.Integer(), nullable=False),
        sa.Column('sha256', sa.String(), nullable=False),
        sa.Column('text', sa.Text(), nullable=True),
        sa.Column('text_chars', sa.Integer(), nullable=False),
        sa.Column('note', sa.String(), nullable=True),
        sa.Column('uploaded_by', sa.String(), nullable=False),
        sa.Column('uploaded_by_id', sa.String(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('attachment', schema=None) as b:
        b.create_index(b.f('ix_attachment_tenant_id'), ['tenant_id'], unique=False)
        b.create_index(b.f('ix_attachment_purpose'), ['purpose'], unique=False)
        b.create_index(b.f('ix_attachment_idea_id'), ['idea_id'], unique=False)
        b.create_index(b.f('ix_attachment_uploaded_by_id'), ['uploaded_by_id'], unique=False)


def downgrade() -> None:
    op.drop_table('attachment')
