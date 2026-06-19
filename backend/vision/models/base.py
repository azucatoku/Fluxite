"""
ModelAdapter ABC — 어떤 detection backend 를 쓰든 Camera 가 동일하게 호출한다.

설계 결정: 어댑터의 책임 범위는 "광범위" — 추론뿐 아니라
  · 클래스 매핑(COCO 0 = person, 2/3/5/7 = vehicles)
  · 카테고리 외 클래스 필터링
  · min_box / aspect / conf 같은 후처리 필터
까지 모두 어댑터 안에서 처리한다. Camera 는 어댑터가 돌려준
Detection 리스트만 추적기에 넘긴다.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class Detection:
    """
    한 객체의 탐지 결과 (이미 카테고리 필터를 통과한 상태).
    SimpleTracker 의 입력 형식 [x1,y1,x2,y2,score] 으로 변환하기 쉽도록 설계.
    """
    x1: int
    y1: int
    x2: int
    y2: int
    score: float
    class_id: int
    class_name: str = ""

    def as_track_input(self) -> list:
        """SimpleTracker.update() 가 받는 [x1,y1,x2,y2,score] 형식."""
        return [self.x1, self.y1, self.x2, self.y2, self.score]


class ModelAdapter(ABC):
    """
    탐지 백엔드 어댑터. 한 어댑터 인스턴스 = 한 카테고리 추론기
    (사람용 / 차량용 등을 카메라 단위로 따로 인스턴스화).
    """

    @abstractmethod
    def infer(self, frame: Any) -> list[Detection]:
        """프레임 1장을 받아 카테고리 필터된 Detection 리스트 반환."""
        raise NotImplementedError

    def infer_batch(self, frames: list) -> list[list[Detection]]:
        """프레임 N장을 받아 각 프레임의 Detection 리스트를 순서대로 반환.

        기본 구현은 단순 루프. 배치 추론을 지원하는 백엔드(예: Ultralytics)는
        한 번의 GPU 호출로 처리하도록 오버라이드한다. 런너는 동일 모델·파라미터를
        공유하는 카메라들을 묶어 이 경로로 GPU 를 채운다.
        """
        return [self.infer(f) for f in frames]

    @property
    @abstractmethod
    def category(self) -> str:
        """어댑터의 의미적 카테고리 (예: "person", "vehicle")"""
        raise NotImplementedError
