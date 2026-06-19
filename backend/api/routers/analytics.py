"""
분석 라우터 — Sprint 5 + Sprint 7.

엔드포인트:
  GET /api/v2/analytics/snapshots?camera_id=X&limit=N
  GET /api/v2/analytics/daily-pattern?[camera_id=X | site_id=Y]&days=N
  GET /api/v2/analytics/weekly-pattern?[camera_id=X | site_id=Y]&weeks=N   (Sprint 7)
  GET /api/v2/analytics/od-matrix?[camera_id=X | site_id=Y]&hours=N

Sprint 7 부터 모든 분석 endpoint 가 `camera_id` 또는 `site_id` 둘 중 하나로
스코프를 받는다 (XOR). 비전(다중 카메라가 한 부지를 커버하는 마이크로
부지 분석 서비스) 에 맞춰 부지 통합 시야와 카메라 단위 시야 모두 지원.
"""
from datetime import datetime, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.api.scope import resolve_camera_ids
from backend.api.auth import get_current_user, accessible_camera_ids
from backend.core.db import get_db
from backend.core import models

router = APIRouter(prefix="/api/v2/analytics", tags=["analytics"])


# ── Schemas ────────────────────────────────────────────────────────────────
class SnapshotPayload(BaseModel):
    timestamp: datetime
    camera_id: str
    people_avg: float
    people_max: int
    vehicles_avg: float
    vehicles_max: int
    people_in_delta: int
    people_out_delta: int
    vehicle_pass_delta: int
    congestion_avg: float
    fps_avg: float

    class Config:
        from_attributes = True


class HourlyBucket(BaseModel):
    hour_of_day: int
    people_avg: float
    vehicles_avg: float
    samples: int


class HourlyInOut(BaseModel):
    hour_of_day: int
    people_in_sum: int
    people_out_sum: int
    samples: int


class WeeklyCell(BaseModel):
    day_of_week: int  # 0=월 ~ 6=일 (DB 가 적재한 그대로)
    hour_of_day: int
    people_avg: float
    vehicles_avg: float
    samples: int


class ODCell(BaseModel):
    from_label: str
    to_label: str
    count: int


