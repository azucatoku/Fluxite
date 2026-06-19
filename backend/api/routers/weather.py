"""
날씨 라우터 — site 위치별 적재된 날씨 조회 (weather_snapshots).

이상감지/예측에서 날씨를 feature 로 쓰기 위한 데이터. 프론트는 traffic 과
(site_id, timestamp) 근접 매칭해 함께 표시할 수 있다.
"""
from datetime import datetime, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.core.db import get_db
from backend.core import models
from backend.core.config import load_config
from backend.api.auth import get_current_user, accessible_site_ids

router = APIRouter(prefix="/api/v2/weather", tags=["weather"])


class WeatherPayload(BaseModel):
    timestamp: datetime
    site_id: str
    temperature: Optional[float] = None
    precipitation: Optional[float] = None
    rain: Optional[float] = None
    snowfall: Optional[float] = None
    weather_code: Optional[int] = None
    humidity: Optional[float] = None
    wind_speed: Optional[float] = None
    cloud_cover: Optional[float] = None

    class Config:
        from_attributes = True


class WeatherSiteInfo(BaseModel):
    site_id: str
    site_name: str
    latitude: float
    longitude: float
    label: str


@router.get("/sites", response_model=List[WeatherSiteInfo])
def weather_sites(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    """날씨가 적재되는 site(location 지정) 목록 + 좌표. viewer 는 배정 site 만."""
    allowed = accessible_site_ids(user, db)
    out: List[WeatherSiteInfo] = []
    for s in load_config().sites_with_location():
        if s.site_id not in allowed:
            continue
        loc = s.location
        out.append(WeatherSiteInfo(
            site_id=s.site_id, site_name=s.site_name,
            latitude=loc.latitude, longitude=loc.longitude, label=loc.label,
        ))
    return out


@router.get("", response_model=List[WeatherPayload])
def get_weather(
    site_id: Optional[str] = None,
    hours: int = Query(24, ge=1, le=720),
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    """site 의 최근 hours 시간 날씨. viewer 는 배정 site 로 한정(site_id 지정 시 접근 검증, 생략 시 자기 site)."""
    allowed = accessible_site_ids(user, db)
    cutoff = datetime.now() - timedelta(hours=hours)
    q = db.query(models.WeatherSnapshot).filter(models.WeatherSnapshot.timestamp >= cutoff)
    if site_id:
        if site_id not in allowed:
            raise HTTPException(status_code=403, detail="해당 부지에 대한 접근 권한이 없습니다")
        q = q.filter(models.WeatherSnapshot.site_id == site_id)
    else:
        q = q.filter(models.WeatherSnapshot.site_id.in_(allowed))
    return q.order_by(models.WeatherSnapshot.timestamp.desc()).limit(2000).all()
