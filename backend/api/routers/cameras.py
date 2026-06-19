"""
카메라 라우터 — Sprint 5 (GET) + Sprint 6 (POST/PUT/DELETE/test-connection).

웹 setup 흐름:
  1. POST /cameras  → 새 카메라 추가 (placeholder 선 3개 자동 — 곧바로 LineEditor 로 교체)
  2. PUT  /cameras/{id} → 선 좌표·라벨·source 수정
  3. POST /cameras/{id}/test-connection → 엣지 /info 호출해 연결 상태 확인

cameras.json 의 일관성은 backend.core.config.save_config 가 보장:
  - Pydantic 재검증 (보행자 선 정확히 3개 등)
  - atomic rename (os.replace)
"""
import threading
import time
from typing import List, Optional
from urllib.parse import urlparse
import urllib.request
import urllib.error

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field

from backend.core.config import (
    AppConfig,
    CameraConfig,
    ClassConfig,
    Line,
    load_config,
)
from backend.api.routers._config_write import with_config_lock as _with_config_lock, commit as _commit
from backend.api.auth import require_role, get_current_user, accessible_site_ids
from backend.core.db import get_db
from backend.core.models import User
from sqlalchemy.orm import Session

router = APIRouter(prefix="/api/v2", tags=["cameras"])


# ── Payloads ────────────────────────────────────────────────────────────────
class LinePayload(BaseModel):
    label: str
    points: List[List[int]]


class ClassParams(BaseModel):
    """detector 파라미터 — person 또는 vehicle 한 쪽의 임계값들."""
    conf: float
    iou: float
    min_box: int
    aspect_min: float
    aspect_max: float


class ModelParams(BaseModel):
    """YOLO 모델 파일과 입력 크기 설정."""
    person_name: str
    person_imgsz: int
    vehicle_name: str
    vehicle_imgsz: int


class CameraDetail(BaseModel):
    id: str
    name: str
    site_id: str
    site_name: str
    source: str
    stream_origin: str
    person_lines: List[LinePayload]
    vehicle_lines: List[LinePayload]
    person_params: ClassParams
    vehicle_params: ClassParams
    model_params: ModelParams
    person_count_mode: str  # "triple"(3선 순차) | "tripwire"(단일 선)


class CameraCreatePayload(BaseModel):
    """새 카메라 추가용. 선은 비워둬도 placeholder 가 들어가서 곧바로 setup 할 수 있다."""
    id: str = Field(..., min_length=1, max_length=64)
    site_id: str = Field("default", min_length=1, max_length=64)
    site_name: str = ""
    name: str = ""
    source: str = Field(..., min_length=1)
    stream_origin: str = ""


class ClassParamsUpdate(BaseModel):
    conf: Optional[float] = Field(None, ge=0.0, le=1.0)
    iou: Optional[float] = Field(None, ge=0.0, le=1.0)
    min_box: Optional[int] = Field(None, ge=0, le=10000)
    aspect_min: Optional[float] = Field(None, ge=0.0, le=20.0)
    aspect_max: Optional[float] = Field(None, ge=0.0, le=20.0)


class ModelParamsUpdate(BaseModel):
    person_name: Optional[str] = None
    person_imgsz: Optional[int] = Field(None, ge=32, le=4096)
    vehicle_name: Optional[str] = None
    vehicle_imgsz: Optional[int] = Field(None, ge=32, le=4096)


class CameraUpdatePayload(BaseModel):
    """카메라 수정 (모든 필드 optional)."""
    site_id: Optional[str] = None
    site_name: Optional[str] = None
    name: Optional[str] = None
    source: Optional[str] = None
    stream_origin: Optional[str] = None
    person_lines: Optional[List[LinePayload]] = None
    vehicle_lines: Optional[List[LinePayload]] = None
    person_params: Optional[ClassParamsUpdate] = None
    vehicle_params: Optional[ClassParamsUpdate] = None
    model_params: Optional[ModelParamsUpdate] = None
    person_count_mode: Optional[str] = None  # "triple" | "tripwire"


