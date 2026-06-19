"""
Prophet 기반 시계열 예측 어댑터.

Prophet 의 강점:
  - 인자 거의 없이 동작 (changepoint_prior_scale 만 조절)
  - daily + weekly 계절성 자동 분해
  - 결측·이상치에 강건 (Bayesian 기반)
  - 결과를 trend + seasonality + noise 로 분해 가능 (해석성)

약점:
  - 비선형 외생 의존 (날씨, 사건) 약함 — 별도 regressor 로 추가해야 함
  - 데이터가 충분히 모이면 LSTM 보다 정확도 낮을 수 있음
"""
from __future__ import annotations

import os
import sys
import time
import requests

# 프로젝트 루트
_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if _root not in sys.path:
    sys.path.insert(0, _root)

from backend.analytics.forecast.base import ForecastAdapter, ForecastPoint, ForecastResult
from backend.core.ml_config import load_ml_config

PROM_URL = os.getenv("PROMETHEUS_URL", "http://localhost:9090")
MIN_POINTS = 50  # legacy 기본값 (실제로는 ml.json 의 forecast.min_points 사용)


def _prom_range(query: str, start: float, end: float, step: str = "300s") -> list:
    try:
        r = requests.get(f"{PROM_URL}/api/v1/query_range", params={
            "query": query, "start": start, "end": end, "step": step,
        }, timeout=10)
        r.raise_for_status()
        data = r.json()
        if data["status"] != "success" or not data["data"]["result"]:
            return []
        return data["data"]["result"][0]["values"]
    except Exception as e:
        print(f"[prophet] Prometheus 쿼리 실패: {e}")
        return []


