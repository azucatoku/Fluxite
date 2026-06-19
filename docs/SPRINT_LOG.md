# Sprint 진행 이력

`feat/v3-restructure` 브랜치의 모든 Sprint 변경 요약. 자세한 코드 변경은 git log 참고.

---

## 진행 상황

- [x] **Sprint 0** — 안전망 (브랜치 + 스냅샷)
- [x] **Sprint 1** — 폴더 골격 + R1/R2 버그픽스
- [x] **Sprint 1.5** — conda env + Pillow<12 + 베이스라인
- [x] **Sprint 2** — 다중 카메라 스키마 (cameras.json + Camera 클래스 + runner)
- [x] **Sprint 3** — 분산 엣지 (MJPEG) + ModelAdapter + Docker Prometheus
- [x] **Sprint 3.5** — 차량 OD 흐름 (`crosswalk_vehicle_flow_total{from, to}`)
- [x] **Sprint 4** — Alembic + RDB 재설계 + ForecastAdapter 골격 + scheduler
- [x] **Cleanup** — `src/` → `backend/` rename, 사용 안 하는 자산 1.2GB 삭제, docs/report 통합
- [x] **Sprint 5** — Frontend SPA 베이스 (React+Vite+TS+Tailwind+shadcn+Recharts) + Dashboard 부지 통합 뷰 + FastAPI 라우터 분리 + site_id 도입
- [x] **Sprint 6** — Cameras CRUD + 웹 setup (master-detail UI + Fabric.js 캔버스 + cameras.json atomic write)
- [x] **Sprint 7** — Analytics 페이지 (EDA) — 부지 통합/카메라 단위 토글 + 5개 카드 (시간대 패턴, 요일×시간 heatmap, OD, Prophet 예측, 이상 로그)
- [x] **Sprint 7.1** — 사용자 발견 결함 fix + 전수 리뷰 (LineEditor 버그 4건 / Dashboard 확장 / Frontend·Backend critical 9건)
- [x] **Sprint 7.2** — 멀티에이전트 전수 진단 → 18 고유 결함 수정 (ForecastCard 완전 복구 등) — `47e686f` (7.1 과 동일 커밋)
- [x] **archiver refactor** — 단일 트랜잭션 + idle 스킵 + `/snapshots` 시간창 param — `906b9b7`
- [x] **무인 운영 보강** — 런너 자가복구 + supervisor(`run_all.ps1`) + yt-dlp EJS + run_archiver.ps1 픽스 — `7fb8c03`
- [x] **비전 파이프라인 재설계** — 스레드 캡처 + 배치 추론 → 카메라당 fps 2배(다중 카메라 확장)
- [x] **코드리뷰 후속 fix** — 멀티에이전트 리뷰 4건(추론 예외격리·그래버 무한루프/busy-spin·fps 워밍업·supervisor liveness)
- [x] **운영 중 발견·수정** — scheduler 분 적재 catch-up(드리프트 누락 해결) + cam02 스트림 스톨은 liveness 프로브 자동복구(손실0) + 06-08 업데이트 재부팅 ~10h 공백→재개(손실0)·업데이트 일시중지·단일인스턴스 가드
- [x] **예측 페이즈** — Prophet `stan_backend` 수정 + cam01 `ml_predictions` 적재·일일곡선 sanity check, 무인 03시 forecast 자동 작동. **진짜 원인=raw 런치가 conda activate 우회로 CMDSTAN/PATH 누락(설치는 정상); 최종수정=run_all.ps1 이 CMDSTAN+Library\bin PATH 세팅해 conda cmdstan 사용(`5a4720d`). 초기 RTools40+DLL 우회는 제거됨.** 정확도 본검증은 1주일치 후
- [x] **Sprint 8 (운영 증분)** — Models 페이지: 모델 상태·하이퍼파라미터(`config/ml.json`)·수동 재학습 (`70378e7`). 모델 비교(SARIMA/baseline)·정확도(MAPE/RMSE)는 1주일 데이터 후
- [x] **날씨 적재 + 클린 재시작** — Open-Meteo 날씨(비/눈 분리) + `weather_snapshots` + site 위치 config(도쿄 신주쿠/히로시마 혼도리 2 site) `d922d72`·`ef12f20`. Segment A(42h) 유지·최근 데이터 정리(PG+Prometheus admin-api) 후 깨끗한 일주일 재시작
- [x] **v4 비전·로드맵** — 군중 트래킹 서비스(건설 특화), Site>Camera 위계, 모델 비교, 인증 `4adf18e`
- [x] **v4 Phase 1** — Site>Camera 위계 IA 재구성 + Site CRUD API + Fluxite 브랜딩 + 날씨 표시/지도 위치설정 UI `53709e0`
- [x] **v4 Phase 2** — 사이트 단위 모델 비교(백테스트 bakeoff MAPE/RMSE, `model_backtests`) + 카메라 트래킹 프리뷰 `3778c9c`·`75fd5d8`
- [x] **ML 계절성 + 날씨 regressor** — Prophet 일·요일·날씨 게이팅 + 계절 이상감지 `24d1277`·`0717dfb`
- [x] **v4 Phase 3 / 3.5** — Google 로그인 + 앱 JWT(HttpOnly) + RBAC(master>admin>viewer) + 사이트 스코프(`auth.user_sites`) + 이메일 경고(SMTP) + 보안 리뷰 `e0ab403`·`15f3224`·`6b84b6a`
- [x] **관리자 표면** — 내 계정 / DB 관리 / 모델 관리 (master) + 멀티에이전트 코드·보안 리뷰 `3576be0`·`548d5a6`
- [x] **보행자 카운팅 모드** — `triple`(3선) / `tripwire`(단일 선) / `directional`(in·out 2선, 세로이동) `958b87b`·`616e0c5`. 도쿄=directional, 히로시마=triple
- [x] **프론트엔드 디자인 패스** — Claude Design 라운드트립 → **커스텀 다크 디자인 시스템**(`fluxite.css` 토큰, shadcn `ui/*` 제거). 분석 시간대 평균/null·카메라 에디터 카드 뷰포트 고정·로그인 GIS 버튼 반응형 폭
- [x] **forecast 주기 매일 03시 → 2시간** — 매일 1회면 6h horizon 이 09시 이후 과거가 되어 ForecastCard 에 예측이 안 보이던 문제 해결(재시작 직후 즉시 1회 + 항상 미래 4~6h)
- [x] **공개 릴리스 (2026-06-15)** — README EN/KO + MIT LICENSE + Fluxite 브랜딩. **public** = `github.com/azucatoku/Fluxite`(단일 초기 커밋), **개발일지** = `Fluxite_snapshot`(private, 전체 히스토리)
- [ ] **Sprint 9** — 다른 건축 도구들과의 묶음 (shell app / 마이크로프론트엔드)
- [ ] pytest 묶음 — 각 Sprint 안에 분산

