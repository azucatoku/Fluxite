# Fluxite — 마이크로 부지 군중·교통 분석 플랫폼

[English](README.md) · **한국어**

<p align="center">
  <img src="report/Fluxite_Demonstration.gif" alt="Fluxite 대시보드 시연" width="880">
</p>

엣지 노드 N대가 영상을 **HTTP MJPEG** 로 송출하면, 메인 서버(GPU)가 **YOLO** 로 보행자·차량을
탐지·추적·집계하고 **Prometheus**(실시간 TSDB) 와 **PostgreSQL**(분석·ML RDB) 에 적재한다.
그 위에 **Site › Camera 위계**의 SPA 대시보드가 시각화·예측(Prophet)·이상감지를 제공하고,
**Google 로그인 + RBAC** 로 부지 단위 접근을 통제한다.

한 **부지**(교차로/광장/시공현장)를 **다중 카메라**가 커버하는 것이 서비스의 단위 — 카메라 1대가
아니라 부지가 기준이다. 그래서 `cameras.json` 이 처음부터 배열 스키마이고, 라운드로빈 스케줄링과
OD(출발→도착) 매트릭스가 일급 시민이다. Fluxite 는 더 큰 건축 도구 묶음의 한 부품으로 설계됐다.

> 구 명칭: *스마트 교차로 모니터링 플랫폼* → **Fluxite** 로 브랜딩 확정.
> 상태: 기능 완성, 두 시범 카메라에 대해 무인 라이브 적재 운영 중.

---

## 한 페이지로 보기

```
[엣지 × N] ──MJPEG──▶ [메인 (YOLO · 스레드캡처 + 배치추론)] ──:9100──▶ [Prometheus :9090] ─┐
 edge/streamer.py       vision/runner.py · Camera × N                  (TSDB 15s raw, 90d)     │ PromQL
                        ├ SimpleTracker (IoU)                                                  ▼
                        ├ 보행자 카운터  triple | tripwire | directional             [FastAPI v2 + 인증]
                        └ 차량 OD (VehicleFlowCounter)                              /api/v2/ · Google + RBAC
                                │ 매분 archiver (Prom → PG enriched row)                       ▲
                                ▼                                                              │ REST
                        [PostgreSQL (Alembic)] ◀──────── JOIN / SELECT ──────────────────────┘
                        ├ traffic_snapshots · vehicle_flows · anomaly_logs · ml_predictions
                        ├ weather_snapshots (Open-Meteo) · model_backtests
                        └ auth 스키마: users · user_sites
                                ▲ analytics/scheduler.py:
                                  archiver(1분) · 날씨(10분) · 이상감지(매시) · 예측(2시간마다) · 백테스트(매주)
                                                                                              │
                        [SPA 대시보드 :5173]  Site › Camera · React + Vite + TS + 커스텀 디자인 ┘
```

---

## 주요 기능

- **마이크로 부지 모델** — 카메라 여러 대를 부지 단위로 집계, 사이트 대시보드 + 카메라 드릴다운.
- **보행자 카운팅 3모드** — `triple`(3선 순차) / `tripwire`(단일 선) / `directional`(in·out 2선, 세로이동 Δy).
  카메라별로 `cameras.json` 에서 설정(도쿄=directional, 히로시마=triple).
- **차량 OD 매트릭스** — 다중 선 통과로 출발→도착 카운트(`VehicleFlowCounter`).
- **혼잡도 분류** — 임계값 기반 레벨을 대시보드 배지로 표시.
- **이상감지** — 롤링 윈도우 **z-score** + **계절(seasonal)** 검출기 → `anomaly_logs` 적재.
- **예측** — **Prophet**(trend + 일·요일 계절성 + **날씨 regressor**), 향후 6h 롤링 예측을
  **2시간마다** 갱신해 `ml_predictions` 에 캐시.
- **모델 비교(bake-off)** — Prophet vs SARIMA / seasonal-naive / moving-average 백테스트(MAPE/RMSE),
  온디맨드 + 주간 자동 → `model_backtests`.
- **날씨 적재** — Open-Meteo 사이트 단위 스냅샷(비/눈 분리)을 ML feature 로 사용.
- **브라우저 내 카메라 설정** — Fabric.js 캔버스로 라이브 프레임 위에 카운팅 선을 직접 그리고,
  YOLO conf/iou/min-box/aspect 를 카메라별로 조정해 `cameras.json` 에 atomic 저장.
- **인증·RBAC** — Google 로그인 → 앱 JWT(HS256, HttpOnly) → 역할 **master > admin > viewer**,
  사이트 스코프, 선택적 이메일 경고(SMTP). PII 는 별도 `auth` DB 스키마로 분리.
- **관리자 표면(master)** — 사용자 관리 / 내 계정 / DB 관리 / 모델 관리.

---

## 기술 스택

