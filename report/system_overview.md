# Fluxite — 시스템 종합 (구 스마트 교차로 모니터링 플랫폼)

**상태 (2026-06-10)**: Sprint 0~8 + **v4 서비스 페이즈(Phase 1~3.5)** 완료 — Site>Camera 위계 IA · 사이트 단위 모델 비교(백테스트) · **Google 로그인 + RBAC(master>admin>viewer) + 사이트 스코프 + 이메일 경고 + 보안 리뷰** · 관리자 표면(내 계정/DB/모델) · ML 계절성+날씨 regressor · **보행자 카운팅 3모드(triple/tripwire/directional, 도쿄=directional·히로시마=triple)**. **현재 작업 = 프론트엔드 디자인 패스(Claude Design 라운드트립, 비주얼만).** (이하 기록은 그 토대가 된 적재·예측 페이즈.) **일주일 무인 적재 라이브 운영 중**(scheduler 분 적재 catch-up `ace2cf0` 적용). 06-08 06:48 Windows 업데이트 재부팅으로 ~10h 적재 공백 발생 후 17:16 재개(데이터 손실0, 업데이트 일시중지로 재발 차단) — 중단 직전 **두 카메라 각 2568행 / 42.8h(주야 ~2회) / 적재율 100%** 베이스라인 확보. **Prophet 예측 페이즈 완료**(`stan_backend` 원인=raw 런치가 conda activate 우회로 CMDSTAN/PATH 누락; run_all.ps1 이 CMDSTAN/PATH 세팅해 conda cmdstan 사용 `5a4720d` → cam01 `ml_predictions`·무인 03시 forecast 작동) + **Sprint 8 운영 증분**(Models 페이지 `70378e7`) + **날씨 적재**(Open-Meteo 비/눈 분리 + `weather_snapshots` + site 위치 config, 도쿄 신주쿠/히로시마 혼도리 2 site `d922d72`·`ef12f20`). **2026-06-08 환경 정석화 + Segment A(42h) 유지·최근 정리 후 깨끗한 일주일 재시작(라이브 검증 완료).** 모델 비교·정확도(MAPE/RMSE)는 1주일치 후. **날씨 표시·지도 위치설정 UI 는 v4 Phase 1 에서 반영 완료.** 06-10 출근 러시 점검 정상(결측 0). 전체 v4 변경 이력은 [SPRINT_LOG](../docs/SPRINT_LOG.md), 로드맵은 [vision_and_roadmap](vision_and_roadmap.md).

> 무인 운영 보강(`7fb8c03`) = 런너 자가복구 + supervisor(`run_all.ps1`) + yt-dlp EJS. **비전 파이프라인 재설계(`adb79d9` + 리뷰 fix `02ad437`)** = 스레드 캡처 + 배치 추론으로 **카메라당 fps 2배(1.7→3.4), 다중 카메라 확장**(3대도 ~3.4fps, GPU 여유) + 멀티에이전트 코드리뷰 4건 fix. **일주일 무인 다중 카메라 적재 대비**. 자세한 내역은 [SPRINT_LOG](../docs/SPRINT_LOG.md) 참조.

> 이 문서는 프로젝트 전체 모양을 한 페이지로 훑기 위한 *단일 종합 보고서*입니다.
> 상세 개발 가이드는 [docs/DEVELOPMENT.md](../docs/DEVELOPMENT.md), 아키텍처 깊이는 [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md), Sprint 이력은 [docs/SPRINT_LOG.md](../docs/SPRINT_LOG.md).

---

## 1. 비전 (사용자 정의)

여러 카메라가 한 **부지** (교차로 / 광장 / 블록) 의 유동인구·교통량을 측정·분석하는 **"마이크로 부지 분석 서비스"**. 이 서비스는 더 큰 *건축 도구 묶음 서비스* 의 한 부품. 카메라 1대 자체가 도구가 아니라 **다중 카메라가 한 부지를 커버하는 단위**가 마이크로 서비스 — 그래서 처음부터 `cameras.json` 이 배열 스키마이고 라운드로빈·OD 매트리스가 핵심.

화면 (**Site > Camera 위계**, Google 로그인 게이트):
- **사이트 선택** → **사이트 대시보드**(전 카메라 집계 + 카메라 카드 조감) → 카메라 드릴다운
- **카메라 관리** — 엣지 URL 등록, 영상 위 선 그리기(Fabric.js, 카운팅 3모드)
- **분석(EDA)** — 시간대·요일·OD·유입/유출 패턴 + Prophet 예측 곡선
- **모델** — 예측·이상감지 모델 비교(백테스트 bakeoff) + 하이퍼파라미터
- **관리(master)** — 사용자 관리 / 내 계정 / DB 관리 / 모델 관리
- (예정) **상위 셸** — 다른 건축 도구들과 묶이는 외각

