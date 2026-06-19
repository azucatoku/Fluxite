"""
인증 라우터 — Phase 3 (public, RBAC 가드 없음).

POST /auth/google   : GIS credential(id_token) → 검증 → User upsert → HttpOnly 쿠키 + user 반환
GET  /auth/me       : 쿠키의 현재 user (세션 복원)
POST /auth/logout   : 쿠키 삭제
"""
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.core.db import get_db
from backend.core.models import User, UserSite
from backend.api.auth import (
    verify_google_id_token,
    create_access_token,
    set_auth_cookie,
    clear_auth_cookie,
    get_current_user,
    role_for_email,
    accessible_site_ids,
    master_count,
    ROLE_LEVEL,
)

router = APIRouter(prefix="/api/v2/auth", tags=["auth"])


class GoogleLoginPayload(BaseModel):
    credential: str  # GIS id_token


class UserPayload(BaseModel):
    id: int
    email: str
    name: Optional[str] = None
    picture: Optional[str] = None
    role: str

    class Config:
        from_attributes = True


@router.post("/google", response_model=UserPayload)
def google_login(payload: GoogleLoginPayload, response: Response, db: Session = Depends(get_db)):
    """GIS id_token 검증 → User upsert(role 은 ADMIN_EMAILS 로 결정) → 앱 JWT 쿠키 발급."""
    info = verify_google_id_token(payload.credential)
    bootstrap_role = role_for_email(info["email"])  # master/admin (.env 고정) 또는 None

    user = (
        db.query(User)
        .filter((User.google_sub == info["sub"]) | (User.email == info["email"]))
        .first()
    )
    now = datetime.now()
    if user is None:
        # 신규: .env 고정 역할 또는 viewer(권한 없음 — 마스터 배정 대기)
        user = User(
            google_sub=info["sub"], email=info["email"], name=info.get("name"),
            picture=info.get("picture"), role=bootstrap_role or "viewer",
            created_at=now, last_login_at=now,
        )
        db.add(user)
    else:
        # 기존: 프로필 갱신 + sub 보정. role 은 .env 고정이면 재고정, 아니면 마스터가 배정한 DB role 유지.
        user.google_sub = info["sub"] or user.google_sub
        user.name = info.get("name") or user.name
        user.picture = info.get("picture") or user.picture
        if bootstrap_role is not None:
            user.role = bootstrap_role
        user.last_login_at = now
    db.commit()
    db.refresh(user)

    token = create_access_token(user)
    set_auth_cookie(response, token)
    return user


@router.get("/me", response_model=UserPayload)
def me(user: User = Depends(get_current_user)):
    return user


@router.post("/logout")
def logout(response: Response):
    clear_auth_cookie(response)
    return {"status": "ok"}


# ── 내 계정 (self-service, 로그인 필수·master 아님) ──────────────────────────
class AccountProfile(BaseModel):
    id: int
    email: str
    name: Optional[str] = None
    picture: Optional[str] = None
    role: str
    email_alerts: bool = False
    requested_role: Optional[str] = None
    assigned_site_ids: List[str] = []
    created_at: Optional[datetime] = None
    last_login_at: Optional[datetime] = None


class RoleRequestPayload(BaseModel):
    requested_role: Optional[str] = None  # None = 요청 취소


@router.get("/account", response_model=AccountProfile)
def my_account(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """내 프로필 + 권한 + (viewer)배정 사이트 + 권한요청 상태."""
    sids = sorted(accessible_site_ids(user, db))
    return AccountProfile(
        id=user.id, email=user.email, name=user.name, picture=user.picture, role=user.role,
        email_alerts=user.email_alerts, requested_role=user.requested_role,
        assigned_site_ids=sids, created_at=user.created_at, last_login_at=user.last_login_at,
    )


@router.post("/account/request-role", response_model=AccountProfile)
def request_role(payload: RoleRequestPayload, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    """권한 상승 요청(현재보다 높은 역할만). None 이면 요청 취소."""
    req = payload.requested_role
    if req is not None:
        if req not in ROLE_LEVEL:
            raise HTTPException(status_code=422, detail=f"잘못된 역할: {req}")
        if ROLE_LEVEL[req] <= ROLE_LEVEL.get(user.role, 0):
            raise HTTPException(status_code=400, detail="현재보다 높은 권한만 요청할 수 있습니다")
    user.requested_role = req
    db.commit()
    db.refresh(user)
    sids = sorted(accessible_site_ids(user, db))
    return AccountProfile(
        id=user.id, email=user.email, name=user.name, picture=user.picture, role=user.role,
        email_alerts=user.email_alerts, requested_role=user.requested_role,
        assigned_site_ids=sids, created_at=user.created_at, last_login_at=user.last_login_at,
    )


@router.delete("/account", status_code=204)
def delete_account(response: Response, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    """본인 탈퇴. 마지막 마스터는 차단(시스템에 master 0 방지)."""
    if user.role == "master" and master_count(db) <= 1:
        raise HTTPException(status_code=409, detail="마지막 마스터는 탈퇴할 수 없습니다")
    db.query(UserSite).filter(UserSite.user_id == user.id).delete(synchronize_session=False)
    db.delete(user)
    db.commit()
    clear_auth_cookie(response)
    return None
