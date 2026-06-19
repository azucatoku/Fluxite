"""weather_snapshots 에 rain/snowfall 분리 컬럼 추가

Revision ID: b2c8d4e6f1a3
Revises: a1f7b3c92e04
Create Date: 2026-06-08

precipitation(총 강수) 외에 비(rain, mm)와 눈(snowfall, cm)을 분리 기록 — 교통에 다르게 영향.
nullable 이라 가동 중 적용 안전(구코드 INSERT 는 NULL).
"""
from alembic import op
import sqlalchemy as sa


revision = "b2c8d4e6f1a3"
down_revision = "a1f7b3c92e04"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("weather_snapshots", sa.Column("rain", sa.Float(), nullable=True))
    op.add_column("weather_snapshots", sa.Column("snowfall", sa.Float(), nullable=True))


def downgrade():
    op.drop_column("weather_snapshots", "snowfall")
    op.drop_column("weather_snapshots", "rain")