class PreviewPayload(BaseModel):
    """트래킹 프리뷰용 오버라이드 파라미터(저장 안 함). 미지정 필드는 cameras.json 값 사용."""
    person_params: Optional[ClassParamsUpdate] = None
    vehicle_params: Optional[ClassParamsUpdate] = None
    model_params: Optional[ModelParamsUpdate] = None


class TestConnectionResult(BaseModel):
    ok: bool
    url: str
    status_code: Optional[int] = None
    elapsed_ms: Optional[float] = None
    info: Optional[dict] = None
    error: Optional[str] = None


# ── Helpers ─────────────────────────────────────────────────────────────────
def _to_detail(cam: CameraConfig) -> CameraDetail:
    return CameraDetail(
        id=cam.id,
        name=cam.name,
        site_id=cam.site_id,
        site_name=cam.site_name or cam.site_id,
        source=cam.source,
        stream_origin=cam.stream_origin,
        person_lines=[LinePayload(label=ln.label, points=ln.points) for ln in cam.person.lines],
        vehicle_lines=[LinePayload(label=ln.label, points=ln.points) for ln in cam.vehicle.lines],
        person_params=ClassParams(
            conf=cam.person.conf, iou=cam.person.iou, min_box=cam.person.min_box,
            aspect_min=cam.person.aspect_min, aspect_max=cam.person.aspect_max,
        ),
        vehicle_params=ClassParams(
            conf=cam.vehicle.conf, iou=cam.vehicle.iou, min_box=cam.vehicle.min_box,
            aspect_min=cam.vehicle.aspect_min, aspect_max=cam.vehicle.aspect_max,
        ),
        model_params=ModelParams(
            person_name=cam.model.person_name, person_imgsz=cam.model.person_imgsz,
            vehicle_name=cam.model.vehicle_name, vehicle_imgsz=cam.model.vehicle_imgsz,
        ),
        person_count_mode=cam.person.count_mode,
    )


def _placeholder_person_lines() -> List[Line]:
    """보행자 3선 placeholder (near/mid/far). 사용자가 LineEditor 로 즉시 교체."""
    return [
        Line(label="near", points=[[100, 700], [800, 700]]),
        Line(label="mid", points=[[150, 500], [750, 500]]),
        Line(label="far", points=[[200, 300], [700, 300]]),
    ]


def _template_class_configs(cfg: AppConfig) -> tuple[ClassConfig, ClassConfig]:
    """기존 첫 카메라의 detector 설정 (conf/iou/min_box/aspect) 을 템플릿으로.
    placeholder 는 near/mid/far 3선이므로 count_mode 도 'triple' 로 고정한다 — 첫 카메라가
    tripwire(1선)면 model_copy 가 count_mode='tripwire' 를 물려와 3선과 충돌(검증 실패)하기 때문."""
    first = cfg.cameras[0]
    person_tpl = first.person.model_copy(update={"lines": _placeholder_person_lines(), "count_mode": "triple"})
    vehicle_tpl = first.vehicle.model_copy(update={"lines": []})
    return person_tpl, vehicle_tpl