---

## Sprint 별 요약

### v4 서비스 페이즈 (Phase 1~3.5) — 2026-06-08~09

Sprint 8 이후 **"마이크로 부지 군중 트래킹 서비스"**(건설 특화) 비전으로 전환(`report/vision_and_roadmap.md`, `4adf18e`). Site>Camera 위계·사이트 단위 모델·Google 인증/RBAC 가 핵심. 적재 stack 은 전 과정 무중단(읽기전용/INSERT) — 새 라우트·마이그레이션은 적용되나 **라이브 반영은 API 재시작 후**.

**Phase 1 — 위계 IA + Site CRUD + 브랜딩 (`53709e0`)**
- 네이밍 **Fluxite** 확정(Sidebar/Header/index.html). 프론트 IA 를 `/sites` → `/sites/:siteId` 위계로 재구성(`SiteLayout` + `SiteContext`, 2단 사이드바). 대시보드/카메라/분석/모델이 site 스코프.
- 백엔드 Site CRUD(`GET/POST/PUT/DELETE /sites`, enriched `GET /sites` = 위치·camera_count). 카메라 CRUD 가 sites 블록을 날리던 잠재버그 픽스 + 단일 락 공유(`_config_write.py`).
- 사이트 위치 = 지명검색 + **Leaflet 지도 핀**(`LocationPicker`, CDN) + 날씨 표시(`WeatherBadge`). 동적 완결(scheduler/archiver/weather 가 매 사이클 load_config → 새 site 는 재시작 없이 다음 날씨 사이클에 자동 적재).

**Phase 2 — 사이트 단위 모델 비교 + 프리뷰 (`3778c9c`·`75fd5d8`)**
- `ForecastAdapter.predict_series` + **SARIMA**(statsmodels lazy)·seasonal-naive·moving-average 어댑터 + registry + **evaluator 백테스트**(PG 10분 resample·동일 train/test·MAPE/RMSE) + **`model_backtests`** 테이블(Alembic `c3d9e5a7b2f4`).
- `ml.py`: `POST /ml/backtest/run`(온디맨드)·`GET /ml/backtest`·`/ml/data-availability`·`/ml/models`. scheduler 주간(일 04시) 자동 백테스트.
- 프론트: `ModelComparisonCard`("지금 비교"→막대+추천)·`DataAvailabilityCard`. 카메라 트래킹 프리뷰: `POST /cameras/{id}/preview`(lazy YOLO·엣지 snapshot·검출 박스 JPEG) + DetectorTab 폴링.

**ML 계절성 + 날씨 regressor (`24d1277`·`0717dfb`)**
- Prophet 에 일·요일 seasonality 게이팅 + **날씨 regressor**(`weather_snapshots` JOIN). 계절(seasonal) 이상감지 추가. UI 통합 회귀 + 이상감지 콜드스타트 견고성. 상세 `report/ml_seasonal_weather_2026-06-09.md`.

**Phase 3 — 인증 코어 (`e0ab403`)**
- Google GIS **id_token 검증**(client secret 불필요) → 앱 **JWT**(HttpOnly 쿠키). user DB = 같은 `traffic_monitor` 의 **별도 `auth` 스키마**(`users`, Alembic `d4e0f6b8c3a5` CREATE SCHEMA). auth 라우터(`/auth/google·me·logout`) + `require_role`. RBAC: 보호 라우터 로그인 필수 + mutation 은 admin. **Anomaly ABC**(`AnomalyDetector` + registry, zscore→ZScoreDetector, 이메일 훅 자리). `pip install pyjwt google-auth`.

**Phase 3.5 — RBAC 확장 (`15f3224`·`96e1a4c`)**
- **3단계 master > admin > viewer**(`require_role` 계층). 부트스트랩 `.env` `MASTER_EMAILS`/`ADMIN_EMAILS`(로그인마다 재고정 — 자기잠금 방지), 그 외 신규 = viewer(마스터 배정 대기). **사이트 스코프**: `auth.user_sites`(Alembic `e5f1a7c9d2b6`) + `accessible_site_ids`/`assert_site_access` → 읽기 enforcement 전수(sites/cameras/weather/analytics/ml). 사용자관리 API(master 전용) + 프론트 `UserManagement`.

**Phase 3 이메일 경고 + 보안 리뷰 (`6b84b6a`)**
- `auth.users.email_alerts`(Alembic `f6a2b8d4e0c7`) + SMTP(`email.py`, 미설정 시 graceful skip) + `registry.persist_results` 알림 훅(알림ON·접근가능 사이트 이상만 다이제스트). 멀티에이전트 코드·보안 리뷰 → **Prometheus 9090 → 127.0.0.1 바인딩**(admin-api 외부 노출 차단, compose recreate 필요) + 인증 오류메시지 일반화.

**관리자 표면 (`3576be0` → `581d18e`·`548d5a6`·`8309bcf`)**
- **내 계정**(self GET / 탈퇴[마지막 마스터 차단], `auth.users.requested_role` Alembic `a7c3b9e5f1d8`) + **DB 관리**(master: 상태·고아 카메라 감지/제거·오래된 데이터 삭제[lock_timeout·미래 가드]·reset[auth 불가침]) + **모델 관리**(master: 목록/업로드/할당/삭제, 런너 재시작 후 적용). 멀티에이전트 코드리뷰(31→19 수정·critical/high 0) + 보안 리뷰(배포 가능, 셀렉터 인젝션 LOW 1건 수정). 상세 `report/admin_features_and_review_2026-06-09.md`.

