"""auth.users.requested_role 컬럼 (권한 상승 요청)

Revision ID: a7c3b9e5f1d8
Revises: f6a2b8d4e0c7
Create Date: 2026-06-09

사용자가 더 높은 역할을 요청한 값(없으면 NULL). master 가 승인하면 role 갱신 + 해소.
nullable=True 라 기존 행 안전(additive).
"""
from alembic import op
import sqlalchemy as sa


revision = "a7c3b9e5f1d8"
down_revision = "f6a2b8d4e0c7"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users",
                  sa.Column("requested_role", sa.String(length=16), nullable=True),
                  schema="auth")


def downgrade():
    op.drop_column("users", "requested_role", schema="auth")