---

## 2. 가치 제안 (발표용)

> 단발성 RDB 모놀리스에서 **실시간 TSDB (Prometheus) + 정제 RDB (PostgreSQL) 하이브리드 분산 아키텍처**로 진화.
> 엣지(라즈베리파이) → 메인(GPU) → 시각화/예측/이상감지 까지 풀스택.

핵심 기술 결정:
- 비전 처리는 메인에 집중 (RTX 4060), 엣지는 영상만 (라즈베리파이 부하 작음)
- TSDB = 실시간 + 90d, RDB = ML features + 장기 + JOIN
- 모든 ML 컴포넌트가 ABC 패턴 (어댑터 교체 가능)

---

## 3. 시스템 한 페이지

```
┌─────────────────────┐    MJPEG    ┌──────────────────────────────────────────────┐    scrape    ┌──────────────────┐
│  엣지 N개            │ ─────────▶ │  메인 노드 (RTX 4060)                          │   ◀──────    │  Prometheus      │
│  (라즈베리파이 /     │   HTTP     │                                              │  15초마다    │  (Docker)        │
│   다른 터미널)       │            │  vision/runner.py                            │              │  :9090, 90d ret. │
│                     │            │  ├ Camera × N (라운드로빈)                   │              └────────┬─────────┘
│  edge/streamer.py   │            │  │  ├ ModelAdapter (Ultralytics YOLO)        │                       │
│  YouTube/RTSP/USB   │            │  │  ├ SimpleTracker (IoU)                   │                       │ PromQL
│  → MJPEG :8001      │            │  │  ├ LineCrossingCounter (보행자 3선)      │                       ▼
└─────────────────────┘            │  │  └ VehicleFlowCounter (OD)               │              ┌──────────────────┐
                                   │  └ MetricsExporter :9100/metrics             │              │ 대시보드 (브라우저)│
                                   │                                              │              │ frontend/ SPA    │
                                   │  매분 정각                                   │              │ (Sprint 5~)      │
                                   │       ▼                                      │              └────────▲─────────┘
                                   │  analytics/scheduler.py                      │                       │
                                   │  ├ archiver (Prom → PG, 1분 enriched row)   │                       │ REST
                                   │  ├ zscore  (매시 → AnomalyLog)             │                       │
                                   │  └ Prophet (매일 03시 → ml_predictions)    │                       │
                                   └─────────────┬────────────────────────────────┘                       │
                                                 │ INSERT                                                 │
                                                 ▼                                                        │
                                   ┌─────────────────────────────────┐    JOIN/SELECT    ┌───────────────┴──┐
                                   │  PostgreSQL (Alembic)            │  ◀────────────    │  FastAPI v2      │
                                   │  ├ traffic_snapshots (1분)       │                   │  /api/v2/        │
                                   │  ├ vehicle_flows     (OD)        │                   │  Sprint 5 분리   │
                                   │  ├ anomaly_logs      (이벤트)    │                   └──────────────────┘
                                   │  └ ml_predictions    (예측)      │
                                   └─────────────────────────────────┘
```

---

## 4. 데이터 흐름 — 두 트랙

| | **실시간 (TSDB)** | **분석 (RDB)** |
|---|---|---|
| 경로 | 영상 → YOLO → exporter → Prometheus | Prometheus → archiver → PostgreSQL |
| 해상도 | 15초 raw | 1분 down-sample |
| 보존 | 90d | 무제한 |
| 데이터 형태 | 시계열 메트릭만 | 시계열 + **이벤트** + **OD** + **예측 캐시** |
| ML features | 없음 (라벨만) | `day_of_week`, `hour_of_day`, `is_rush_hour`, ... |
| 대시보드 레이턴시 | ~6초 | ~1분 |

**왜 둘 다?** RDB 에는 단순 down-sample 만 들어가는 게 아니라 ML 학습 features 와 비-시계열 데이터 (OD, 이벤트, 예측) 가 함께 들어감. 의미 있는 분담.

---

## 5. ML 파이프라인 8단계

