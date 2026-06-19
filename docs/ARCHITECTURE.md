# 시스템 아키텍처

**Fluxite**(구 스마트 교차로 모니터링)의 데이터 흐름 · 컴포넌트 책임 · 저장소 분담을 정리합니다.

---

## 1. 한 줄 요약

**라즈베리파이 같은 엣지 노드 N대가 영상을 HTTP MJPEG 로 송출 → 메인 서버가 영상을 받아 YOLO 로 보행자·차량을 탐지·집계 → Prometheus (실시간) 와 PostgreSQL (분석·ML) 에 적재 → 대시보드 / 분석 API 가 시각화·예측·이상감지**.

핵심 가치 = *"단일 RDB 모놀리스 → 실시간 TSDB + 정제 RDB 하이브리드 분산 아키텍처"*.

---

## 2. 시스템 다이어그램

```
┌─────────────────────┐    HTTP    ┌──────────────────────────────────────────────┐    scrape    ┌──────────────────┐
│  엣지 노드 N개       │   MJPEG    │  메인 노드 (RTX 4060)                          │   ◀──────    │  Prometheus      │
│  (라즈베리파이 /     │ ─────────▶ │                                              │  15초마다    │  (Docker)        │
│   다른 터미널)       │            │  backend/vision/runner.py                    │              │  :9090, 90d ret. │
│                     │            │  ├ Camera × N (스레드캡처+배치추론)         │              └────────┬─────────┘
│  backend/edge/      │            │  │  ├ ModelAdapter (Ultralytics YOLO)        │                       │
│   streamer.py       │            │  │  ├ SimpleTracker (IoU)                   │                       │ PromQL
│  YouTube/RTSP/USB   │            │  │  ├ LineCrossingCounter (보행자 3선)      │                       ▼
│  → cv2 capture      │            │  │  └ VehicleFlowCounter (차량 OD)          │              ┌──────────────────┐
│  → JPEG (Q=80)      │            │  └ MetricsExporter :9100/metrics             │              │ 대시보드          │
│  → uvicorn :8001    │            │                                              │              │ (브라우저)        │
│                     │            │  매분 정각                                   │              │ Sprint 5 부터     │
│ 엔드포인트:         │            │       ▼                                      │              │ frontend/ SPA    │
│  /stream            │            │  backend/analytics/scheduler.py              │              └────────▲─────────┘
│  /snapshot.jpg      │            │  ├ archiver  (Prom → PG enriched row)        │                       │
│  /info, /health     │            │  ├ zscore    (매시 anomaly → AnomalyLog)     │                       │ REST
└─────────────────────┘            │  └ Prophet   (2시간마다 forecast → cache)    │                       │
                                   └────────────────┬─────────────────────────────┘                       │
                                                    │ INSERT                                              │
                                                    ▼                                                     │
                                   ┌──────────────────────────────────┐    JOIN/SELECT    ┌──────────────┴───┐
                                   │  PostgreSQL (Alembic 관리)        │  ◀────────────    │  FastAPI v2      │
                                   │  ├ traffic_snapshots (1분 행)    │                   │  backend/api/    │
                                   │  ├ vehicle_flows     (OD)        │                   │  /api/v2/        │
                                   │  ├ anomaly_logs      (이벤트)    │                   │  Sprint 5 분리   │
                                   │  └ ml_predictions    (예측 캐시) │                   └──────────────────┘
                                   └──────────────────────────────────┘
```

---

## 3. 두 트랙 — 왜 TSDB + RDB?

### 실시간 트랙 (Prometheus, 15초 라운드)
- 엣지 영상 → YOLO → 카운터 → `:9100/metrics` → Prometheus scrape
- **레이턴시**: 영상 수신 ~ 대시보드 표시까지 **~6초** (5fps + 15s scrape + 5s refresh)
- **보존**: 90일 retention
- **쓰임**: "지금 무슨 일?", 실시간 알람, 5분/1시간 윈도우 통계 (PromQL `avg_over_time`, `increase`, `rate`)

### 분석 트랙 (PostgreSQL, 1분 ETL)
- archiver 가 매분 정각 Prometheus → enriched row 1개 INSERT
- **레이턴시**: 분석 결과 ~1분 지연
- **보존**: 무제한 (운영 정책에 따라)
- **쓰임**: ML 학습 features, 장기 패턴 분석, 외생변수 JOIN, 이벤트 이력

