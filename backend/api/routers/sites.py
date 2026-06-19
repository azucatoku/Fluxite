"""
부지 (site) 라우터 — Sprint 5 (GET) + v4 Phase 1 (Site 1급화: CRUD + 위치).

비전: 여러 카메라가 한 부지를 커버하는 군중 트래킹 서비스. Site 가 1급 객체 —
위치(날씨·향후 정밀 좌표) 와 모델 1세트가 site 에 붙는다. Frontend 는 사이트를 먼저
선택하고(`/sites`) 사이트 컨텍스트 안에서 대시보드·카메라·분석·모델을 본다.

site 정의의 진실의 원천 = cameras.json 의 `sites` 블록(이름+위치). 카메라는 site_id 로
이 site 를 참조. 쓰기는 cameras 라우터와 같은 파일을 만지므로 공용 락(_config_write)으로
직렬화하고, AppConfig 재구성 시 `sites=` 와 `cameras=` 를 항상 함께 보존한다.
"""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.core.config import (
    AppConfig,
    SiteConfig,
    SiteLocation,
    load_config,
)
from backend.core.db import get_db
from backend.core.models import User
from backend.api.routers._config_write import with_config_lock, commit
from backend.api.auth import require_role, get_current_user, accessible_site_ids

router = APIRouter(prefix="/api/v2", tags=["sites"])


# ── Payloads ────────────────────────────────────────────────────────────────
class CameraBrief(BaseModel):
    id: str
    name: str
    site_id: str
    site_name: str
    source: str
    stream_origin: str


class SiteLocationPayload(BaseModel):
    latitude: float
    longitude: float
    label: str = ""
    timezone: str = "Asia/Seoul"


class SitePayload(BaseModel):
    site_id: str
    site_name: str
    location: Optional[SiteLocationPayload] = None
    cameras: List[CameraBrief]
    camera_count: int


class SiteCreatePayload(BaseModel):
    site_id: str = Field(..., min_length=1, max_length=64)
    site_name: str = Field("", max_length=128)
    location: Optional[SiteLocationPayload] = None


class SiteUpdatePayload(BaseModel):
    """site_name / location 만 편집 가능. site_id 는 불변(카메라·DB·Prometheus 가 FK 로 참조)."""
    site_name: Optional[str] = None
    location: Optional[SiteLocationPayload] = None


# ── helpers ─────────────────────────────────────────────────────────────────
def _cameras_of(cfg: AppConfig, site_id: str) -> List[CameraBrief]:
    return [
        CameraBrief(
            id=cam.id,
            name=cam.name,
            site_id=cam.site_id,
            site_name=cam.site_name or cam.site_id,
            source=cam.source,
            stream_origin=cam.stream_origin,
        )
        for cam in cfg.cameras
        if cam.site_id == site_id
    ]


def _loc_payload(loc: Optional[SiteLocation]) -> Optional[SiteLocationPayload]:
    if loc is None:
        return None
    return SiteLocationPayload(
        latitude=loc.latitude, longitude=loc.longitude,
        label=loc.label, timezone=loc.timezone,
    )


def _site_payload(cfg: AppConfig, site_id: str, site_name: str,
                  loc: Optional[SiteLocation]) -> SitePayload:
    cams = _cameras_of(cfg, site_id)
    return SitePayload(
        site_id=site_id,
        site_name=site_name or site_id,
        location=_loc_payload(loc),
        cameras=cams,
        camera_count=len(cams),
    )


def _ordered_site_ids(cfg: AppConfig) -> List[str]:
    """cfg.sites(명시·위치 포함) 먼저, 그다음 카메라가 참조하지만 sites 블록에 없는 site_id
    를 카메라 등장 순서로. 0대 site(위치만 있는)도 포함."""
    order: List[str] = [s.site_id for s in cfg.sites]
    seen = set(order)
    for cam in cfg.cameras:
        if cam.site_id not in seen:
            order.append(cam.site_id)
            seen.add(cam.site_id)
    return order


def _name_for(cfg: AppConfig, site_id: str) -> str:
    s = cfg.site(site_id)
    if s and s.site_name:
        return s.site_name
    for cam in cfg.cameras:
        if cam.site_id == site_id and cam.site_name:
            return cam.site_name
    return site_id


