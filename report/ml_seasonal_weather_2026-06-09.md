# ML 근본 개선 — 하루·요일·날씨 패턴 반영 (2026-06-09)

> 교차로 데이터에는 **① 하루(시간대) ② 요일 ③ 계절(날씨)** 패턴이 있다는 전제로, 이상감지·예측이 이를
> 실제로 쓰도록 ML 구성을 바꿨다. 진단(왜 Prophet이 나빴나)과 함께 기록.

## 1. 문제 (변경 전)
- **Prophet 부진**: 데이터 <1일(14.8h)인데 `daily_seasonality=True` + `weekly_seasonality=True`를 **강제** →
  식별 불가능한 24h/주 주기를 과적합 → 6h 외삽 폭주. 백테스트 **MAPE 179.7% / RMSE 205.9** (이동평균 35.7의 6배).
- **이상감지 맥락 없음**: `zscore.py`가 "현재값 vs 직전 1h 평균"만 봄 → 출근 급증을 정상인데 오탐, 시간대/요일/날씨 무시.
- **날씨 미사용**: `weather_snapshots` 적재만 되고 어떤 모델에도 안 들어감.

## 2. 변경 (세 패턴을 단계적·안전하게 반영)
### A. 예측 — 계절성 게이팅 (`prophet_predictor.py`)
- 학습 데이터 **span 기준**으로만 계절성 ON: `daily` ≥ 2일, `weekly` ≥ 14일(`ForecastConfig.seasonality_min_days_*`).
- 짧은 데이터면 둘 다 OFF → 추세만 적합(과적합 제거). `predict_series`(백테스트)·`fit_predict`(실시간) 양쪽 적용.
- **효과(실측)**: 동일 데이터 백테스트에서 **Prophet RMSE 205.9 → 29.0 (≈7배 개선)**, MAPE 179.7%→26.7%.
  이제 베이스라인과 경쟁(아래). 데이터가 2일+ 쌓이면 daily, 2주+면 weekly 가 자동 활성.

  | 모델 | MAPE(전→후) | RMSE(전→후) |
  |---|---|---|
  | prophet | 179.7 → **26.7** | 205.9 → **29.0** |
  | sarima | 51.1 → 22.8 | 52.0 → 25.1 |
  | seasonal_naive | 43.5 → 24.6 | 44.8 → 26.9 |
  | moving_average | 33.2 → 33.1 | 35.7 → 35.5 |

### B. 이상감지 — 시간대×요일유형 베이스라인 (`anomaly/seasonal.py`, 신규·기본)
- **같은 hour_of_day + 같은 요일유형(주중/주말)** 의 과거 분포(PG `traffic_snapshots`) 대비 z-score →
  "이 시간대·요일 치고 비정상"을 판단(출근 정상 급증은 안 잡음).
- **단계적 폴백**(콜드스타트 안전): L1 (시간대×요일유형) → L2 (시간대) → 레거시 1h 롤링 z-score(`zscore.py`).
  표본 `seasonal_min_samples`(기본 5) 이상일 때 승격. 현재(<1일)는 대부분 롤링 폴백 → 며칠 쌓이면 계절 베이스라인.
- 날씨는 설명에 **부기**(강수 중 등). (hour×요일×날씨) 조건화는 데이터 더 모인 뒤 확장(과분할 방지).
- registry 기본 감지기 = `seasonal`.

### C. 날씨 — Prophet regressor (`weather_features.py` 신규 + `prophet_predictor.fit_predict`)
- `weather_aligned(site, ds)` : 교통 시점에 `weather_snapshots`(온도·강수) **근접 JOIN**(merge_asof, 미래는 forward-fill).
  실패 시 None → 날씨 미사용 안전 폴백.
- `fit_predict` 가 **충분한 기간(≥`weather_min_days`=3일) + 날씨 변동**이 있을 때만 `add_regressor("temp"/"precip")`.
  공정 비교 위해 **백테스트(predict_series)에는 미적용**(Prophet만 유리해지는 편향 방지).
- 검증: 도쿄 site 날씨 정렬 OK(20.3°C), 게이트 강제 시 `weather_regressor=True` 로 end-to-end 동작 확인.

