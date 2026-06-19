"""
인증/인가 유틸 — Phase 3.

흐름: 프론트 GIS 버튼 → Google id_token(credential) → `verify_google_id_token`(google-auth, audience=
GOOGLE_CLIENT_ID 로 서명 검증, client secret 불필요) → User upsert → 앱 JWT(HS256, JWT_SECRET) →
**HttpOnly 쿠키**. 이후 요청은 쿠키로 `get_current_user`. mutation 은 `require_role("admin")`.

무거운/선택 의존성(pyjwt, google-auth)은 **함수 안에서 lazy-import** — 미설치 환경에서도 모듈 import
는 성공(런타임 호출 시에만 명확한 오류). 설치: pip install pyjwt google-auth.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta
from typing import Optional

from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from backend.core.db import get_db
from backend.core.models import User

COOKIE_NAME = "access_token"


# ── 설정 (호출 시점에 env 읽음 — db.py 와 동일 패턴) ──────────────────────────
def _google_client_id() -> str:
    cid = os.getenv("GOOGLE_CLIENT_ID")
    if not cid:
        raise HTTPException(status_code=500, detail="GOOGLE_CLIENT_ID 가 설정되지 않았습니다 (.env)")
    return cid


def _jwt_secret() -> str:
    sec = os.getenv("JWT_SECRET")
    if not sec:
        raise HTTPException(status_code=500, detail="JWT_SECRET 이 설정되지 않았습니다 (.env)")
    return sec


def _jwt_expire_hours() -> int:
    try:
        return int(os.getenv("JWT_EXPIRE_HOURS", "12"))
    except ValueError:
        return 12


def _cookie_secure() -> bool:
    return os.getenv("COOKIE_SECURE", "0") == "1"


def _email_set(var: str) -> set[str]:
    return {e.strip().lower() for e in os.getenv(var, "").split(",") if e.strip()}


def role_for_email(email: str) -> str | None:
    """.env 부트스트랩 역할: MASTER_EMAILS → master, ADMIN_EMAILS → admin, 그 외 None
    (None = .env 고정 아님 → DB 의 마스터 배정 역할을 따름, 신규는 viewer)."""
    e = email.lower()
    if e in _email_set("MASTER_EMAILS"):
        return "master"
    if e in _email_set("ADMIN_EMAILS"):
        return "admin"
    return None


# 역할 계층 — 높을수록 상위. require_role 은 "이상" 비교(master 는 admin 권한 포함).
ROLE_LEVEL = {"viewer": 0, "admin": 1, "master": 2}


# ── Google id_token 검증 ──────────────────────────────────────────────────────
def verify_google_id_token(credential: str) -> dict:
    """GIS credential(id_token) 검증 → {sub,email,name,picture}. 실패 401."""
    try:
        from google.oauth2 import id_token as google_id_token
        from google.auth.transport import requests as google_requests
    except ImportError:
        raise HTTPException(status_code=500,
                            detail="google-auth 미설치 (pip install google-auth)")
    try:
        info = google_id_token.verify_oauth2_token(
            credential, google_requests.Request(), _google_client_id()
        )
    except Exception as e:
        print(f"[auth] Google 토큰 검증 실패: {e}")  # 상세는 서버 로그만
        raise HTTPException(status_code=401, detail="Google 토큰 검증에 실패했습니다")
    if not info.get("email"):
        raise HTTPException(status_code=401, detail="이메일 정보가 없는 토큰입니다")
    if info.get("email_verified") is False:
        raise HTTPException(status_code=401, detail="이메일이 검증되지 않은 계정입니다")
    return {
        "sub": info.get("sub"),
        "email": info["email"],
        "name": info.get("name"),
        "picture": info.get("picture"),
    }


# ── 앱 JWT ────────────────────────────────────────────────────────────────────
def create_access_token(user: User) -> str:
    import jwt  # PyJWT
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "role": user.role,
        "exp": datetime.utcnow() + timedelta(hours=_jwt_expire_hours()),
        "iat": datetime.utcnow(),
    }
    return jwt.encode(payload, _jwt_secret(), algorithm="HS256")


def decode_token(token: str) -> dict:
    import jwt  # PyJWT
    try:
        return jwt.decode(token, _jwt_secret(), algorithms=["HS256"])
    except Exception as e:
        print(f"[auth] JWT decode 실패: {e}")  # 상세는 서버 로그만
        raise HTTPException(status_code=401, detail="세션이 유효하지 않습니다. 다시 로그인하세요")


# ── 쿠키 헬퍼 ─────────────────────────────────────────────────────────────────
def set_auth_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=_cookie_secure(),
        max_age=_jwt_expire_hours() * 3600,
        path="/",
    )


def clear_auth_cookie(response: Response) -> None:
    response.delete_cookie(key=COOKIE_NAME, path="/")


# ── 의존성 ────────────────────────────────────────────────────────────────────
def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """쿠키의 JWT → User. 없음/만료/무효 → 401."""
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="로그인이 필요합니다")
    payload = decode_token(token)
    user = db.query(User).filter(User.id == int(payload.get("sub", 0))).first()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="사용자를 찾을 수 없습니다")
    return user


def require_role(role: str):
    """역할 가드 dependency 팩토리(계층 — 상위 역할은 통과). 예: Depends(require_role('admin'))
    은 admin·master 통과, require_role('master') 는 master 만."""
    need = ROLE_LEVEL.get(role, 99)
    label = {"admin": "관리자", "master": "마스터"}.get(role, role)
    def _guard(user: User = Depends(get_current_user)) -> User:
        if ROLE_LEVEL.get(user.role, -1) < need:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                                detail=f"{label} 권한이 필요합니다")
        return user
    return _guard


def master_count(db: Session) -> int:
    """시스템의 master 사용자 수 — '마지막 마스터' 락아웃 방지 가드 공용(users/auth 라우터)."""
    return db.query(User).filter(User.role == "master").count()


# ── 사이트 스코프 접근 ────────────────────────────────────────────────────────
def accessible_site_ids(user: User, db: Session) -> set[str]:
    """이 사용자가 접근 가능한 site_id 집합. master/admin = 전 site, viewer = 배정 site."""
    if ROLE_LEVEL.get(user.role, 0) >= ROLE_LEVEL["admin"]:
        from backend.core.config import load_config
        cfg = load_config()
        sids = {s.site_id for s in cfg.sites} | {c.site_id for c in cfg.cameras}
        return sids
    from backend.core.models import UserSite
    rows = db.query(UserSite.site_id).filter(UserSite.user_id == user.id).all()
    return {r[0] for r in rows}


def accessible_camera_ids(user: User, db: Session) -> list[str]:
    """접근 가능한 site 에 속한 카메라 id 목록. 무스코프 조회(snapshots/anomalies)의 viewer 한정용
    (admin/master 는 전 카메라)."""
    from backend.core.config import load_config
    sids = accessible_site_ids(user, db)
    return [c.id for c in load_config().cameras if c.site_id in sids]


def assert_site_access(user: User, site_ids, db: Session) -> None:
    """요청 site_id(들)가 모두 접근 가능인지 검증. 아니면 403. (admin/master 는 항상 통과.)"""
    if ROLE_LEVEL.get(user.role, 0) >= ROLE_LEVEL["admin"]:
        return
    allowed = accessible_site_ids(user, db)
    want = {site_ids} if isinstance(site_ids, str) else set(site_ids)
    if not want.issubset(allowed):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="해당 부지에 대한 접근 권한이 없습니다")