# ── Read ────────────────────────────────────────────────────────────────────
@router.get("/sites", response_model=List[SitePayload])
def list_sites(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """접근 가능한 site 목록 (master/admin=전체, viewer=배정 site). 위치 포함, 0대 site 포함."""
    cfg = load_config()
    allowed = accessible_site_ids(user, db)
    out: List[SitePayload] = []
    for sid in _ordered_site_ids(cfg):
        if sid not in allowed:
            continue
        s = cfg.site(sid)
        out.append(_site_payload(cfg, sid, _name_for(cfg, sid), s.location if s else None))
    return out


@router.get("/sites/{site_id}", response_model=SitePayload)
def get_site(site_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    cfg = load_config()
    s = cfg.site(site_id)
    has_cameras = any(cam.site_id == site_id for cam in cfg.cameras)
    if s is None and not has_cameras:
        raise HTTPException(status_code=404, detail=f"site '{site_id}' 를 찾을 수 없습니다")
    if site_id not in accessible_site_ids(user, db):
        raise HTTPException(status_code=403, detail="해당 부지에 대한 접근 권한이 없습니다")
    return _site_payload(cfg, site_id, _name_for(cfg, site_id), s.location if s else None)


# ── Create / Update / Delete (v4 Phase 1) ───────────────────────────────────
@router.post("/sites", response_model=SitePayload, status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(require_role("admin"))])
@with_config_lock
def create_site(payload: SiteCreatePayload):
    cfg = load_config()
    # sites 블록 + 카메라가 참조하는 site_id 둘 다 검사 (enriched GET /sites 가 보여주는 것과 일치).
    referenced = any(cam.site_id == payload.site_id for cam in cfg.cameras)
    if cfg.site(payload.site_id) is not None or referenced:
        raise HTTPException(status_code=409, detail=f"site id '{payload.site_id}' 가 이미 존재합니다")

    loc = None
    if payload.location is not None:
        loc = SiteLocation(**payload.location.model_dump())
    new_site = SiteConfig(
        site_id=payload.site_id,
        site_name=payload.site_name or payload.site_id,
        location=loc,
    )
    commit(AppConfig(metrics_port=cfg.metrics_port, sites=[*cfg.sites, new_site], cameras=cfg.cameras))
    new_cfg = load_config()
    return _site_payload(new_cfg, new_site.site_id, new_site.site_name, new_site.location)


@router.put("/sites/{site_id}", response_model=SitePayload,
            dependencies=[Depends(require_role("admin"))])
@with_config_lock
def update_site(site_id: str, payload: SiteUpdatePayload):
    cfg = load_config()
    existing = cfg.site(site_id)
    has_cameras = any(cam.site_id == site_id for cam in cfg.cameras)
    if existing is None and not has_cameras:
        raise HTTPException(status_code=404, detail=f"site '{site_id}' 를 찾을 수 없습니다")

    fields = payload.model_dump(exclude_unset=True)

    # 갱신될 site_name / location 계산. site_name 미지정 시 현재 유효 이름(_name_for: sites 블록
    # 또는 카메라 denormalized) 보존 — 카메라만 참조하던 site 를 위치만 수정할 때 이름이 site_id 로
    # 덮어써지지 않도록.
    new_name = (fields["site_name"] if "site_name" in fields else _name_for(cfg, site_id)) or site_id
    if "location" in fields:
        new_loc = SiteLocation(**payload.location.model_dump()) if payload.location is not None else None
    else:
        new_loc = existing.location if existing else None

    updated_site = SiteConfig(site_id=site_id, site_name=new_name, location=new_loc)

    # sites 블록에 없던(카메라만 참조하던) site 면 새로 추가, 있으면 교체
    if existing is None:
        new_sites = [*cfg.sites, updated_site]
    else:
        new_sites = [updated_site if s.site_id == site_id else s for s in cfg.sites]

    # site_name 변경 시 자식 카메라의 denormalized site_name 도 cascade (라벨 desync 방지)
    if "site_name" in fields:
        new_cameras = [
            cam.model_copy(update={"site_name": new_name}) if cam.site_id == site_id else cam
            for cam in cfg.cameras
        ]
    else:
        new_cameras = cfg.cameras

    commit(AppConfig(metrics_port=cfg.metrics_port, sites=new_sites, cameras=new_cameras))
    new_cfg = load_config()
    return _site_payload(new_cfg, site_id, new_name, new_loc)


@router.delete("/sites/{site_id}", status_code=status.HTTP_204_NO_CONTENT,
               dependencies=[Depends(require_role("admin"))])
@with_config_lock
def delete_site(site_id: str):
    cfg = load_config()
    orphan_ids = [cam.id for cam in cfg.cameras if cam.site_id == site_id]
    if orphan_ids:
        raise HTTPException(
            status_code=409,
            detail=f"이 부지에 카메라가 있어 삭제할 수 없습니다. 먼저 이동/삭제하세요: {orphan_ids}",
        )
    if cfg.site(site_id) is None:
        raise HTTPException(status_code=404, detail=f"site '{site_id}' 를 찾을 수 없습니다")

    remaining = [s for s in cfg.sites if s.site_id != site_id]
    commit(AppConfig(metrics_port=cfg.metrics_port, sites=remaining, cameras=cfg.cameras))
    return None