# ── Endpoints ──────────────────────────────────────────────────────────────
@router.get("/snapshots", response_model=List[SnapshotPayload])
def get_snapshots(
    camera_id: Optional[str] = None,
    # hours 지정 시 '최근 N시간' 시간창으로 필터한다 (ForecastCard 의 24h actual 곡선).
    # 행 수가 아니라 시간으로 의도를 표현 → FE 의 magic row-cap 결합 제거. limit 은 안전 상한.
    hours: Optional[int] = Query(None, ge=1, le=168),
    limit: int = Query(50, ge=1, le=2000),
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    """정제된 1분 스냅샷 — 최신순. hours 지정 시 최근 N시간만 (limit 은 안전 상한).
    viewer 는 접근 가능 카메라로 한정(camera_id 지정 시 그 카메라 site 검증)."""
    q = db.query(models.TrafficSnapshot)
    if camera_id:
        resolve_camera_ids(camera_id, None, user=user, db=db)  # 접근 검증(403)
        q = q.filter(models.TrafficSnapshot.camera_id == camera_id)
    else:
        # 무스코프 — viewer 는 접근 가능 카메라로, admin/master 는 전 카메라(no-op)
        q = q.filter(models.TrafficSnapshot.camera_id.in_(accessible_camera_ids(user, db)))
    if hours is not None:
        cutoff = datetime.now() - timedelta(hours=hours)
        q = q.filter(models.TrafficSnapshot.timestamp >= cutoff)
    return q.order_by(models.TrafficSnapshot.timestamp.desc()).limit(limit).all()


@router.get("/daily-pattern", response_model=List[HourlyBucket])
def get_daily_pattern(
    camera_id: Optional[str] = None,
    site_id: Optional[str] = None,
    days: int = Query(7, ge=1, le=90),
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    """
    시간대별 평균 패턴 — `hour_of_day` GROUP BY.
    site_id 모드에서는 부지 안 모든 카메라 평균이 한 곡선으로 합쳐진다.
    """
    camera_ids = resolve_camera_ids(camera_id, site_id, user=user, db=db)
    cutoff = datetime.now() - timedelta(days=days)
    rows = (
        db.query(
            models.TrafficSnapshot.hour_of_day.label("hour"),
            func.avg(models.TrafficSnapshot.people_avg).label("people"),
            func.avg(models.TrafficSnapshot.vehicles_avg).label("vehicles"),
            func.count().label("samples"),
        )
        .filter(models.TrafficSnapshot.camera_id.in_(camera_ids))
        .filter(models.TrafficSnapshot.timestamp >= cutoff)
        .group_by(models.TrafficSnapshot.hour_of_day)
        .order_by(models.TrafficSnapshot.hour_of_day)
        .all()
    )
    return [
        HourlyBucket(
            hour_of_day=int(r.hour),
            people_avg=float(r.people or 0),
            vehicles_avg=float(r.vehicles or 0),
            samples=int(r.samples),
        )
        for r in rows
    ]


@router.get("/hourly-in-out", response_model=List[HourlyInOut])
def get_hourly_in_out(
    camera_id: Optional[str] = None,
    site_id: Optional[str] = None,
    days: int = Query(7, ge=1, le=90),
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    """
    시간대별 사람 유입/유출 합계 — `hour_of_day` GROUP BY, in/out delta 의 SUM.
    교차로의 시간대별 유동 방향(유입 vs 유출) 경향을 본다.
    site_id 모드에서는 부지 안 모든 카메라의 in/out 이 합산된다.
    """
    camera_ids = resolve_camera_ids(camera_id, site_id, user=user, db=db)
    cutoff = datetime.now() - timedelta(days=days)
    rows = (
        db.query(
            models.TrafficSnapshot.hour_of_day.label("hour"),
            func.sum(models.TrafficSnapshot.people_in_delta).label("in_sum"),
            func.sum(models.TrafficSnapshot.people_out_delta).label("out_sum"),
            func.count().label("samples"),
        )
        .filter(models.TrafficSnapshot.camera_id.in_(camera_ids))
        .filter(models.TrafficSnapshot.timestamp >= cutoff)
        .group_by(models.TrafficSnapshot.hour_of_day)
        .order_by(models.TrafficSnapshot.hour_of_day)
        .all()
    )
    return [
        HourlyInOut(
            hour_of_day=int(r.hour),
            people_in_sum=int(r.in_sum or 0),
            people_out_sum=int(r.out_sum or 0),
            samples=int(r.samples),
        )
        for r in rows
    ]


@router.get("/weekly-pattern", response_model=List[WeeklyCell])
def get_weekly_pattern(
    camera_id: Optional[str] = None,
    site_id: Optional[str] = None,
    weeks: int = Query(4, ge=1, le=52),
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    """
    요일 × 시간대 평균 패턴 — `(day_of_week, hour_of_day)` GROUP BY.
    최대 7×24 = 168 행. heatmap 시각화용.
    빈 셀(samples=0)은 결과에 포함되지 않음 — frontend 에서 채워서 표시.
    """
    camera_ids = resolve_camera_ids(camera_id, site_id, user=user, db=db)
    cutoff = datetime.now() - timedelta(weeks=weeks)
    rows = (
        db.query(
            models.TrafficSnapshot.day_of_week.label("dow"),
            models.TrafficSnapshot.hour_of_day.label("hour"),
            func.avg(models.TrafficSnapshot.people_avg).label("people"),
            func.avg(models.TrafficSnapshot.vehicles_avg).label("vehicles"),
            func.count().label("samples"),
        )
        .filter(models.TrafficSnapshot.camera_id.in_(camera_ids))
        .filter(models.TrafficSnapshot.timestamp >= cutoff)
        .group_by(
            models.TrafficSnapshot.day_of_week,
            models.TrafficSnapshot.hour_of_day,
        )
        .order_by(
            models.TrafficSnapshot.day_of_week,
            models.TrafficSnapshot.hour_of_day,
        )
        .all()
    )
    return [
        WeeklyCell(
            day_of_week=int(r.dow),
            hour_of_day=int(r.hour),
            people_avg=float(r.people or 0),
            vehicles_avg=float(r.vehicles or 0),
            samples=int(r.samples),
        )
        for r in rows
    ]


@router.get("/od-matrix", response_model=List[ODCell])
def get_od_matrix(
    camera_id: Optional[str] = None,
    site_id: Optional[str] = None,
    hours: int = Query(24, ge=1, le=168),
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    """
    차량 OD 매트리스 — `(from_label, to_label)` GROUP BY 합계.
    site_id 모드에서는 부지 안 모든 카메라의 같은 라벨 OD 가 합산된다
    (라벨 네임스페이스가 카메라마다 다를 수 있는 점은 카메라 등록 시 정책).
    """
    camera_ids = resolve_camera_ids(camera_id, site_id, user=user, db=db)
    cutoff = datetime.now() - timedelta(hours=hours)
    rows = (
        db.query(
            models.VehicleFlow.from_label,
            models.VehicleFlow.to_label,
            func.sum(models.VehicleFlow.count).label("total"),
        )
        .filter(models.VehicleFlow.camera_id.in_(camera_ids))
        .filter(models.VehicleFlow.timestamp >= cutoff)
        .group_by(models.VehicleFlow.from_label, models.VehicleFlow.to_label)
        .order_by(models.VehicleFlow.from_label, models.VehicleFlow.to_label)
        .all()
    )
    return [
        ODCell(from_label=r.from_label, to_label=r.to_label, count=int(r.total or 0))
        for r in rows
    ]