| 단계 | 모델/알고리즘 | 위치 | 출력 |
|---|---|---|---|
| 1 | **Ultralytics YOLO** (yolo26n + fine-tuned) | `backend/vision/models/ultralytics_yolo.py` | bbox + class + conf |
| 2 | **SimpleTracker** (IoU greedy) | `backend/vision/engine/tracker.py` | track ID 유지 |
| 3a | **보행자 카운터** — `LineCrossingCounter`(triple 3선) / `TripwireCounter`(단일) / `DirectionalCounter`(in·out 2선, Δy) | `backend/vision/engine/counter.py` | IN/OUT delta |
| 3b | **VehicleFlowCounter** (차량 OD) | `backend/vision/engine/counter.py` | from→to count |
| 4 | **Prometheus exporter** (7 시리즈) | `backend/metrics/exporter.py` | `:9100/metrics` |
| 5 | **archiver** (PromQL → enriched row) | `backend/analytics/etl/archiver.py` | PG INSERT |
| 6 | **Z-score** (1h 윈도우 통계) | `backend/analytics/anomaly/zscore.py` | AnomalyLog 행 |
| 7 | **Prophet** (trend + 일·요일 seasonality + **날씨 regressor**) | `backend/analytics/forecast/prophet_predictor.py` | ml_predictions 행 |

추가: 혼잡도 임계값 분류(`exporter.py`). **계절(seasonal) 이상감지**(`anomaly/seasonal.py`) + **모델 비교 어댑터**(SARIMA / seasonal-naive / moving-average, `forecast/`) + 백테스트 evaluator(MAPE/RMSE → `model_backtests`). 모든 ML 컴포넌트가 ABC + registry(어댑터 교체).

---

## 6. DB 스키마 (Alembic)

```sql
traffic_snapshots         -- 1분 1행
  timestamp, camera_id (UNIQUE), people/vehicles_avg/max/min,
  in/out/pass_delta, congestion_avg,
  day_of_week, hour_of_day, is_rush_hour, is_weekend,  -- ML features
  fps_avg

vehicle_flows             -- OD 페어당 1행/분
  timestamp, camera_id, from_label, to_label, count
  UNIQUE(camera_id, ts, from, to)

anomaly_logs              -- 이벤트 단위
  timestamp, camera_id, anomaly_type, metric,
  score, current/baseline_mean/baseline_stddev, description

ml_predictions            -- 예측 캐시
  run_at, camera_id, model_name, metric, horizon_hours,
  forecast_json TEXT, mape, rmse

weather_snapshots         -- site(위치) 단위 날씨 (Open-Meteo, 이상감지/예측 feature)
  timestamp, site_id, temperature, precipitation, rain, snowfall,
  weather_code, humidity, wind_speed, cloud_cover, source
  UNIQUE(site_id, timestamp)

model_backtests           -- 모델 bakeoff (Phase 2 — 온디맨드 + 주간 자동)
  run_at, site_id, camera_id, metric, model_name, mape, rmse, ...

-- auth 스키마 (Phase 3/3.5 — PII 논리 분리, 같은 DB 의 별도 schema="auth")
auth.users                -- google_sub, email, role(master/admin/viewer), email_alerts, requested_role
auth.user_sites           -- (user_id, site_id) 사이트 스코프, UNIQUE(user_id, site_id)

-- 백업 (사용 안 함)
traffic_snapshots_v1 / anomaly_logs_v1
```

---

## 7. 프로젝트 구조 (Cleanup 후)

```
project-root/
├── backend/              # 모든 Python 백엔드
│   ├── core/             # config / db / models / migrations
│   ├── edge/             # streamer (라즈베리파이 호환)
│   ├── vision/           # runner + Camera + ModelAdapter
│   ├── metrics/          # Prometheus exporter
│   ├── analytics/        # ETL + anomaly + forecast + scheduler
│   ├── api/              # FastAPI v2 (Sprint 5: routers/health,sites,cameras,analytics,ml)
│   └── dashboard/        # (임시) 정적 HTML — frontend/ 안정화 후 삭제 예정
├── frontend/             # SPA (Sprint 5 완료: React+Vite+TS+Tailwind+shadcn+Recharts, Dashboard B)
├── config/cameras.json
├── docker/               # compose + prometheus.yml
├── docs/                 # ARCHITECTURE / DEVELOPMENT / SPRINT_LOG
├── report/               # 본 문서
├── models/               # YOLO weights (yolo26n + fine-tuned)
├── scripts/              # 운영 ps1 + admin/
├── tests/                # Sprint 6 자리
├── alembic.ini
├── requirements.txt
├── .env, .env.example, .gitignore
└── README.md
```

---

## 8. 운영

