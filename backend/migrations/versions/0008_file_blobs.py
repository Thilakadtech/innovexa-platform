"""File bytes in the database (FILE_STORE=db), for hosts without a persistent disk. Additive only (new table).

Revision ID: 0008_file_blobs
Revises: 0007_attachments
Create Date: 2026-12-09 23:30:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0008_file_blobs'
down_revision = '0007_attachments'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'fileblob',
        sa.Column('key', sa.String(), nullable=False),
        sa.Column('data', sa.LargeBinary(), nullable=False),
        sa.PrimaryKeyConstraint('key'),
    )


def downgrade() -> None:
    op.drop_table('fileblob')
