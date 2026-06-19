"""
스마트 교차로 모니터링 — 비전 엔진 (Camera 클래스).

재설계(파이프라인 분리):
  · 스트림 캡처는 백그라운드 StreamGrabber 스레드가 담당 — Camera/런너는 최신
    프레임만 집어가므로 GPU 가 프레임 수신/디코드를 기다리지 않는다.
  · 추론은 런너가 '여러 카메라 프레임을 배치로' 수행하고(GPU 포화), Camera 는
    그 결과(Detection 리스트)를 받아 추적·카운팅·메트릭만 처리한다(process).
  · 어댑터(person/vehicle)는 Camera 가 보유하되, 실제 predict 는 런너가 동일
    파라미터 카메라끼리 묶어 호출한다 (batch_key 기준).

엣지 분산 모델에서 source 는 보통 엣지의 MJPEG endpoint
(예: "http://localhost:8001/stream") 가 된다.
"""

from __future__ import annotations

import time

from backend.core.config import CameraConfig
from backend.metrics.exporter import MetricsExporter
from backend.vision.engine.counter import (
    DirectionalCounter, LineCrossingCounter, TripwireCounter, VehicleFlowCounter,
)
from backend.vision.engine.grabber import StreamGrabber
from backend.vision.engine.tracker import SimpleTracker
from backend.vision.models.base import Detection, ModelAdapter
from backend.vision.models.factory import build_person_adapter, build_vehicle_adapter


