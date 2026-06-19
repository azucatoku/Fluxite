"""
SARIMA(X) 기반 시계열 예측 어댑터 — 고전 통계 모델 비교점.

statsmodels 의 SARIMAX 사용. **statsmodels 는 lazy-import** — 미설치 시 어댑터가
available=False 로 표시되고 백테스트에서 자동 skip(설치 전에도 Prophet+baseline 비교는 동작).
설치: pip install statsmodels  (vision_project conda env).

강점: 자기상관·추세·계절성을 명시적 차분/계수로 모델링 (해석 가능, 통계적 근거).
약점: 정상성 가정·차수 선택 민감, 긴 계절주기·짧은 데이터에 취약(→ 데이터 짧으면 비계절 ARIMA 폴백).
"""
from __future__ import annotations

import importlib.util

from backend.analytics.forecast.base import ForecastAdapter, ForecastResult


def _statsmodels_installed() -> bool:
    return importlib.util.find_spec("statsmodels") is not None


class SarimaAdapter(ForecastAdapter):
    """SARIMAX 어댑터. 비교(predict_series) 중심 — 라이브 fit_predict 는 Prophet 이 담당하므로
    여기선 백테스트용 predict_series 만 의미. 데이터가 계절 2주기 미만이면 비계절 ARIMA 로 폴백."""

    # 기본 차수 — 짧은 데이터에 안전한 보수적 차수.
    ORDER = (2, 1, 2)
    SEASONAL_ORDER = (1, 0, 1)  # (P,D,Q); 주기 m 은 season_length 로 주입

    @property
    def name(self) -> str:
        return "sarima"

    @property
    def available(self) -> bool:
        return _statsmodels_installed()

    def fit_predict(self, camera_id, metric="crosswalk_people_current", hours_ahead=6):
        # 라이브 단일모델 forecast 는 Prophet 운영. SARIMA 는 비교 전용이라 미구현(None).
        return None

    def predict_series(self, ts_train, y_train, ts_future, season_length):
        if not self.available:
            return None
        try:
            import warnings
            import numpy as np
            from statsmodels.tsa.statespace.sarimax import SARIMAX
        except Exception as e:  # pragma: no cover
            print(f"[sarima] import 실패: {e}")
            return None

        steps = len(ts_future)
        y = [float(v) for v in y_train]
        if len(y) < max(2 * self.ORDER[0] + 2, 10) or steps < 1:
            return None
        try:
            # 계절 주기 2회분 이상일 때만 계절 SARIMA, 아니면 비계절 ARIMA 폴백(짧은 데이터 안전)
            use_seasonal = season_length >= 2 and len(y) >= 2 * season_length
            seasonal_order = (*self.SEASONAL_ORDER, season_length) if use_seasonal else (0, 0, 0, 0)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                model = SARIMAX(
                    np.asarray(y, dtype=float),
                    order=self.ORDER,
                    seasonal_order=seasonal_order,
                    enforce_stationarity=False,
                    enforce_invertibility=False,
                )
                res = model.fit(disp=False)
                fc = res.forecast(steps=steps)
            return [max(float(v), 0.0) for v in np.asarray(fc).tolist()]
        except Exception as e:
            print(f"[sarima] predict_series 실패: {e}")
            return None
