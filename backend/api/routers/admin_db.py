"""
DB 관리 라우터 — master 전용. **정형(curated) 작업만**(임의 SQL 없음).

- GET  /admin/db/status        : 부지·카메라별 적재 현황 + 고아(config 없는 camera_id) + Prometheus 상태
- POST /admin/db/remove-camera : 카메라 완전 삭제(설정[있으면]+4개 적재 테이블+Prometheus 시리즈). 타이핑 확인.
- POST /admin/db/delete-older  : 기준 시각 이전 행 삭제(스코프 all|site|camera). PG 한정.
- POST /admin/db/reset-all     : 적재 테이블 TRUNCATE + Prometheus crosswalk_* 전체 삭제. auth.* 불가침.

삭제는 적재 데이터에만 영향(auth 스키마 불가침). 적재 스택은 계속 새 행을 쌓는다.
"""
import os
import re
from datetime import datetime
from typing import List, Optional

import requests
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from backend.core.db import get_db, engine
from backend.core import models
from backend.core.config import load_config, AppConfig
from backend.api.auth import require_role
from backend.api.routers._config_write import commit as _commit, _config_lock

router = APIRouter(prefix="/api/v2/admin/db", tags=["admin-db"],
                   dependencies=[Depends(require_role("master"))])

PROMETHEUS_URL = os.getenv("PROMETHEUS_URL", "http://localhost:9090")

# camera_id 화이트리스트 — Prometheus 셀렉터 `{camera_id="..."}` 인터폴레이션 인젝션 차단.
# 실제 camera_id(예: intersection_01)는 모두 통과. 따옴표/공백/특수문자가 든 값은 거부.
_CAMERA_ID_RE = re.compile(r"^[A-Za-z0-9._:-]+$")

# 카메라 스코프 적재 테이블 — (모델, 시간 컬럼). ml_predictions 만 run_at.
_CAM_MODELS = [models.TrafficSnapshot, models.VehicleFlow, models.AnomalyLog, models.MLPrediction]
_TS_COL = {
    models.TrafficSnapshot: models.TrafficSnapshot.timestamp,
    models.VehicleFlow: models.VehicleFlow.timestamp,
    models.AnomalyLog: models.AnomalyLog.timestamp,
    models.MLPrediction: models.MLPrediction.run_at,
}


# ── Prometheus admin API (localhost) ────────────────────────────────────────
def _prom_ok() -> bool:
    try:
        return requests.get(f"{PROMETHEUS_URL}/-/healthy", timeout=3).status_code == 200
    except Exception:
        return False


def _prom_delete_series(selectors: List[str]) -> bool:
    """delete_series — 실패해도 PG 작업은 유지(로그만). 반환=성공 여부."""
    try:
        r = requests.post(
            f"{PROMETHEUS_URL}/api/v1/admin/tsdb/delete_series",
            params=[("match[]", s) for s in selectors], timeout=8,
        )
        return r.status_code in (204, 200)
    except Exception as e:
        print(f"[admin_db] Prometheus delete_series 실패: {e}")
        return False


# ── Schemas ─────────────────────────────────────────────────────────────────
class CameraDbStat(BaseModel):
    camera_id: str
    name: str
    snapshots: int
    flows: int
    anomalies: int
    predictions: int
    latest_ts: Optional[datetime] = None


class SiteDbStat(BaseModel):
    site_id: str
    site_name: str
    cameras: List[CameraDbStat]


class OrphanStat(BaseModel):
    camera_id: str
    snapshots: int
    flows: int
    anomalies: int
    predictions: int


class DbStatus(BaseModel):
    sites: List[SiteDbStat]
    orphans: List[OrphanStat]
    weather_count: int
    backtests_count: int
    prometheus_ok: bool


def _counts(db: Session, cam_col) -> dict:
    return {r[0]: r[1] for r in db.query(cam_col, func.count()).group_by(cam_col).all()}