**UX 다듬기 (`52120ba`·`cd31328`·`a6b7b1a`·`5ee5edd`·`78cfab1`)**
- 내비 데드엔드 해소(브랜드=홈 링크) + 브랜딩 일원화(Fluxite=사이드바 로고) + 유입/유출 가시화(카메라 상세 하단 그래프·박스, 관례 유입=emerald/유출=rose) + 저장 토스트(dep-free) + 선그리기 캔버스 라벨 + 분석 OD 옆 카메라 선 프리뷰 + 사이드바 메뉴 순서.

**보행자 카운팅 모드 — triple / tripwire / directional (`958b87b`·`54903b1`·`3a6ded8`·`616e0c5`)**
- 밀집 군중에서 3선 순차(near→mid→far)가 IoU 트래커 ID churn 으로 원리적 실패(병목=GPU 아닌 CPU 쪽 O(N²) 트래커) → 카메라별 `config.person.count_mode`:
  - **`triple`**(기본·하위호환): 3선 순차 부호 패턴. 한산한 장면.
  - **`tripwire`**: 단일 선, first/last side flip 으로 방향. 군중·저fps 에 견고.
  - **`directional`**: 2선(in·out 라벨), 트랙 세로이동 Δy 로 방향 판정(near=화면 아래=유입). in선=유입·out선=유출 전담, Δy 부호 하나라 이중집계 없음.
- 도쿄(`intersection_01`)=directional, 히로시마(`intersection_02`)=triple. 선·모드는 런너 startup 로드 → 변경 시 재시작. 회귀 테스트 `tests/test_tripwire_counting.py`(20). 진단 도구 `scripts/experiments/fps_diagnostic.py`. 상세 `report/tripwire_dense_crowd_2026-06-09.md`.

> 다음 = **프론트엔드 디자인 패스**(Claude Design 라운드트립, 비주얼만 — 입력 `report/frontend_design_brief.md`).

### Sprint 0 — 안전망 (`a8f5281`)
- `feat/v3-restructure` 브랜치 분기
- 직전 구조 스냅샷 커밋

### Sprint 1 — 폴더 골격 + 버그픽스 (`9bce483`)
**폴더 리팩토링** (git mv, history 보존):
```
src/pipeline/                     → src/metrics/, src/analytics/etl/
src/api/{database,models}.py      → src/core/{db.py, models/_legacy.py}
src/ml/                           → src/analytics/{anomaly, forecast}/
src/vision/{detector,tracker,counter}.py → src/vision/engine/
docker-compose.yml, prometheus.yml       → docker/
```

**버그픽스**:
- R1: archiver 하드코딩 `cam_main` → config.json 에서 로드 + 멱등성
- R2: DB 비밀번호 평문 기본값 제거. CORS 화이트리스트
- FastAPI `@app.on_event` → `lifespan`

### Sprint 1.5 — 환경 + 베이스라인 (`435ea9a`)
- `vision_project` conda env (Python 3.12, PyTorch 2.6 cu124)
- Pillow 12 → 11 (`_imaging` DLL 충돌 회피)
- 30초 스모크: IN=24/OUT=7/통과=5

### Sprint 2 — 다중 카메라 (`a17fa6d`)
- `config/cameras.json` 배열 스키마
- `backend/core/config.py` Pydantic 로더 (legacy 자동 래핑)
- `backend/vision/runner.py` 라운드로빈 메인 진입점
- `Camera` 클래스
- `MetricsExporter.update(camera_id, ...)` 시그니처
- 대시보드 카메라 셀렉터 (Prometheus 라벨 API)

### Sprint 3 — 분산 엣지 + ModelAdapter (`e40a52c`)
**분산 모델 도입**:
- `backend/edge/streamer.py` — FastAPI/uvicorn MJPEG (YouTube/RTSP/USB)
- `cameras.json` source = 엣지 endpoint URL
- grabber 무한 retry + 1초 keepalive 안전망

**ModelAdapter 패턴**:
- `backend/vision/models/base.py` — ABC + `Detection`
- `backend/vision/models/ultralytics_yolo.py` — predict + 필터 모두 어댑터로
- `backend/vision/models/factory.py` — YOLO 캐시
- `Camera.step()` 가 `adapter.infer()` 만 호출

**Docker Prometheus**:
- Windows .exe 폐기 → `prom/prometheus:latest`
- `prometheus.yml` target = `host.docker.internal:9100`

### Sprint 3.5 — 차량 OD (`3b16e1a`)
- `cameras.json` lines 가 `{label, points}` 객체 (legacy `[[x,y],[x,y]]` 자동 normalize)
- `backend/core/config.py` — `Line` 모델 + `ClassConfig.labeled_pairs()`
- `backend/vision/engine/counter.py` — `VehicleFlowCounter` (first/last 교차 라벨 → OD)
- `backend/metrics/exporter.py` — `crosswalk_vehicle_flow_total{camera_id, from, to}`
- 사거리 4선 → 12쌍 자동 OD 매트리스

### Sprint 4 — Alembic + RDB 재설계 (`03e7131`)
**RDB 적재 전략 변경**:
- `find_peaks` (빨간불 피크) 폐기 — Prom 와 의미 중복
- **1분 평균 + ML features** 적재로 전환

**테이블**:
- `traffic_snapshots` 확장 (avg/max/min, deltas, day_of_week, hour, is_rush_hour)
- `vehicle_flows` 신규 (1분 OD 행)
- `anomaly_logs` 풍부 (current/mean/stddev)
- `ml_predictions` 신규 (예측 캐시)
- 구 스키마 `*_v1` 백업 보존 (121행)

**Alembic**:
- `alembic init backend/core/migrations`
- 첫 migration: `56c283168da7_sprint4_initial_schema`
- `Base.metadata.create_all()` 폐기

**분석 트랙**:
- `archiver` 매분 1분 윈도우 down-sample
- `zscore --persist` → AnomalyLog
- `ForecastAdapter` 패턴 (ProphetAdapter, evaluator)
- `scheduler.py` 독립 워커

**Docker PG**:
- `postgres:16-alpine`, profile `with-postgres`, port 5433 (native PG 와 분리)

### 운영 중 발견·수정 (일주일 적재 라이브 모니터링)

2026-06-06 일주일 적재를 돌리며 30분 간격 모니터링 중 발견·처리한 항목.

