"""
사용자 관리 라우터 — Phase 3.5 (master 전용).

마스터가 인원을 관리: 역할(master/admin/viewer) 변경 + viewer 의 사이트 배정.
신규 Google 로그인은 viewer(권한 없음=배정 사이트 0)로 생성됨 → 여기서 사이트/역할 배정.

⚠️ .env(MASTER_EMAILS/ADMIN_EMAILS) 에 있는 이메일의 역할은 **로그인마다 재고정**된다 —
여기서 바꿔도 그 사용자가 재로그인하면 .env 값으로 돌아감(안내 필요).
"""
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.core.db import get_db
from backend.core.models import User, UserSite
from backend.api.auth import require_role, get_current_user, ROLE_LEVEL, master_count

router = APIRouter(prefix="/api/v2/users", tags=["users"],
                   dependencies=[Depends(require_role("master"))])

_VALID_ROLES = {"master", "admin", "viewer"}


class ManagedUser(BaseModel):
    id: int
    email: str
    name: Optional[str] = None
    picture: Optional[str] = None
    role: str
    email_alerts: bool = False
    requested_role: Optional[str] = None
    assigned_site_ids: List[str]
    last_login_at: Optional[datetime] = None
    created_at: Optional[datetime] = None


class UserUpdatePayload(BaseModel):
    role: Optional[str] = None
    site_ids: Optional[List[str]] = None
    email_alerts: Optional[bool] = None


def _to_payload(u: User, db: Session) -> ManagedUser:
    sids = [r[0] for r in db.query(UserSite.site_id).filter(UserSite.user_id == u.id).all()]
    return ManagedUser(
        id=u.id, email=u.email, name=u.name, picture=u.picture, role=u.role,
        email_alerts=u.email_alerts, requested_role=u.requested_role, assigned_site_ids=sids,
        last_login_at=u.last_login_at, created_at=u.created_at,
    )


@router.get("", response_model=List[ManagedUser])
def list_users(db: Session = Depends(get_db)):
    users = db.query(User).order_by(User.created_at.asc()).all()
    return [_to_payload(u, db) for u in users]


@router.put("/{user_id}", response_model=ManagedUser)
def update_user(
    user_id: int,
    payload: UserUpdatePayload,
    db: Session = Depends(get_db),
    me: User = Depends(get_current_user),
):
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=404, detail="사용자를 찾을 수 없습니다")

    if payload.role is not None:
        if payload.role not in _VALID_ROLES:
            raise HTTPException(status_code=422, detail=f"잘못된 역할: {payload.role}")
        # 자기 자신을 master 미만으로 강등 금지(자기잠금 방지)
        if user.id == me.id and ROLE_LEVEL[payload.role] < ROLE_LEVEL["master"]:
            raise HTTPException(status_code=400, detail="자신의 마스터 권한은 강등할 수 없습니다")
        # 마지막 마스터 강등 금지(시스템에 master 0명 = 관리 락아웃 방지) — self-delete 가드와 일관.
        if (user.role == "master" and ROLE_LEVEL[payload.role] < ROLE_LEVEL["master"]
                and master_count(db) <= 1):
            raise HTTPException(status_code=409, detail="마지막 마스터는 강등할 수 없습니다")
        user.role = payload.role
        user.requested_role = None  # 역할이 정해지면 보류 중 권한 요청 해소

    if payload.email_alerts is not None:
        user.email_alerts = payload.email_alerts

    if payload.site_ids is not None:
        # 사이트 배정 교체 (viewer 용 — admin/master 는 전 사이트라 무의미하지만 저장은 허용)
        db.query(UserSite).filter(UserSite.user_id == user.id).delete(synchronize_session=False)
        for sid in dict.fromkeys(payload.site_ids):  # 중복 제거, 순서 보존
            db.add(UserSite(user_id=user.id, site_id=sid))

    db.commit()
    db.refresh(user)
    return _to_payload(user, db)


@router.delete("/{user_id}", status_code=204)
def delete_user(user_id: int, db: Session = Depends(get_db),
                me: User = Depends(get_current_user)):
    if user_id == me.id:
        raise HTTPException(status_code=400, detail="자기 자신은 삭제할 수 없습니다")
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=404, detail="사용자를 찾을 수 없습니다")
    # 마지막 마스터 강제 탈퇴 금지(관리 락아웃 방지) — self-delete 가드와 일관.
    if user.role == "master" and master_count(db) <= 1:
        raise HTTPException(status_code=409, detail="마지막 마스터는 삭제할 수 없습니다")
    db.query(UserSite).filter(UserSite.user_id == user_id).delete(synchronize_session=False)
    db.delete(user)
    db.commit()
    return None