### 권장 — supervisor 한 번에 (장기/무인)
```powershell
# 새 PowerShell 창에서 (deno 가 PATH 에 잡히도록). 종료는 Ctrl+C.
.\scripts\run_all.ps1          # 엣지·런너·scheduler·API 전부 + 자동 재시작 (-NoApi 로 적재만)
cd frontend; npm run dev       # 대시보드 볼 때만 (별도 창, :5173)
```
엣지·런너·scheduler·API 를 숨김 백그라운드로 띄우고 죽으면 자동 재시작. 로그는 `logs\`. 분산 배포 시 `cameras.json` 의 `stream_origin` 을 비우면 엣지를 자동 기동하지 않고 메인 쪽만 띄워 원격(라즈베리파이) 스트림을 받는다.

### 컴포넌트별 수동 (디버깅·시연용 N터미널)
```powershell
# T1: Prometheus
.\scripts\run_prometheus.ps1

# T2~: 엣지 N개
.\scripts\run_edge.ps1 -CameraId intersection_01 `
    -Source "https://www.youtube.com/watch?v=6dp-bvQ7RWo" -Port 8001

# T3: 메인 비전 런너
.\scripts\run_vision.ps1

# T4: 분석 스케줄러 (장기)
python -m backend.analytics.scheduler

# T5: FastAPI v2
.\scripts\run_api.ps1

# T6: Frontend SPA (Sprint 5 부터)
cd frontend; npm run dev      # http://localhost:5173

# (legacy) 옛 정적 대시보드: backend/dashboard/index.html — frontend/ 안정화 후 삭제
```

---

## 9. 최신 검증 수치 (Sprint 4 시점)

| 항목 | 값 |
|---|---|
| 엣지 송출 | 24K+ 프레임 / 5분, fail_count=0 |
| 메인 처리 fps | ~4.5 fps (Sprint 2 ~15fps 대비 MJPEG 비용) |
| 1분 ETL 적재 | 분당 snapshots=1 + flows=N (OD 발생 시) |
| 차량 OD (2선 시나리오) | a→b: 1대 / 90초 |
| DB 행 검증 | day_of_week=2 / hour=15 / is_rush_hour=0 ML features 자동 |

**2026-05-30 무인 운영 보강 후 재검증**: 엔드투엔드 1행 적재 실증 — 엣지(1920×1080, 43k프레임 0실패) → 런너(GPU YOLO ~4fps, 사람 최대 110명·차량 통과 누적) → exporter → Prometheus(3 스크랩/45초) → archiver → PG `traffic_snapshots`(people_avg=50, vehicles_avg=7.5, pass=32, fps=4.1, ML features). 보행자 IN/OUT delta=0 은 **신호 교차로라 정상**(신호 바뀔 때만 선 통과). 검증 후 **PG 0행 / Prometheus 0시리즈 클린 출발선으로 복원** → 일주일치 새 데이터 적재 준비.

---

## 10. Sprint 5~7.1 결과 + Sprint 8 가이드

### 화면 우선순위 (확정 매핑)
- ✅ **Sprint 5**: 프레임워크 세팅 + Dashboard 페이지 (부지 통합 카드 + 카메라 카드 격자 + 드릴다운)
- ✅ **Sprint 6**: Cameras 페이지 (master-detail + Fabric.js 캔버스 선 그리기, setup.py CLI 대체)
- ✅ **Sprint 7**: Analytics 페이지 (EDA — 부지/카메라 시야 토글 + 시간대 패턴 + 요일×시간 heatmap + OD matrix + Prophet 곡선 + 이상 로그)
- ✅ **Sprint 7.1**: 사용자 발견 + 전수 리뷰 픽스 (LineEditor 4 / Dashboard 24h 유입·유출 / Frontend 4 / Backend 5)
- ✅ **Sprint 7.2**: 멀티에이전트 전수 진단 → 18 고유 결함 수정 (ForecastCard 완전 복구 등)
- ✅ **무인 운영 보강** (`7fb8c03`): 런너 자가복구 + supervisor(`run_all.ps1`) + yt-dlp EJS(deno) + run_archiver.ps1 버그픽스 — 일주일 무인 적재 대비
- **Sprint 8**: Models 페이지 (모델 비교, 하이퍼파라미터)
- **Sprint 9**: 상위 셸 (다른 건축 도구들과의 묶음 — Module Federation 검토)

### 기술 결정 (Sprint 5 확정)
| 영역 | 채택 |
|---|---|
| 프레임워크 | React 18 + Vite 5 + TypeScript |
| UI 키트 | Tailwind v3 + shadcn/ui (`new-york`, slate) |
| 차트 | Recharts |
| 영상 위 선 그리기 | Fabric.js (Sprint 6 진입 시) |
| 데이터 패칭 | TanStack Query v5 |
| 부지 그룹 키 | `cameras.json` 의 `site_id` (Pydantic 검증) |