- **scheduler 분(分) 적재 드리프트 → catch-up 수정 (`ace2cf0`)**: 기존 main_loop 은 매 사이클 `now` 의 분만 적재해, archiver 한 사이클(2대 × Prometheus 쿼리 ~16개, 각 8s 타임아웃)이 1분 넘게 걸리면 그 분이 통째로 누락되고 인접 분은 두 번 적재되는 드리프트가 있었다(두 카메라가 *같은* 분을 빠뜨림 = 공통 컴포넌트 문제, 구간별 10~27% 손실, 누적 ~3%). `last_minute` 추적 → 마지막 적재 분 다음부터 현재 분까지 모두 채우는 **catch-up**(멱등이라 중복 자동 skip, 최근 10분 상한)으로 수정. **정당성**: archiver 가 `time=m` 로 과거 윈도우를 Prometheus(15초 raw, 90d)에 질의하므로, 늦게 채워도 그 분의 *실제* 통계를 복원 — 신호 주기 같은 분단위 패턴도 정확. 수정 후 12:00 클린 재시작에서 분 적재율 100% 확인.
- **cam02 스트림 주기 스톨 → liveness 프로브 자동복구(손실0)**: cam02 YouTube 라이브가 ~1.5h 간격으로 ~30s `Stream timeout` 스톨 → 엣지 /health 503 → supervisor liveness 프로브(코드리뷰에서 추가)가 엣지 3회씩 재시작해 복구. 매번 **데이터 손실 0**(해당 분 모두 적재됨) 확인. 추가 조치 불필요.
- **Prophet 일일 예측 stan_backend 에러 (보류)**: 03시 일일 forecast 가 `'Prophet' object has no attribute 'stan_backend'` 로 실패 → ml_predictions 미적재. cmdstan/Prophet 환경 문제. 적재 핵심과 무관하고 데이터 충분(~수일)해진 뒤 고쳐 실제 예측으로 검증 예정.
- **12:00 클린 재시작**: scheduler 수정 적용 위해 PG + Prometheus 둘 다 wipe(archiver 가 잔여 Prometheus 데이터를 재적재하지 않게) 후 fresh 시작.
- **★ Windows 업데이트 재부팅 → ~10h 적재 공백 (2026-06-08)**: 06-08 **06:48 자동 재부팅(업데이트 추정)** 으로 stack 전체 종료. Prometheus(Docker `restart:unless-stopped`)만 복구되고 python 4종은 자동시작 설계가 아니라 **17:16 수동 재기동(`run_all.ps1`)까지 ~10.4h 적재 중단**. 진단: `LastBootUpTime`(06:48) = 데이터 max 시각과 일치. **데이터 손실/초기화 없음** — wipe 없이 기존 유지하고 재개, 06:48~17:16 한 구간만 공백. 조치: ① 사용자 **Windows 업데이트 일시중지**(근본 차단) ② `run_all.ps1` 에 **단일 인스턴스 가드**(런너 :9100 LISTEN 시 종료 — 중복 기동 포트충돌 방지) 추가. 로그인 자동시작 작업은 안전상 미등록.
- **★ 베이스라인 확정 + 예측 페이즈는 새 세션 (2026-06-08)**: 중단 직전까지 두 카메라 각 **2568행 / 42.8h(주야 ~2회) / 적재율 100%** 확보. 이 ~43h 는 Prophet 구동·`stan_backend` 수정·cam01 `ml_predictions` 적재·일일곡선 sanity check 에 충분(정확도 본검증은 1주일치 후). **예측 페이즈는 별도 세션에서 진행하며, 그동안에도 적재 stack 은 계속 가동 — 중단/wipe 없이 읽기 전용으로만 접근.**

### 예측 페이즈 — Prophet 복구 (2026-06-08)

`stan_backend` 에러를 진단·수정해 cam01 forecast 가 ml_predictions 를 채우도록 살림. 적재 stack 전 과정 별도 프로세스·읽기전용/INSERT·무중단. 상세는 메모리 `prophet-cmdstan-fix`.

- **근본원인 2단계**: ① **cmdstan 2.37.0 미설치** — prophet wheel 이 `prophet_model.bin`(컴파일된 exe)만 동봉하고 cmdstan 툴체인은 없음 → `Prophet()` 생성자가 백엔드 로딩 실패 → 삼켜진 `ValueError: No CmdStan installation found` 가 `AttributeError: stan_backend` 로 표면화. ② **prophet_model.bin 동적 DLL 의존** — cmdstan 설치 후에도 `fit()` 이 빈 에러(직접 실행 exit 127 = DLL 로드 실패). objdump 결과 `tbb.dll` + `libstdc++-6.dll`(+전이적 libgcc/winpthread) 필요.
- **수정 (디스크 영구, 패키지 버전 불변 → 적재 stack 안전)**: ① RTools40.exe 를 **절대경로로 직접 silent 설치**(cmdstanpy 자동설치는 상대경로 subprocess `WinError 2` 버그) 후 `install_cmdstan(version=2.37.0, compiler=False)`. ② **4 DLL**(tbb + 런타임 3종)을 `prophet/stan_model/` 에 복사(Windows DLL 검색은 exe 디렉토리 우선). cmdstanpy 가 `~/.cmdstan` 기본 globbing 으로 자동 탐지 → **가동 중 scheduler 재시작 없이 다음 03시 forecast 자동 성공.**
- **검증**: 합성 fit → cam01 실데이터 fit → `scheduler --forecast-now`(production 경로) → ml_predictions 적재 → FastAPI `/ml/predictions` 서빙 전 체인 OK. cam01 보행자 6h 예측 = 18시 107.8(실제 저녁 수준 일치) → 야간 하강(상식적).
- **윈도우 판단(사용자 질문)**: 깨끗한 Segment A(42.8h=1.78주기)는 정오시작·새벽종료라 Prophet trend 가 가짜 −84 하강으로 오해(저점 0 클리핑·피크 억압). **24h 위상정렬이 더 안정**(trend 완만·상식적 곡선). `<2일` 데이터는 daily seasonality 가 trend 로 새는 한계 → **정확도 본검증은 1주일 무중단 데이터 후**.

### Sprint 8 (운영 증분) — Models 페이지 (`70378e7`)

