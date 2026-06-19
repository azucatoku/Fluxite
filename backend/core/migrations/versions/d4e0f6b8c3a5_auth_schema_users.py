"""auth 스키마 + users 테이블 (Phase 3 인증)

Revision ID: d4e0f6b8c3a5
Revises: c3d9e5a7b2f4
Create Date: 2026-06-09

분석 데이터(public)와 논리 분리 — 사용자/PII 는 별도 `auth` 스키마. 새 스키마+테이블만 추가,
기존 데이터·적재 무영향. (autogenerate 는 CREATE SCHEMA 를 빠뜨리므로 수동 작성.)
"""
from alembic import op
import sqlalchemy as sa


revision = "d4e0f6b8c3a5"
down_revision = "c3d9e5a7b2f4"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("CREATE SCHEMA IF NOT EXISTS auth")
    op.create_table(
        "users",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("google_sub", sa.String(length=255), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=True),
        sa.Column("picture", sa.String(length=512), nullable=True),
        sa.Column("role", sa.String(length=16), nullable=False, server_default="viewer"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("last_login_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("google_sub", name="uq_auth_users_google_sub"),
        sa.UniqueConstraint("email", name="uq_auth_users_email"),
        schema="auth",
    )
    op.create_index("ix_auth_users_email", "users", ["email"], schema="auth")


def downgrade():
    op.drop_index("ix_auth_users_email", table_name="users", schema="auth")
    op.drop_table("users", schema="auth")
    op.execute("DROP SCHEMA IF EXISTS auth")
