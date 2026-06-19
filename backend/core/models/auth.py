"""
인증/사용자 모델 — Phase 3.

★ 분석 데이터(public 스키마)와 **논리 분리**: 사용자 PII(이메일)는 같은 traffic_monitor DB 의
별도 `auth` 스키마에 둔다(`__table_args__` schema="auth"). 단일 Base/엔진/get_db 재사용 —
별도 데이터베이스/연결 불필요. Alembic 첫 마이그레이션이 `CREATE SCHEMA auth` 수행.

Google 계정 로그인만(비밀번호 없음). role = admin | viewer (RBAC). timestamp 는 다른 writer 와
동일하게 KST-naive(datetime.now).
"""
from datetime import datetime

from sqlalchemy import (Column, BigInteger, String, DateTime, Index, ForeignKey,
                        UniqueConstraint, Boolean)

from backend.core.db import Base


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        Index("ix_auth_users_email", "email"),
        {"schema": "auth"},
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    google_sub = Column(String(255), unique=True, nullable=True)  # Google 계정 고유 ID(sub)
    email = Column(String(255), unique=True, nullable=False)
    name = Column(String(255), nullable=True)
    picture = Column(String(512), nullable=True)
    role = Column(String(16), nullable=False, default="viewer")   # 'master' | 'admin' | 'viewer'
    email_alerts = Column(Boolean, nullable=False, default=False)  # 이상감지 이메일 수신(마스터가 배정)
    requested_role = Column(String(16), nullable=True)            # 사용자의 권한 상승 요청(master 가 승인 시 해소)
    created_at = Column(DateTime, nullable=False, default=datetime.now)
    last_login_at = Column(DateTime, nullable=True)


class UserSite(Base):
    """viewer 의 사이트 배정 (다대다). master/admin 은 전 사이트라 행 없음 — viewer 만 기록.
    site_id 는 cameras.json 의 site (FK 아님 — config 파일 소스)."""
    __tablename__ = "user_sites"
    __table_args__ = (
        UniqueConstraint("user_id", "site_id", name="uq_user_site"),
        Index("ix_user_sites_user", "user_id"),
        {"schema": "auth"},
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("auth.users.id", ondelete="CASCADE"), nullable=False)
    site_id = Column(String(64), nullable=False)