운영 중심 증분. 모델 *비교*(SARIMA/baseline)·*정확도*(MAPE/RMSE)는 1주일 데이터 후로 분리(사용자 결정 3가지: 운영중심 / `config/ml.json` 저장 / BackgroundTasks 비동기).

- **Backend**: `config/ml.json` + `backend/core/ml_config.py`(Pydantic+atomic, **load 는 예외 안 던지고 기본값 fallback → 재시작 안전**). ProphetAdapter/zscore 가 ml.json 하이퍼파라미터 읽음(다음 실행부터 반영, override 유지). `scheduler.run_forecast_daily(camera_ids)` 리팩터. `ml.py` +5 endpoint: `GET /models·/config·/status`, `PUT /config`(범위검증 422), `POST /forecast/run`(BackgroundTasks 비동기 202, camera/site 스코프).
- **Frontend**: `pages/Models.tsx` + `components/models/`(운영상태 / Prophet 예측[하이퍼파라미터 슬라이더 + "지금 재학습"] / zscore 이상감지 카드 + ParamSlider/format) + Analytics 의 ForecastCard 재사용.
- **검증**: 백엔드 import-clean + TestClient 7 endpoint 전수(GET/PUT/POST/422/400) + `npm run build`(2535 모듈, tsc OK). 적재 stack 무중단.
- **⚠️ 라이브 반영**: 코드 변경은 가동 중 프로세스(구버전 메모리)엔 재시작 전까지 미반영. Models 라이브 확인엔 **API(:8000) 재시작 필요**(적재 stack 분리, 데이터 공백 0). ProphetAdapter/zscore 의 ml.json 연동도 다음 재시작부터. 전체 stack 재시작은 1주일 적재 끝난 뒤.

### 비전 파이프라인 재설계 — 스레드 캡처 + 배치 추론

다중 카메라 처리량 병목 해결. 측정상 GPU 가 ~50% 만 쓰이고(메모리 8%, 전력 12W) 카메라당 fps 가 1/N 로 떨어지던 원인 = **직렬 라운드로빈**(GPU 가 프레임 수신/디코드를 기다림) + **per-call Python 오버헤드**.

- **`backend/vision/engine/grabber.py` (신규) — StreamGrabber**: 카메라별 백그라운드 스레드가 소스에서 최신 numpy 프레임만 보관(캡처/추론 분리). `grab()`으로 버퍼를 비워 저지연 유지하되 `retrieve()` 디코드는 상한(~12fps)까지만 → 추론이 안 쓸 프레임 디코드로 GIL 낭비 안 함. 끊김 시 무한 재오픈(자가복구). YouTube 해석(yt-dlp+deno/EJS)도 이리로 이동.
- **`models/base.py` + `ultralytics_yolo.py`**: `predict_batch(frames)` + `filter(result)` 로 분리(배치 predict 1번 + 카메라별 필터), `batch_key()`(모델·imgsz·conf·iou·classes)로 그룹핑. `infer()`/`infer_batch()` 유지(하위호환).
- **`engine/detector.py` Camera**: cap 직접 read 제거 → 그래버 보유. `read()`(신선한 새 프레임만) + `process(person_dets, vehicle_dets, seq)`(추적/카운팅/메트릭)로 분리. 어댑터·summary·vehicle_flows 유지.
- **`runner.py`**: 매 사이클 신선한 프레임 카메라 수집 → `_batched_detect`(동일 batch_key 묶어 predict 1번, 카메라별 filter) → 카메라별 process. 그래버가 자가복구하므로 live/down 리스트 불필요(신선한 프레임 있는 카메라만 처리).
- **벤치마크(RTX 4060 Laptop, 1920/1280 imgsz, 2 모델)**: 기존 2대 1.7fps×2(합 3.4) → **새 2대 3.4×2(합 6.8), 3대 3.4×3(합 ~10)**. **카메라당 fps 2배 + 카메라 수 늘려도 유지**(배치가 추가 부하를 GPU 여유로 흡수). GPU 여전히 30~50%라 4~5대 여지. 단일 카메라는 스레드 오버헤드로 ~4→3fps 소폭 하락(다중 최적화 트레이드오프). end-to-end(런너→exporter→Prometheus→archiver) 메트릭·OD·보행자 카운팅 정상 확인.
- blast radius: Camera/adapter 는 runner 만 사용, exporter/tracker/counter API 불변, 테스트 디렉토리 없음. `verify_detection.py` 독립.

**후속 코드리뷰 fix (`02ad437`)** — 멀티에이전트 리뷰(4 finder, 일주일 무인 관점)로 찾은 결함 4건:
- **runner**: `_batched_detect` 그룹별 추론 `try/except` + `len(raw)==len(frames)` 검증. 한 카메라의 나쁜 프레임/CUDA 일시 오류가 **런너 전체를 죽이던** 문제 격리(기존 KeyboardInterrupt 만 catch). person 추론 실패 카메라는 seq 안 올리고 스킵(빈 결과로 거짓 track 소멸 방지).
- **grabber**: retrieve 실패도 `fail` 카운트 → 손상 JPEG 지속 시 **무한 루프 대신 재오픈**. 디코드 throttle/grab-fail 경로에 sleep(즉시-grab 소스 **busy-spin/코어 점유 방지**). fail 은 프레임 저장 성공 시에만 리셋.
- **detector**: fps `start_time` 을 open()→첫 처리 프레임으로 이동(그래버/yt-dlp 워밍업이 분모 오염 → `crosswalk_fps` 과소보고 수정).
- **run_all.ps1**: `HasExited` 외 엣지·API `/health` **liveness 프로브** 추가(워밍업 45s 유예 후 연속 3회 실패 → hang 으로 보고 강제 재시작).
- 검증: 전체 스택 재기동 80초 무중단(거짓 restart 0), scheduler 실제 PG 행 적재, supervisor 자동 재시작(런너 강제종료→부활), Prophet/API 엔드포인트 전수, 2대 ~3.3fps 크래시 없음. 낮은 위험 6건(좀비스레드 재구성시·connected dead·stdout 미보존·포트 regex 폴백·idle-skip 약화·대량배치 OOM)은 기록만.

### 무인 운영 보강 — 런너 자가복구 + supervisor + yt-dlp EJS (`7fb8c03`)