### 분담 표

| | Prometheus (TSDB) | PostgreSQL (RDB) |
|---|---|---|
| 보존 | 90d | 1년+ |
| 해상도 | 15s raw | 1분 down-sample |
| 스키마 | `metric{labels}` | 풍부한 컬럼 + JOIN |
| 데이터 형태 | 시계열만 | 시계열 + **이벤트** + **OD** + **예측 캐시** |
| 쓰임 | 실시간 / 알람 | ML 학습 / 보고서 |

**핵심**: RDB 에는 메트릭 down-sample 만 들어가는 게 아니다. `day_of_week`, `hour_of_day`, `is_rush_hour` 같은 시간 context features, OD 매트리스 (vehicle_flows), Z-score 이벤트 (anomaly_logs), Prophet 예측 결과 (ml_predictions) 가 함께 들어간다. 그래서 의미 있다.

---

## 4. 컴포넌트별 책임

| 컴포넌트 | 위치 | 책임 |
|---|---|---|
| **엣지 스트리머** | `backend/edge/streamer.py` | 영상 캡처 + JPEG 인코딩 + MJPEG HTTP 송출. YOLO 의존 없음 (라즈베리파이 호환). YouTube 소스는 yt-dlp + deno(EJS 솔버)로 URL 해석, grabber 무한 재시도 |
| **비전 런너** | `backend/vision/runner.py` | N개 카메라를 **배치 추론**으로 처리, `:9100/metrics` 노출. 동일 모델·파라미터 카메라들의 최신 프레임을 한 번의 predict 로 묶어 GPU 포화 → 카메라 수가 늘어도 카메라당 fps 유지(2대·3대 모두 ~3.4fps, 기존 1.7의 2배). 후처리(추적/카운팅/메트릭)는 카메라별 |
| **StreamGrabber** | `backend/vision/engine/grabber.py` | 카메라별 백그라운드 스레드 — 소스에서 최신 numpy 프레임만 보관(캡처/추론 분리, GPU 가 수신 대기 안 함). grab()으로 버퍼를 비우고 디코드는 상한(~12fps)까지만 → GIL 절약. 끊김 시 무한 재오픈(**자가복구**) → 런너는 신선한 프레임 있는 카메라만 처리하므로 일부 끊겨도 종료 안 함 |
| **ModelAdapter** | `backend/vision/models/` | YOLO 추론(`predict_batch`/`filter` 분리로 배치 지원) + 클래스 매핑 + min_box/aspect/conf 필터. `batch_key()` 로 동일 파라미터 카메라 그룹핑 |
| **SimpleTracker** | `backend/vision/engine/tracker.py` | IoU 기반 greedy matching, ID 유지 |
| **보행자 카운터 (3 모드)** | `backend/vision/engine/counter.py` | `triple`(3선 순차)·`tripwire`(단일 선 side flip)·`directional`(in·out 2선, Δy 방향) → IN/OUT. `config.person.count_mode` 선택(런너 startup 로드) |
| **VehicleFlowCounter** | `backend/vision/engine/counter.py` | 차량 ID 별 첫·마지막 교차 선 → OD (a→b) |
| **MetricsExporter** | `backend/metrics/exporter.py` | Prometheus Counter/Gauge 노출 (카메라별 라벨) |
| **archiver** | `backend/analytics/etl/archiver.py` | 매분 Prom → PG enriched row |
| **zscore** | `backend/analytics/anomaly/zscore.py` | 1h 윈도우 통계 이상감지 → AnomalyLog |
| **Prophet (ForecastAdapter)** | `backend/analytics/forecast/` | 시계열 예측 (trend + seasonality) → ml_predictions |
| **scheduler** | `backend/analytics/scheduler.py` | 통합 워커 — archiver(매분) · 날씨(매10분 Open-Meteo) · anomaly(매시: zscore+seasonal) · forecast(2시간마다 Prophet, 롤링 향후 6h) · backtest(매주 MAPE/RMSE). 매 사이클 load_config(새 site 동적 반영) |
| **FastAPI v2 + 인증** | `backend/api/` | PG 위 분석/ML/관리 REST. 라우터 health·sites·cameras·analytics·ml·auth·users·admin·models. **Google id_token→JWT(HttpOnly), RBAC(master>admin>viewer) + 사이트 스코프**(`scope.py`·`require_role`) |
| **supervisor** | `scripts/run_all.ps1` | 엣지·런너·scheduler·API 일괄 기동 + 죽으면 자동 재시작 + 크래시 로그 보존 (장기/무인 운영용. 분산 배포 시 메인 쪽만 기동) |
| **SPA 대시보드** | `frontend/` | React+Vite+TS + 커스텀 다크 디자인 시스템(`fluxite.css` 토큰) + Recharts+Fabric.js+Leaflet. Site>Camera 위계 (구 `backend/dashboard/index.html` 정적 대시보드 대체) |