class ProphetAdapter(ForecastAdapter):
    """Facebook Prophet 어댑터. 데이터 ~1주일치 이상 모이면 잘 동작."""

    def __init__(self,
                 changepoint_prior_scale: float | None = None,
                 daily_seasonality: bool | None = None,
                 weekly_seasonality: bool | None = None):
        # config/ml.json 의 forecast 섹션에서 기본값 로드. 인자를 명시하면 그 값이 우선
        # (None = config 값 사용). load_ml_config 는 예외를 던지지 않아 항상 안전.
        fc = load_ml_config().forecast
        self.changepoint_prior_scale = (
            fc.changepoint_prior_scale if changepoint_prior_scale is None else changepoint_prior_scale)
        self.daily_seasonality = (
            fc.daily_seasonality if daily_seasonality is None else daily_seasonality)
        self.weekly_seasonality = (
            fc.weekly_seasonality if weekly_seasonality is None else weekly_seasonality)
        self.training_window_days = fc.training_window_days
        self.min_points = fc.min_points
        self.horizon_hours = fc.horizon_hours
        # 계절성 게이팅 + 날씨 regressor 설정
        self.min_days_daily = fc.seasonality_min_days_daily
        self.min_days_weekly = fc.seasonality_min_days_weekly
        self.use_weather = fc.use_weather
        self.weather_min_days = fc.weather_min_days

    def _effective_seasonality(self, span_days: float) -> tuple[bool, bool]:
        """학습 데이터 span(일)에 따라 계절성 on/off — 짧은 데이터에 24h/주 주기를 억지로
        적합해 과적합하는 것을 방지. daily 는 2일+, weekly 는 14일+ 모여야 식별 가능."""
        daily = bool(self.daily_seasonality) and span_days >= self.min_days_daily
        weekly = bool(self.weekly_seasonality) and span_days >= self.min_days_weekly
        return daily, weekly

    @property
    def name(self) -> str:
        return "prophet"

    def predict_series(self, ts_train, y_train, ts_future, season_length):
        """백테스트용: 떼준 학습 시리즈로 Prophet 학습 → ts_future 예측."""
        try:
            import pandas as pd
            from prophet import Prophet
        except ImportError as e:
            print(f"[prophet] predict_series 미설치: {e}")
            return None
        if len(y_train) < 2:
            return None
        try:
            df = pd.DataFrame({"ds": pd.to_datetime(list(ts_train)), "y": [float(v) for v in y_train]})
            span_days = (df["ds"].max() - df["ds"].min()).total_seconds() / 86400.0
            daily, weekly = self._effective_seasonality(span_days)
            model = Prophet(
                daily_seasonality=daily,
                weekly_seasonality=weekly,
                changepoint_prior_scale=self.changepoint_prior_scale,
            )
            model.fit(df)
            future = pd.DataFrame({"ds": pd.to_datetime(list(ts_future))})
            fc = model.predict(future)
            return [max(float(v), 0.0) for v in fc["yhat"].tolist()]
        except Exception as e:
            print(f"[prophet] predict_series 실패: {e}")
            return None

    def fit_predict(self,
                    camera_id: str,
                    metric: str = "crosswalk_people_current",
                    hours_ahead: int | None = None) -> ForecastResult | None:
        # Prophet import 는 지연 (conda 환경 무거움)
        try:
            import pandas as pd
            from prophet import Prophet
        except ImportError as e:
            print(f"[prophet] Prophet 미설치: {e}")
            return None

        if hours_ahead is None:
            hours_ahead = self.horizon_hours

        now = time.time()
        start = now - self.training_window_days * 86400  # ml.json: training_window_days
        query = f'{metric}{{camera_id="{camera_id}"}}'
        values = _prom_range(query, start, now, step="300s")

        if len(values) < self.min_points:
            print(f"[prophet] 데이터 부족: {len(values)}건 (최소 {self.min_points}건 필요)")
            return None

        df = pd.DataFrame(values, columns=["ds", "y"])
        # Prometheus 는 epoch UTC. archiver/scheduler/snapshots.timestamp 가 모두
        # KST naive datetime 으로 적재되므로 forecast 의 ds 도 KST naive 로 맞춤
        # (frontend 의 `new Date(p.ds)` 가 local 로 해석 → ForecastCard 가
        # actual + forecast 를 같은 좌표계에서 그림). 이 변환을 빠뜨리면 9시간
        # 어긋남 발생.
        df["ds"] = (
            pd.to_datetime(df["ds"], unit="s", utc=True)
            .dt.tz_convert("Asia/Seoul")
            .dt.tz_localize(None)
        )
        df["y"] = df["y"].astype(float)

        # 계절성 게이팅(데이터 span 기준 daily/weekly on/off)
        span_days = (df["ds"].max() - df["ds"].min()).total_seconds() / 86400.0
        daily, weekly = self._effective_seasonality(span_days)
        model = Prophet(
            daily_seasonality=daily,
            weekly_seasonality=weekly,
            changepoint_prior_scale=self.changepoint_prior_scale,
        )

        # 날씨 regressor(온도·강수) — 충분한 기간 + 날씨 변동이 있을 때만. 미래는 forward-fill.
        weather_used = False
        if self.use_weather and span_days >= self.weather_min_days:
            from backend.analytics.weather_features import site_of_camera, weather_aligned
            site_id = site_of_camera(camera_id)
            wx = weather_aligned(site_id, df["ds"].tolist()) if site_id else None
            if wx is not None:
                df["temp"], df["precip"] = wx
                if (df["temp"].std() or 0) > 1e-6 or (df["precip"].std() or 0) > 1e-6:
                    model.add_regressor("temp")
                    model.add_regressor("precip")
                    weather_used = True
                else:  # 변동 없음 → 무의미, 스킵
                    df = df.drop(columns=["temp", "precip"])

        fit_start = time.time()
        model.fit(df)
        fit_seconds = time.time() - fit_start

        periods = hours_ahead * 12  # 5분 간격
        future = model.make_future_dataframe(periods=periods, freq="5min")
        if weather_used:
            from backend.analytics.weather_features import site_of_camera, weather_aligned
            fx = weather_aligned(site_of_camera(camera_id), future["ds"].tolist())
            if fx is not None:
                future["temp"], future["precip"] = fx
            else:  # 미래 날씨 정렬 실패 → 마지막 값 상수로(예측은 유효)
                future["temp"] = float(df["temp"].iloc[-1])
                future["precip"] = float(df["precip"].iloc[-1])
        forecast = model.predict(future)

        cutoff = df["ds"].max()
        future_only = forecast[forecast["ds"] > cutoff][["ds", "yhat", "yhat_lower", "yhat_upper"]]

        points = [
            ForecastPoint(
                timestamp=row.ds.isoformat(),
                value=round(max(row.yhat, 0), 1),
                lower=round(max(row.yhat_lower, 0), 1),
                upper=round(max(row.yhat_upper, 0), 1),
            )
            for row in future_only.itertuples()
        ]
        return ForecastResult(
            model_name=self.name,
            metric=metric,
            camera_id=camera_id,
            horizon_hours=hours_ahead,
            forecast=points,
            fit_metadata={
                "n_train_points": len(df),
                "fit_seconds": round(fit_seconds, 2),
                "changepoint_prior_scale": self.changepoint_prior_scale,
                "span_days": round(span_days, 2),
                "daily_seasonality": daily,
                "weekly_seasonality": weekly,
                "weather_regressor": weather_used,
            },
        )


# Legacy 함수 API — 기존 호출자(API, 스크립트)와 호환
def predict_traffic(hours_ahead: int = 6,
                    metric: str = "crosswalk_people_current",
                    camera_id: str = "intersection_01") -> dict | None:
    adapter = ProphetAdapter()
    result = adapter.fit_predict(camera_id=camera_id, metric=metric, hours_ahead=hours_ahead)
    if result is None:
        return None
    return {
        "metric": metric,
        "model": result.model_name,
        "forecast": [
            {"timestamp": p.timestamp, "value": p.value,
             "lower": p.lower, "upper": p.upper}
            for p in result.forecast
        ],
    }


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser("Prophet 예측")
    parser.add_argument("--camera-id", default="intersection_01")
    parser.add_argument("--metric", default="crosswalk_people_current")
    parser.add_argument("--hours", type=int, default=6)
    args = parser.parse_args()

    adapter = ProphetAdapter()
    r = adapter.fit_predict(args.camera_id, args.metric, args.hours)
    if r is None:
        print("[prophet] 예측 불가")
    else:
        print(f"[prophet] {args.metric} 향후 {args.hours}h "
              f"({len(r.forecast)} 포인트, fit={r.fit_metadata['fit_seconds']}s)")
