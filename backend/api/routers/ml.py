"""
ML 라우터 — Sprint 5 + Sprint 7.

  GET /api/v2/ml/anomalies?[camera_id=X | site_id=Y]&limit=N
  GET /api/v2/ml/predictions?[camera_id=X | site_id=Y]&metric=Y&model=Z

Sprint 7 부터 모든 ML endpoint 가 `camera_id` 또는 `site_id` 둘 중 하나로
스코프를 받는다 (XOR). 부지 통합 모드에서는:
  - anomalies: 부지 안 모든 카메라의 이상 로그를 timestamp DESC 합쳐 반환
  - predictions: 같은 (metric, model_name) 페어의 카메라별 forecast 를
    동일 시간점(ds) 에서 합산 (value/lower/upper 모두 합). 통계적으로 엄밀한
    합산은 아니지만, 시각화 용도로 부지 전체 향후 6시간 트렌드 표시.
"""
import json
from collections import defaultdict
from datetime import datetime
from typing import Any, List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.api.scope import resolve_camera_ids
from backend.api.auth import require_role, get_current_user, accessible_camera_ids
from backend.core.db import get_db
from backend.core import models
from backend.core.config import load_config
from backend.core.ml_config import MLConfig, load_ml_config, save_ml_config
from backend.analytics.forecast.registry import FORECAST_ADAPTERS, ADAPTER_META
from backend.analytics.anomaly.registry import ANOMALY_DETECTORS, ANOMALY_META

router = APIRouter(prefix="/api/v2/ml", tags=["ml"])


class AnomalyPayload(BaseModel):
    timestamp: datetime
    camera_id: str
    anomaly_type: str
    metric: str
    score: float
    current_value: float
    baseline_mean: float
    baseline_stddev: float
    description: str

    class Config:
        from_attributes = True


class PredictionPoint(BaseModel):
    ds: str
    value: float
    lower: Optional[float] = None
    upper: Optional[float] = None


class PredictionPayload(BaseModel):
    run_at: datetime
    camera_id: str
    model_name: str
    metric: str
    horizon_hours: int
    forecast: List[PredictionPoint]
    mape: Optional[float] = None
    rmse: Optional[float] = None