# ── 상태 ────────────────────────────────────────────────────────────────────
@router.get("/status", response_model=DbStatus)
def db_status(db: Session = Depends(get_db)):
    cfg = load_config()
    name_of = {c.id: (c.name or c.id) for c in cfg.cameras}
    config_ids = {c.id for c in cfg.cameras}

    snap_c = _counts(db, models.TrafficSnapshot.camera_id)
    flow_c = _counts(db, models.VehicleFlow.camera_id)
    anom_c = _counts(db, models.AnomalyLog.camera_id)
    pred_c = _counts(db, models.MLPrediction.camera_id)
    latest = dict(
        db.query(models.TrafficSnapshot.camera_id, func.max(models.TrafficSnapshot.timestamp))
        .group_by(models.TrafficSnapshot.camera_id).all()
    )

    def s(cid):
        return dict(snapshots=snap_c.get(cid, 0), flows=flow_c.get(cid, 0),
                    anomalies=anom_c.get(cid, 0), predictions=pred_c.get(cid, 0))

    sites = [
        SiteDbStat(
            site_id=sm.site_id, site_name=sm.site_name,
            cameras=[CameraDbStat(camera_id=cid, name=name_of.get(cid, cid),
                                  latest_ts=latest.get(cid), **s(cid))
                     for cid in sm.camera_ids],
        )
        for sm in cfg.site_summaries()
    ]

    orphan_ids = sorted((set(snap_c) | set(flow_c) | set(anom_c) | set(pred_c)) - config_ids)
    orphans = [OrphanStat(camera_id=cid, **s(cid)) for cid in orphan_ids]

    return DbStatus(
        sites=sites, orphans=orphans,
        weather_count=db.query(func.count(models.WeatherSnapshot.id)).scalar() or 0,
        backtests_count=db.query(func.count(models.ModelBacktest.id)).scalar() or 0,
        prometheus_ok=_prom_ok(),
    )


# ── 카메라 완전 삭제 ──────────────────────────────────────────────────────────
class RemoveCameraPayload(BaseModel):
    camera_id: str
    confirm: str  # camera_id 와 일치해야 실행


def _delete_camera_rows(db: Session, cid: str) -> int:
    total = 0
    for model in _CAM_MODELS:
        total += db.query(model).filter(model.camera_id == cid).delete(synchronize_session=False)
    db.commit()
    return total


_LAST_CAM = "마지막 카메라는 삭제할 수 없습니다 (cameras 배열이 비면 안 됨)"


@router.post("/remove-camera")
def remove_camera(payload: RemoveCameraPayload, db: Session = Depends(get_db)):
    """활성 카메라: 데이터+Prometheus 삭제 후 config 제거. 고아: 데이터만(config 없음).

    순서 = 데이터 먼저 → config 마지막: 중간 실패해도 config 가 보존돼 같은 camera_id 로 멱등 재시도 가능.
    전역 config 락은 read-modify-write 구간만 잡아(긴 DB/HTTP I/O 는 락 밖) 다른 설정 변경을 막지 않는다.
    """
    cid = payload.camera_id
    if not _CAMERA_ID_RE.match(cid):
        raise HTTPException(status_code=400, detail="잘못된 camera_id 형식")
    if payload.confirm != cid:
        raise HTTPException(status_code=400, detail="확인 문자열이 camera_id 와 일치하지 않습니다")

    # 1) config 제거를 먼저 — 락 안에서 가드+제거를 원자적으로(동시 remove 가 가드 사이로 끼어드는 race 차단).
    #    고아(config 없음)면 이 단계 생략. 락은 이 read-modify-write 만(긴 DB/HTTP I/O 는 아래 락 밖).
    config_removed = False
    with _config_lock:
        cur = load_config()
        if any(c.id == cid for c in cur.cameras):
            if len(cur.cameras) <= 1:
                raise HTTPException(status_code=422, detail=_LAST_CAM)
            remaining = [c for c in cur.cameras if c.id != cid]
            _commit(AppConfig(metrics_port=cur.metrics_port, sites=cur.sites, cameras=remaining))
            config_removed = True

    # 2) 데이터 + Prometheus (락 밖). 여기서 실패하면 행이 남아 status 의 '고아'로 노출되고,
    #    같은 camera_id 로 재호출 시 config 단계는 건너뛰고 데이터만 멱등 정리된다.
    rows = _delete_camera_rows(db, cid)
    prom = _prom_delete_series([f'{{camera_id="{cid}"}}'])

    return {
        "camera_id": cid, "config_removed": config_removed, "rows_deleted": rows, "prometheus": prom,
        "note": "라이브 카메라는 비전 런너 재시작 전까지 exporter 가 Prometheus 시리즈를 재생성할 수 있습니다.",
    }


