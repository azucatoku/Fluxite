"""
예측 어댑터 레지스트리 — 이름 → 어댑터 클래스 매핑 + 팩토리.

scheduler(라이브 forecast)·evaluator(백테스트)·ml API(모델 목록)가 공유. 새 모델 추가 =
여기 한 줄 등록. 어댑터의 `available`(의존성 설치 여부)로 SARIMA 미설치를 graceful 처리.
"""
from __future__ import annotations

from backend.analytics.forecast.base import ForecastAdapter
from backend.analytics.forecast.prophet_predictor import ProphetAdapter
from backend.analytics.forecast.sarima_predictor import SarimaAdapter
from backend.analytics.forecast.baseline_predictor import (
    SeasonalNaiveAdapter,
    MovingAverageAdapter,
)

# 이름 → 클래스. 표시 라벨/설명은 ml API 가 별도 보유.
FORECAST_ADAPTERS: dict[str, type[ForecastAdapter]] = {
    "prophet": ProphetAdapter,
    "sarima": SarimaAdapter,
    "seasonal_naive": SeasonalNaiveAdapter,
    "moving_average": MovingAverageAdapter,
}

# 발표/UI 용 한글 라벨 + 한 줄 설명 (정성 비교).
ADAPTER_META: dict[str, dict[str, str]] = {
    "prophet": {"label": "Prophet", "description": "Bayesian 추세+계절 분해. 결측·이상치에 강건, 해석 용이."},
    "sarima": {"label": "SARIMA", "description": "고전 통계 모델. 자기상관·계절을 명시적으로 모델링."},
    "seasonal_naive": {"label": "계절 단순(어제 같은 시각)", "description": "하루 전 같은 시각 반복. 강한 일주기에 강력한 기준선."},
    "moving_average": {"label": "이동평균", "description": "최근 평균을 수평 투사. 가장 단순한 기준선."},
}


def get_forecast_adapter(name: str) -> ForecastAdapter:
    cls = FORECAST_ADAPTERS.get(name)
    if cls is None:
        raise KeyError(f"알 수 없는 forecast 모델: {name!r} (등록: {list(FORECAST_ADAPTERS)})")
    return cls()


def all_adapter_names() -> list[str]:
    return list(FORECAST_ADAPTERS)


def available_adapters() -> list[ForecastAdapter]:
    """현재 환경에서 사용 가능한(의존성 충족) 어댑터 인스턴스 목록."""
    out: list[ForecastAdapter] = []
    for name in FORECAST_ADAPTERS:
        a = get_forecast_adapter(name)
        if a.available:
            out.append(a)
    return out