---

## 5. ML / 분석 파이프라인

총 **8개의 모델 / 알고리즘** 이 7개 단계에 배치됨.

### 5.1 객체 탐지 — Ultralytics YOLO (실시간)
- **모델**: `yolo26n_fine-tuned.pt` (사람), `yolo26n.pt` (차량 COCO)
- **원리**: CNN 단일패스 detector. 한 forward 로 bbox + class + conf
- **위치**: `backend/vision/models/ultralytics_yolo.py`
- 어댑터 책임 = predict + 클래스 필터 + 후처리 (conf / iou(NMS) / min_box / aspect)
- COCO 클래스 매핑: `[0]` person, `[2,3,5,7]` car/motorcycle/bus/truck
- Sprint 7.1 부터 `iou` 도 `cameras.json` 의 값 그대로 사용 (이전엔 0.65 하드코딩으로 DetectorTab UI 가 무의미했음)

### 5.2 추적 — SimpleTracker (실시간)
- IoU greedy matching. IoU ≥ 0.3 이면 같은 ID
- lost ≥ 20 프레임 → purge
- 외부 라이브러리 없음 (~50줄)

### 5.3 보행자 IN/OUT — 카운팅 3 모드 (`config.person.count_mode`)
밀집 군중에서 3선 순차가 IoU 트래커 ID churn 으로 원리적 실패(병목=GPU 아닌 CPU O(N²) 트래커) → 카메라별 모드:
- **`triple`**(기본·하위호환): 3선 순차 부호 패턴 `OUT (0,1,2)·(0,1)·(1,2)·(0,2)` / `IN (2,1,0)·...`, 그 외(단일·U-turn) 미집계. 한산한 장면.
- **`tripwire`**: 단일 선. 트랙 first/last side flip 으로 방향(음→양=유입). 추적 끊겨도 한 선만 넘으면 잡혀 군중·저fps 에 견고.
- **`directional`**: 2선(in·out 라벨). 트랙 세로이동 Δy 로 방향(near=화면 아래=유입). in선=유입·out선=유출 전담, Δy 부호 하나라 이중집계 없음.

세 모드 동일 인터페이스(update/finalize/pop_deltas/summary) → exporter·detector 무변. 도쿄=directional, 히로시마=triple. 회귀 테스트 `tests/test_tripwire_counting.py`(20).

### 5.4 차량 OD — VehicleFlowCounter (Sprint 3.5)
- 차량 ID 별 첫 교차 선 = origin, 다른 라벨의 마지막 교차 선 = destination
- U-turn (같은 선 재교차) 무시
- 사거리 4선 → 최대 12쌍 자동 생성
- 메트릭: `crosswalk_vehicle_flow_total{camera_id, from, to}`

### 5.5 메트릭 노출 — Prometheus exporter
- 7 시리즈: people_current, vehicle_current, people_in_total, people_out_total, vehicle_pass_total, vehicle_flow_total, congestion_level, fps
- 카메라마다 `camera_id` 라벨 분리
- 혼잡도: `≤10→1`, `≤25→2`, `≤45→3`, `>45→4`

### 5.6 1분 ETL — archiver (Sprint 4 재설계)
PromQL `avg/max/min_over_time` + `increase` + `sum by (from, to)` 로 1분 윈도우 down-sample.
- 1행/카메라/분 → `traffic_snapshots`
- OD 페어마다 1행 → `vehicle_flows`
- 시간 context 자동: `day_of_week`, `hour_of_day`, `is_rush_hour (07-09 or 17-19)`, `is_weekend`
- 멱등성: `UniqueConstraint(camera_id, timestamp)` 충돌 시 skip
- **이전 find_peaks(빨간불 피크) 적재는 폐기** — Prom 와 의미 중복 + 신호 주기 카메라마다 달라 누락/다중 검출