일주일 무인 데이터 적재 대비 안정성 보강.
- **런너 자가복구** (`backend/vision/runner.py`, `engine/detector.py`): 기존엔 단일 카메라가 ~80초 재연결 실패 시 `step()`→False→풀이 비면 **런너 프로세스 종료**(무인 운영 최대 리스크). 이제 `detector.step()` 은 MAX_FAIL 시 close 후 False 만 반환(블로킹 `_reconnect` 제거), `runner` 가 `down` 리스트에서 10초마다 `open()` 재시도하며 **풀이 비어도 종료하지 않음**(엣지 streamer 처럼 절대 포기 안 함).
- **supervisor** (`scripts/run_all.ps1`, 신규): 엣지·런너·scheduler·API 일괄 기동 + 죽으면 자동 재시작 + 크래시 stderr 보존(`logs/crashes`) + Prometheus 헬스 확인. UTF-8 BOM(PS 5.1 한글). `stream_origin` 없는 카메라는 엣지 자동 기동 생략 → 라즈베리파이 분산 배포 시 메인만 기동.
- **yt-dlp EJS** (`edge/streamer.py`, `engine/detector.py`): `remote_components=["ejs:github"]` 로 YouTube JS 챌린지(n-sig) 해결. deno 런타임 + EJS 솔버(github, 최초 1회 캐시). 없으면 "some formats may be missing" 으로 포맷 누락 위험.
- **run_archiver.ps1**: archiver 가 안 받는 `--hours` → `--backfill`, conda python 사용으로 수정.
- **검증**: GPU YOLO → exporter → Prometheus → archiver → PG enriched row 1행 실증 후 PG/Prometheus 클린 출발선(0행/0시리즈)으로 복원. 보행자 IN/OUT=0 은 신호 교차로라 정상(신호 바뀔 때만 카운트), people_current 상시 측정 확인.

### archiver refactor — 단일 트랜잭션 + idle 스킵 (`906b9b7`)
코드리뷰 보류 항목 반영.
- archiver: snapshot + flows 를 **한 트랜잭션**으로 커밋(부분 실패로 orphan flow 방지), `(camera_id, timestamp)` 충돌 시 윈도우 통째 멱등 skip.
- **idle 스킵**: fps_avg=0 && 모든 delta=0 인 분은 전부-0 행을 만들지 않음(daily/weekly 평균 오염 방지 + 1440분 backfill 시 gauge 쿼리 절약). 카운터가 증가했으면 실데이터로 간주해 적재.
- `/snapshots` API 에 시간창 param.

### Sprint 7.2 — 멀티에이전트 전수 버그 진단 (`47e686f`, 7.1 과 동일 커밋)
- 멀티에이전트 전수 진단 → **18 고유 결함 수정**.
- **ForecastCard 완전 복구**: metric 이름 계약 통일 + Prometheus 쿼리 `le=2000` 등.

### Sprint 7.1 — 사용자 발견 결함 + 전수 리뷰 (`47e686f`)

발표 직전 실사용 중 발견한 결함 + frontend/backend 전수 리뷰로 잡은 잠재 결함.

**Frontend — LineEditor 4가지 버그 (사용자 신고)**:
- `mode` / `pending` 이 `useEffect(() => {...}, [])` 의 closure 에 캡처되어 `setMode("add-person")` 후에도 핸들러 안 mode 는 "select" 그대로 → 캔버스 클릭이 선 그리기로 안 이어짐. `useRef` 패턴으로 항상 최신값 읽도록 수정
- handle drag 가 `object:moving` 에서 `setLines` 호출 → lines effect 재실행으로 handle 객체가 매번 remove+재생성 → drag context 끊김. drag 중에는 fabric line 의 끝점만 동시 mutate, `object:modified` (mouse up) 에서만 state commit
- `FabricImage.fromURL(url, { crossOrigin: "anonymous" })` 가 엣지 CORS 헤더 없을 때 silent fail. `crossOrigin` 제거 + catch 에서 Alert 로 사용자 안내
- streamer `/snapshot.jpg` 에 CORSMiddleware 추가 (보수적 안전망)

**Frontend — Dashboard 정보 확장 (사용자 요청)**:
- `LiveCameraMetrics` 에 `people_in_24h` / `people_out_24h` 추가
- `prometheus.ts` 에 `sum by (camera_id) (increase(crosswalk_people_{in,out}_total[24h]))` 2개 query 추가 (Promise.all 병렬)
- `CameraCard` 에 "유입 24h / 유출 24h" 박스 (LogIn/LogOut 아이콘)
- `SiteOverview` 의 "현재 보행자 (합계)" 카드 밑에 `↑유입 X · ↓유출 Y · 24h` 작은 글씨

**Frontend — 전수 리뷰 후 4건 픽스**:
- `ForecastCard`: `_Unused` export 제거 / Recharts Area band 를 흰색 Area 로 덮기 → `band: [low, high]` tuple + 단일 Area 로 정리 / `mergeSnapshotsByTimestamp` 의 max sum 오류 → `Math.max`, `(prev+r)/2` 누적 평균 오류 → 카메라 수로 나누기 + `_n` 카운터
- `CameraDetailDialog`: 30분 차트 `people[i]`/`vehicle[i]` 인덱스 매칭 → timestamp 기반 `Map` merge (길이 불일치 안전)
- `CameraAddDialog`: Dialog 닫힘 시 `useEffect` 로 form + mutation reset
- `CameraCard.useTickEvery`: `fn` 매 렌더 새 reference → `fnRef` 패턴으로 setInterval 재설정 회피

**Backend — 전수 리뷰 후 5건 픽스 (3 CRITICAL + 2 MEDIUM)**:
- `api/main.py` CORS `allow_methods=["GET"]` → `["GET","POST","PUT","DELETE","OPTIONS"]`. Sprint 6 cameras CRUD/test-connection 이 dev vite proxy 우회 없이 (production · 다른 origin) cross-origin 환경에서 막혀 있던 결함 — 이제 preflight OPTIONS 200
- `vision/models/ultralytics_yolo.py` `predict(iou=0.65)` 하드코딩 → `iou=self.cfg.iou`. **DetectorTab UI 의 iou 슬라이더가 실제 효과 0 이던 결함**. cameras.json 의 person.iou=0.55 / vehicle.iou=0.5 가 이제 실제 NMS 임계값
- `analytics/forecast/prophet_predictor.py` Prometheus epoch → `pd.to_datetime(unit="s")` = UTC naive, isoformat 결과 tz suffix 없음. `utc=True → tz_convert("Asia/Seoul") → tz_localize(None)` 로 KST naive 통일. **ForecastCard 의 actual + forecast 9시간 어긋남 해결**
- `api/main.py` 진입점에 `sys.stdout/stderr.reconfigure(encoding="utf-8")` 안전망 추가 + lifespan print em-dash 제거 (cp949 startup 실패 회피)
- `core/db.py` engine 에 `pool_pre_ping=True, pool_recycle=3600` 추가. 장기 운영 시 PG idle timeout 후 stale connection OperationalError 회피

