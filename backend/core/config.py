"""
다중 카메라 설정 로더 (Pydantic v2 기반).

기본 경로: <repo>/config/cameras.json (배열 스키마)

하위 호환:
- 기존 <repo>/config.json 이 "단일 카메라 객체" 형식이면 자동으로
  {"metrics_port": ..., "cameras": [단일객체]} 형태로 래핑해 로드한다.
- cameras.json 이 우선. 없으면 config.json 으로 폴백.

Sprint 2 기준 — exporter / vision runner / archiver 가 모두 이 모듈을 통해
camera_id 를 일관되게 가져온다.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import List, Tuple

from pydantic import BaseModel, Field, model_validator


# ── repo 루트 (src/core/config.py 에서 2단계 위) ────────────────────────────
_THIS = Path(__file__).resolve()
REPO_ROOT = _THIS.parent.parent.parent

CAMERAS_PATH = REPO_ROOT / "config" / "cameras.json"
LEGACY_CONFIG_PATH = REPO_ROOT / "config.json"


# ── 모델 ────────────────────────────────────────────────────────────────────
LinePoints = Tuple[Tuple[int, int], Tuple[int, int]]


class ModelConfig(BaseModel):
    person_name: str = "yolo26n_fine-tuned.pt"
    person_imgsz: int = 1920
    vehicle_name: str = "yolo26n.pt"
    vehicle_imgsz: int = 1280

    # 기존 단일 모델 키와의 호환
    @model_validator(mode="before")
    @classmethod
    def _legacy_keys(cls, v):
        if isinstance(v, dict):
            if "name" in v and "person_name" not in v:
                v["person_name"] = v["name"]
            if "imgsz" in v and "person_imgsz" not in v:
                v["person_imgsz"] = v["imgsz"]
        return v


class Line(BaseModel):
    """
    한 횡단/통과선. Sprint 3.5 부터 label 을 부여해 차량 OD 매트리스
    (예: from='a' → to='b') 추적에 사용.
    """
    label: str
    points: List[List[int]]  # [[x1,y1],[x2,y2]]


class ClassConfig(BaseModel):
    conf: float
    iou: float
    min_box: int
    aspect_min: float
    aspect_max: float
    lines: List[Line] = Field(default_factory=list)
    # 보행자 카운팅 방식 — "triple"(near/mid/far 3선 순차) | "tripwire"(단일 선 방향).
    # 군중·저fps에서 3선 순차가 완성 안 되는 카메라는 tripwire 로 둔다. (vehicle 에는 미사용)
    count_mode: str = "triple"

    @model_validator(mode="before")
    @classmethod
    def _normalize_lines(cls, v):
        """
        Legacy 형식 [[x1,y1],[x2,y2]] 와 신 형식 {label,points} 를 모두 받는다.
        label 미지정 시 자동으로 'line_0', 'line_1', ... 부여.
        """
        if isinstance(v, dict) and "lines" in v and isinstance(v["lines"], list):
            normalized = []
            for i, item in enumerate(v["lines"]):
                if isinstance(item, dict):
                    normalized.append(item)
                elif isinstance(item, list):
                    # legacy [[x1,y1],[x2,y2]]
                    normalized.append({"label": f"line_{i}", "points": item})
                else:
                    raise ValueError(f"lines[{i}]: 알 수 없는 형식 {type(item)}")
            v = {**v, "lines": normalized}
        return v

    def line_pairs(self) -> List[LinePoints]:
        """{label,points} → ((x1,y1),(x2,y2)) — 좌표만 추출 (label 무관)."""
        return [((ln.points[0][0], ln.points[0][1]),
                 (ln.points[1][0], ln.points[1][1])) for ln in self.lines]

    def labeled_pairs(self) -> List[tuple]:
        """[(label, ((x1,y1),(x2,y2))), ...] — label 도 같이 필요한 경우."""
        return [(ln.label,
                 ((ln.points[0][0], ln.points[0][1]),
                  (ln.points[1][0], ln.points[1][1]))) for ln in self.lines]


class CameraConfig(BaseModel):
    id: str
    name: str = ""
    source: str
    # Sprint 5 — 부지 단위 그룹화. cameras.json 에 site_id 가 없으면 자동으로
    # "default" 사이트로 묶이도록 _legacy_site default 처리.
    site_id: str = "default"
    site_name: str = ""
    stream_origin: str = ""
    model: ModelConfig
    person: ClassConfig
    vehicle: ClassConfig

    @model_validator(mode="before")
    @classmethod
    def _legacy_site(cls, v):
        if isinstance(v, dict):
            v.setdefault("site_id", "default")
            v.setdefault("site_name", v.get("name", ""))
        return v

    @model_validator(mode="after")
    def _validate_person_lines(self):
        mode = self.person.count_mode
        if mode not in ("triple", "tripwire", "directional"):
            raise ValueError(
                f"camera '{self.id}': person.count_mode 는 'triple'·'tripwire'·'directional' 중 하나여야 합니다 (받은: {mode})."
            )
        n = len(self.person.lines)
        if mode == "tripwire":
            if n != 1:
                raise ValueError(
                    f"camera '{self.id}': 트립와이어(단일 선) 모드는 보행자 선이 정확히 1개여야 합니다 (현재 {n}개)."
                )
        elif mode == "directional":
            labels = sorted(ln.label for ln in self.person.lines)
            if labels != ["in", "out"]:
                raise ValueError(
                    f"camera '{self.id}': 방향 분리 모드는 'in'(유입)·'out'(유출) 라벨 선 각 1개여야 합니다 "
                    f"(현재 {n}개, 라벨 {labels})."
                )
        elif n != 3:
            raise ValueError(
                f"camera '{self.id}': 3선 순차 모드는 보행자 횡단선이 정확히 3개여야 합니다 "
                f"(현재 {n}개). setup 으로 다시 지정하세요."
            )
        return self


class SiteSummary(BaseModel):
    """한 부지(site) 안의 카메라 묶음 요약. Frontend Dashboard 가 사용."""
    site_id: str
    site_name: str
    camera_ids: List[str]


class SiteLocation(BaseModel):
    """site 의 지리적 위치 — 날씨 적재용 (Open-Meteo lat/lon).
    교차로 현지 timezone (예: Asia/Tokyo) — JST/KST 모두 UTC+9 라 KST-naive 적재와 정렬."""
    latitude: float
    longitude: float
    label: str = ""
    timezone: str = "Asia/Seoul"


class SiteConfig(BaseModel):
    """site(부지) 단위 설정 — 이름 + 위치. cameras.json 의 sites 블록.
    카메라는 site_id 로 이 site 를 참조. 날씨는 location 이 있는 site 마다 적재."""
    site_id: str
    site_name: str = ""
    location: SiteLocation | None = None


class AppConfig(BaseModel):
    metrics_port: int = 9100
    sites: List[SiteConfig] = Field(default_factory=list)   # 부지 메타 + 위치 (선택)
    cameras: List[CameraConfig]

    @model_validator(mode="after")
    def _validate_unique_ids(self):
        ids = [c.id for c in self.cameras]
        if len(ids) != len(set(ids)):
            dup = sorted({i for i in ids if ids.count(i) > 1})
            raise ValueError(f"중복된 camera id: {dup}")
        if not self.cameras:
            raise ValueError("cameras 배열이 비어 있습니다.")
        return self

    def get(self, camera_id: str) -> CameraConfig:
        for c in self.cameras:
            if c.id == camera_id:
                return c
        raise KeyError(f"camera_id '{camera_id}' 를 cameras.json 에서 찾지 못했습니다.")

    def site_summaries(self) -> List[SiteSummary]:
        """site_id 별 카메라 묶음 (cameras 에서 파생). 순서는 등장 순서 (안정적)."""
        order: List[str] = []
        names: dict[str, str] = {}
        groups: dict[str, List[str]] = {}
        for c in self.cameras:
            if c.site_id not in groups:
                order.append(c.site_id)
                groups[c.site_id] = []
                names[c.site_id] = c.site_name or c.site_id
            groups[c.site_id].append(c.id)
        return [
            SiteSummary(site_id=sid, site_name=names[sid], camera_ids=groups[sid])
            for sid in order
        ]

    def site(self, site_id: str) -> SiteConfig | None:
        """sites 블록에서 site_id 로 설정(위치 포함) 조회."""
        for s in self.sites:
            if s.site_id == site_id:
                return s
        return None

    def sites_with_location(self) -> List[SiteConfig]:
        """location 이 지정된 site 목록 — 날씨 적재 대상."""
        return [s for s in self.sites if s.location is not None]


# ── 로더 ────────────────────────────────────────────────────────────────────
def _wrap_legacy(raw: dict) -> dict:
    """단일 카메라 객체 형식의 config.json 을 cameras 배열 형식으로 래핑."""
    # person/vehicle detector 블록은 필수 (ClassConfig 에 기본값이 없어 빈 dict 면
    # 모호한 ValidationError 가 난다). 누락 시 명확한 메시지로 즉시 실패.
    missing = [k for k in ("source", "model", "person", "vehicle") if k not in raw]
    if missing:
        raise ValueError(
            f"레거시 config.json 형식 오류 — 필수 키 누락: {missing}. "
            "person/vehicle 모두 detector 블록(conf/iou/min_box/aspect_min/aspect_max)이 필요합니다."
        )
    cam = {
        "id": raw.get("camera_id", "intersection_01"),
        "name": raw.get("name", ""),
        "source": raw["source"],
        "model": raw["model"],
        "person": raw["person"],
        "vehicle": raw["vehicle"],
    }
    return {
        "metrics_port": raw.get("metrics_port", 9100),
        "cameras": [cam],
    }


def load_config(path: os.PathLike | str | None = None) -> AppConfig:
    """
    cameras.json (우선) 또는 config.json (단일 객체) 을 읽어 AppConfig 반환.

    path 인자가 주어지면 그 경로를 그대로 읽는다 (테스트용).
    """
    if path is not None:
        target = Path(path)
        with open(target, "r", encoding="utf-8") as f:
            raw = json.load(f)
        if "cameras" not in raw:
            raw = _wrap_legacy(raw)
        return AppConfig.model_validate(raw)

    if CAMERAS_PATH.exists():
        with open(CAMERAS_PATH, "r", encoding="utf-8") as f:
            return AppConfig.model_validate(json.load(f))

    if LEGACY_CONFIG_PATH.exists():
        with open(LEGACY_CONFIG_PATH, "r", encoding="utf-8") as f:
            raw = json.load(f)
        return AppConfig.model_validate(_wrap_legacy(raw))

    raise FileNotFoundError(
        f"카메라 설정 파일이 없습니다. 다음 중 하나가 필요:\n"
        f"  - {CAMERAS_PATH}\n"
        f"  - {LEGACY_CONFIG_PATH} (단일 카메라 레거시)\n"
        f"setup 을 실행해 생성하세요: python -m backend.vision.tools.setup"
    )


def load_primary_camera_id() -> str:
    """archiver 등 단일 카메라 fallback 용 helper."""
    return load_config().cameras[0].id


def save_config(cfg: AppConfig, path: os.PathLike | str | None = None) -> Path:
    """
    AppConfig 을 cameras.json 에 안전하게 쓴다.

    절차:
      1. Pydantic 재검증 (model_dump → model_validate 라운드트립)
      2. 같은 디렉토리 안 임시 파일에 UTF-8 JSON 으로 직렬화
      3. os.replace 로 원본 덮어쓰기 (Windows 호환 atomic)

    실패 시 임시 파일은 정리하고 예외 전파. 호출자가 422 등으로 매핑.
    """
    target = Path(path) if path is not None else CAMERAS_PATH
    revalidated = AppConfig.model_validate(cfg.model_dump())

    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(target.suffix + ".tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(revalidated.model_dump(), f, ensure_ascii=False, indent=2)
        os.replace(tmp, target)
    except Exception:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
        raise
    return target


if __name__ == "__main__":
    cfg = load_config()
    print(f"metrics_port = {cfg.metrics_port}")
    for c in cfg.cameras:
        print(f"  - {c.id}  ({c.name or '이름없음'})  source={c.source[:60]}...")
