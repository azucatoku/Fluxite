# 개발 / 운영 가이드

새 머신 또는 새 세션에서 프로젝트를 띄우고 작업할 때 필요한 모든 명령.

---

## 1. 환경 셋업 (한 번만)

### 1.1 의존성
- Windows 11 + PowerShell
- Conda (Miniconda 또는 Anaconda)
- Docker Desktop (Prometheus 컨테이너)
- (선택) PostgreSQL 18 native, 또는 docker 컨테이너 사용
- **deno** (YouTube 소스를 쓰는 엣지에만 필요) — yt-dlp 2026.03+ 의 YouTube JS 챌린지(n-sig) 해결용 JS 런타임. `winget install DenoLand.Deno` 후 **새 셸**. RTSP/USB 카메라만 쓰면 불필요.

### 1.2 Python 환경
```powershell
conda create -n vision_project python=3.12 -y
conda activate vision_project
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu124
pip install -r requirements.txt
pip install pyjwt google-auth              # Phase 3 인증 (Google 로그인 + JWT)
conda install -c conda-forge prophet -y    # Prophet 만 conda 채널
```

**Pillow 는 11.x 로 고정** (12.x 는 torchvision/ultralytics 와 `_imaging` DLL 충돌).
`requirements.txt` 에 `Pillow>=11.0,<12.0` 명시.

