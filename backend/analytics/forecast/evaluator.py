"""
ForecastAdapter 비교 평가.

여러 어댑터의 hold-out back-test 결과를 한 번에 비교 (MAPE / RMSE).
Sprint 4 에서는 인터페이스만. 1주일치 데이터 모이면 SARIMA / Naive seasonal
어댑터를 추가하면서 활성화.

사용 예 (1주일치 모인 후):
    from backend.analytics.forecast.prophet_predictor import ProphetAdapter
    # from backend.analytics.forecast.sarima_predictor import SarimaAdapter      # 미정
    # from backend.analytics.forecast.baseline_seasonal import NaiveSeasonal     # 미정

    adapters = [ProphetAdapter()]
    compare = evaluate(adapters, camera_id="intersection_01", horizon_hours=6)
    print(compare)  # {"prophet": {"mape": ..., "rmse": ...}}
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import asc

from backend.analytics.forecast.base import ForecastAdapter, ForecastResult
from backend.analytics.forecast.registry import available_adapters
from backend.core.db import SessionLocal
from backend.core import models as _models
from backend.core.ml_config import load_ml_config

# 백테스트 설정 — 전 모델 동일 조건.
_METRIC_COLUMN = {
    "crosswalk_people_current": "people_avg",
    "crosswalk_vehicle_current": "vehicles_avg",
}
_RESAMPLE = "10min"          # 1분 행 → 10분 평균 (SARIMA 속도 + 잡음 완화)
_STEPS_PER_HOUR = 6          # 10분 그리드: 시간당 6 스텝
_SEASON_LENGTH = 144         # 10분 그리드: 하루 = 144 스텝


@dataclass
class BacktestScore:
    model_name: str
    mape: float
    rmse: float
    train_points: int
    test_points: int
    fit_seconds: float


def _mape(actual: list[float], predicted: list[float]) -> float:
    """Mean Absolute Percentage Error."""
    if not actual:
        return float("inf")
    errs = []
    for a, p in zip(actual, predicted):
        if a == 0:
            continue
        errs.append(abs((a - p) / a))
    if not errs:
        return float("inf")
    return sum(errs) / len(errs) * 100


def _rmse(actual: list[float], predicted: list[float]) -> float:
    if not actual:
        return float("inf")
    sq = [(a - p) ** 2 for a, p in zip(actual, predicted)]
    if not sq:  # predicted 가 비었거나 짧아 zip 결과가 0쌍 → 0/0 방지 (_mape 와 동일 가드)
        return float("inf")
    return math.sqrt(sum(sq) / len(sq))


def evaluate(adapters: list[ForecastAdapter],
             camera_id: str,
             metric: str = "crosswalk_people_current",
             horizon_hours: int = 6) -> dict[str, dict]:
    """
    각 어댑터의 back-test 결과를 비교. 어댑터의 evaluate_backtest() 가 None 을
    반환하면 (구현 안 함) 그 모델은 결과에서 빠짐.

    NOTE: Sprint 4 시점에는 evaluate_backtest() 가 모두 None 기본. 실제 비교는
    어댑터별로 구현 후 데이터가 충분히 모이면 활성화.
    """
    results: dict[str, dict] = {}
    for adapter in adapters:
        score = adapter.evaluate_backtest(camera_id=camera_id,
                                          metric=metric,
                                          horizon_hours=horizon_hours)
        if score is None:
            print(f"[evaluator] {adapter.name}: back-test 미구현 — skip")
            continue
        results[adapter.name] = score
    return results


def _load_grid(db, camera_id: str, metric: str):
    """PG traffic_snapshots → 등간격(_RESAMPLE) 시리즈. 데이터 없으면 None."""
    import pandas as pd

    col = _METRIC_COLUMN.get(metric)
    if col is None:
        return None
    rows = (
        db.query(_models.TrafficSnapshot.timestamp, getattr(_models.TrafficSnapshot, col))
        .filter(_models.TrafficSnapshot.camera_id == camera_id)
        .order_by(asc(_models.TrafficSnapshot.timestamp))
        .all()
    )
    if not rows:
        return None
    s = pd.Series(
        [float(r[1]) if r[1] is not None else float("nan") for r in rows],
        index=pd.to_datetime([r[0] for r in rows]),
        dtype=float,
    )
    # 10분 평균 그리드 + 내부 **짧은** 결측만 보간(limit). 긴 공백(정전·장애)을 선형 램프로
    # 채우면 가짜 학습데이터가 백테스트를 편향 → limit 으로 1시간(6 스텝)까지만 채우고 나머지
    # 긴 공백은 NaN 유지 후 dropna(가짜 데이터 주입 방지).
    s = s.resample(_RESAMPLE).mean().interpolate(limit=6, limit_direction="both").dropna()
    return s


def backtest(camera_id: str,
             metric: str = "crosswalk_people_current",
             horizon_hours: int = 6,
             db=None) -> list[BacktestScore]:
    """
    한 카메라·metric 에 대해 **동일 train/test split** 으로 가용 어댑터 전체를 백테스트.
    마지막 horizon 을 test 로 hold-out → 각 어댑터 predict_series(train) → MAPE/RMSE.
    데이터 부족(< min_points)·예측 실패 어댑터는 제외. 추천 = MAPE 최소(호출자 판단).
    """
    own = db is None
    if own:
        db = SessionLocal()
    try:
        grid = _load_grid(db, camera_id, metric)
        if grid is None or len(grid) == 0:
            return []
        min_points = load_ml_config().forecast.min_points
        test_steps = max(1, horizon_hours * _STEPS_PER_HOUR)
        if len(grid) <= test_steps + min_points:
            return []  # 학습+테스트 분리에 데이터 부족

        train = grid.iloc[:-test_steps]
        test = grid.iloc[-test_steps:]
        ts_train = list(train.index)
        y_train = [float(v) for v in train.values]
        ts_future = list(test.index)
        y_test = [float(v) for v in test.values]

        scores: list[BacktestScore] = []
        for adapter in available_adapters():
            t0 = time.time()
            try:
                pred = adapter.predict_series(ts_train, y_train, ts_future, _SEASON_LENGTH)
            except Exception as e:
                print(f"[evaluator] {adapter.name}: predict_series 예외 — {e}")
                pred = None
            if pred is None or len(pred) != len(y_test):
                continue
            scores.append(BacktestScore(
                model_name=adapter.name,
                mape=round(_mape(y_test, pred), 2),
                rmse=round(_rmse(y_test, pred), 3),
                train_points=len(y_train),
                test_points=len(y_test),
                fit_seconds=round(time.time() - t0, 2),
            ))
        return scores
    finally:
        if own:
            db.close()


def _finite(x: float) -> float | None:
    return None if (x is None or math.isinf(x) or math.isnan(x)) else x


def run_and_store(camera_ids: list[str],
                  metric: str = "crosswalk_people_current",
                  horizon_hours: int | None = None,
                  db=None) -> int:
    """
    각 카메라 백테스트 → `model_backtests` 적재(한 호출의 모든 행이 같은 run_at).
    온디맨드(POST /ml/backtest/run) + 주간 자동(scheduler) 공용. 반환 = 적재 행수.
    """
    from backend.core.config import load_config

    own = db is None
    if own:
        db = SessionLocal()
    try:
        if horizon_hours is None:
            horizon_hours = load_ml_config().forecast.horizon_hours
        run_at = datetime.now()  # KST-naive (다른 writer 와 통일)
        site_of = {c.id: c.site_id for c in load_config().cameras}
        n = 0
        for cam in camera_ids:
            for s in backtest(cam, metric=metric, horizon_hours=horizon_hours, db=db):
                db.add(_models.ModelBacktest(
                    run_at=run_at,
                    site_id=site_of.get(cam, "default"),
                    camera_id=cam,
                    metric=metric,
                    model_name=s.model_name,
                    horizon_hours=horizon_hours,
                    mape=_finite(s.mape),
                    rmse=_finite(s.rmse),
                    train_points=s.train_points,
                    test_points=s.test_points,
                    fit_seconds=s.fit_seconds,
                ))
                n += 1
        db.commit()
        print(f"[evaluator] 백테스트 적재 {n}행 (카메라 {len(camera_ids)}, metric={metric})")
        return n
    finally:
        if own:
            db.close()
