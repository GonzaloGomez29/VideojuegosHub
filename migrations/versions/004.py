"""Add the fakenodo deposition table.

Fakenodo is a development-only stand-in for the Zenodo API. Its depositions
live in a table, not in memory, so they survive restarts of the development
server and are shared by every worker. The table is also created in
production, where the feature is not loaded and it stays empty.

Revision ID: 004
Revises: 003
Create Date: 2026-12-03
"""

import sqlalchemy as sa
from alembic import op

revision = "004"
down_revision = "003"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "fakenodo_deposition",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("conceptrecid", sa.Integer(), nullable=True),
        sa.Column("doi", sa.String(length=120), nullable=True),
        sa.Column("conceptdoi", sa.String(length=120), nullable=True),
        sa.Column("state", sa.String(length=20), nullable=False),
        sa.Column("deposition_metadata", sa.JSON(), nullable=False),
        sa.Column("files", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade():
    op.drop_table("fakenodo_deposition")
