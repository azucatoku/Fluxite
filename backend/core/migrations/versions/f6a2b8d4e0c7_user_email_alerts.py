"""auth.users.email_alerts 컬럼 (Phase 3 이메일 경고)

Revision ID: f6a2b8d4e0c7
Revises: e5f1a7c9d2b6
Create Date: 2026-06-09

이상감지 이메일 수신 여부(opt-in). nullable=False, server_default=false 라 기존 행 안전.
"""
from alembic import op
import sqlalchemy as sa


revision = "f6a2b8d4e0c7"
down_revision = "e5f1a7c9d2b6"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users",
                  sa.Column("email_alerts", sa.Boolean(), nullable=False, server_default=sa.false()),
                  schema="auth")


def downgrade():
    op.drop_column("users", "email_alerts", schema="auth")
