"""
계절(시간대×요일유형) 베이스라인 이상감지 — 하루·요일 패턴을 반영.

기존 zscore 는 "현재값 vs 직전 1h 평균"이라 출근 급증을 정상인데 이상으로 오탐하고,
시간대/요일/날씨 맥락이 없었다. 이 감지기는 **같은 hour_of_day + 같은 요일유형(주중/주말)**의
과거 분포(PG traffic_snapshots) 대비 z-score 로 "이 시간대·요일 치고 비정상"을 판단한다.

표본 부족 시 단계적 폴백:
  L1 (hour_of_day × 주중/주말)  →  L2 (hour_of_day)  →  레거시 1h 롤링 z-score(zscore.py)
→ 데이터가 얇은 콜드스타트에도 안전(폴백)하고, 쌓일수록 자동으로 계절 베이스라인으로 승격.

날씨는 베이스라인 조건화 대신 설명에 부기(강수 중 등) — (hour×요일×날씨) 조건화는 데이터가
훨씬 더 모인 뒤 확장(과분할 방지). weather_snapshots 는 예측(Prophet regressor)에서 본격 사용.
"""
from __future__ import annotations

import datetime as dt
import statistics

from backend.core.ml_config import load_ml_config
from backend.analytics.anomaly.base import AnomalyDetector, AnomalyResult
from backend.analytics.anomaly.zscore import ZScoreDetector

# (Prometheus metric 라벨, traffic_snapshots 평균 컬럼)
_METRICS = [
    ("crosswalk_people_current", "people_avg"),
    ("crosswalk_vehicle_current", "vehicles_avg"),
]


class SeasonalAnomalyDetector(AnomalyDetector):
    @property
    def name(self) -> str:
        return "seasonal"

    def check_camera(self, camera_id: str) -> list[AnomalyResult]:
        ac = load_ml_config().anomaly
        if ac.mode == "rolling":
            return ZScoreDetector().check_camera(camera_id)

        from backend.core.db import SessionLocal
        from backend.core import models as M

        db = SessionLocal()
        try:
            latest = (
                db.query(M.TrafficSnapshot)
                .filter(M.TrafficSnapshot.camera_id == camera_id)
                .order_by(M.TrafficSnapshot.timestamp.desc())
                .first()
            )
            if latest is None:
                return []

            # 신선도 가드: 적재 지연/중단으로 latest 가 오래됐으면 과거 stale 값 비교를 피하고
            # 실시간 롤링(Prometheus current)으로 폴백 — stale 오탐/반복 발화 방지.
            now = dt.datetime.now()
            if (now - latest.timestamp) > dt.timedelta(minutes=ac.seasonal_recency_min):
                return ZScoreDetector().check_camera(camera_id)

            cutoff = now - dt.timedelta(days=ac.seasonal_lookback_days)
            hour = int(latest.hour_of_day)
            weekend = int(latest.is_weekend or 0)
            note = _weather_note(db, camera_id, latest.timestamp)

            detected: list[AnomalyResult] = []
            rolling_fallback_metrics: list[str] = []

            for prom_metric, col_name in _METRICS:
                col = getattr(M.TrafficSnapshot, col_name)
                current = float(getattr(latest, col_name) or 0.0)
                base = _baseline(db, M.TrafficSnapshot, camera_id, col, cutoff,
                                 latest.timestamp, hour, weekend, ac.seasonal_min_samples)
                if base is None:
                    rolling_fallback_metrics.append(prom_metric)
                    continue

                mean, std, n, ctx = base
                z = (current - mean) / std
                if abs(z) < ac.z_threshold:
                    continue
                direction = "급증" if z > 0 else "급감"
                pct = int(abs(current - mean) / max(mean, 1) * 100)
                msg = (f"{prom_metric} {direction} ({pct}%, {ctx} 기준): "
                       f"현재={current:.0f}, {hour}시 평균={mean:.1f}±{std:.1f}, z={z:.2f}, n={n}{note}")
                print(f"[anomaly][{camera_id}] {msg}")
                detected.append(AnomalyResult(
                    camera_id=camera_id, anomaly_type="seasonal", metric=prom_metric,
                    score=round(z, 3), current_value=current,
                    baseline_mean=round(mean, 2), baseline_stddev=round(std, 2),
                    description=msg,
                ))

            # 표본 부족한 metric 은 레거시 1h 롤링으로 폴백(콜드스타트 안전망)
            if rolling_fallback_metrics:
                for r in ZScoreDetector().check_camera(camera_id):
                    if r.metric in rolling_fallback_metrics:
                        detected.append(r)
            return detected
        finally:
            db.close()


def _baseline(db, TS, camera_id, col, cutoff, latest_ts, hour, weekend, min_samples):
    """L1 (hour×요일유형) → L2 (hour) 순으로 베이스라인(mean,std,n,context). 없으면 None."""
    def stats(query):
        vals = [float(v[0]) for v in query.all() if v[0] is not None]
        if len(vals) < min_samples:
            return None
        m = statistics.mean(vals)
        s = statistics.stdev(vals)  # 표본 표준편차(n-1; min_samples>=2 보장)
        # std floor — 저트래픽(심야 등) 버킷의 과소 std 로 z 가 폭주(오탐)하는 것 방지.
        s = max(s, abs(m) * 0.15, 0.5)
        return m, s, len(vals)

    base = (db.query(col)
            .filter(TS.camera_id == camera_id, TS.hour_of_day == hour,
                    TS.is_weekend == weekend, TS.timestamp >= cutoff, TS.timestamp < latest_ts))
    r = stats(base)
    if r:
        return (*r, "시간대×요일유형")
    base2 = (db.query(col)
             .filter(TS.camera_id == camera_id, TS.hour_of_day == hour,
                     TS.timestamp >= cutoff, TS.timestamp < latest_ts))
    r = stats(base2)
    if r:
        return (*r, "시간대")
    return None


_WET_CODES = {51, 53, 55, 61, 63, 65, 71, 73, 75, 80, 81, 82, 85, 86, 95, 96, 99}


def _weather_note(db, camera_id, at) -> str:
    """해당 시각 직전 날씨가 강수면 설명에 부기(베이스라인 조건화는 아직 안 함)."""
    try:
        from backend.analytics.weather_features import site_of_camera
        from backend.core.models import WeatherSnapshot
        site = site_of_camera(camera_id)
        if not site:
            return ""
        w = (db.query(WeatherSnapshot)
             .filter(WeatherSnapshot.site_id == site, WeatherSnapshot.timestamp <= at)
             .order_by(WeatherSnapshot.timestamp.desc()).first())
        if w and ((w.precipitation or 0) > 0.1 or (w.weather_code or 0) in _WET_CODES):
            return " · 강수 중"
    except Exception:
        pass
    return ""