# ── Read ────────────────────────────────────────────────────────────────────
@router.get("/cameras", response_model=List[CameraDetail])
def list_cameras(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """접근 가능한 site 의 카메라만 (master/admin=전체, viewer=배정 site)."""
    cfg = load_config()
    allowed = accessible_site_ids(user, db)
    return [_to_detail(c) for c in cfg.cameras if c.site_id in allowed]


@router.get("/cameras/{camera_id}", response_model=CameraDetail)
def get_camera(camera_id: str, db: Session = Depends(get_db),
               user: User = Depends(get_current_user)):
    cfg = load_config()
    try:
        cam = cfg.get(camera_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"camera_id '{camera_id}' not found")
    if cam.site_id not in accessible_site_ids(user, db):
        raise HTTPException(status_code=403, detail="해당 카메라에 대한 접근 권한이 없습니다")
    return _to_detail(cam)


# ── Create / Update / Delete (Sprint 6) ─────────────────────────────────────
@router.post("/cameras", response_model=CameraDetail, status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(require_role("admin"))])
@_with_config_lock
def create_camera(payload: CameraCreatePayload):
    cfg = load_config()
    if any(c.id == payload.id for c in cfg.cameras):
        raise HTTPException(status_code=409, detail=f"camera id '{payload.id}' already exists")

    person_tpl, vehicle_tpl = _template_class_configs(cfg)
    new_cam = CameraConfig(
        id=payload.id,
        site_id=payload.site_id,
        site_name=payload.site_name or payload.site_id,
        name=payload.name or payload.id,
        source=payload.source,
        stream_origin=payload.stream_origin,
        model=cfg.cameras[0].model.model_copy(),
        person=person_tpl,
        vehicle=vehicle_tpl,
    )

    # sites= 를 반드시 보존: 빠뜨리면 save_config 라운드트립에서 sites 블록(위치·날씨 타깃)이
    # 통째로 지워져 날씨 적재가 멈춘다.
    new_cfg = AppConfig(metrics_port=cfg.metrics_port, sites=cfg.sites, cameras=[*cfg.cameras, new_cam])
    _commit(new_cfg)
    return _to_detail(new_cam)


@router.put("/cameras/{camera_id}", response_model=CameraDetail,
            dependencies=[Depends(require_role("admin"))])
