"""Replace feature-model dataset metrics with videogame metrics.

The old ``number_of_models`` / ``number_of_features`` columns only made sense
for UVL datasets. Their values cannot be translated into videogame metrics, so
they are dropped; datasets created before this migration keep their metrics
row with every counter at zero.

Revision ID: 003
Revises: 002
Create Date: 2026-12-02
"""

import sqlalchemy as sa
from alembic import op

revision = "003"
down_revision = "002"
branch_labels = None
depends_on = None

COUNTERS = (
    "number_of_games",
    "number_of_developers",
    "number_of_free_games",
    "number_of_online_multiplayer",
    "number_of_local_multiplayer",
    "number_of_competitive",
    "number_of_crossplay",
    "number_of_sagas",
    "number_of_games_with_sequel",
)


def upgrade():
    with op.batch_alter_table("ds_metrics") as batch:
        batch.drop_column("number_of_models")
        batch.drop_column("number_of_features")
        for column in COUNTERS:
            batch.add_column(sa.Column(column, sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("average_rating", sa.Numeric(4, 2), nullable=True))
        batch.add_column(sa.Column("average_price", sa.Numeric(10, 2), nullable=True))
        batch.add_column(sa.Column("min_price", sa.Numeric(10, 2), nullable=True))
        batch.add_column(sa.Column("max_price", sa.Numeric(10, 2), nullable=True))
        batch.add_column(sa.Column("first_release_date", sa.Date(), nullable=True))
        batch.add_column(sa.Column("last_release_date", sa.Date(), nullable=True))
        batch.add_column(sa.Column("genres_distribution", sa.JSON(), nullable=True))
        batch.add_column(sa.Column("platforms_distribution", sa.JSON(), nullable=True))


def downgrade():
    with op.batch_alter_table("ds_metrics") as batch:
        for column in COUNTERS + (
            "average_rating",
            "average_price",
            "min_price",
            "max_price",
            "first_release_date",
            "last_release_date",
            "genres_distribution",
            "platforms_distribution",
        ):
            batch.drop_column(column)
        batch.add_column(sa.Column("number_of_models", sa.String(length=120), nullable=True))
        batch.add_column(sa.Column("number_of_features", sa.String(length=120), nullable=True))