# ── 기간 이전 삭제 (PG 한정) ──────────────────────────────────────────────────
class DeleteOlderPayload(BaseModel):
    before: datetime
    scope: str = "all"  # all | site | camera
    site_id: Optional[str] = None
    camera_id: Optional[str] = None
    confirm: str        # "DELETE"


@router.post("/delete-older")
def delete_older(payload: DeleteOlderPayload, db: Session = Depends(get_db)):
    if payload.confirm != "DELETE":
        raise HTTPException(status_code=400, detail='확인 문자열이 일치하지 않습니다 ("DELETE")')
    # DB 컬럼은 KST-naive — aware 입력이 와도 naive 로 정규화(9시간 오차/바인딩 오류 방지).
    before = payload.before.replace(tzinfo=None) if payload.before.tzinfo else payload.before
    if before >= datetime.now():
        raise HTTPException(status_code=422,
                            detail="미래 시각은 사용할 수 없습니다 (전체 삭제는 '전체 초기화'를 쓰세요)")
    cfg = load_config()
    if payload.scope == "camera":
        if not payload.camera_id or not _CAMERA_ID_RE.match(payload.camera_id):
            raise HTTPException(status_code=422, detail="유효한 camera_id 가 필요합니다")
        cam_ids: Optional[List[str]] = [payload.camera_id]
    elif payload.scope == "site":
        if not payload.site_id:
            raise HTTPException(status_code=422, detail="site_id 가 필요합니다")
        cam_ids = [c.id for c in cfg.cameras if c.site_id == payload.site_id]
        if not cam_ids:  # 빈 in_([]) 로 0행 '성공' 오해 방지
            raise HTTPException(status_code=422, detail="해당 부지에 카메라가 없습니다")
    else:
        cam_ids = None  # 전체

    # 적재 트랜잭션과 무한 대기 방지(행 락 경합 시 5s 후 실패).
    db.execute(text("SET LOCAL lock_timeout = '5s'"))
    total = 0
    for model in _CAM_MODELS:
        q = db.query(model).filter(_TS_COL[model] < before)
        if cam_ids is not None:
            q = q.filter(model.camera_id.in_(cam_ids))
        total += q.delete(synchronize_session=False)
    db.commit()
    # Prometheus 는 시간 스코프 삭제 미지원(시리즈 단위) → PG 만. (전체 정리는 reset-all 사용.)
    return {"rows_deleted": total, "before": before, "scope": payload.scope}


# ── 전체 초기화 ───────────────────────────────────────────────────────────────
class ResetAllPayload(BaseModel):
    confirm: str  # "RESET"
    include_weather: bool = False
    include_backtests: bool = False


@router.post("/reset-all")
def reset_all(payload: ResetAllPayload):
    if payload.confirm != "RESET":
        raise HTTPException(status_code=400, detail='확인 문자열이 일치하지 않습니다 ("RESET")')
    tables = ["traffic_snapshots", "vehicle_flows", "anomaly_logs", "ml_predictions"]
    if payload.include_weather:
        tables.append("weather_snapshots")
    if payload.include_backtests:
        tables.append("model_backtests")
    with engine.begin() as conn:
        # 적재가 같은 테이블에 INSERT 중이면 TRUNCATE(ACCESS EXCLUSIVE)가 대기 → 5s 후 실패(무한대기 방지).
        conn.execute(text("SET LOCAL lock_timeout = '5s'"))
        conn.execute(text(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY"))
    prom = _prom_delete_series(['{__name__=~"crosswalk_.*"}'])
    return {"truncated": tables, "prometheus": prom}
