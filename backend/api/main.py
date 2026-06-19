"""
Traffic Monitor ML/Analytics API (v2)

분석/ML 트랙 전용 백엔드. PostgreSQL 위 정제된 스냅샷·OD·이상 로그·예측을 서빙한다.
실시간 메트릭은 Prometheus(:9090) 그대로, 이 API 는 PG 위의 분석 뷰 + cameras.json 메타만 담당.

Sprint 5 부터 단일 파일이 아니라 라우터별 분리 (backend/api/routers/).
ETL 스케줄링은 backend/analytics/scheduler.py 별도 워커.
"""
import os
import sys
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timedelta

# Windows cp949 콘솔에서 em-dash 등 유니코드 print 가 startup 시 실패해
# uvicorn lifespan 자체가 죽는 일이 없도록 utf-8 로 재구성. (entry 별로 도입한
# 패턴을 api 진입점에도 적용 — DEVELOPMENT.md 의 알려진 이슈)
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace",  # type: ignore[attr-defined]
                            line_buffering=True)
    except Exception:
        pass

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.core.db import engine
from backend.api.routers import (
    health, sites, cameras, analytics, ml, weather, auth, users, admin_db, admin_models,
)
from backend.api.auth import get_current_user


def _parse_origins() -> list[str]:
    raw = os.getenv(
        "CORS_ALLOW_ORIGINS",
        "http://localhost:3333,http://127.0.0.1:3333,http://localhost:5173,http://127.0.0.1:5173",
    )
    return [o.strip() for o in raw.split(",") if o.strip()]


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    앱 수명주기. 스키마는 Alembic 이 관리 (create_all 제거).
    ETL 스케줄링은 backend/analytics/scheduler.py 별도 워커가 담당하므로 인라인 모드는
    legacy compat 으로만 유지.
    """
    print(f"[Startup] FastAPI v2 - DB engine: {engine.url}")
    print("[Startup] 스키마는 Alembic 이 관리 (python -m alembic upgrade head 로 적용)")

    enable_etl = os.getenv("ENABLE_INLINE_ETL", "0") == "1"
    etl_task = None
    if enable_etl:
        etl_task = asyncio.create_task(_inline_etl_loop())
        print("[Startup] Inline ETL scheduler started (legacy mode).")

    yield

    if etl_task:
        etl_task.cancel()
        try:
            await etl_task
        except asyncio.CancelledError:
            pass


async def _inline_etl_loop():
    """레거시 인라인 ETL — ENABLE_INLINE_ETL=1 일 때만. 평시엔 별도 scheduler.py 권장."""
    while True:
        now = datetime.now()
        next_minute = (now.replace(second=0, microsecond=0) + timedelta(minutes=1))
        sleep_sec = (next_minute - now).total_seconds()
        try:
            await asyncio.sleep(sleep_sec)
        except asyncio.CancelledError:
            return
        try:
            from backend.analytics.etl.archiver import run_all_cameras
            await asyncio.to_thread(run_all_cameras, end_at=datetime.now())
        except Exception as e:
            print(f"[ETL] failed: {e}")


app = FastAPI(
    title="Traffic Monitor ML/Analytics API",
    version="2.1.0",  # Sprint 5: routers 분리 + sites/cameras/od-matrix/daily-pattern 추가
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_parse_origins(),
    allow_credentials=True,
    # Sprint 6 cameras CRUD: POST/PUT/DELETE + preflight OPTIONS 모두 필요.
    # 기존 GET-only 가 cross-origin 환경 (dev vite proxy 우회 없이 직접 호출 시,
    # production 빌드 등)에서 cameras 편집/삭제를 막아 왔음.
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    # Phase 3: 쿠키 기반 인증 — Authorization 헤더는 안 쓰지만 명시적으로 조임.
    allow_headers=["Content-Type", "Authorization"],
)

# ── 라우터 등록 ────────────────────────────────────────────────────────────
# public: health(상태) + auth(로그인). 그 외는 로그인 필수(라우터 레벨 의존성).
app.include_router(health.router)
app.include_router(auth.router)

_login_required = [Depends(get_current_user)]   # viewer 도 읽기 가능 — mutation 은 라우터 내 require_role("admin")
app.include_router(sites.router, dependencies=_login_required)
app.include_router(cameras.router, dependencies=_login_required)
app.include_router(analytics.router, dependencies=_login_required)
app.include_router(ml.router, dependencies=_login_required)
app.include_router(weather.router, dependencies=_login_required)
app.include_router(users.router)         # 라우터 자체에 require_role("master") 가드
app.include_router(admin_db.router)      # master 전용 (DB 관리)
app.include_router(admin_models.router)  # master 전용 (모델 관리)
