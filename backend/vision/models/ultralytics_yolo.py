"""
Ultralytics YOLO 어댑터 — predict + 카테고리 + 후처리 필터를 모두 책임.

같은 모델 파일을 쓰는 어댑터끼리 YOLO 인스턴스를 공유할 수 있도록
factory.py 에서 model_cache 를 주입한다.
"""

from __future__ import annotations

from typing import Any

from ultralytics import YOLO

from backend.core.config import ClassConfig
from backend.vision.models.base import Detection, ModelAdapter

# COCO 클래스 ID 매핑
COCO_NAMES: dict[int, str] = {
    0: "person",
    2: "car",
    3: "motorcycle",
    5: "bus",
    7: "truck",
}


class UltralyticsYoloAdapter(ModelAdapter):
    """
    한 카테고리(예: person 단일 / vehicle 4종)의 detection 을 책임.

    매개변수:
      model           — YOLO 인스턴스 (factory 가 캐시에서 공유)
      imgsz           — predict 시 입력 해상도
      allowed_classes — 이 어댑터가 통과시킬 COCO 클래스 ID 목록
      class_cfg       — config 의 person/vehicle 블록 (conf, iou, min_box, aspect_*)
      device          — "cuda" / "cpu"
      category        — "person" / "vehicle" 등 의미 라벨
    """

    def __init__(self,
                 model: YOLO,
                 imgsz: int,
                 allowed_classes: list[int],
                 class_cfg: ClassConfig,
                 device: str,
                 category: str):
        self.model = model
        self.imgsz = imgsz
        self.allowed_classes = allowed_classes
        self.cfg = class_cfg
        self.device = device
        self._category = category

    @property
    def category(self) -> str:
        return self._category

    def batch_key(self) -> tuple:
        """배치 그룹 키. 이 키가 같은 어댑터들은 한 번의 predict 로 묶을 수 있다.
        (같은 YOLO 인스턴스 + 동일 predict 파라미터). 필터(min_box/aspect)는 키에
        없으므로 묶인 뒤에도 카메라별로 따로 적용한다."""
        return (id(self.model), self.imgsz, self.cfg.conf, self.cfg.iou,
                tuple(self.allowed_classes))

    def predict_batch(self, frames: list) -> list:
        """프레임 리스트를 한 번의 predict 로 추론해 ultralytics Results 리스트 반환
        (필터 전 raw). 런너가 동일 batch_key 카메라들의 프레임을 모아 호출한다."""
        return self.model.predict(
            frames,
            imgsz=self.imgsz,
            conf=self.cfg.conf,
            classes=self.allowed_classes,
            # cameras.json 의 iou 임계값. DetectorTab UI 슬라이더와 직결.
            iou=self.cfg.iou,
            max_det=400,
            verbose=False,
            device=self.device,
        )

    def filter(self, result: Any) -> list[Detection]:
        """한 프레임의 ultralytics Result 에 카테고리/박스크기/aspect/conf 필터 적용."""
        out: list[Detection] = []
        for box in result.boxes:
            cid = int(box.cls[0])
            if cid not in self.allowed_classes:
                continue
            x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
            w, h = x2 - x1, y2 - y1
            score = round(float(box.conf[0]), 3)

            if w < self.cfg.min_box or h < self.cfg.min_box:
                continue
            if score < self.cfg.conf:
                continue
            aspect = w / max(h, 1)
            if not (self.cfg.aspect_min <= aspect <= self.cfg.aspect_max):
                continue

            out.append(Detection(
                x1=x1, y1=y1, x2=x2, y2=y2,
                score=score, class_id=cid,
                class_name=COCO_NAMES.get(cid, str(cid)),
            ))
        return out

    def infer(self, frame: Any) -> list[Detection]:
        return self.filter(self.predict_batch([frame])[0])

    def infer_batch(self, frames: list) -> list[list[Detection]]:
        return [self.filter(r) for r in self.predict_batch(frames)]
