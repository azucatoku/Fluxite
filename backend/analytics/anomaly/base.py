"""
이상감지 어댑터 ABC — forecast 와 대칭(Phase 3).

기존 zscore 하드코딩을 ABC+레지스트리로 일반화. 새 감지기(IsolationForest 등) 추가 = 클래스 1개 +
레지스트리 1줄. 이메일 경고(다음 세션)는 레지스트리의 적재 경로에 detector-agnostic 하게 붙는다.

감지기는 **탐지만**(AnomalyResult) 책임 — 적재(AnomalyLog)·이메일은 registry.check_all 이 담당.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class AnomalyResult:
    """한 건의 이상 — DB(AnomalyLog) 컬럼과 1:1."""
    camera_id: str
    anomaly_type: str       # 'zscore' 등 (감지기 name)
    metric: str
    score: float
    current_value: float
    baseline_mean: float
    baseline_stddev: float
    description: str


class AnomalyDetector(ABC):
    @property
    @abstractmethod
    def name(self) -> str:
        """감지기 식별자 — AnomalyLog.anomaly_type 으로 저장."""

    @abstractmethod
    def check_camera(self, camera_id: str) -> list[AnomalyResult]:
        """한 카메라의 이상 목록(0건 이상). 적재/이메일은 호출자(registry)가 담당."""