**검증**:
- Frontend `npm run build` → 2530 modules, JS 1050 kB / gzip 309 kB
- Backend 전부 import 통과. CORS preflight OPTIONS → 200 + `Allow-Methods: GET,POST,PUT,DELETE,OPTIONS`. KST 변환 unit-check 통과 (`1716883200 UTC → 2024-05-28T17:00:00 naive`)
- 운영 영향: vision runner (T3) / FastAPI (T5) / scheduler (T4) 재시작 시 새 동작. 엣지 (T2) 도 streamer CORS 적용 위해 재시작 필요

### Sprint 7 — Analytics 페이지 (EDA) (`7b04c0a`)
**Backend**:
- `backend/api/scope.py` 신규 — `resolve_camera_ids(camera_id, site_id)` helper. camera_id XOR site_id 검증 (둘 다 / 둘 다 없음 → 400). site_id 면 cameras.json 에서 그 site 의 모든 camera_id 반환
- `backend/api/routers/analytics.py`:
  - `GET /analytics/daily-pattern` — `site_id` 옵션 추가. site 모드 = 부지 안 모든 카메라의 hour_of_day 평균
  - `GET /analytics/od-matrix` — `site_id` 옵션. site 모드 = 부지 안 모든 카메라의 같은 라벨 OD 합산
  - `GET /analytics/weekly-pattern` 신규 — `(day_of_week, hour_of_day)` GROUP BY, 최대 7×24 = 168 셀, heatmap 용
- `backend/api/routers/ml.py`:
  - `GET /ml/anomalies` — `site_id` 옵션. site 모드 = 부지 안 모든 카메라 anomaly_logs 합쳐 timestamp DESC
  - `GET /ml/predictions` — `site_id` 옵션. site 모드 = (metric, model) 그룹별로 카메라들의 forecast 를 동일 ds 에서 value/lower/upper 합산 → 단일 PredictionPayload 반환. 통계적 엄밀성보다 시각화 우선 (camera_id 필드는 `site:<site_id>` 형식)

**Frontend** — Analytics 페이지 (placeholder → 실 데이터):
- `frontend/src/types.ts` — `WeeklyCell`, `AnalyticsScope = {kind:"camera",cameraId} | {kind:"site",siteId}` 추가
- `frontend/src/api/v2.ts` — 모든 analytics/ml 함수가 `AnalyticsScope` 객체 받음. 기존 호출자(SiteOverview / CameraDetailDialog / ODLabelsTab) 3곳 갱신
- `components/analytics/` 7개 신규:
  - `AnalyticsHeader.tsx` — 부지 통합 ↔ 카메라 단위 토글 (shadcn tabs) + site 드롭다운 + camera 드롭다운 (계층). 첫 진입 시 자동으로 첫 site 의 부지 통합 모드
  - `EmptyState.tsx` — 공용 빈 상태 카드 (제목 + 힌트 + 선택적 progress bar)
  - `DailyPatternCard.tsx` — Recharts LineChart. hour_of_day x축, people/vehicles 두 line. 24시간 모두 표시 (빈 시간 0 채움)
  - `WeeklyPatternHeatmap.tsx` — **직접 SVG/CSS grid 7×24** (의존성 0). 보행자/차량 토글, hover tooltip, intensity 범례
  - `ODHeatmapCard.tsx` — from×to 매트리스, intensity 색상 + 셀에 숫자
  - `ForecastCard.tsx` — Recharts ComposedChart. **과거 24h actual + 향후 6h forecast (lower/upper Area band)** + ReferenceLine "지금". site 모드는 카메라별 snapshots 병렬 fetch 후 timestamp 별 reduce. 보행자/차량 토글, MAPE 표시 (있을 때)
  - `AnomalyLogCard.tsx` — table list (시각/카메라/메트릭/z/현재/평균)
- `pages/Analytics.tsx` — Header + 2-column grid (이상 로그는 full-width)

**검증**:
- Backend smoke: 5 endpoint + XOR 검증 모두 통과. weekly-pattern 실데이터 3 cell, OD `a→b: 6대`
- `npm run build` → 2530 modules (Sprint 6 +13), JS 1048 kB / gzip 309 kB (Sprint 6 +54 kB)
- dev `:5173` 응답 200, Vite proxy 신규 weekly-pattern 정상 라우팅
- 데이터 없는 카드 (predictions, anomalies) 는 EmptyState 안내문 표시

### Sprint 6 — Cameras CRUD + 웹 setup (`c2a55be`)
**Backend**:
- `backend/core/config.py` — `save_config()` 추가: Pydantic 재검증 → 임시 파일 → `os.replace` (atomic, Windows 호환)
- `backend/api/routers/cameras.py`:
  - `POST /cameras` — 새 카메라 추가. 첫 카메라의 detector 설정을 템플릿으로 복사, 보행자 선은 near/mid/far placeholder 자동 생성
  - `PUT /cameras/{id}` — 부분 수정. person_lines 의 라벨 set 이 {near, mid, far} 이어야 함 (422)
  - `DELETE /cameras/{id}` — 삭제. 마지막 1대는 422
  - `POST /cameras/{id}/test-connection` — 엣지 `/info` 호출 (2s timeout), 응답 시간·상태 코드·body 반환

