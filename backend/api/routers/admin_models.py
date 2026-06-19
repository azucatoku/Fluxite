"""
모델 관리 라우터 — master 전용. YOLO 가중치(.pt) 목록·업로드·카메라 할당·삭제.

모델명은 cameras.json 의 `model.person_name`/`vehicle_name`(단순 파일명), 가중치는 루트 `models/`.
교체 = 설정 편집(여기) + **비전 런너 재시작** 후 적용. ⚠️ 업로드는 신뢰된 가중치만(torch.load=pickle).
"""
import os
import re
import tempfile
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from backend.core.config import load_config, AppConfig
from backend.api.auth import require_role
from backend.api.routers._config_write import with_config_lock, commit as _commit

router = APIRouter(prefix="/api/v2/admin/models", tags=["admin-models"],
                   dependencies=[Depends(require_role("master"))])

_MAX_BYTES = 500 * 1024 * 1024  # 업로드 상한 500MB
_SAFE_NAME = re.compile(r"^[A-Za-z0-9._-]+\.pt$")


def _models_dir() -> str:
    """프로젝트 루트의 ./models (factory._models_dir 와 동일 경로 — ultralytics 무거운 import 회피)."""
    here = os.path.abspath(__file__)  # backend/api/routers/admin_models.py
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(here))))
    d = os.path.join(root, "models")
    os.makedirs(d, exist_ok=True)
    return d


# ── Schemas ─────────────────────────────────────────────────────────────────
class ModelFile(BaseModel):
    name: str
    size_mb: float
    modified: datetime


class CameraModelUse(BaseModel):
    camera_id: str
    name: str
    site_id: str
    person_name: str
    vehicle_name: str
    person_imgsz: int
    vehicle_imgsz: int


class ModelsInfo(BaseModel):
    files: List[ModelFile]
    cameras: List[CameraModelUse]


class AssignPayload(BaseModel):
    camera_ids: List[str]
    person_name: Optional[str] = None
    vehicle_name: Optional[str] = None
    person_imgsz: Optional[int] = None
    vehicle_imgsz: Optional[int] = None


# ── 목록 ────────────────────────────────────────────────────────────────────
@router.get("", response_model=ModelsInfo)
def list_models():
    d = _models_dir()
    files: List[ModelFile] = []
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".pt"):
            continue
        st = os.stat(os.path.join(d, fn))
        files.append(ModelFile(name=fn, size_mb=round(st.st_size / 1024 / 1024, 2),
                               modified=datetime.fromtimestamp(st.st_mtime)))
    cfg = load_config()
    cams = [
        CameraModelUse(camera_id=c.id, name=c.name or c.id, site_id=c.site_id,
                       person_name=c.model.person_name, vehicle_name=c.model.vehicle_name,
                       person_imgsz=c.model.person_imgsz, vehicle_imgsz=c.model.vehicle_imgsz)
        for c in cfg.cameras
    ]
    return ModelsInfo(files=files, cameras=cams)


# ── 업로드 (원시 바디 스트리밍 — python-multipart 의존성 회피) ────────────────
# 프론트: POST /admin/models/upload?name=foo.pt  body=파일 바이트(octet-stream).
@router.post("/upload", response_model=ModelFile)
async def upload_model(name: str, request: Request):
    """.pt 가중치 업로드(쿼리 name + 원시 바디) → models/. ⚠️ 신뢰된 가중치만(코드실행 위험)."""
    name = os.path.basename(name)
    if not _SAFE_NAME.match(name):
        raise HTTPException(status_code=400,
                            detail=".pt 파일만, 파일명은 영숫자·._- 만 허용됩니다")
    dest = os.path.join(_models_dir(), name)
    # 고유 임시파일 — 같은 name 동시 업로드가 공유 tmp 를 덮어써 손상 .pt 가 안착하는 것 방지.
    fd, tmp = tempfile.mkstemp(dir=_models_dir(), prefix=".upload-", suffix=".tmp")
    os.close(fd)
    size = 0
    try:
        with open(tmp, "wb") as out:
            async for chunk in request.stream():
                if not chunk:
                    continue
                size += len(chunk)
                if size > _MAX_BYTES:
                    raise HTTPException(status_code=413, detail="파일이 너무 큽니다 (최대 500MB)")
                out.write(chunk)
        if size == 0:
            raise HTTPException(status_code=400, detail="빈 파일입니다")
        os.replace(tmp, dest)
    except HTTPException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
    except Exception as e:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise HTTPException(status_code=500, detail=f"업로드 실패: {e}")
    return ModelFile(name=name, size_mb=round(size / 1024 / 1024, 2), modified=datetime.now())


# ── 카메라 할당 ───────────────────────────────────────────────────────────────
@router.post("/assign")
@with_config_lock
def assign_model(payload: AssignPayload):
    """선택 카메라들의 model_params 를 한 번에 패치(원자적). 런너 재시작 후 적용."""
    patch = {}
    if payload.person_name is not None:
        patch["person_name"] = payload.person_name
    if payload.vehicle_name is not None:
        patch["vehicle_name"] = payload.vehicle_name
    if payload.person_imgsz is not None:
        patch["person_imgsz"] = payload.person_imgsz
    if payload.vehicle_imgsz is not None:
        patch["vehicle_imgsz"] = payload.vehicle_imgsz
    if not patch:
        raise HTTPException(status_code=422, detail="변경할 항목이 없습니다")

    cfg = load_config()
    targets = set(payload.camera_ids)
    unknown = targets - {c.id for c in cfg.cameras}
    if unknown:
        raise HTTPException(status_code=404, detail=f"알 수 없는 camera_id: {sorted(unknown)}")

    new_cams = [
        c.model_copy(update={"model": c.model.model_copy(update=patch)}) if c.id in targets else c
        for c in cfg.cameras
    ]
    _commit(AppConfig(metrics_port=cfg.metrics_port, sites=cfg.sites, cameras=new_cams))
    return {"assigned": sorted(targets), "patch": patch}


# ── 삭제 (미사용만) ───────────────────────────────────────────────────────────
@router.delete("/{name}")
def delete_model(name: str):
    name = os.path.basename(name)
    if not _SAFE_NAME.match(name):
        raise HTTPException(status_code=400, detail="잘못된 파일명")
    cfg = load_config()
    used_by = [c.id for c in cfg.cameras
               if c.model.person_name == name or c.model.vehicle_name == name]
    if used_by:
        raise HTTPException(status_code=409, detail=f"사용 중인 모델은 삭제할 수 없습니다: {used_by}")
    p = os.path.join(_models_dir(), name)
    if not os.path.exists(p):
        raise HTTPException(status_code=404, detail="파일이 없습니다")
    os.remove(p)
    return {"deleted": name}
