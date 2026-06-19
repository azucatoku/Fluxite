"""
날씨 feature 정렬 — 교통 시계열의 각 시점(ds)에 (site, timestamp) 근접 JOIN 으로
온도·강수를 부착. Prophet 의 외생 regressor(계절/날씨 패턴)용. 실패하면 None 을 반환해
호출자가 '날씨 미사용' 으로 안전 폴백하도록 한다(무인 운영 중 절대 죽지 않게).

timestamp 좌표계: traffic/weather 모두 KST-naive 로 적재되므로 같은 축에서 정렬된다.
"""
from __future__ import annotations

import datetime as dt
from typing import Optional, Tuple, List


def site_of_camera(camera_id: str) -> Optional[str]:
    from backend.core.config import load_config
    for c in load_config().cameras:
        if c.id == camera_id:
            return c.site_id
    return None


def weather_aligned(
    site_id: str,
    ds_list: list,
    db=None,
    tolerance_min: int = 40,
) -> Optional[Tuple[List[float], List[float]]]:
    """`ds_list`(datetime 들) 각각에 가장 가까운 weather_snapshots(같은 site)의
    (temperature, precipitation) 을 정렬해 (temp[], precip[]) 반환.

    - 근접 매칭(merge_asof nearest, tolerance_min 분). 미래/범위 밖은 마지막 값 forward-fill.
    - weather 데이터가 2건 미만이거나 정렬 실패 → None(날씨 미사용 폴백).
    """
    if not ds_list:
        return None
    try:
        import pandas as pd
    except ImportError:
        return None

    own = db is None
    if own:
        from backend.core.db import SessionLocal
        db = SessionLocal()
    try:
        from sqlalchemy import asc
        from backend.core.models import WeatherSnapshot

        lo = min(ds_list) - dt.timedelta(days=1)
        hi = max(ds_list) + dt.timedelta(hours=1)
        rows = (
            db.query(WeatherSnapshot.timestamp, WeatherSnapshot.temperature,
                     WeatherSnapshot.precipitation)
            .filter(WeatherSnapshot.site_id == site_id)
            .filter(WeatherSnapshot.timestamp >= lo, WeatherSnapshot.timestamp <= hi)
            .order_by(asc(WeatherSnapshot.timestamp))
            .all()
        )
        if len(rows) < 2:
            return None

        wdf = pd.DataFrame(rows, columns=["timestamp", "temp", "precip"])
        # 양쪽 키를 ns 정밀도로 통일 — merge_asof 는 dtype 이 같아야 함(DB=us, Prophet=ns 혼재 방지).
        wdf["timestamp"] = pd.to_datetime(wdf["timestamp"]).astype("datetime64[ns]")
        wdf = wdf.sort_values("timestamp")
        wdf["temp"] = pd.to_numeric(wdf["temp"], errors="coerce").ffill().bfill()
        wdf["precip"] = pd.to_numeric(wdf["precip"], errors="coerce").fillna(0.0)
        if wdf["temp"].isna().all():
            return None

        target = pd.DataFrame({"ds": pd.to_datetime(list(ds_list)).astype("datetime64[ns]")})
        order = target.index  # 원래 순서 보존
        target = target.sort_values("ds")
        merged = pd.merge_asof(
            target, wdf, left_on="ds", right_on="timestamp",
            direction="nearest", tolerance=pd.Timedelta(minutes=tolerance_min),
        )
        # tolerance 밖(미래 등)은 NaN → 마지막 알려진 값으로 채움
        merged["temp"] = merged["temp"].ffill().bfill()
        merged["precip"] = merged["precip"].fillna(0.0)
        merged.index = target.index
        merged = merged.reindex(order)  # 입력 ds_list 순서로 복원
        if merged["temp"].isna().any():
            return None
        return merged["temp"].astype(float).tolist(), merged["precip"].astype(float).tolist()
    except Exception as e:  # noqa: BLE001
        print(f"[weather_features] 정렬 실패(날씨 미사용): {e}")
        return None
    finally:
        if own:
            db.close()