### Dashboard 가 보여주는 것 (Sprint 7.1 후)
- 부지 합계 카드: 현재 보행자/차량 + **24h 유입/유출 (이번 사이클 누적)** + 차량 OD 상위 3
- 카메라 카드: 현재 보행자/차량 + 혼잡도 배지 + **24h 유입/유출 박스** + FPS
- 카메라 상세 드릴다운: 큰 MJPEG + 30분 시계열 (timestamp merge) + OD 매트리스

### Analytics 시간대 정확성 (Sprint 7.1 후)
Prometheus epoch (UTC) → archiver/scheduler 의 `datetime.now()` (KST naive) → Prophet 의 forecast (Sprint 7.1 부터 명시적 `tz_convert("Asia/Seoul")`) 모두 KST naive 로 통일. Frontend 의 `new Date(ds)` 가 local KST 로 해석 → ForecastCard 의 actual + forecast 가 같은 좌표계.

### YOLO 임계값 wiring (Sprint 7.1 후)
DetectorTab UI 의 conf/iou/min_box/aspect 슬라이더 모두 cameras.json → ultralytics 어댑터까지 실제 전달. 이전엔 `iou=0.65` 하드코딩으로 UI 효과 없었음.

### 백엔드 API 현황 (Sprint 5~7)
- ✅ `GET /api/v2/sites` — site 별 카메라 묶음
- ✅ `GET /api/v2/cameras`, `GET /api/v2/cameras/{id}`
- ✅ `GET /api/v2/analytics/snapshots`
- ✅ `GET /api/v2/analytics/daily-pattern?[camera_id=X | site_id=Y]&days=N` — Sprint 7: site_id 옵션 추가 (부지 평균)
- ✅ `GET /api/v2/analytics/weekly-pattern?[camera_id=X | site_id=Y]&weeks=N` — **Sprint 7 신규** (7×24 heatmap)
- ✅ `GET /api/v2/analytics/od-matrix?[camera_id=X | site_id=Y]&hours=N` — Sprint 7: site_id (부지 합산)
- ✅ `GET /api/v2/ml/predictions?[camera_id=X | site_id=Y]&metric=Y&model=Z` — Sprint 7: site_id (forecast 합산)
- ✅ `GET /api/v2/ml/anomalies?[camera_id=X | site_id=Y]&limit=N` — Sprint 7: site_id 옵션
- ✅ `POST/PUT/DELETE /api/v2/cameras` — Sprint 6 (cameras.json atomic write + Pydantic 재검증)
- ✅ `POST /api/v2/cameras/{id}/test-connection` — 엣지 /info 2s timeout 호출

스코프 해석: `backend/api/scope.py` 의 `resolve_camera_ids(camera_id, site_id)` 헬퍼 — camera_id XOR site_id (둘 다 / 둘 다 없음 → 400).

CORS (Sprint 7.1): `allow_methods=["GET","POST","PUT","DELETE","OPTIONS"]` 로 Sprint 6 cameras CRUD 의 cross-origin preflight 정상 통과. 엣지 streamer (`/snapshot.jpg`) 에도 `CORSMiddleware` 추가.

DB engine pool (Sprint 7.1): `pool_pre_ping=True, pool_recycle=3600` 으로 장기 운영 시 PG idle timeout stale connection 회피.

### 데이터 가용성 (2026-06-08 현재 — 라이브 적재 중)
카메라 **2대**(intersection_01·02). 06-06 12:00 적재 시작, 06-08 06:48 업데이트 재부팅 ~10h 공백 후 17:16 재개. **누적 베이스라인: 두 카메라 각 2568행 / 42.8h / 적재율 100%(주야 ~2회)** — Prophet 예측 페이즈 진행에 충분. (아래 표는 0행 클린 출발선에서 채워지던 순서 참고용.)

| 경과 | 채워지는 것 |
|---|---|
| 즉시 | `traffic_snapshots` 분당 1행 (런너 가동 시 people_current>0 → idle-skip 안 됨), `vehicle_flows` |
| ~1시간 | `anomaly_logs` (z-score 1h 윈도우) |
| ~1시간+ / 매일 03시 | `ml_predictions` (Prophet, `MIN_POINTS=50` 충족 후) |
| ~1일 / ~1주일 | DailyPattern → WeeklyHeatmap 순으로 의미 있어짐 |

> archiver 의 idle-skip 은 `fps_avg=0 && 모든 delta=0` 일 때만 발동 → 런너 상시 가동이면 매분 1행 보장.