@_with_config_lock
def update_camera(camera_id: str, payload: CameraUpdatePayload):
    cfg = load_config()
    try:
        cam = cfg.get(camera_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"camera_id '{camera_id}' not found")

    updates: dict = {}
    if payload.site_id is not None:
        updates["site_id"] = payload.site_id
    if payload.site_name is not None:
        updates["site_name"] = payload.site_name
    if payload.name is not None:
        updates["name"] = payload.name
    if payload.source is not None:
        updates["source"] = payload.source
    if payload.stream_origin is not None:
        updates["stream_origin"] = payload.stream_origin

    # person 측 — lines·detector 파라미터·count_mode 를 한 번의 model_copy 로 합침.
    # 유효 모드 = payload 우선, 없으면 현재값. 선 검증을 모드별로(triple=near/mid/far 3선, tripwire=1선).
    person_patch: dict = {}
    eff_mode = payload.person_count_mode if payload.person_count_mode is not None else cam.person.count_mode
    if payload.person_count_mode is not None:
        if payload.person_count_mode not in ("triple", "tripwire", "directional"):
            raise HTTPException(status_code=422,
                                detail=f"person_count_mode 는 'triple'·'tripwire'·'directional' 중 하나여야 합니다 (받은: {payload.person_count_mode})")
        person_patch["count_mode"] = payload.person_count_mode
    if payload.person_lines is not None:
        labels = [ln.label for ln in payload.person_lines]
        if eff_mode == "tripwire":
            if len(payload.person_lines) != 1:
                raise HTTPException(
                    status_code=422,
                    detail=f"트립와이어(단일 선) 모드는 보행자 선이 정확히 1개여야 합니다 (받은: {len(payload.person_lines)}개)",
                )
            # 라벨은 "io" 로 정규화(라운드트립 색/계약 일관성 — 카운팅은 좌표만 사용).
            person_patch["lines"] = [Line(label="io", points=payload.person_lines[0].points)]
        elif eff_mode == "directional":
            if sorted(labels) != ["in", "out"]:
                raise HTTPException(
                    status_code=422,
                    detail=f"방향 분리 모드는 'in'(유입)·'out'(유출) 라벨 선을 각 1개씩 가져야 합니다 (받은: {labels})",
                )
            person_patch["lines"] = [Line(label=ln.label, points=ln.points) for ln in payload.person_lines]
        else:
            if set(labels) != {"near", "mid", "far"}:
                raise HTTPException(
                    status_code=422,
                    detail=f"3선 순차 모드의 보행자 선은 near/mid/far 라벨을 각각 1개씩 가져야 합니다 (받은: {labels})",
                )
            person_patch["lines"] = [Line(label=ln.label, points=ln.points) for ln in payload.person_lines]
    elif payload.person_count_mode is not None:
        # 모드만 바꾸고 선을 안 보낸 경우 — 기존 선 개수가 새 모드와 맞는지 라우터에서 명시적으로 검증
        # (안 그러면 save 단계 ValidationError 가 500 으로 샘). 정상 UI 는 모드+선을 함께 보냄.
        need = {"tripwire": 1, "directional": 2}.get(eff_mode, 3)
        if len(cam.person.lines) != need:
            raise HTTPException(
                status_code=422,
                detail=f"'{eff_mode}' 모드로 전환하려면 보행자 선 {need}개를 person_lines 로 함께 보내야 합니다 "
                       f"(현재 {len(cam.person.lines)}개).",
            )
    if payload.person_params is not None:
        person_patch.update({k: v for k, v in payload.person_params.model_dump(exclude_unset=True).items()})
    if person_patch:
        updates["person"] = cam.person.model_copy(update=person_patch)

    vehicle_patch: dict = {}
    if payload.vehicle_lines is not None:
        vehicle_patch["lines"] = [Line(label=ln.label, points=ln.points) for ln in payload.vehicle_lines]
    if payload.vehicle_params is not None:
        vehicle_patch.update({k: v for k, v in payload.vehicle_params.model_dump(exclude_unset=True).items()})
    if vehicle_patch:
        updates["vehicle"] = cam.vehicle.model_copy(update=vehicle_patch)

    if payload.model_params is not None:
        model_patch = {k: v for k, v in payload.model_params.model_dump(exclude_unset=True).items()}
        if model_patch:
            updates["model"] = cam.model.model_copy(update=model_patch)

    # aspect_min < aspect_max 검증 (둘 중 하나만 들어왔어도 결과는 검증)
    for klass in ("person", "vehicle"):
        new_class = updates.get(klass, getattr(cam, klass))
        if new_class.aspect_min > new_class.aspect_max:
            raise HTTPException(
                status_code=422,
                detail=f"{klass}.aspect_min({new_class.aspect_min}) > aspect_max({new_class.aspect_max}) 가 될 수 없습니다",
            )

    new_cam = cam.model_copy(update=updates)
    new_cameras = [new_cam if c.id == camera_id else c for c in cfg.cameras]
    _commit(AppConfig(metrics_port=cfg.metrics_port, sites=cfg.sites, cameras=new_cameras))
    return _to_detail(new_cam)


@router.delete("/cameras/{camera_id}", status_code=status.HTTP_204_NO_CONTENT,
               dependencies=[Depends(require_role("admin"))])
@_with_config_lock
def delete_camera(camera_id: str):
    cfg = load_config()
    if not any(c.id == camera_id for c in cfg.cameras):
        raise HTTPException(status_code=404, detail=f"camera_id '{camera_id}' not found")
    if len(cfg.cameras) == 1:
        raise HTTPException(status_code=422, detail="마지막 카메라는 삭제할 수 없습니다 (cameras 배열이 비면 안 됨)")

    remaining = [c for c in cfg.cameras if c.id != camera_id]
    _commit(AppConfig(metrics_port=cfg.metrics_port, sites=cfg.sites, cameras=remaining))
    return None