### 5.7 이상 감지 — Z-score
- `z = (current - mean_1h) / stddev_1h`. `|z| ≥ 2.0` 이면 이상
- mean / stddev 는 PromQL `avg/stddev_over_time` 으로 즉시 계산 (별도 학습 없음)
- `--persist` 시 AnomalyLog 행 적재 (current, mean, stddev, score 모두 보존)
- **계절(seasonal) 이상감지** (`anomaly/seasonal.py`): 같은 요일·시간대의 과거 분포 대비 편차 — 신호/러시 주기를 정상으로 보정. `AnomalyDetector` ABC + registry(어댑터 교체, 이메일 경고 훅)

### 5.8 시계열 예측 — Prophet (ForecastAdapter 패턴)
- Facebook Prophet (Bayesian) — `y(t) = trend(t) + seasonality(t) + noise`
- daily + weekly 계절성 자동 분해
- 입력: Prom 최근 7일 5분 step (`MIN_POINTS = 50`)
- 출력: 향후 6시간 5분 간격, `{ds, value, lower, upper}`
- 어댑터 패턴 (`backend/analytics/forecast/base.py`) + registry — **SARIMA(statsmodels)·seasonal-naive·moving-average 구현**(Phase 2). evaluator 백테스트(PG 10분 resample·동일 train/test·MAPE/RMSE → `model_backtests`, 주간 자동 + 온디맨드)
- **날씨 regressor**: `weather_snapshots` JOIN 으로 강수/기온을 외생변수로. 일·요일 seasonality 게이팅
- 시간대: Sprint 7.1 부터 Prometheus epoch (UTC) → `tz_convert("Asia/Seoul")` → naive 로 학습/응답. archiver/scheduler 의 `datetime.now()` (KST naive) 와 통일 → frontend `new Date(ds)` 가 local 로 해석해서 actual + forecast 같은 좌표계

---

## 6. DB 스키마 (Alembic 관리)

### 6.1 운영 테이블 + 날씨 + 모델 + auth 스키마

```sql
traffic_snapshots         -- 1분 1행 (1년 ≈ 525K rows / 카메라)
  id BIGSERIAL PK
  timestamp DATETIME      UNIQUE(camera_id, timestamp)
  camera_id VARCHAR(64)
  people_avg/max/min      -- 시계열 통계
  vehicles_avg/max/min
  people_in/out_delta     -- 1분 누적
  vehicle_pass_delta
  congestion_avg
  day_of_week, hour_of_day, is_rush_hour, is_weekend  -- ML features
  fps_avg                 -- 시스템 헬스

vehicle_flows             -- OD 페어당 1행/분
  timestamp, camera_id, from_label, to_label, count
  UNIQUE(camera_id, timestamp, from_label, to_label)

anomaly_logs              -- 이벤트 단위
  timestamp, camera_id
  anomaly_type, metric, score, current_value, baseline_mean, baseline_stddev
  description TEXT

ml_predictions            -- 예측 캐시 (매일 1행/(카메라, 메트릭))
  run_at, camera_id, model_name, metric, horizon_hours
  forecast_json TEXT      -- [{ds, value, lower, upper}, ...]
  mape, rmse              -- back-test 시

weather_snapshots         -- site 단위 날씨 (Open-Meteo, 예측/이상감지 feature)
  timestamp, site_id, temperature, precipitation, rain, snowfall, weather_code, ...
  UNIQUE(site_id, timestamp)

model_backtests           -- 모델 bakeoff (Phase 2: 온디맨드 + 주간 자동)
  run_at, site_id, camera_id, metric, model_name, mape, rmse

-- auth 스키마 (Phase 3/3.5 — 같은 traffic_monitor DB, schema="auth", PII 논리 분리)
auth.users                -- google_sub, email, role(master/admin/viewer), email_alerts, requested_role
auth.user_sites           -- (user_id, site_id) UNIQUE — 사이트 스코프
```

### 6.2 백업
- `traffic_snapshots_v1` (121행, 옛 스키마)
- `anomaly_logs_v1` (0행)

### 6.3 관리
- **Alembic** — `python -m alembic upgrade head` 로 적용
- 첫 migration: `backend/core/migrations/versions/56c283168da7_sprint4_initial_schema.py`
- `Base.metadata.create_all()` 호출은 폐기

