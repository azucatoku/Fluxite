"""
Prometheus 기반 Z-score 이상 감지 (Sprint 4 — PG 적재 옵션 추가).

원리:
  z = (current - mean_1h) / stddev_1h
  |z| >= 2.0  → 이상 (급증/급감)

mean / stddev 는 PromQL 의 avg_over_time / stddev_over_time 으로 즉시 계산
(별도 storage 불필요). 검출 시 콘솔 출력 + (옵션) AnomalyLog 에 적재.

대안: Prometheus Alerting Rules 로 같은 식을 등록해 push 도 가능.
"""
from __future__ import annotations

import os
import sys
import argparse
import datetime as dt
import requests

# 프로젝트 루트
_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if _root not in sys.path:
    sys.path.insert(0, _root)

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace",  # type: ignore[attr-defined]
                            line_buffering=True)
    except Exception:
        pass

from backend.core.config import load_config
from backend.core.ml_config import load_ml_config
from backend.analytics.anomaly.base import AnomalyDetector, AnomalyResult


PROM_URL = os.getenv("PROMETHEUS_URL", "http://localhost:9090")
Z_THRESHOLD = 2.0  # legacy 기본값 (실제로는 ml.json 의 anomaly.z_threshold 사용)
METRICS = [
    "crosswalk_people_current",
    "crosswalk_vehicle_current",
]


def _prom_query(query: str):
    try:
        r = requests.get(f"{PROM_URL}/api/v1/query",
                         params={"query": query}, timeout=5)
        r.raise_for_status()
        data = r.json()
        if data["status"] != "success" or not data["data"]["result"]:
            return None
        return float(data["data"]["result"][0]["value"][1])
    except Exception:
        return None


class ZScoreDetector(AnomalyDetector):
    """Prometheus 1h 윈도우 통계 기반 Z-score 감지기. 탐지만 — 적재는 registry 가 담당."""

    @property
    def name(self) -> str:
        return "zscore"

    def check_camera(self, camera_id: str) -> list[AnomalyResult]:
        detected: list[AnomalyResult] = []
        # ml.json 의 anomaly 섹션에서 임계값/윈도우 로드 (호출마다 → 다음 실행부터 반영).
        ac = load_ml_config().anomaly
        z_threshold = ac.z_threshold
        window = f"{ac.window_hours}h"

        for metric in METRICS:
            base = f'{metric}{{camera_id="{camera_id}"}}'
            current = _prom_query(base)
            mean = _prom_query(f"avg_over_time({base}[{window}])")
            stddev = _prom_query(f"stddev_over_time({base}[{window}])")

            if current is None or mean is None or stddev is None or stddev == 0:
                continue

            z = (current - mean) / stddev
            if abs(z) < z_threshold:
                continue

            direction = "급증" if z > 0 else "급감"
            pct = int(abs(current - mean) / max(mean, 1) * 100)
            msg = (f"{metric} {direction} ({pct}%): "
                   f"현재={current:.0f}, 평균={mean:.1f}±{stddev:.1f}, z={z:.2f}")
            print(f"[anomaly][{camera_id}] {msg}")

            detected.append(AnomalyResult(
                camera_id=camera_id,
                anomaly_type="zscore",
                metric=metric,
                score=round(z, 3),
                current_value=current,
                baseline_mean=mean,
                baseline_stddev=stddev,
                description=msg,
            ))
        return detected


# ── 하위호환 래퍼 (기존 호출자·CLI 호환; 신규 코드는 registry.check_all 사용) ──────
def check_camera(camera_id: str, persist: bool = False) -> list[AnomalyResult]:
    from backend.analytics.anomaly.registry import persist_results
    results = ZScoreDetector().check_camera(camera_id)
    if persist and results:
        persist_results(results)
    return results


def check_all_cameras(persist: bool = False) -> dict[str, list[AnomalyResult]]:
    from backend.analytics.anomaly.registry import check_all
    return check_all(persist=persist)


if __name__ == "__main__":
    parser = argparse.ArgumentParser("Z-score 이상 감지")
    parser.add_argument("--camera-id", default=None,
                        help="특정 카메라만 (기본: cameras.json 의 모든 카메라)")
    parser.add_argument("--persist", action="store_true",
                        help="검출된 이상을 AnomalyLog 테이블에 적재")
    args = parser.parse_args()

    if args.camera_id:
        results = {args.camera_id: check_camera(args.camera_id, persist=args.persist)}
        if not results[args.camera_id]:
            print(f"[anomaly][{args.camera_id}] 이상 없음")
    else:
        check_all_cameras(persist=args.persist)
