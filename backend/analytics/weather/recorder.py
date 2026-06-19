"""
날씨 적재 — WeatherObs → weather_snapshots (멱등). location 이 지정된 site 마다.

  - record_current : 현재 날씨 1점씩 (scheduler 가 매 10분 호출)
  - backfill       : 최근 N일 시간별 소급 적재 (보관한 42h 베이스라인에 날씨 채우기)

멱등성: (site_id, timestamp) 가 이미 있으면 skip. timestamp 는 Open-Meteo 관측 시각
(현지 naive) — 같은 관측을 두 번 받아도 자동 dedup.
"""
from __future__ import annotations

from datetime import datetime

from backend.core.config import load_config
from backend.core.db import SessionLocal
from backend.core.models import WeatherSnapshot
from backend.analytics.weather import openmeteo as om


def _insert(db, site_id: str, obs: "om.WeatherObs") -> bool:
    """upsert — (site_id, timestamp) 있으면 값 갱신(컬럼 추가/보정 대응), 없으면 insert.
    신규 insert 일 때만 True (라이브 적재 카운트가 새 행만 세도록)."""
    row = (db.query(WeatherSnapshot)
           .filter(WeatherSnapshot.site_id == site_id,
                   WeatherSnapshot.timestamp == obs.timestamp)
           .first())
    is_new = row is None
    if is_new:
        row = WeatherSnapshot(timestamp=obs.timestamp, site_id=site_id, source="open-meteo")
        db.add(row)
    row.temperature = obs.temperature
    row.precipitation = obs.precipitation
    row.rain = obs.rain
    row.snowfall = obs.snowfall
    row.weather_code = obs.weather_code
    row.humidity = obs.humidity
    row.wind_speed = obs.wind_speed
    row.cloud_cover = obs.cloud_cover
    return is_new


def record_current(db=None) -> int:
    """location 이 지정된 모든 site 의 현재 날씨 1점씩 적재. 적재된 행 수 반환."""
    own = db is None
    db = db or SessionLocal()
    n = 0
    try:
        for s in load_config().sites_with_location():
            loc = s.location
            obs = om.fetch_current(loc.latitude, loc.longitude, loc.timezone)
            if obs and _insert(db, s.site_id, obs):
                n += 1
        db.commit()
    finally:
        if own:
            db.close()
    return n


def backfill(past_days: int = 3, db=None,
             start: datetime | None = None, end: datetime | None = None) -> int:
    """모든 위치 site 의 최근 past_days 시간별 날씨 소급 적재. 적재된 행 수 반환.
    start/end(현지 naive)를 주면 그 범위만 적재 — 보관한 Segment A 구간과 일관되게 한정."""
    own = db is None
    db = db or SessionLocal()
    n = 0
    try:
        for s in load_config().sites_with_location():
            loc = s.location
            obs_list = om.fetch_recent_hourly(loc.latitude, loc.longitude,
                                              loc.timezone, past_days=past_days)
            site_n = 0
            for o in obs_list:
                if start and o.timestamp < start:
                    continue
                if end and o.timestamp > end:
                    continue
                if _insert(db, s.site_id, o):
                    site_n += 1
            n += site_n
            print(f"[weather] backfill {s.site_id}: {site_n} 시간 적재 (조회 {len(obs_list)})")
        db.commit()
    finally:
        if own:
            db.close()
    return n


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser("날씨 적재")
    p.add_argument("--backfill", type=int, metavar="DAYS",
                   help="최근 N일 시간별 소급 적재")
    args = p.parse_args()
    if args.backfill:
        total = backfill(past_days=args.backfill)
        print(f"[weather] 소급 적재 완료 — 총 {total} 행")
    else:
        n = record_current()
        print(f"[weather] 현재 날씨 {n} 행 적재")