**Frontend** — Cameras 페이지 강화 (master-detail):
- `pages/Cameras.tsx` — 좌측 리스트 + 우측 Tabs (정보 / 선 그리기 / OD 라벨)
- `components/cameras/CameraList.tsx` — site 그룹화 + 카메라 추가 버튼
- `components/cameras/CameraInfoTab.tsx` — 메타데이터 편집 + 저장 + 삭제 + 엣지 연결 테스트 (TestResultAlert)
- `components/cameras/LineEditorTab.tsx` — Fabric.js 캔버스. snapshot 1장 freeze + "다시 찍기" 버튼.
  - 도구: 선택 / +보행자 / +차량 모드
  - 끝점 드래그로 좌표 수정, 선 클릭으로 활성화
  - 보행자 라벨 = near/mid/far 강제 (탭 버튼), 차량 라벨 = 자유 텍스트
  - 검증: 보행자 정확히 3선 + 라벨 set {near, mid, far}, 차량 라벨 중복 X
- `components/cameras/ODLabelsTab.tsx` — vehicle_lines 의 모든 OD 페어 + 최근 1주일 누적치
- `components/cameras/CameraAddDialog.tsx` — id/site/source/stream_origin 입력
- `components/cameras/DetectorTab.tsx` — **YOLO 추론 파라미터 UI**: 보행자/차량 각각 conf·iou·min_box·aspect_min/max 슬라이더+직접입력, 모델 파일명, imgsz (32배수 프리셋). aspect_min>aspect_max 즉시 차단
- 백엔드: `CameraDetail` 응답에 `person_params/vehicle_params/model_params` 직렬화. `PUT` 에서 같은 3개 그룹 부분 패치 가능 (범위 검증 + aspect 검증 422)
- shadcn 추가: `tabs`, `input`, `label`, `separator`, `alert`, `slider`
- 의존성 추가: `fabric@6`, `@radix-ui/react-{tabs,label,separator,slider}`
- 부수: `scripts/run_api.ps1` 잔재 수정 (`$Host` 자동변수 충돌 → `$BindHost`, `src.api.main` → `backend.api.main`)

**검증**:
- `npm run build` → 2517 modules (Sprint 5 +22), JS 993 kB (gzip 295 kB) — fabric.js ~+330 kB
- dev `:5173` 응답 OK (`/`, `/cameras`, `/src/main.tsx` 모두 HTTP 200)
- `save_config` round-trip 테스트: cameras.json 읽고 다시 쓰면 id/site_id/line 라벨 그대로 보존

### Sprint 5 — Frontend SPA + 라우터 분리 + site_id (`39dea6b`)
**Backend**:
- `config/cameras.json` + `backend/core/config.py` — `site_id`, `site_name` 도입. `AppConfig.sites()` helper + `SiteSummary` 추가
- `backend/api/main.py` 슬림화 → `backend/api/routers/` 5개로 분리: `health`, `sites`, `cameras`, `analytics`, `ml`
- 신규 엔드포인트:
  - `GET /api/v2/sites` — site 별 카메라 묶음
  - `GET /api/v2/cameras`, `GET /api/v2/cameras/{id}` — 메타 + 선 좌표
  - `GET /api/v2/analytics/daily-pattern` — `hour_of_day` GROUP BY
  - `GET /api/v2/analytics/od-matrix` — `(from_label, to_label)` GROUP BY
  - `GET /api/v2/ml/predictions` — `(metric, model_name)` 별 최신 1행 + JSON forecast 파싱
- FastAPI 버전 2.1.0

**Frontend** (`frontend/` 전체 신규):
- 스택: React 18 + Vite 5 + TypeScript + Tailwind v3 + shadcn/ui (`new-york`, slate, 컴포넌트 5개 직접 작성: card/button/dialog/badge/skeleton) + Recharts + TanStack Query v5 + React Router v6
- Vite proxy: `/api/*` → :8000, `/prom/*` → :9090
- Layout: Sidebar (Sprint 별 메뉴 라벨) + Header (FastAPI health 배지)
- **Dashboard (B, 부지 통합 모드 c)**:
  - 상단 `SiteOverview` — 부지 합계 카드 (보행자/차량/OD 상위 3)
  - 격자 `CameraCard` — 5초 폴링 `/snapshot.jpg` + IN/OUT + 혼잡도 배지
  - 카드 클릭 → `CameraDetailDialog` — 큰 MJPEG 스트림 + 30분 Recharts 시계열 + OD 매트리스
- Cameras 페이지: 읽기 전용 (Sprint 6 에서 CRUD + Fabric.js 캔버스 도입)
- Analytics/Models: placeholder (Sprint 7/8)

**검증**:
- Node 20 LTS 를 `vision_project` conda env 에 conda-forge 로 추가 설치
- `npm install` (223 packages) + `npm run build` (`tsc -b && vite build`, 2495 modules) 성공
- `npm run dev` → `:5173` HTTP 200 응답 확인

### Cleanup — 모노레포 정리 (`e5ffe17`)
- `src/` → `backend/` rename (history 보존, import 일괄 변경)
- `frontend/` 디렉토리 신규 (Sprint 5 시작점)
- 삭제: `prometheus-3.5.1.windows-amd64/` (576MB), `output/` 비디오 5개 (~570MB), 사용 안 하는 YOLO weights 5개 (~94MB), legacy `config.json`, 일회성 스크립트
- `docs/` + `report/` 전면 재작성: ARCHITECTURE.md / DEVELOPMENT.md / SPRINT_LOG.md / report/system_overview.md
- 총 ~1.24GB 절약

---

## 핵심 설계 결정 (사용자 확정)

| 영역 | 결정 |
|---|---|
| 다중 카메라 프로세스 모델 | A — 단일 프로세스 + 라운드로빈 (메인 노드 안에서) |
| 분산 모델 (엣지/메인 분할) | 엣지 = 영상만 (라즈베리파이 호환), 메인 = YOLO |
| 영상 전송 채널 | MJPEG over HTTP (cv2 + 브라우저 호환) |
| ModelAdapter 책임 범위 | 광범위 — 필터/클래스 매핑까지 |
| RDB 적재 정책 | 1분 평균 + 풍부 컬럼 (`find_peaks` 폐기) |
| DB 마이그레이션 | Alembic 완전 전환 |
| Prometheus 운영 | Docker 컨테이너 |
| ForecastAdapter | 골격만 도입, SARIMA/baseline 은 1주일치 모이면 추가 |
| 테스트 | 로컬 pytest, CI 없음 |
| 프로젝트 구조 | `backend/` + `frontend/` 모노레포 (Sprint 5 부터 SPA) |
