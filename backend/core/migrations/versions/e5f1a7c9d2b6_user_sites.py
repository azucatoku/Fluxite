"""auth.user_sites — viewer 사이트 배정 (Phase 3.5 RBAC)

Revision ID: e5f1a7c9d2b6
Revises: d4e0f6b8c3a5
Create Date: 2026-06-09

viewer 가 접근 가능한 site 배정(다대다). master/admin 은 전 사이트라 행 없음. auth 스키마에 추가,
기존 데이터·적재 무영향.
"""
from alembic import op
import sqlalchemy as sa


revision = "e5f1a7c9d2b6"
down_revision = "d4e0f6b8c3a5"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "user_sites",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("site_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["auth.users.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("user_id", "site_id", name="uq_user_site"),
        schema="auth",
    )
    op.create_index("ix_user_sites_user", "user_sites", ["user_id"], schema="auth")


def downgrade():
    op.drop_index("ix_user_sites_user", table_name="user_sites", schema="auth")
    op.drop_table("user_sites", schema="auth")