@router.get("/anomalies", response_model=List[AnomalyPayload])
def get_anomalies(
    camera_id: Optional[str] = None,
    site_id: Optional[str] = None,
    limit: int = Query(20, ge=1, le=500),
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    # camera_id / site_id 둘 다 없으면 전체 — viewer 는 접근 가능 카메라로 한정(admin/master 는 전체)
    if camera_id is None and site_id is None:
        q = db.query(models.AnomalyLog).filter(
            models.AnomalyLog.camera_id.in_(accessible_camera_ids(user, db)))
    else:
        camera_ids = resolve_camera_ids(camera_id, site_id, user=user, db=db)
        q = db.query(models.AnomalyLog).filter(models.AnomalyLog.camera_id.in_(camera_ids))
    return q.order_by(models.AnomalyLog.timestamp.desc()).limit(limit).all()


@router.get("/predictions", response_model=List[PredictionPayload])
def get_predictions(
    camera_id: Optional[str] = None,
    site_id: Optional[str] = None,
    metric: Optional[str] = None,
    model: Optional[str] = Query(None, alias="model"),
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    """
    가장 최근 학습된 예측. camera_id 모드 = 그 카메라의 (metric, model) 별 최신 1행.
    site_id 모드 = 부지 안 모든 카메라의 (metric, model) 별 최신 forecast 를
    동일 시간점에서 합산해 하나의 PredictionPayload 로 반환.
    """
    camera_ids = resolve_camera_ids(camera_id, site_id, user=user, db=db)

    q = db.query(models.MLPrediction).filter(models.MLPrediction.camera_id.in_(camera_ids))
    if metric:
        q = q.filter(models.MLPrediction.metric == metric)
    if model:
        q = q.filter(models.MLPrediction.model_name == model)
    rows = q.order_by(models.MLPrediction.run_at.desc()).all()

    # (camera_id, metric, model_name) 별 최신 1행만
    seen: set[tuple[str, str, str]] = set()
    latest: list[models.MLPrediction] = []
    for r in rows:
        key = (r.camera_id, r.metric, r.model_name)
        if key in seen:
            continue
        seen.add(key)
        latest.append(r)

    if camera_id:
        return [_to_payload(r) for r in latest]

    # site_id 모드 — (metric, model) 그룹별 카메라 forecast 합산
    groups: dict[tuple[str, str], list[models.MLPrediction]] = defaultdict(list)
    for r in latest:
        groups[(r.metric, r.model_name)].append(r)

    out: List[PredictionPayload] = []
    for (m, mdl), rs in groups.items():
        out.append(_merge_site_forecast(site_id or "", m, mdl, rs))
    return out


def _to_payload(r: models.MLPrediction) -> PredictionPayload:
    try:
        forecast_raw: List[dict[str, Any]] = json.loads(r.forecast_json or "[]")
    except json.JSONDecodeError:
        forecast_raw = []
    return PredictionPayload(
        run_at=r.run_at,
        camera_id=r.camera_id,
        model_name=r.model_name,
        metric=r.metric,
        horizon_hours=r.horizon_hours,
        forecast=[PredictionPoint(**p) for p in forecast_raw],
        mape=r.mape,
        rmse=r.rmse,
    )


def _merge_site_forecast(
    site_id: str,
    metric: str,
    model_name: str,
    rows: list[models.MLPrediction],
) -> PredictionPayload:
    """부지 안 카메라들의 forecast 를 ds 단위로 합산 (value/lower/upper)."""
    by_ds: dict[str, dict[str, float]] = defaultdict(lambda: {"value": 0.0, "lower": 0.0, "upper": 0.0, "has_band": 0.0})
    latest_run = rows[0].run_at
    horizon = rows[0].horizon_hours
    for r in rows:
        if r.run_at > latest_run:
            latest_run = r.run_at
        try:
            pts = json.loads(r.forecast_json or "[]")
        except json.JSONDecodeError:
            pts = []
        for p in pts:
            ds = p.get("ds")
            if not ds:
                continue
            agg = by_ds[ds]
            v = float(p.get("value") or 0)
            agg["value"] += v
            if p.get("lower") is not None and p.get("upper") is not None:
                agg["lower"] += float(p["lower"])
                agg["upper"] += float(p["upper"])
                agg["has_band"] = 1.0
            else:
                # band 없는 카메라(예: baseline 모델 행)는 value 로 폴백 — 그래야 band 가
                # value 와 같은 카메라 집합을 덮어 합산 band 가 합산 value 를 bracket 한다.
                agg["lower"] += v
                agg["upper"] += v

    points = [
        PredictionPoint(
            ds=ds,
            value=agg["value"],
            lower=agg["lower"] if agg["has_band"] else None,
            upper=agg["upper"] if agg["has_band"] else None,
        )
        for ds, agg in sorted(by_ds.items(), key=lambda kv: kv[0])
    ]
    return PredictionPayload(
        run_at=latest_run,
        camera_id=f"site:{site_id}",
        model_name=model_name,
        metric=metric,
        horizon_hours=horizon,
        forecast=points,
        mape=None,
        rmse=None,
    )


# ─────────────────────────────────────────────────────────────────────────────
# Sprint 8 — Models 페이지: 모델 운영 (상태 / 설정 / 수동 재학습)
# ─────────────────────────────────────────────────────────────────────────────


class ModelInfo(BaseModel):
    """등록된 모델 1개의 메타 + 현재 하이퍼파라미터."""
    kind: str           # "forecast" | "anomaly"
    name: str           # "prophet" | "zscore"
    label: str          # 표시명
    status: str         # "active"
    description: str
    config: dict


class MLStatus(BaseModel):
    """운영 상태 — 마지막 적재/학습 시각 + 누적 건수."""
    archiver_last_ingest: Optional[datetime] = None   # 최신 traffic_snapshots.timestamp
    forecast_last_run: Optional[datetime] = None      # 최신 ml_predictions.run_at
    anomaly_last_event: Optional[datetime] = None      # 최신 anomaly_logs.timestamp
    snapshot_count: int = 0
    prediction_count: int = 0
    anomaly_count: int = 0


@router.get("/models", response_model=List[ModelInfo])
def get_models():
    """등록된 예측/이상감지 모델 목록 + 현재 설정(ml.json). 예측 모델은 레지스트리 기반 —
    SARIMA 처럼 의존성 미설치(available=False)면 status='unavailable'."""
    cfg = load_ml_config()
    out: List[ModelInfo] = []
    for name, cls in FORECAST_ADAPTERS.items():
        meta = ADAPTER_META.get(name, {})
        available = cls().available
        if not available:
            status = "unavailable"
        elif name == cfg.forecast.model:
            status = "active"
        else:
            status = "available"
        out.append(ModelInfo(
            kind="forecast", name=name, label=meta.get("label", name),
            status=status, description=meta.get("description", ""),
            # 하이퍼파라미터는 현재 Prophet(운영 모델)만 ml.json 보유
            config=cfg.forecast.model_dump() if name == "prophet" else {},
        ))
    # 이상감지: 레지스트리가 진실의 원천. 등록된(=운영) 감지기를 active 로, 설정도 그 감지기에 부착.
    # cfg.anomaly.model/mode 어느 쪽과 일치해도 active(ml.json 미마이그레이션 환경 호환).
    for name in ANOMALY_DETECTORS:
        meta = ANOMALY_META.get(name, {})
        is_active = name in (cfg.anomaly.model, cfg.anomaly.mode)
        out.append(ModelInfo(
            kind="anomaly", name=name, label=meta.get("label", name),
            status="active" if is_active else "available",
            description=meta.get("description", ""),
            config=cfg.anomaly.model_dump() if is_active else {},
        ))
    return out


@router.get("/config", response_model=MLConfig)
def get_ml_config():
    """현재 ML 하이퍼파라미터 (config/ml.json)."""
    return load_ml_config()


@router.put("/config", response_model=MLConfig, dependencies=[Depends(require_role("admin"))])
def put_ml_config(cfg: MLConfig):
    """ML 하이퍼파라미터 수정 — Pydantic 범위 검증 + atomic write. 다음 학습/감지부터 반영."""
    try:
        save_ml_config(cfg)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=422, detail=f"ml.json 저장 실패: {e}")
    return load_ml_config()


@router.get("/status", response_model=MLStatus)
def get_ml_status(db: Session = Depends(get_db)):
    """운영 상태 카드용 — archiver/forecast/anomaly 마지막 활동 시각 + 누적 건수."""
    return MLStatus(
        archiver_last_ingest=db.query(func.max(models.TrafficSnapshot.timestamp)).scalar(),
        forecast_last_run=db.query(func.max(models.MLPrediction.run_at)).scalar(),
        anomaly_last_event=db.query(func.max(models.AnomalyLog.timestamp)).scalar(),
        snapshot_count=db.query(models.TrafficSnapshot).count(),
        prediction_count=db.query(models.MLPrediction).count(),
        anomaly_count=db.query(models.AnomalyLog).count(),
    )


def _forecast_task(camera_ids: Optional[List[str]]):
    """BackgroundTask 본체 — 무거운 import 는 여기서 (API startup 영향 최소화)."""
    from backend.analytics.scheduler import run_forecast_daily
    run_forecast_daily(camera_ids=camera_ids)


@router.post("/forecast/run", status_code=202, dependencies=[Depends(require_role("admin"))])
def run_forecast_now(
    background: BackgroundTasks,
    camera_id: Optional[str] = None,
    site_id: Optional[str] = None,
):
    """수동 '지금 재학습' — Prophet 학습을 백그라운드로 트리거(즉시 202). 스코프 미지정 시 전체.
    완료 후 GET /ml/predictions 가 새 forecast 를 반환한다 (UI 는 잠시 뒤 재조회)."""
    camera_ids: Optional[List[str]] = None
    if camera_id is not None or site_id is not None:
        camera_ids = resolve_camera_ids(camera_id, site_id)  # XOR 검증 (둘 다 → 400)
    background.add_task(_forecast_task, camera_ids)
    target = ", ".join(camera_ids) if camera_ids else "전체 카메라"
    return {"status": "accepted", "detail": f"forecast 학습을 백그라운드에서 시작했습니다 ({target})."}


# ─────────────────────────────────────────────────────────────────────────────
# Phase 2 — 모델 비교 (백테스트 bakeoff) + 데이터 사용가능성
# ─────────────────────────────────────────────────────────────────────────────


class BacktestScorePayload(BaseModel):
    model_name: str
    label: str
    mape: Optional[float] = None   # % (낮을수록 정확). None = 산출 불가
    rmse: Optional[float] = None
    train_points: int
    test_points: int
    fit_seconds: Optional[float] = None


class BacktestResult(BaseModel):
    run_at: Optional[datetime] = None   # None = 아직 백테스트 없음
    metric: str
    horizon_hours: Optional[int] = None
    cameras: int                        # 집계에 포함된 카메라 수
    scores: List[BacktestScorePayload]
    recommended: Optional[str] = None   # MAPE 최소 모델 (model_name)


class CameraAvailability(BaseModel):
    camera_id: str
    name: str
    points: int
    min_points: int
    available: bool


def _backtest_task(camera_ids: List[str], metric: str):
    """BackgroundTask 본체 — 무거운 import(pandas/statsmodels/prophet)는 여기서."""
    from backend.analytics.forecast.evaluator import run_and_store
    run_and_store(camera_ids, metric=metric)


@router.post("/backtest/run", status_code=202, dependencies=[Depends(require_role("admin"))])
def run_backtest_now(
    background: BackgroundTasks,
    camera_id: Optional[str] = None,
    site_id: Optional[str] = None,
    metric: str = "crosswalk_people_current",
):
    """수동 '지금 비교' — 스코프 카메라×가용모델 백테스트를 백그라운드로 트리거(즉시 202).
    완료 후 GET /ml/backtest 가 새 결과를 반환(UI 는 잠시 뒤 재조회)."""
    camera_ids = resolve_camera_ids(camera_id, site_id)  # XOR 검증
    background.add_task(_backtest_task, camera_ids, metric)
    return {"status": "accepted",
            "detail": f"백테스트를 백그라운드에서 시작했습니다 ({len(camera_ids)}개 카메라, {metric})."}


@router.get("/backtest", response_model=BacktestResult)
def get_backtest(
    camera_id: Optional[str] = None,
    site_id: Optional[str] = None,
    metric: str = "crosswalk_people_current",
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    """스코프(카메라/부지)의 **가장 최근 백테스트** 결과를 모델별 MAPE/RMSE 로 반환.
    부지 모드 = 카메라별 최신 run 을 모델별로 평균. 추천 = 평균 MAPE 최소."""
    camera_ids = resolve_camera_ids(camera_id, site_id, user=user, db=db)
    Bt = models.ModelBacktest

    # 스코프 전체의 **단일 최신 run_at** 기준으로 집계 (site/주간 백테스트는 한 run_at 에 전
    # 카메라를 기록하므로, 카메라마다 다른 run 을 섞지 않도록 하나의 run 으로 묶는다).
    latest_run: Optional[datetime] = (
        db.query(func.max(Bt.run_at))
        .filter(Bt.camera_id.in_(camera_ids), Bt.metric == metric)
        .scalar()
    )
    rows: list = []
    horizon: Optional[int] = None
    if latest_run is not None:
        rows = db.query(Bt).filter(
            Bt.camera_id.in_(camera_ids), Bt.metric == metric, Bt.run_at == latest_run).all()
        if rows:
            horizon = rows[0].horizon_hours

    by_model: dict[str, list] = defaultdict(list)
    for r in rows:
        by_model[r.model_name].append(r)

    def _avg(xs: list) -> Optional[float]:
        vals = [x for x in xs if x is not None]
        return round(sum(vals) / len(vals), 3) if vals else None

    scores: List[BacktestScorePayload] = []
    for model_name, rs in by_model.items():
        scores.append(BacktestScorePayload(
            model_name=model_name,
            label=ADAPTER_META.get(model_name, {}).get("label", model_name),
            mape=_avg([r.mape for r in rs]),
            rmse=_avg([r.rmse for r in rs]),
            train_points=max((r.train_points for r in rs), default=0),
            test_points=max((r.test_points for r in rs), default=0),
            fit_seconds=_avg([r.fit_seconds for r in rs]),
        ))
    # 추천·정렬은 RMSE 기준 — MAPE 는 실제값이 0/저값(야간 등)에 가까우면 폭주해 불안정.
    # RMSE 는 같은 시리즈 내 모델 비교에 견고. MAPE 는 해석용으로 표에 병기.
    scores.sort(key=lambda s: (s.rmse is None, s.rmse if s.rmse is not None else 0))
    recommended = next((s.model_name for s in scores if s.rmse is not None), None)

    return BacktestResult(
        run_at=latest_run, metric=metric, horizon_hours=horizon,
        cameras=len(camera_ids), scores=scores, recommended=recommended,
    )


@router.get("/data-availability", response_model=List[CameraAvailability])
def get_data_availability(
    camera_id: Optional[str] = None,
    site_id: Optional[str] = None,
    db: Session = Depends(get_db),
    user: models.User = Depends(get_current_user),
):
    """스코프 카메라별 **백테스트 가용성** — 모델 비교(backtest)와 동일 잣대.
    원본 1분 행수가 아니라 10분 리샘플 그리드 길이를 (min_points + 예측 검증구간 test_steps)
    와 비교한다. evaluator.backtest 의 `len(grid) <= test_steps + min_points` 분기와 일치 →
    뱃지가 '사용 가능'인데 비교 결과가 빈 모순을 제거."""
    from backend.analytics.forecast.evaluator import _load_grid, _STEPS_PER_HOUR

    camera_ids = resolve_camera_ids(camera_id, site_id, user=user, db=db)
    fc = load_ml_config().forecast
    test_steps = max(1, fc.horizon_hours * _STEPS_PER_HOUR)
    required = fc.min_points + test_steps  # backtest 가 결과를 내는 최소 그리드 길이
    name_of = {c.id: (c.name or c.id) for c in load_config().cameras}
    out: List[CameraAvailability] = []
    for cam in camera_ids:
        grid = _load_grid(db, cam, "crosswalk_people_current")
        glen = 0 if grid is None else len(grid)
        out.append(CameraAvailability(
            camera_id=cam, name=name_of.get(cam, cam),
            points=int(glen), min_points=int(required), available=glen > required,
        ))
    return out