# ── Test connection (Sprint 6) ──────────────────────────────────────────────
@router.post("/cameras/{camera_id}/test-connection", response_model=TestConnectionResult)
def test_connection(camera_id: str, db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)):
    """
    엣지 endpoint 의 /info 를 호출해 연결 가능성을 확인. 2초 timeout.
    source URL 에서 host:port 추출 → /info 로 변환.
    """
    cfg = load_config()
    try:
        cam = cfg.get(camera_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"camera_id '{camera_id}' not found")
    if cam.site_id not in accessible_site_ids(user, db):
        raise HTTPException(status_code=403, detail="해당 카메라에 대한 접근 권한이 없습니다")

    parsed = urlparse(cam.source)
    if not parsed.scheme or not parsed.netloc:
        return TestConnectionResult(
            ok=False, url=cam.source, error="source URL 형식이 잘못됨 (scheme/host 누락)"
        )
    info_url = f"{parsed.scheme}://{parsed.netloc}/info"

    t0 = time.perf_counter()
    try:
        req = urllib.request.Request(info_url, headers={"User-Agent": "smart-intersection/test"})
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            elapsed = (time.perf_counter() - t0) * 1000
            body = resp.read().decode("utf-8", errors="replace")
            import json as _json
            try:
                info = _json.loads(body)
            except _json.JSONDecodeError:
                info = {"raw": body[:200]}
            return TestConnectionResult(
                ok=200 <= resp.status < 300,
                url=info_url,
                status_code=resp.status,
                elapsed_ms=round(elapsed, 1),
                info=info,
            )
    except urllib.error.HTTPError as e:
        return TestConnectionResult(
            ok=False, url=info_url, status_code=e.code, elapsed_ms=round((time.perf_counter() - t0) * 1000, 1),
            error=str(e),
        )
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return TestConnectionResult(
            ok=False, url=info_url, elapsed_ms=round((time.perf_counter() - t0) * 1000, 1),
            error=str(e),
        )


# ── Detection preview (트래킹 프리뷰) ─────────────────────────────────────────
# API 프로세스에 YOLO 를 lazy-load 해 오버라이드 파라미터로 한 프레임 추론 → 박스 그린
# JPEG 반환. 무거운 import(torch/ultralytics/cv2)는 핸들러 첫 호출 때만(=API 기동 가벼움).
# runner 와 별도 프로세스라 모델은 따로 로드(GPU 비용) — 프리뷰는 온디맨드·저빈도.
_preview_yolo_cache: dict = {}            # model_name → YOLO (프리뷰 호출 간 재사용)
_preview_device: Optional[str] = None     # "cuda" / "cpu" (1회 결정)
# uvicorn 은 sync 엔드포인트를 스레드풀에서 실행 → 동시 프리뷰 요청이 같은 YOLO 인스턴스에
# 동시 .predict 하면 CUDA 비-스레드세이프(커널 충돌/이중 로드). 모델 로드+추론을 직렬화.
_preview_lock = threading.Lock()

# BGR 색 (cv2)
_PERSON_COLOR = (0, 200, 0)      # green
_VEHICLE_COLOR = (255, 120, 0)   # blue


def _snapshot_url(source: str) -> Optional[str]:
    """엣지 source → /snapshot.jpg (호스트 루트). scheme/host 없으면 None."""
    p = urlparse(source)
    if not p.scheme or not p.netloc:
        return None
    return f"{p.scheme}://{p.netloc}/snapshot.jpg"


