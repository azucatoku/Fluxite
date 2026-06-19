"""
다중 카메라 비전 런너 (배치 파이프라인).

cameras.json 에 등록된 N대의 카메라를 처리한다. 재설계 핵심:
  · 캡처/추론 분리 — 카메라마다 백그라운드 그래버 스레드가 최신 프레임을 보관하고,
    추론 루프는 그 최신 프레임만 모아 처리한다(GPU 가 프레임 수신을 안 기다림).
  · 배치 추론 — 동일 모델·파라미터를 쓰는 카메라들의 프레임을 한 번의 predict 로
    묶어 GPU 를 포화시킨다(카메라 수가 늘어도 GPU 효율 유지). 필터(min_box/aspect)는
    카메라별로 따로 적용.
  · 자가복구 — 그래버가 끊긴 스트림을 무한 재시도. 런너는 '신선한 프레임이 있는'
    카메라만 매 사이클 처리하므로, 일부/전체가 잠시 끊겨도 종료하지 않는다.

메트릭은 :metrics_port/metrics 에 camera_id 라벨로 합쳐 노출된다.

사용:
  python -m backend.vision.runner                       # 모든 카메라 무제한
  python -m backend.vision.runner --max_seconds 30
  python -m backend.vision.runner --only intersection_01
"""

from __future__ import annotations

import argparse
import os
import sys
import time

# Windows cp949 콘솔 유니코드 안전망 + 백그라운드 redirect 즉시 flush
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace",  # type: ignore[attr-defined]
                            line_buffering=True)
    except Exception:
        pass

import torch
from dotenv import load_dotenv

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)
load_dotenv(os.path.join(_ROOT, ".env"))

from backend.core.config import load_config
from backend.metrics.exporter import MetricsExporter
from backend.vision.engine.detector import Camera
from backend.vision.models.base import Detection


def _batched_detect(items: list, category: str) -> dict[str, list[Detection]]:
    """여러 카메라의 (cam, frame) 을 받아 배치로 추론.

    동일 `batch_key`(같은 YOLO 인스턴스 + 동일 imgsz/conf/iou/classes)를 가진
    카메라들의 프레임을 한 번의 predict 로 묶고, 결과는 카메라별 어댑터의 filter 로
    후처리한다(카메라마다 min_box/aspect 가 달라도 정확).

    반환: {camera_id: [Detection, ...]}
    """
    groups: dict = {}  # batch_key → [(cam, adapter, frame), ...]
    for cam, frame in items:
        adapter = cam.person_adapter if category == "person" else cam.vehicle_adapter
        if adapter is None:
            continue
        groups.setdefault(adapter.batch_key(), []).append((cam, adapter, frame))

    out: dict[str, list[Detection]] = {}
    for group in groups.values():
        rep_adapter = group[0][1]                       # 그룹 대표 (파라미터 동일)
        frames = [f for _, _, f in group]
        # 한 그룹의 추론 실패(나쁜 프레임/CUDA 일시 오류 등)가 다른 그룹이나 런너 전체를
        # 죽이지 않게 격리한다. 실패하면 이 그룹 카메라는 결과 없음(out 에 미포함) →
        # 런너가 seq 를 올리지 않고 다음 사이클에 재시도(자가복구 유지).
        try:
            raw = rep_adapter.predict_batch(frames)     # 한 번의 GPU 호출
        except Exception as e:
            print(f"[runner] {category} 배치 추론 실패 ({type(e).__name__}): {e} "
                  f"— 이 사이클 {len(group)}대 스킵")
            continue
        if len(raw) != len(frames):                     # 결과-프레임 정렬 깨짐 방어
            print(f"[runner] {category} predict 결과 수 불일치 "
                  f"({len(raw)}!={len(frames)}) — 이 사이클 스킵")
            continue
        for (cam, adapter, _), result in zip(group, raw):
            try:
                out[cam.id] = adapter.filter(result)    # 카메라별 필터
            except Exception as e:
                print(f"[runner] {cam.id} {category} filter 실패: {e}")
    return out


