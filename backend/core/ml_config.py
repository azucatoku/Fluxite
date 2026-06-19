"""
ML 하이퍼파라미터 설정 로더 (Sprint 8 — Models 페이지).

기본 경로: <repo>/config/ml.json

cameras.json (config.py) 과 동일한 패턴:
  - Pydantic v2 검증 + 기본값
  - atomic write (revalidate → tmp → os.replace, Windows 호환)

설계 의도:
  - scheduler / ProphetAdapter / zscore 가 매 실행마다 이 설정을 읽어 하이퍼파라미터를
    반영 (재시작 없이 다음 run 부터 적용 — 어댑터를 run 마다 새로 생성하므로).
  - **load 는 절대 예외를 던지지 않는다** — 파일 누락/손상 시 기본값 MLConfig() 반환.
    무인 운영 중 supervisor 가 자식을 재시작해도 ml.json 문제로 죽지 않도록 하는 안전장치.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from pydantic import BaseModel, Field

_THIS = Path(__file__).resolve()
REPO_ROOT = _THIS.parent.parent.parent
ML_CONFIG_PATH = REPO_ROOT / "config" / "ml.json"


class ForecastConfig(BaseModel):
    """Prophet 예측 어댑터 하이퍼파라미터."""
    model: str = "prophet"
    horizon_hours: int = Field(6, ge=1, le=72)          # 향후 몇 시간 예측
    training_window_days: int = Field(7, ge=1, le=90)   # 학습에 쓸 과거 기간
    min_points: int = Field(50, ge=10, le=5000)         # 학습 최소 포인트
    changepoint_prior_scale: float = Field(0.05, gt=0, le=2.0)  # trend 유연성
    daily_seasonality: bool = True
    weekly_seasonality: bool = True
    # ── 계절성 게이팅: 데이터가 패턴을 식별할 만큼 길 때만 켠다(짧은 데이터 과적합 방지) ──
    # daily 는 최소 2일, weekly 는 최소 2주(=14일)가 모여야 Prophet 이 그 주기를 학습 가능.
    seasonality_min_days_daily: float = Field(2.0, ge=0, le=30)
    seasonality_min_days_weekly: float = Field(14.0, ge=0, le=90)
    # ── 날씨 regressor(온도·강수): 데이터가 충분(아래 일수↑)히 모여 날씨 변동을 학습할 수 있을 때만 ──
    use_weather: bool = True
    weather_min_days: float = Field(3.0, ge=0, le=90)


class AnomalyConfig(BaseModel):
    """이상 감지 하이퍼파라미터."""
    model: str = "seasonal"
    z_threshold: float = Field(2.0, gt=0, le=10.0)      # |z| 임계값
    window_hours: int = Field(1, ge=1, le=24)           # rolling 폴백 윈도우(시간)
    # ── 계절(시간대×요일유형) 베이스라인: 같은 hour_of_day + 주중/주말의 과거 분포 대비 z ──
    mode: str = "seasonal"                              # "seasonal" | "rolling"(레거시 1h)
    seasonal_min_samples: int = Field(20, ge=2, le=5000)  # (시간대,요일유형) 버킷 최소 표본(소표본 std 불안정 방지)
    seasonal_lookback_days: int = Field(28, ge=1, le=365)  # 베이스라인 산출 과거 기간
    seasonal_recency_min: int = Field(10, ge=1, le=1440)   # latest 가 이보다 오래되면 실시간 롤링으로 폴백(stale 오탐 방지)


class MLConfig(BaseModel):
    forecast: ForecastConfig = Field(default_factory=ForecastConfig)
    anomaly: AnomalyConfig = Field(default_factory=AnomalyConfig)


def load_ml_config(path: os.PathLike | str | None = None) -> MLConfig:
    """
    config/ml.json 을 읽어 MLConfig 반환. **예외를 던지지 않음** — 파일이 없거나
    손상됐으면 기본값 MLConfig() 반환 (무인 운영 안전).
    """
    target = Path(path) if path is not None else ML_CONFIG_PATH
    try:
        if target.exists():
            with open(target, "r", encoding="utf-8") as f:
                return MLConfig.model_validate(json.load(f))
    except Exception as e:  # noqa: BLE001 — 어떤 오류든 기본값으로 폴백
        print(f"[ml_config] {target} 로드 실패, 기본값 사용: {e}")
    return MLConfig()


def save_ml_config(cfg: MLConfig, path: os.PathLike | str | None = None) -> Path:
    """
    MLConfig 를 ml.json 에 안전하게 쓴다 (save_config 와 동일 절차):
      1. Pydantic 재검증 (model_dump → model_validate)
      2. 같은 디렉토리 임시 파일에 UTF-8 JSON
      3. os.replace 로 원본 덮어쓰기 (atomic)
    실패 시 임시 파일 정리 + 예외 전파 (호출자가 422 매핑).
    """
    target = Path(path) if path is not None else ML_CONFIG_PATH
    revalidated = MLConfig.model_validate(cfg.model_dump())

    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(target.suffix + ".tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(revalidated.model_dump(), f, ensure_ascii=False, indent=2)
        os.replace(tmp, target)
    except Exception:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
        raise
    return target


if __name__ == "__main__":
    cfg = load_ml_config()
    print("forecast:", cfg.forecast.model_dump())
    print("anomaly:", cfg.anomaly.model_dump())