| 레이어 | 기술 |
|---|---|
| **비전** | Ultralytics YOLO(`yolo26n` + fine-tuned), OpenCV, 스레드 캡처 + 배치 추론 |
| **메트릭** | `prometheus-client` exporter(`:9100`), Prometheus(Docker, 127.0.0.1 바인딩, 90일 보존) |
| **분석·ML** | Prophet(+ cmdstan), statsmodels(SARIMA), pandas, scipy; ABC + registry 어댑터 |
| **백엔드** | FastAPI, SQLAlchemy 2, PostgreSQL, Alembic, Pydantic v2; PyJWT + google-auth |
| **프론트엔드** | React 18 + Vite 5 + TypeScript, Tailwind + 커스텀 다크 디자인 시스템, Recharts, Fabric.js, Leaflet, TanStack Query v5 |
| **운영** | `run_all.ps1` supervisor(자동 재시작), conda `vision_project` env, Windows 11 / RTX 4060 |

---

## 데이터 흐름 — 두 트랙

| | **실시간 (TSDB)** | **분석 (RDB)** |
|---|---|---|
| 경로 | 영상 → YOLO → exporter → Prometheus | Prometheus → archiver → PostgreSQL |
| 해상도 | 15초 raw | 1분 down-sample |
| 보존 | 90일 | 무제한 |
| 형태 | 시계열 메트릭만 | 시계열 + **이벤트** + **OD** + **예측 캐시** |
| ML features | 없음(라벨만) | `day_of_week`, `hour_of_day`, `is_rush_hour`, … |
| 대시보드 레이턴시 | ~6초 | ~1분 |

**왜 둘 다?** RDB 에는 단순 down-sample 만 들어가는 게 아니라 ML 학습 features 와 비-시계열
데이터(OD 페어, 이벤트, 예측)가 함께 들어간다. 의미 있는 분담.

---

## ML 파이프라인

| 단계 | 모델 / 알고리즘 | 위치 | 출력 |
|---|---|---|---|
| 1 | **Ultralytics YOLO**(`yolo26n` + fine-tuned) | `backend/vision/models/` | bbox + class + conf |
| 2 | **SimpleTracker**(greedy IoU) | `backend/vision/engine/tracker.py` | track ID |
| 3a | **보행자 카운터** — triple / tripwire / directional | `backend/vision/engine/counter.py` | IN/OUT delta |
| 3b | **VehicleFlowCounter**(OD) | `backend/vision/engine/counter.py` | from→to count |
| 4 | **Prometheus exporter** | `backend/metrics/exporter.py` | `:9100/metrics` |
| 5 | **archiver**(PromQL → enriched row) | `backend/analytics/etl/archiver.py` | PG INSERT |
| 6 | **z-score / seasonal** 이상감지 | `backend/analytics/anomaly/` | `anomaly_logs` |
| 7 | **Prophet**(+ 날씨 regressor) | `backend/analytics/forecast/` | `ml_predictions` |

모든 ML 컴포넌트는 ABC + registry 패턴이라 어댑터 교체가 가능하다.

---

## DB 스키마 (Alembic)

```sql
traffic_snapshots   -- 1분 1행 / 카메라
  timestamp, camera_id, people/vehicles avg/max, in/out/pass_delta, congestion_avg,
  day_of_week, hour_of_day, is_rush_hour, is_weekend (ML features), fps_avg

vehicle_flows       -- OD 페어당 1행/분   UNIQUE(camera_id, ts, from, to)
anomaly_logs        -- 이벤트 단위: anomaly_type, metric, score, baseline mean/stddev, description
ml_predictions      -- 예측 캐시: run_at, model_name, metric, horizon_hours, forecast_json, mape, rmse
weather_snapshots   -- 사이트 단위: temperature, precipitation, rain, snowfall, weather_code, ... UNIQUE(site_id, ts)
model_backtests     -- bake-off: run_at, site/camera, metric, model_name, mape, rmse

auth.users          -- google_sub, email, role(master/admin/viewer), email_alerts, requested_role
auth.user_sites     -- (user_id, site_id) 사이트 스코프   UNIQUE(user_id, site_id)
```

---

## 빠른 시작

```powershell
# 1. 환경 (한 번만)
conda create -n vision_project python=3.12 -y
conda activate vision_project
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu124
pip install -r requirements.txt
conda install -c conda-forge prophet -y  # Prophet + cmdstan 툴체인 (Windows pip 빌드 깨짐 다발)
winget install DenoLand.Deno             # yt-dlp YouTube 추출용 JS 런타임 (RTSP/USB만 쓰면 생략)

# 2. 시크릿 — 예제 복사 후 본인 값 입력 (.env 는 절대 커밋 금지)
copy .env.example .env
#   DB_PASS(필수). 인증: GOOGLE_CLIENT_ID / JWT_SECRET / MASTER_EMAILS(본인) / ADMIN_EMAILS,
#   (선택) 이메일 경고용 SMTP_USER / SMTP_PASS.
copy frontend\.env.example frontend\.env   # VITE_GOOGLE_CLIENT_ID = 위와 같은 client id

# 3. DB 스키마
python -m alembic upgrade head

# 4. 운영 — supervisor 한 번에 (엣지·런너·scheduler·API + 자동 재시작). 종료는 Ctrl+C.
.\scripts\run_all.ps1                       # 전부.  -NoApi 로 순수 적재만

# 5. 대시보드 (별도 창)
cd frontend; npm install; npm run dev       # http://localhost:5173 (Google 로그인)
```