### 1.2.5 Node.js (Frontend SPA, Sprint 5 부터)
같은 `vision_project` env 에 conda-forge 채널로 Node 20 LTS 설치 (시스템 PATH 오염 회피):
```powershell
conda install -n vision_project -c conda-forge nodejs=20 -y
# vision_project 가 활성화된 상태에서:
cd frontend
npm install
```
- Node/npm 위치: `<env>\node.exe`, `<env>\npm.cmd` (예: `C:\Users\<user>\.conda\envs\vision_project\`)
- 첫 `npm install` 도중 `node` 가 PATH 에 없어 esbuild postinstall 이 실패하면, env 의 node 디렉토리를 PATH 앞에 prepend 하고 재시도

### 1.2.6 deno (YouTube 엣지에만)
yt-dlp 2026.03+ 는 YouTube 추출 시 JS 챌린지(n-sig 등)를 풀려면 ① JS 런타임(deno) ② EJS "challenge solver script" 가 필요하다.
```powershell
winget install DenoLand.Deno --accept-source-agreements --accept-package-agreements
# 설치 후 PATH 갱신을 위해 새 PowerShell 창에서 작업 (run_all.ps1 도 새 창에서 실행)
```
- 코드(`backend/edge/streamer.py`, `backend/vision/engine/detector.py`)의 `YoutubeDL` opts 에 `"remote_components": ["ejs:github"]` 가 들어 있어, deno 만 있으면 EJS 솔버를 github 에서 받아 캐시(최초 1회)하고 챌린지를 푼다.
- deno 가 없거나 옵션이 없으면 `n challenge solving failed: Some formats may be missing` 경고와 함께 포맷 누락 → 장기 운영 중 스트림 해석 실패의 잠재 원인.
- RTSP/USB/파일 소스만 쓰면 yt-dlp/deno 자체가 불필요.

### 1.3 환경변수 (.env)
`.env.example` 을 복사해 `.env` 만들고 채우기:
```env
DB_HOST=127.0.0.1
DB_PORT=5432
DB_USER=postgres
DB_PASS=<your-password>
DB_NAME=traffic_monitor

CORS_ALLOW_ORIGINS=http://localhost:3333,http://127.0.0.1:3333
ENABLE_INLINE_ETL=0

# Phase 3 인증 (Google 로그인 + RBAC) — 비우면 보호 라우터가 401
GOOGLE_CLIENT_ID=<Google Cloud OAuth 2.0 웹 client id>   # 승인된 JS 원본에 http://localhost:5173
JWT_SECRET=<긴 랜덤 문자열, 깃 커밋 금지>
MASTER_EMAILS=<본인 이메일>          # 최고권한(인원관리)
ADMIN_EMAILS=<카메라/사이트 관리자>  # 그 외 신규 로그인 = viewer(마스터 배정 대기)
COOKIE_SECURE=0                       # HTTPS 배포 시 1
# (선택) 이상감지 이메일 경고 — 미설정 시 발송만 스킵
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=
SMTP_PASS=                            # Gmail 앱 비밀번호
```
프론트엔드: `frontend/.env.example` → `frontend/.env` 복사 후 `VITE_GOOGLE_CLIENT_ID=<위와 같은 client id>`(공개값).

### 1.4 데이터베이스 초기화
**Native PG 사용 (기본)**:
```powershell
# PG 가 이미 5432 LISTEN 중 + traffic_monitor DB 가 있어야 함
python -m alembic upgrade head
```

> **또는 샘플 데이터로 시작**: `db_sample_data/restore.ps1` 이 ~8.5일치 실데이터(PII 제외)를
> 새 DB 로 복원 → `alembic upgrade head` 없이 대시보드·EDA·예측을 바로 확인. (라이브 `traffic_monitor` 로는 복원 금지.)

**Docker PG 사용 (다른 머신 등)**:
```powershell
# .env 의 DB_PORT 를 5433 으로 변경
docker compose --profile with-postgres -f docker/docker-compose.yml up -d postgres
python -m alembic upgrade head
```

### 1.5 카메라 설정
`config/cameras.json` 에 카메라 목록. Pydantic 로더가 검증 (`backend/core/config.py`).

영상 위 선 그리기는 **웹 UI**(Cameras 페이지 → 선 그리기, Fabric.js 캔버스 + 카운팅 모드 토글)로 한다. CLI `python -m backend.vision.tools.setup` 도 잔존.

---

## 2. 평시 운영

### 2.0 한 번에 (권장) — supervisor `run_all.ps1`

장기/무인 운영은 컴포넌트를 일일이 띄우지 말고 supervisor 하나로:
```powershell
# 새 PowerShell 창에서 (deno 가 PATH 에 잡히도록)
.\scripts\run_all.ps1                 # 엣지·런너·scheduler·API 전부 + 자동 재시작
.\scripts\run_all.ps1 -NoApi          # API 제외 (순수 데이터 적재만)
.\scripts\run_all.ps1 -CheckIntervalSec 30   # 감시 주기 변경 (기본 15초)
```
- 4종(엣지·런너·scheduler·API)을 **숨김 백그라운드 프로세스**로 띄우고, 죽으면 **자동 재시작**.
- 로그: `logs\<name>.out/err.log`, 재시작 이벤트 `logs\supervisor.log`, 크래시 직전 stderr `logs\crashes\`.
- Prometheus(Docker `restart:unless-stopped`)는 살아있는지 확인하고 없으면 올림.
- 엣지 소스는 `cameras.json` 의 `stream_origin`(YouTube URL 등)을 사용. `stream_origin` 이 없는 카메라는 "외부 소스로 간주" 하고 엣지를 자동 기동하지 않음 → **라즈베리파이 분산 배포 시** 이 상태로 두면 메인 쪽(런너·scheduler·API)만 띄우고 원격 엣지 스트림을 받는다.
- 종료: 그 창에서 **Ctrl+C** (자식 프로세스까지 정리).
- 일주일 무인 운영 전 점검: 아래 4.x 의 "장기 무인 운영" 항목 참고(절전 차단·재부팅 복구).

> 아래 2.1~ 컴포넌트별 수동 실행은 디버깅/시연/부분 재시작용. supervisor 가 내부에서 같은 명령을 실행한다.

### 터미널 1 — Prometheus (Docker)
```powershell
.\scripts\run_prometheus.ps1            # up -d
.\scripts\run_prometheus.ps1 -Logs      # follow logs
.\scripts\run_prometheus.ps1 -Down      # stop
.\scripts\run_prometheus.ps1 -Restart   # config 변경 후
```
확인: http://localhost:9090

### 터미널 2~N — 엣지 스트리머 (카메라당 하나)
```powershell
.\scripts\run_edge.ps1 -CameraId intersection_01 `
    -Source "https://www.youtube.com/watch?v=6dp-bvQ7RWo" -Port 8001

.\scripts\run_edge.ps1 -CameraId intersection_02 `
    -Source "<다른 YouTube/RTSP/USB(0)>" -Port 8002
```
- YouTube URL → yt-dlp 자동 추출
- RTSP URL → 그대로 cv2
- 정수 (0, 1, ...) → USB / Pi Camera

확인: http://localhost:8001/info, http://localhost:8001/snapshot.jpg

### 터미널 N+1 — 메인 비전 런너
```powershell
.\scripts\run_vision.ps1                       # 무제한
.\scripts\run_vision.ps1 -MaxSeconds 60        # 60초
.\scripts\run_vision.ps1 -Only intersection_01 # 특정 카메라만
```
확인: http://localhost:9100/metrics

### 터미널 N+2 — 분석 스케줄러 (장기 운영 시)
```powershell
python -m backend.analytics.scheduler           # 매분 ETL · 매10분 날씨 · 매시 anomaly · 2시간마다 forecast · 매주 backtest
python -m backend.analytics.scheduler --once    # 1회 사이클 (테스트)
python -m backend.analytics.scheduler --forecast-now   # Prophet 즉시 학습
```

### 터미널 N+3 (선택) — FastAPI v2
```powershell
.\scripts\run_api.ps1
```
확인: http://localhost:8000/api/v2/health · http://localhost:8000/api/v2/sites

### 터미널 N+4 — Frontend SPA (Sprint 5 부터)
```powershell
cd frontend
npm run dev          # http://localhost:5173
```
- Vite proxy 가 `/api/*` → :8000, `/prom/*` → :9090 로 라우팅
- 빌드: `npm run build` (`tsc -b && vite build` → dist/), 타입 체크: `npm run lint` (`tsc -b --noEmit`)
  - ⚠ tsconfig 가 solution-style(`files:[]`+references)이라 **`tsc --noEmit` 단독은 아무것도 검사 안 함(no-op)** — 실제 타입체크는 반드시 **`tsc -b`**(전체 재검사는 `tsc -b --force`)

### (legacy) 옛 정적 대시보드
`backend/dashboard/index.html` 을 브라우저로 직접 열기. `frontend/` SPA 안정화 후 삭제 예정.

---

## 3. 수동 작업

### 단일 ETL 사이클
```powershell
python -m backend.analytics.etl.archiver --dry-run         # 확인만
python -m backend.analytics.etl.archiver                   # 직전 1분 적재
python -m backend.analytics.etl.archiver --backfill 60     # 최근 60분 backfill
python -m backend.analytics.etl.archiver --camera-id intersection_01
```

### 이상 감지 수동 호출
```powershell
python -m backend.analytics.anomaly.zscore                # 콘솔 출력만
python -m backend.analytics.anomaly.zscore --persist      # AnomalyLog 적재
```

### 예측 1회 학습
```powershell
python -m backend.analytics.forecast.prophet_predictor --camera-id intersection_01 --hours 6
```

### DB 점검
```powershell
python -m scripts.admin.db_check
# 출력: 테이블별 row count + traffic_snapshots 최근 5행 + vehicle_flows 최근 5행
```

### Alembic 마이그레이션
```powershell
python -m alembic current                              # 현재 revision
python -m alembic history                              # 히스토리
python -m alembic upgrade head                         # 최신 적용
python -m alembic downgrade -1                         # 한 단계 롤백
python -m alembic revision --autogenerate -m "..."     # 모델 변경 후 새 migration
```

---

## 4. 트러블슈팅

### 엣지가 yt-dlp DNS 실패로 hang
- 일시적 — 잠시 후 재시도. grabber 가 무한 retry 안전망 보유.
- 영구적 — `nslookup www.youtube.com` 으로 DNS 확인.

### yt-dlp `n challenge solving failed: Some formats may be missing`
- 원인: yt-dlp 2026.03+ 의 YouTube JS 챌린지(n-sig)를 풀 JS 런타임/솔버가 없음.
- 해결: `winget install DenoLand.Deno` 후 **새 셸**에서 실행. 코드는 이미 `remote_components=["ejs:github"]` 로 EJS 솔버를 받아 캐시한다.
- `No supported JavaScript runtime could be found` 경고 → deno 미설치 또는 PATH 미반영(새 셸 필요).
- 라이브 스트림은 경고가 떠도 종종 해석되지만, 장기 무인 운영에선 deno 설치로 확실히 막아둘 것.

### cv2 stream timeout (메인 런너)
- 엣지의 `latest_jpeg` 가 stale 상태일 때 발생.
- 엣지 generator 가 1초 keepalive 로 stale frame 다시 보냄. timeout 발생하면 엣지 grabber 가 죽었을 가능성 — `curl /info` 의 `frames_grabbed` 가 정지했는지 확인.
- **런너 자가복구**: 카메라별 `StreamGrabber` 스레드가 끊긴 스트림을 무한 재오픈한다. 런너는 매 사이클 '신선한 프레임이 있는' 카메라만 배치 처리하므로, 단일/전체 카메라가 끊겨도 **런너 프로세스는 종료되지 않고**(엣지 streamer 처럼 절대 포기 안 함) 복구되면 자동 재개 → 무인 운영 중 개입 불필요. (`logs\runner.out.log` 에 `[대기] 스트리밍 N/M대` 로 연결 상태 표시)
- **다중 카메라 처리량**: 런너는 동일 모델·파라미터 카메라들의 프레임을 한 번의 predict 로 배치 추론한다 → 카메라당 fps 가 카메라 수에 거의 무관(2~3대 모두 ~3.4fps). GPU 여유가 크면 4~5대도 가능. 카메라가 많아 fps 가 부족하면 카메라를 줄이거나 person imgsz 를 낮춘다.

### Prophet forecast 가 `No CmdStan installation found` / `stan_backend` AttributeError
- **원인 (설치 문제 아님)**: conda-forge `prophet` 은 `cmdstan` 까지 설치하지만, cmdstan 발견은 `conda activate` 가 돌리는 활성화 스크립트(`etc/conda/activate.d/cmdstan_activate.ps1`)가 `CMDSTAN` 환경변수 + `Library\bin` 을 PATH 에 세팅해줘야 한다. supervisor(`run_all.ps1`)는 `conda activate` 없이 raw `python.exe` 절대경로로 자식을 띄워 이게 누락된다 → cmdstanpy 가 cmdstan 을 못 찾고(`Prophet()` 이 `AttributeError: stan_backend`로 표면화), 찾게 해도 prophet_model.bin 이 `tbb.dll`/`libstdc++-6.dll` 을 PATH 에서 못 찾음(`fit()` exit 127). **torch 등 site-packages 는 무관 — 활성화 스크립트(CMDSTAN·Library\bin DLL)에 의존하는 cmdstan/prophet 만 깨진다.**
- **해결(적용됨)**: `run_all.ps1` 이 python 호출 전 `$Env:CMDSTAN = <env>\Library\bin\cmdstan` + `Library\bin` 및 cmdstan tbb 디렉토리를 PATH 에 세팅 → Start-Process 자식이 상속 → 03시 forecast 가 conda cmdstan 사용.
- **수동 확인**: `conda activate vision_project; python -c "import cmdstanpy; print(cmdstanpy.cmdstan_path())"` 가 `...\Library\bin\cmdstan` 을 출력하면 정상.
- **다른 머신 포팅 — 핵심 리스크**: conda-forge prophet 설치가 정상이어도 "**raw 런치가 conda 활성화를 건너뛴다**"가 함정. 런처가 CMDSTAN/PATH 를 세팅하거나 `conda run`/`conda activate` 로 띄울 것. (cmdstanpy 의 `install_cmdstan(compiler=True)` 자동설치는 Windows 에서 RTools40 을 상대경로 subprocess 로 실행하다 `WinError 2` 로 깨지는 별개 버그가 있으니 의존 금지.)

### 날씨 적재 (Open-Meteo)
- site 위치별 날씨를 `weather_snapshots` 에 적재 — 이상감지/예측의 feature(요일·시간뿐 아니라 비/기온이 보행·교통량에 영향). **API 키 불필요·무료**(Open-Meteo, requests 만 — 의존성 추가 없음).
- 위치는 `config/cameras.json` 의 `sites` 블록에 `location {latitude, longitude, label, timezone}` 로 지정. location 이 있는 site 만 적재(카메라는 site_id 로 site 참조). **한 site = 한 위치 = 한 날씨** — 카메라가 다른 도시면 site 를 나눌 것.
- scheduler 가 매 10분 현재 날씨 적재. 과거 소급: `python -m backend.analytics.weather.recorder --backfill 4` (Open-Meteo archive 는 ~5일 지연이라 최근 며칠은 forecast API past_days 사용).
- 조회: `GET /api/v2/weather?site_id=...&hours=N`, `GET /api/v2/weather/sites`. traffic 과 (site_id, timestamp) 근접 JOIN.

### Prometheus 구간 표적 삭제 (클린 재시작)
- `docker-compose.yml` 에 `--web.enable-admin-api` 활성(localhost 전용). 잘못 적재된 구간만 삭제:
  ```powershell
  # 특정 시각 이후 전체 시리즈 삭제 (start=Unix epoch)
  Invoke-RestMethod -Method Post "http://localhost:9090/api/v1/admin/tsdb/delete_series?match[]={__name__=~`".+`"}&start=<epoch>&end=<epoch>"
  Invoke-RestMethod -Method Post "http://localhost:9090/api/v1/admin/tsdb/clean_tombstones"
  ```
- PG 는 SQL `DELETE FROM traffic_snapshots WHERE timestamp >= '...'` 등으로 직접.

### 장기 무인 운영 (일주일 등)
- **supervisor 사용**: `run_all.ps1` 로 4종을 띄우면 하나가 죽어도 자동 재시작 + `logs\supervisor.log` 에 기록.
- **절전 차단**(노트북 필수): 자면 전부 멈춘다.
  ```powershell
  powercfg /change standby-timeout-ac 0
  powercfg /change hibernate-timeout-ac 0
  powercfg /hibernate off
  ```
  뚜껑 닫아도 안 자게: 설정 > 전원 > "덮개를 닫으면" → 아무 것도 안 함.
- **재부팅 복구**: Windows Update 등으로 재부팅되면 Prometheus(Docker)는 자동 복구되지만 Python 4종은 자동 시작 안 됨 → 재부팅 후 `run_all.ps1` 재실행.
- **디스크**: PG 분당 1행(≈카메라당 1만 행/주) + Prometheus 7시리즈/카메라 — 모두 작음. 로그만 누적되니 필요시 `logs\` 정리.

### Prometheus 가 `:9100/metrics` 못 잡음
- Docker 컨테이너 안에서 `localhost` 는 컨테이너 자신 — 호스트가 아님
- `docker/prometheus.yml` 의 target 이 `host.docker.internal:9100` 인지 확인
- Linux 서버에서는 `host.docker.internal` 자동 매핑 안 됨 → host IP 명시 또는 `--add-host` 추가

### Postgres 충돌
- Native PG 18 이 :5432 사용 + Docker PG 도 :5432 시도 시 충돌
- Docker PG 는 `profiles: with-postgres` + port 5433 으로 분리됨 (기본 up 에서 제외)
- 사용 시 `.env DB_PORT=5433` 으로 변경

### PG idle timeout 으로 query OperationalError
- Sprint 7.1 부터 `backend/core/db.py` 의 engine 에 `pool_pre_ping=True, pool_recycle=3600` 적용
- 그래도 PG 가 죽었다 살아나면 일시적 실패 가능 — 한 번 재시도 또는 FastAPI 재시작

### Timezone 가정 (KST)
- 모든 DB timestamp 는 **naive datetime + KST 가정**
- archiver / scheduler / zscore 가 `datetime.now()` (시스템 local) 사용 — 시스템이 KST 면 일관성
- Prophet forecast 도 Sprint 7.1 부터 `tz_convert("Asia/Seoul")` 후 `tz_localize(None)` 으로 KST naive 통일
- 다른 timezone 환경에서 운영 시 `prophet_predictor.py` 의 `Asia/Seoul` 을 변경하거나 환경변수로 빼야 함

### Windows 콘솔 인코딩 (em-dash 등 깨짐)
- `backend/{edge,vision,analytics,api}/...` 모든 진입점이 `sys.stdout.reconfigure(encoding="utf-8")` 안전망 보유 (Sprint 7.1 부터 `backend/api/main.py` 에도 적용)
- uvicorn lifespan 안에서 print 실패하면 startup failed 발생 — 위 안전망으로 회피
- 그래도 PowerShell 에서 첫 줄에 `$env:PYTHONIOENCODING="utf-8"` 으로 한 번 더 보강해두면 외부 라이브러리 print 도 안전

---

## 5. 백엔드 구조

```
backend/
├── core/
│   ├── config.py        # Pydantic cameras.json 로더 (site_id 그룹 키 포함)
│   ├── db.py            # SQLAlchemy engine
│   ├── models/          # ORM 정의
│   └── migrations/      # Alembic
├── edge/
│   └── streamer.py      # FastAPI/uvicorn MJPEG 서버
├── vision/
│   ├── runner.py        # 메인 진입점 (라운드로빈)
│   ├── engine/
│   │   ├── grabber.py   # StreamGrabber (카메라별 스레드 캡처 · 자가복구)
│   │   ├── detector.py  # Camera 클래스 (read/process 분리)
│   │   ├── tracker.py   # SimpleTracker
│   │   └── counter.py   # 보행자 3모드(LineCrossing/Tripwire/Directional) + VehicleFlowCounter
│   ├── models/          # ModelAdapter 패턴
│   │   ├── base.py
│   │   ├── ultralytics_yolo.py
│   │   └── factory.py
│   └── tools/           # setup, verify_detection (CLI)
├── metrics/
│   └── exporter.py      # Prometheus client
├── analytics/
│   ├── etl/archiver.py
│   ├── anomaly/zscore.py
│   ├── forecast/        # ForecastAdapter ABC + ProphetAdapter
│   └── scheduler.py     # 독립 워커
├── api/
│   ├── main.py          # FastAPI 인스턴스 + lifespan + CORS + 라우터 등록만
│   ├── routers/         # health·sites·cameras·analytics·ml + auth·users·admin·models
│   └── scope.py         # 사이트 스코프 + require_role (RBAC enforcement)
└── dashboard/           # (legacy) 정적 HTML — frontend/ SPA 가 대체
```

---

## 6. 새 기능 추가 가이드

### 새 ModelAdapter (예: TensorRT YOLO)
1. `backend/vision/models/tensorrt_yolo.py` 신규 — `ModelAdapter` 상속
2. `infer(frame)` 구현 — `Detection` 리스트 반환
3. `factory.py` 에 새 빌더 함수 추가
4. `cameras.json` 에 `model.type = "tensorrt"` (스키마 확장 시)

### 새 ForecastAdapter (SARIMA·seasonal-naive·moving-average 는 이미 구현 — 새 모델 추가 시)
1. `backend/analytics/forecast/<name>_predictor.py` 신규 — `ForecastAdapter` 상속 (`base.py`)
2. `predict_series(...)` 구현 + registry 등록
3. evaluator 백테스트(MAPE/RMSE → `model_backtests`)에 자동 포함, Models 페이지 비교에 노출

### 새 AnomalyDetector (예: IsolationForest)
1. `backend/analytics/anomaly/base.py` ABC + registry (이미 있음 — zscore·seasonal 구현됨)
2. `isolation_forest.py` 추가 + registry 등록
3. scheduler 에서 어댑터 선택. 이메일 경고 훅 = `registry.persist_results`

---

## 7. 코드 변경 후 재시작 매트릭스

| 변경 위치 | 재시작 필요 | 방법 |
|---|---|---|
| `frontend/src/**` | dev :5173 자동 hot reload | 페이지 새로고침만 |
| `backend/api/**` (FastAPI 라우터·main) | T5 (FastAPI) | `Ctrl+C` 후 `.\scripts\run_api.ps1` |
| `backend/core/{config,db,models}` | T4 (scheduler) + T5 (FastAPI) + T3 (vision runner) | 모든 Python 진입점 |
| `backend/vision/**` (Camera/ModelAdapter/엔진) | T3 (vision runner) | `.\scripts\run_vision.ps1` |
| `backend/metrics/exporter.py` | T3 (vision runner) | T3 재시작 (메트릭 시리즈 새로 등록) |
| `backend/analytics/{etl,anomaly,forecast,scheduler}` | T4 (scheduler) | `python -m backend.analytics.scheduler` |
| `backend/edge/streamer.py` | T2~ (모든 엣지) | 각 엣지 PowerShell `Ctrl+C` 후 `.\scripts\run_edge.ps1 ...` |
| `config/cameras.json` (PUT API 통해 atomic write) | T3 (vision runner) | 비전 런너만 — 다른 진입점은 다음 호출 시 자동 reload |
| `docker/prometheus.yml` | T1 (Prometheus 컨테이너) | `.\scripts\run_prometheus.ps1 -Restart` |

`config/cameras.json` 의 detector 파라미터 (conf, iou, min_box, aspect, imgsz) 는 vision runner 가 캐시한 ModelAdapter 인스턴스를 들고 있어 변경 시 T3 재시작 필요. DetectorTab UI 의 안내문 참고.

**supervisor(`run_all.ps1`)로 운영 중일 때**: 코드 변경을 반영하려면 ⓐ supervisor 창에서 Ctrl+C 후 재실행(전체 재시작), 또는 ⓑ 해당 자식 프로세스만 종료(예: `Stop-Process -Name python` 은 모두 죽이므로 주의) → supervisor 가 ~15초 내 새 코드로 자동 재시작. 단순 크래시는 supervisor 가 알아서 되살리므로 개입 불필요.