@router.post("/cameras/{camera_id}/preview", dependencies=[Depends(require_role("admin"))])
def preview_detection(camera_id: str, payload: PreviewPayload):
    """현재(또는 오버라이드) detector 파라미터로 한 프레임 검출 → 박스 그린 JPEG 반환.
    DetectorTab 이 슬라이더 조정 시 호출해 검출 결과를 영상 위에서 확인(저장 전 미리보기)."""
    # 무거운 의존성은 여기서만 import
    try:
        import numpy as np
        import cv2
        import requests
    except ImportError as e:  # pragma: no cover
        raise HTTPException(status_code=500, detail=f"프리뷰 의존성 누락: {e}")

    cfg = load_config()
    try:
        cam = cfg.get(camera_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"camera_id '{camera_id}' not found")

    snap = _snapshot_url(cam.source)
    if snap is None:
        raise HTTPException(status_code=422, detail="source URL 에서 host 를 찾을 수 없습니다 (snapshot 불가)")

    # 1) 프레임 획득 (엣지 snapshot.jpg)
    try:
        resp = requests.get(snap, timeout=4.0)
        resp.raise_for_status()
        frame = cv2.imdecode(np.frombuffer(resp.content, dtype=np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            raise ValueError("프레임 디코드 실패")
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"카메라 프레임을 가져올 수 없습니다 ({snap}): {e}")

    # 2) 오버라이드 적용한 임시 설정
    person_cfg = cam.person
    if payload.person_params is not None:
        person_cfg = person_cfg.model_copy(update=payload.person_params.model_dump(exclude_unset=True))
    vehicle_cfg = cam.vehicle
    if payload.vehicle_params is not None:
        vehicle_cfg = vehicle_cfg.model_copy(update=payload.vehicle_params.model_dump(exclude_unset=True))
    model_cfg = cam.model
    if payload.model_params is not None:
        model_cfg = model_cfg.model_copy(update=payload.model_params.model_dump(exclude_unset=True))

    # 3) 추론 (person + vehicle). YOLO·torch 는 lazy. 모델 로드+추론은 _preview_lock 으로
    #    직렬화 — 동시 요청의 이중 GPU 로드/동시 CUDA 추론(비-스레드세이프) 방지.
    global _preview_device
    try:
        from backend.vision.models.factory import _ensure_yolo, PERSON_CLASSES, VEHICLE_CLASSES
        from backend.vision.models.ultralytics_yolo import UltralyticsYoloAdapter
        with _preview_lock:
            if _preview_device is None:
                try:
                    import torch
                    _preview_device = "cuda" if torch.cuda.is_available() else "cpu"
                except Exception:
                    _preview_device = "cpu"

            person_adapter = UltralyticsYoloAdapter(
                model=_ensure_yolo(model_cfg.person_name, _preview_yolo_cache),
                imgsz=model_cfg.person_imgsz, allowed_classes=PERSON_CLASSES,
                class_cfg=person_cfg, device=_preview_device, category="person",
            )
            vehicle_adapter = UltralyticsYoloAdapter(
                model=_ensure_yolo(model_cfg.vehicle_name, _preview_yolo_cache),
                imgsz=model_cfg.vehicle_imgsz, allowed_classes=VEHICLE_CLASSES,
                class_cfg=vehicle_cfg, device=_preview_device, category="vehicle",
            )
            person_dets = person_adapter.infer(frame)
            vehicle_dets = vehicle_adapter.infer(frame)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"추론 실패: {e}")

    # 4) 그리기 (박스 + 라벨 + 카운트 HUD)
    def _draw(dets, color, tag):
        for d in dets:
            cv2.rectangle(frame, (d.x1, d.y1), (d.x2, d.y2), color, 2)
            cv2.putText(frame, f"{tag} {d.score:.2f}", (d.x1, max(d.y1 - 6, 12)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2, cv2.LINE_AA)

    _draw(person_dets, _PERSON_COLOR, "person")
    _draw(vehicle_dets, _VEHICLE_COLOR, "vehicle")
    cv2.putText(frame, f"person {len(person_dets)}  vehicle {len(vehicle_dets)}",
                (10, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 4, cv2.LINE_AA)
    cv2.putText(frame, f"person {len(person_dets)}  vehicle {len(vehicle_dets)}",
                (10, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 1, cv2.LINE_AA)

    ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
    if not ok:
        raise HTTPException(status_code=500, detail="JPEG 인코딩 실패")
    return Response(content=buf.tobytes(), media_type="image/jpeg",
                    headers={"Cache-Control": "no-store"})
