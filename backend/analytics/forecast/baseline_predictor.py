"""
베이스라인 예측 어댑터 — 단순하지만 강력한 비교 기준선 (의존성 numpy 만).

모델 비교의 핵심: "복잡한 모델(Prophet/SARIMA)이 단순 베이스라인을 이기는가?" 를 보임.
이기지 못하면 복잡한 모델을 쓸 이유가 없다(발표 논거). 둘 다 비교 전용 — 라이브 forecast 는 Prophet.

- SeasonalNaiveAdapter: "어제 같은 시각" 반복 (일 계절성 가정). 교통/유동량의 강한 일주기에 의외로 강력.
- MovingAverageAdapter: 최근 N 스텝 평균을 미래에 그대로 투사 (수평 베이스라인).
"""
from __future__ import annotations

from backend.analytics.forecast.base import ForecastAdapter, ForecastResult


class SeasonalNaiveAdapter(ForecastAdapter):
    """seasonal-naive: 미래 t 의 예측 = 한 계절(보통 하루) 전 같은 위치의 실제값.
    등간격 그리드라 인덱스로 매핑. 데이터가 한 계절 미만이면 마지막 값으로 폴백."""

    @property
    def name(self) -> str:
        return "seasonal_naive"

    def fit_predict(self, camera_id, metric="crosswalk_people_current", hours_ahead=6):
        return None

    def predict_series(self, ts_train, y_train, ts_future, season_length):
        y = [float(v) for v in y_train]
        steps = len(ts_future)
        if not y or steps < 1:
            return None
        if season_length >= 1 and len(y) >= season_length:
            # 미래 i 번째 = 직전 계절의 같은 위상. 계절 끝(=train 끝) 기준으로 wrap.
            last_season = y[-season_length:]
            return [last_season[i % season_length] for i in range(steps)]
        # 계절 한 주기 미만 → 마지막 값 유지 (naive)
        return [y[-1]] * steps


class MovingAverageAdapter(ForecastAdapter):
    """moving-average: 최근 window 스텝 평균을 미래에 수평 투사."""

    WINDOW = 6  # 기본 최근 6 스텝 (10분 그리드 → 1시간)

    @property
    def name(self) -> str:
        return "moving_average"

    def fit_predict(self, camera_id, metric="crosswalk_people_current", hours_ahead=6):
        return None

    def predict_series(self, ts_train, y_train, ts_future, season_length):
        y = [float(v) for v in y_train]
        steps = len(ts_future)
        if not y or steps < 1:
            return None
        w = min(self.WINDOW, len(y))
        avg = sum(y[-w:]) / w
        return [avg] * steps