### 6.4 운영 옵션
- **Native PG 18** (메인 머신, `:5432`) — 현재 사용
- **Docker PG 16-alpine** (`profiles: with-postgres`, `:5433`) — 다른 머신 대비

---

## 7. 디렉토리 구조 (정리 후)

```
project-root/
├── backend/              # 모든 Python 백엔드 코드
│   ├── core/             # config, db, models, migrations
│   ├── edge/             # 엣지 스트리머 (라즈베리파이 호환)
│   ├── vision/           # 비전 엔진 + ModelAdapter
│   ├── metrics/          # Prometheus exporter
│   ├── analytics/        # ETL + anomaly + forecast + scheduler
│   ├── api/              # FastAPI v2
│   └── dashboard/        # (임시) 정적 HTML 대시보드. Sprint 5 부터 frontend/
├── frontend/             # SPA — Sprint 5 부터 채워짐
├── config/cameras.json   # 카메라 정의 (Pydantic 로더가 검증)
├── docker/               # docker-compose + prometheus.yml
├── docs/                 # 문서 (ARCHITECTURE, DEVELOPMENT, SPRINT_LOG)
├── report/               # 진행 보고서
├── models/               # YOLO weights (yolo26n + yolo26n_fine-tuned)
├── scripts/              # 운영 진입점 + admin/
├── tests/                # Sprint 6 자리
├── alembic.ini
├── requirements.txt
├── .env, .env.example, .gitignore
└── README.md
```

---

## 8. 설계 결정 기록

| 결정 | 이유 |
|---|---|
| 분산 모델: 엣지가 영상만, 메인이 YOLO | 라즈베리파이는 GPU 약함, 메인 RTX 4060 활용 |
| 영상 채널: MJPEG over HTTP | cv2.VideoCapture + 브라우저 `<img>` 모두 호환 |
| TSDB+RDB 하이브리드 | 실시간 + 장기 보존 + ML features 모두 만족 |
| RDB 적재 = 1분 평균 + 풍부 컬럼 (find_peaks 폐기) | 신호 주기 카메라별로 다름, ML 학습용 데이터 손실 없음 |
| ModelAdapter ABC (광범위 책임 — 필터·매핑 포함) | 새 backend 추가 용이 |
| ForecastAdapter 패턴 미리 도입 | "여러 모델 비교 결과 Prophet 우수" 발표 가능한 구조 |
| Alembic 도입 | `create_all` 폐기, 스키마 변경 추적 |
| Prometheus = Docker container | Windows .exe 폐기, 일관된 운영 |
| Native PG 18 사용 (Docker PG 옵션) | 머신에 이미 있음, 깨끗한 분리 |
| frontend/ = 모노레포 별도 디렉토리 | Sprint 5 부터 SPA. 미래 건축 도구 묶음 대비 |
| Timezone = KST naive 통일 (Sprint 7.1) | 모든 timestamp 가 같은 좌표계. 환경 변수로 빼는 건 발표 후 작업 |
| 무인 운영 = 런너 자가복구 + supervisor (`7fb8c03`) | 일주일 무인 적재 중 단일 카메라/프로세스 사망에도 데이터 끊기지 않게. 그래버가 끊긴 카메라를 무한 재오픈, supervisor 가 죽은 프로세스 재시작 |
| 비전 파이프라인 = 스레드 캡처 + 배치 추론 | 기존 직렬 라운드로빈은 GPU 가 프레임 수신을 기다려 ~50% 놀고, 카메라당 fps 가 1/N 로 떨어짐. ① 카메라별 그래버 스레드로 캡처/추론 분리 ② 동일 파라미터 카메라 프레임을 한 번의 predict 로 배치 → 카메라당 fps 2배(1.7→3.4) + 카메라 수 늘려도 유지(3대@3.4). GPU 여유 남아 4~5대 여지. 단일 카메라는 스레드 오버헤드로 ~4→3fps 소폭 하락(다중 최적화 트레이드오프) |
| YouTube 해석 = yt-dlp + deno + EJS(`remote_components`) | yt-dlp 2026.03+ 의 JS 챌린지(n-sig) 해결. 없으면 포맷 누락으로 장기 운영 중 스트림 해석 실패 위험. RTSP/USB 소스엔 불필요 |