class Camera:
    """
    한 카메라의 그래버 + 어댑터 + 추적 + 카운팅 + 메트릭을 캡슐화.

    런너 흐름:
      open() → 그래버 스레드 시작
      매 사이클: read() 로 최신 프레임 확보 → (런너가 배치 추론) →
                 process(person_dets, vehicle_dets, seq) 로 후처리
      close() → 그래버 정지
    """

    def __init__(self,
                 cfg: CameraConfig,
                 device: str,
                 model_cache: dict,
                 exporter: MetricsExporter):
        self.cfg = cfg
        self.id = cfg.id
        self.device = device
        self.exporter = exporter

        # ── 어댑터 (factory 가 model_cache 공유 처리) ────────────────────────
        self.person_adapter: ModelAdapter = build_person_adapter(cfg, device, model_cache)
        self.vehicle_adapter: ModelAdapter | None = build_vehicle_adapter(cfg, device, model_cache)

        # ── 추적/카운팅 ──────────────────────────────────────────────────
        self.p_tracker = SimpleTracker()
        self.v_tracker = SimpleTracker()
        # 보행자 카운팅 — triple(3선 순차) | tripwire(단일 선) | directional(in/out 2선 방향 전담).
        if cfg.person.count_mode == "tripwire":
            self.p_counter = TripwireCounter(cfg.person.line_pairs()[0])
        elif cfg.person.count_mode == "directional":
            by_label = {ln.label: ((ln.points[0][0], ln.points[0][1]),
                                   (ln.points[1][0], ln.points[1][1])) for ln in cfg.person.lines}
            self.p_counter = DirectionalCounter(in_line=by_label["in"], out_line=by_label["out"])
        else:
            self.p_counter = LineCrossingCounter(cfg.person.line_pairs())
        v_labeled = cfg.vehicle.labeled_pairs()
        self.v_counter = VehicleFlowCounter(v_labeled) if v_labeled else None

        # ── 스트림 상태 ──────────────────────────────────────────────────
        self.grabber: StreamGrabber | None = None
        self._last_seq = -1          # 이미 처리한 그래버 프레임 seq (중복 처리 방지)
        self.frame_count = 0
        self.start_time = 0.0

        self.exporter.register(self.id)

        print(f"▶ [{self.id}] '{cfg.name or cfg.id}' "
              f"보행자={cfg.model.person_name} imgsz={cfg.model.person_imgsz} "
              f"conf={cfg.person.conf} 선={len(cfg.person.lines)}개({cfg.person.count_mode}) / "
              f"차량={cfg.model.vehicle_name if self.vehicle_adapter else '없음'} "
              f"imgsz={cfg.model.vehicle_imgsz} "
              f"conf={cfg.vehicle.conf} 선={len(cfg.vehicle.lines)}개")

    # ── 스트림 ─────────────────────────────────────────────────────────────
    def open(self) -> bool:
        """그래버 스레드 시작. 실제 연결은 그래버가 백그라운드에서 (무한 재시도로)
        담당하므로 항상 True. 런너는 read() 가 프레임을 주는지로 live 를 판정한다."""
        self.grabber = StreamGrabber(self.cfg.source, name=self.id)
        self.grabber.start()
        return True

    def close(self) -> None:
        if self.grabber is not None:
            self.grabber.stop()
            self.grabber.join(timeout=2)
            self.grabber = None

    def read(self, max_age: float = 2.0):
        """처리할 새 프레임이 있으면 (frame, seq) 반환, 없으면 None.

        - 프레임이 아직 없거나(연결 전), max_age 보다 오래됐으면(스트림 끊김) None
        - 이미 처리한 seq 와 같으면(새 프레임 없음) None
        """
        if self.grabber is None:
            return None
        frame, at, seq = self.grabber.read_latest()
        if frame is None:
            return None
        if (time.time() - at) > max_age:
            return None
        if seq == self._last_seq:
            return None
        return frame, seq

    def frame_age(self) -> float:
        return self.grabber.age() if self.grabber else 1e9

    # ── 후처리 (추론 결과 → 추적/카운팅/메트릭) ─────────────────────────────
    def process(self, person_dets: list[Detection], vehicle_dets: list[Detection],
                seq: int) -> None:
        self._last_seq = seq
        # fps 는 '실제 처리' 첫 프레임부터 측정한다 — 그래버 연결/yt-dlp 해석/버퍼링
        # 워밍업 시간이 분모에 섞여 crosswalk_fps 가 과소보고되는 것을 막는다.
        if self.start_time == 0.0:
            self.start_time = time.time()

        p_tracks, p_purged = self.p_tracker.update([d.as_track_input() for d in person_dets])
        v_tracks, v_purged = self.v_tracker.update([d.as_track_input() for d in vehicle_dets])

        self.p_counter.update(p_tracks)
        self.p_counter.finalize(p_purged)
        p_din, p_dout = self.p_counter.pop_deltas()

        v_delta = 0
        v_flow_deltas: dict = {}
        if self.v_counter is not None:
            self.v_counter.update(v_tracks)
            self.v_counter.finalize(v_purged)
            v_delta = self.v_counter.pop_delta()
            v_flow_deltas = self.v_counter.pop_flow_deltas()

        self.exporter.update(
            camera_id=self.id,
            people_current=len(p_tracks),
            people_in_delta=p_din,
            people_out_delta=p_dout,
            vehicle_current=len(v_tracks),
            vehicle_pass_delta=v_delta,
            vehicle_flow_deltas=v_flow_deltas,
        )

        self.frame_count += 1
        if self.frame_count % 30 == 0:
            elapsed = time.time() - self.start_time
            fps_real = self.frame_count / elapsed if elapsed > 0 else 0
            self.exporter.set_fps(self.id, fps_real)
            t_in, t_out, t_pass = self.exporter.totals(self.id)
            print(f"  [{self.id} | {int(elapsed):>3}s | {self.frame_count:>5}f] "
                  f"사람 {len(p_tracks)}명(IN:{t_in}/OUT:{t_out}) | "
                  f"차량 {len(v_tracks)}대(통과:{t_pass}) | "
                  f"{fps_real:.1f}fps")

    def summary(self) -> tuple[int, int, int, int]:
        """(frame_count, people_in, people_out, vehicle_pass)"""
        p_in, p_out = self.p_counter.summary()
        v_total = self.v_counter.summary() if self.v_counter else 0
        return self.frame_count, p_in, p_out, v_total

    def vehicle_flows(self) -> dict[tuple[str, str], int]:
        """차량 OD 매트리스 — 런너의 최종 요약 출력용."""
        return self.v_counter.flows() if self.v_counter else {}
