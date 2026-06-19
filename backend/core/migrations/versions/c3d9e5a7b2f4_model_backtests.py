"""model_backtests 테이블 추가 (Phase 2 모델 비교 bakeoff)

Revision ID: c3d9e5a7b2f4
Revises: b2c8d4e6f1a3
Create Date: 2026-06-08

여러 ForecastAdapter(Prophet/SARIMA/seasonal-naive/moving-average)를 동일 train/test split
으로 백테스트한 MAPE/RMSE 결과를 적재. 새 테이블만 추가 — 기존 데이터·적재 무영향.
"""
from alembic import op
import sqlalchemy as sa


revision = "c3d9e5a7b2f4"
down_revision = "b2c8d4e6f1a3"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "model_backtests",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("run_at", sa.DateTime(), nullable=False),
        sa.Column("site_id", sa.String(length=64), nullable=False),
        sa.Column("camera_id", sa.String(length=64), nullable=False),
        sa.Column("metric", sa.String(length=64), nullable=False),
        sa.Column("model_name", sa.String(length=32), nullable=False),
        sa.Column("horizon_hours", sa.Integer(), nullable=False),
        sa.Column("mape", sa.Float(), nullable=True),
        sa.Column("rmse", sa.Float(), nullable=True),
        sa.Column("train_points", sa.Integer(), nullable=False),
        sa.Column("test_points", sa.Integer(), nullable=False),
        sa.Column("fit_seconds", sa.Float(), nullable=True),
    )
    op.create_index("ix_model_backtests_run_at", "model_backtests", ["run_at"])
    op.create_index("ix_model_backtests_site_id", "model_backtests", ["site_id"])
    op.create_index("ix_model_backtests_camera_id", "model_backtests", ["camera_id"])
    op.create_index("ix_backtest_cam_metric_run", "model_backtests",
                    ["camera_id", "metric", "run_at"])


def downgrade():
    op.drop_index("ix_backtest_cam_metric_run", table_name="model_backtests")
    op.drop_index("ix_model_backtests_camera_id", table_name="model_backtests")
    op.drop_index("ix_model_backtests_site_id", table_name="model_backtests")
    op.drop_index("ix_model_backtests_run_at", table_name="model_backtests")
    op.drop_table("model_backtests")