def run(max_seconds: int = 0, only: list[str] | None = None) -> None:
    cfg = load_config()
    selected = cfg.cameras
    if only:
        wanted = set(only)
        selected = [c for c in cfg.cameras if c.id in wanted]
        missing = wanted - {c.id for c in selected}
        if missing:
            raise SystemExit(f"--only 에 지정한 카메라가 없습니다: {sorted(missing)}")
    if not selected:
        raise SystemExit("선택된 카메라가 없습니다.")

    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"▶ 디바이스: {device.upper()}  | 카메라 {len(selected)}대  | 메트릭 :{cfg.metrics_port}")

    exporter = MetricsExporter(port=cfg.metrics_port)

    # 동일 모델 파일을 공유하는 카메라끼리 YOLO 인스턴스 재사용(메모리 절감 + 배치 공유)
    model_cache: dict = {}
    cameras: list[Camera] = [Camera(c, device=device, model_cache=model_cache, exporter=exporter)
                             for c in selected]
    for cam in cameras:
        cam.open()  # 그래버 스레드 시작 (연결은 백그라운드 무한 재시도)

    limit_str = f"{max_seconds}초" if max_seconds > 0 else "무제한(자가복구)"
    print(f"제한={limit_str}  | 카메라 {len(cameras)}대 그래버 시작 — 첫 프레임 대기...\n")

    start = time.time()
    last_wait_log = 0.0

    try:
        while True:
            if max_seconds > 0 and (time.time() - start) >= max_seconds:
                print(f"\n{max_seconds}초 경과 — 종료")
                break

            # 1) 신선한 새 프레임이 있는 카메라 수집
            ready: list = []  # [(cam, frame, seq), ...]
            for cam in cameras:
                r = cam.read()
                if r is not None:
                    ready.append((cam, r[0], r[1]))

            if not ready:
                # 처리할 프레임 없음 — busy-spin 방지 + 주기적 상태 로그
                now = time.time()
                if now - last_wait_log >= 5.0:
                    last_wait_log = now
                    streaming = sum(1 for c in cameras if c.frame_age() < 2.0)
                    print(f"  [대기] 스트리밍 {streaming}/{len(cameras)}대 (연결/버퍼링 중)")
                time.sleep(0.01)
                continue

            # 2) 배치 추론 (person + vehicle 각각 동일 파라미터 카메라끼리 묶음)
            items = [(cam, frame) for cam, frame, _ in ready]
            person_res = _batched_detect(items, "person")
            vehicle_res = _batched_detect(items, "vehicle")

            # 3) 카메라별 후처리 (추적/카운팅/메트릭).
            #    person 추론이 실패한 카메라(person_res 에 없음)는 이번 사이클 건너뛴다 —
            #    seq 를 올리지 않으므로 다음 사이클에 재시도(빈 결과를 트래커에 먹여
            #    거짓 track 소멸을 만들지 않게). vehicle 은 best-effort([]).
            for cam, _, seq in ready:
                if cam.id not in person_res:
                    continue
                try:
                    cam.process(person_res[cam.id], vehicle_res.get(cam.id, []), seq)
                except Exception as e:
                    print(f"[runner] {cam.id} process 실패 ({type(e).__name__}): {e}")
    except KeyboardInterrupt:
        print("\n[Ctrl+C] 사용자 중단")
    finally:
        elapsed_total = int(time.time() - start)
        print(f"\n완료 (총 {elapsed_total}초)")
        for cam in cameras:
            fc, p_in, p_out, v_pass = cam.summary()
            print(f"  [{cam.id}] {fc}프레임  보행자 IN={p_in} OUT={p_out}  차량 통과={v_pass}")
            flows = cam.vehicle_flows()
            if flows:
                for (src, dst), n in sorted(flows.items()):
                    print(f"    └ 차량 흐름 {src} → {dst}: {n}대")
            cam.close()


def main() -> None:
    parser = argparse.ArgumentParser("스마트 교차로 다중 카메라 비전 런너")
    parser.add_argument("--max_seconds", type=int, default=0,
                        help="실행 시간 제한 (초). 0 = 무제한")
    parser.add_argument("--only", type=str, default="",
                        help="콤마 구분 camera_id 목록. 지정 시 해당 카메라만 실행")
    args = parser.parse_args()
    only_list = [s.strip() for s in args.only.split(",") if s.strip()] if args.only else None
    run(max_seconds=args.max_seconds, only=only_list)


if __name__ == "__main__":
    main()
