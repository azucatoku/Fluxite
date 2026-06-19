"""
ModelAdapter 빌더 + YOLO 인스턴스 캐시.

설계:
  - 같은 모델 파일을 쓰는 카메라끼리 YOLO 인스턴스를 공유 (메모리 절감).
  - factory 는 build_person_adapter / build_vehicle_adapter 두 entry 만 노출.
  - 미래에 어댑터 종류가 늘면 cameras.json 의 model.type 으로 dispatch 도입.
"""

from __future__ import annotations

import os
from typing import Any

from ultralytics import YOLO

from backend.core.config import CameraConfig
from backend.vision.models.base import ModelAdapter
from backend.vision.models.ultralytics_yolo import UltralyticsYoloAdapter

# COCO 카테고리 매핑
PERSON_CLASSES: list[int] = [0]
VEHICLE_CLASSES: list[int] = [2, 3, 5, 7]


def _models_dir() -> str:
    """프로젝트 루트의 ./models — factory 파일이 src/vision/models/ 에 있으므로 4단계 위."""
    here = os.path.abspath(__file__)
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(here))))
    d = os.path.join(root, "models")
    os.makedirs(d, exist_ok=True)
    return d


def _ensure_yolo(model_name: str, cache: dict[str, YOLO]) -> YOLO:
    if model_name in cache:
        return cache[model_name]
    models_dir = _models_dir()
    model_path = os.path.join(models_dir, model_name)
    if not os.path.exists(model_path):
        print(f"▶ {model_name} 없음 → 다운로드 중...")
        prev = os.getcwd()
        os.chdir(models_dir)
        YOLO(model_name)  # ultralytics 가 cwd 에 다운로드
        os.chdir(prev)
    cache[model_name] = YOLO(model_path)
    return cache[model_name]


def build_person_adapter(cam: CameraConfig, device: str,
                         model_cache: dict[str, YOLO]) -> ModelAdapter:
    yolo = _ensure_yolo(cam.model.person_name, model_cache)
    return UltralyticsYoloAdapter(
        model=yolo,
        imgsz=cam.model.person_imgsz,
        allowed_classes=PERSON_CLASSES,
        class_cfg=cam.person,
        device=device,
        category="person",
    )


def build_vehicle_adapter(cam: CameraConfig, device: str,
                          model_cache: dict[str, YOLO]) -> ModelAdapter | None:
    """차량 어댑터는 lines 가 없으면 None 반환 (차량 카운팅 비활성 카메라)."""
    if not cam.vehicle.lines:
        return None
    yolo = _ensure_yolo(cam.model.vehicle_name, model_cache)
    return UltralyticsYoloAdapter(
        model=yolo,
        imgsz=cam.model.vehicle_imgsz,
        allowed_classes=VEHICLE_CLASSES,
        class_cfg=cam.vehicle,
        device=device,
        category="vehicle",
    )
