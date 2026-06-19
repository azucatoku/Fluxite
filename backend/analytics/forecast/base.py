"""
ForecastAdapter ABC + 공통 데이터 타입.

Sprint 4 에서 골격만 도입. 실제 다중 모델 비교는 1주일치 데이터가 모이는 시점에
SARIMA / Naive seasonal 어댑터를 추가하면서 활성화한다. Prophet 만 현재 운영.

설계 의도:
  - "Prophet 만 썼다" → 발표 약점. "여러 모델 비교 결과 Prophet 우수" → 강점.
  - 어댑터 패턴이 미리 자리잡혀 있으면 새 모델 추가가 trivial (베이스라인,
    SARIMA, LSTM 등).
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class ForecastPoint:
    """한 시점의 예측 결과."""
    timestamp: str  # ISO 8601
    value: float
    lower: float | None = None   # 95% CI 하한
    upper: float | None = None   # 95% CI 상한


@dataclass
class ForecastResult:
    """어댑터가 반환하는 표준화된 예측 결과."""
    model_name: str             # "prophet" / "sarima" / "baseline_seasonal" / ...
    metric: str                 # "crosswalk_people_current" 등
    camera_id: str
    horizon_hours: int
    forecast: list[ForecastPoint]
    fit_metadata: dict = field(default_factory=dict)  # 학습 정보 (mape, rmse, fit 시간 등)


class ForecastAdapter(ABC):
    """
    시계열 예측 어댑터. 한 어댑터 인스턴스 = 한 알고리즘 (Prophet, SARIMA 등).
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """어댑터 식별자 — DB 의 MLPrediction.model_name 으로 저장."""

    @property
    def available(self) -> bool:
        """어댑터가 현재 환경에서 사용 가능한지 (의존성 설치 여부 등).
        예: SARIMA 는 statsmodels 미설치 시 False. 기본 True."""
        return True

    @abstractmethod
    def fit_predict(self,
                    camera_id: str,
                    metric: str = "crosswalk_people_current",
                    hours_ahead: int = 6) -> ForecastResult | None:
        """
        Prometheus 에서 데이터를 끌어와 학습 + 향후 hours_ahead 시간 예측.
        데이터 부족 등으로 예측 불가하면 None.
        """

    def predict_series(self,
                       ts_train: list,
                       y_train: list[float],
                       ts_future: list,
                       season_length: int) -> list[float] | None:
        """
        공정 비교용 시리즈 예측 (백테스트 하니스 전용). 외부에서 떼준 **동일한 등간격
        학습 시리즈**(ts_train, y_train) 로 학습해 ts_future 시점들의 값을 예측한다.
        모든 어댑터가 같은 데이터로 평가되도록 데이터 패칭은 하니스가 담당.

        - ts_train/ts_future: pandas Timestamp(또는 datetime) 의 등간격 그리드.
        - season_length: 일(day) 계절 주기의 스텝 수 (예: 10분 resample → 144).
        - 반환: len(ts_future) 길이의 예측값 리스트. 학습 실패/미구현 시 None.
        """
        return None

    def evaluate_backtest(self,
                          camera_id: str,
                          metric: str = "crosswalk_people_current",
                          horizon_hours: int = 6) -> dict | None:
        """
        (레거시·선택적) 어댑터 자체 hold-out 평가. 현재 비교는 evaluator.backtest()
        가 predict_series 로 일괄 수행 — 이 메서드는 미사용. 기본 None.
        """
        return None