### 설정 (`ml_config.py`, additive)
- ForecastConfig: `seasonality_min_days_daily=2`, `seasonality_min_days_weekly=14`, `use_weather=True`, `weather_min_days=3`.
- AnomalyConfig: `mode="seasonal"`, `seasonal_min_samples=5`, `seasonal_lookback_days=28`.

## 3. 세 패턴 반영 현황 (변경 후)
| 패턴 | 이상감지 | 예측(Prophet) |
|---|---|---|
| 하루(시간대) | ✅ 시간대 baseline (폴백 단계) | ✅ daily 계절성(2일+) |
| 요일 | ✅ 주중/주말 baseline | ✅ weekly 계절성(14일+) |
| 날씨(계절) | ⚠️ 설명 부기(조건화는 데이터 후) | ✅ temp/precip regressor(3일+) |

## 4. 활성화 / 데이터
- **코드 변경 → 다음 스케줄러·API 재시작 시 활성**(config 는 매 run 로드, 코드는 startup 로드). 적재 무영향.
- 지금은 데이터<1일이라 **게이트 대부분 OFF**(안전) — 즉 당장은 "추세 Prophet + 롤링 이상감지"로 동작하고,
  **하루→이틀→이주** 쌓이며 시간대→일간→주간→날씨 순으로 자동 승격. 핵심 개선(Prophet 과적합 제거)은 **즉시** 유효.

## 5. 파일
- 신규: `backend/analytics/weather_features.py`, `backend/analytics/anomaly/seasonal.py`,
  `report/ml_seasonal_weather_2026-06-09.md`.
- 수정: `backend/core/ml_config.py`, `backend/analytics/forecast/prophet_predictor.py`,
  `backend/analytics/anomaly/registry.py`.
- 검증: 백테스트(전/후), seasonal 실행, weather_aligned, fit_predict+weather. tsc/build 무관(백엔드만).

## 6. 다각도 검증 (멀티에이전트, 5차원) + 후속 수정
27건 제기 → **23건 확정(critical/high 0).** 핵심(계절성 게이팅→Prophet 206→29)은 견고. 확정 중 실수정:

**즉시 수정(이 후속 커밋)**
- **UI 통합 회귀**: registry 가 `seasonal` 인데 `get_models` 가 stale `ml.json`(model="zscore")와 비교해 이상감지 모델이 "active" 로 안 뜨고 config 가 빈 문제 →
  ① `get_models` 를 registry 기준(`name in (model, mode)`)으로 수정 ② `config/ml.json` 마이그레이션(anomaly.model="seasonal" + 신규 필드 전부) ③ AnomalyModelCard 제목 "Z-score"→"계절·시간대×요일".
- **이상감지 콜드스타트 견고성**: ① **std floor** `max(s, |mean|·0.15, 0.5)` — 저트래픽(심야) 버킷의 과소 std 로 z 폭주(오탐) 방지 ② **표본 std(n-1)** (pstdev→stdev) ③ **seasonal_min_samples 5→20**(소표본 불안정 완화) ④ **신선도 가드**(`seasonal_recency_min=10분`) — latest 가 오래되면 실시간 롤링으로 폴백(적재 지연 시 stale 오탐 방지).

**문서화한 후속(데이터 누적·하드닝 — 지금 게이트 off 거나 영향 제한적)**
- 날씨 검증 엄밀성: 백테스트(날씨 off)와 배포(날씨 on) 모델 불일치 → 향후 weather on/off **ablation** 으로 효과 검증 후에만 활성/메타 기록.
- 날씨 regressor: temp/precip **개별 게이팅**(상수 컬럼 drop), 미래는 상수 대신 **예보/climatology** fill.
- 이상감지: 단발 오탐 억제 **디바운스/쿨다운**, 추세 드리프트 보정 **EWMA/robust(median+MAD)**, 표본 충분 시 **요일별(7분할) 승격** + 공휴일 플래그, current 의 **N분 평활화**.
- 게이트: weekly 14일(2주기)→여유, span 대신 **실제 커버 일수/결측률** 기준 검토.
- 백테스트 결과에 게이트 상태(daily/weekly on/off) 로깅.