분산 배포 시 `cameras.json` 의 `stream_origin` 을 비우면 엣지를 자동 기동하지 않고 메인만 띄워
원격(라즈베리파이) 스트림을 받는다. 운영·트러블슈팅은 [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

---

## 샘플 데이터

[`db_sample_data/`](db_sample_data/) 에 **~9.7일치 실 분석 데이터의 PII-free 스냅샷**(카메라 2대,
2026-06-10–19: snapshots ~27K, 차량 OD ~20K, 날씨, 예측)이 들어 있다. 새 DB 로 복원하면 일주일
파이프라인을 돌리지 않고도 대시보드·EDA·예측을 바로 볼 수 있다 — auth/사용자 데이터는 제외(구조만):

```powershell
cd db_sample_data; .\restore.ps1     # → DB 'fluxite_sample'; .env 의 DB_NAME 을 바꾸고 재시작
```

자세한 건 [db_sample_data/README.md](db_sample_data/README.md).

---

## 프로젝트 구조

```
project-root/
├── backend/
│   ├── core/        # config(Pydantic) / db / models(_legacy + auth) / ml_config / Alembic migrations
│   ├── edge/        # MJPEG 스트리머 (라즈베리파이 호환)
│   ├── vision/      # runner + Camera + 스레드 grabber + ModelAdapter + counter(3 모드)
│   ├── metrics/     # Prometheus exporter
│   ├── analytics/   # ETL archiver + anomaly(zscore/seasonal) + forecast(prophet/sarima/baseline) + weather + scheduler
│   └── api/         # FastAPI v2 — routers: health/sites/cameras/analytics/ml/auth/users/admin + scope.py(RBAC)
├── frontend/        # SPA (React + Vite + TS + Tailwind + 커스텀 디자인 시스템 + Recharts + Fabric.js + Leaflet)
├── config/          # cameras.json(카메라·사이트, Pydantic 검증) · ml.json(하이퍼파라미터)
├── docker/          # compose + prometheus.yml
├── docs/            # ARCHITECTURE / DEVELOPMENT / SPRINT_LOG
├── report/          # 종합 보고서 + 페이즈 기록
├── models/          # YOLO weights
├── scripts/         # run_all.ps1 등 운영 진입점 + admin/
└── tests/           # pytest (카운팅 회귀 등)
```

---

## 문서

| 문서 | 내용 |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | 시스템·컴포넌트·ML 파이프라인·DB 스키마·설계 결정 |
| [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) | 환경 셋업, 운영 명령, 트러블슈팅 |
| [docs/SPRINT_LOG.md](docs/SPRINT_LOG.md) | 변경 이력 (Sprint 0~8 + v4 Phase 1~3.5) |
| [report/system_overview.md](report/system_overview.md) | 단일 종합 보고서 — 한 페이지 |
| [report/vision_and_roadmap.md](report/vision_and_roadmap.md) | 서비스 비전 · 로드맵 |

---

## 환경

- **OS** Windows 11 · **Python** 3.12(`vision_project` conda env) · **PyTorch** 2.6 + CUDA 12.4 · **GPU** RTX 4060 Laptop
- **Prometheus** Docker(127.0.0.1 바인딩, admin API 외부 비노출) · **PostgreSQL** native
- **cmdstan** conda-forge(Prophet 용; `run_all.ps1` 이 `CMDSTAN` + PATH 세팅) · **Pillow** `<12` 고정(`_imaging` DLL 충돌 회피)
- **deno** yt-dlp YouTube 추출용(RTSP/USB만 쓰면 불필요) · **Node.js** 20 LTS(프론트엔드)
- **시범 카메라** `intersection_01`(도쿄 신주쿠, directional) · `intersection_02`(히로시마 혼도리, triple)

---

## 참고

- **시범 소스**는 데모 목적의 제3자 공개 YouTube 라이브 스트림이며 본 프로젝트와 무관하다.
  실제 운용 시 `cameras.json` 에서 자체 RTSP/USB/MJPEG 소스로 교체.
- **리포지토리에 시크릿 없음** — 자격증명·Google client ID·DB 비밀번호·JWT 시크릿은 모두 git-ignore 된
  `.env` 에 둔다. `.env.example` 템플릿을 복사해 채운다.
- **라이선스** — [MIT License](LICENSE) 로 배포.
