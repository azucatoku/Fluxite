"""add weather_snapshots table (날씨 적재 — Open-Meteo)

Revision ID: a1f7b3c92e04
Revises: 56c283168da7
Create Date: 2026-06-08

site(위치) 단위 날씨 스냅샷. traffic_snapshots 와 (site_id, timestamp) 로 JOIN.
"""
from alembic import op
import sqlalchemy as sa


revision = "a1f7b3c92e04"
down_revision = "56c283168da7"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "weather_snapshots",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("timestamp", sa.DateTime(), nullable=False),
        sa.Column("site_id", sa.String(length=64), nullable=False),
        sa.Column("temperature", sa.Float(), nullable=True),
        sa.Column("precipitation", sa.Float(), nullable=True),
        sa.Column("weather_code", sa.Integer(), nullable=True),
        sa.Column("humidity", sa.Float(), nullable=True),
        sa.Column("wind_speed", sa.Float(), nullable=True),
        sa.Column("cloud_cover", sa.Float(), nullable=True),
        sa.Column("source", sa.String(length=32), nullable=False,
                  server_default="open-meteo"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("site_id", "timestamp", name="uq_weather_site_ts"),
    )
    op.create_index("ix_weather_site_ts", "weather_snapshots",
                    ["site_id", "timestamp"], unique=False)
    op.create_index(op.f("ix_weather_snapshots_timestamp"), "weather_snapshots",
                    ["timestamp"], unique=False)
    op.create_index(op.f("ix_weather_snapshots_site_id"), "weather_snapshots",
                    ["site_id"], unique=False)


def downgrade():
    op.drop_index(op.f("ix_weather_snapshots_site_id"), table_name="weather_snapshots")
    op.drop_index(op.f("ix_weather_snapshots_timestamp"), table_name="weather_snapshots")
    op.drop_index("ix_weather_site_ts", table_name="weather_snapshots")
    op.drop_table("weather_snapshots")
