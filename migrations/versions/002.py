"""Allow files to be associated directly with datasets.

Revision ID: 002
Revises: 001
Create Date: 2026-11-29
"""
from alembic import op
import sqlalchemy as sa


revision = "002"
down_revision = "001"
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    invalid_rows = connection.execute(
        sa.text("SELECT COUNT(*) FROM file WHERE feature_model_id IS NULL")
    ).scalar()
    if invalid_rows:
        raise RuntimeError(
            f"Cannot enforce file association constraint: {invalid_rows} existing files have no feature model"
        )

    op.alter_column(
        "file",
        "feature_model_id",
        existing_type=sa.Integer(),
        existing_nullable=False,
        nullable=True,
    )
    op.add_column("file", sa.Column("dataset_id", sa.Integer(), nullable=True))
    op.create_foreign_key("fk_file_dataset_id_data_set", "file", "data_set", ["dataset_id"], ["id"])
    op.create_check_constraint(
        "ck_file_exactly_one_parent",
        "file",
        "(feature_model_id IS NOT NULL AND dataset_id IS NULL) "
        "OR (feature_model_id IS NULL AND dataset_id IS NOT NULL)",
    )


def downgrade():
    connection = op.get_bind()
    dataset_files = connection.execute(
        sa.text("SELECT COUNT(*) FROM file WHERE dataset_id IS NOT NULL OR feature_model_id IS NULL")
    ).scalar()
    if dataset_files:
        raise RuntimeError(
            "Cannot downgrade while dataset-associated files exist; their file records must be migrated first"
        )
    op.drop_constraint("ck_file_exactly_one_parent", "file", type_="check")
    op.drop_constraint("fk_file_dataset_id_data_set", "file", type_="foreignkey")
    op.drop_column("file", "dataset_id")
    op.alter_column(
        "file",
        "feature_model_id",
        existing_type=sa.Integer(),
        existing_nullable=True,
        nullable=False,
    )
