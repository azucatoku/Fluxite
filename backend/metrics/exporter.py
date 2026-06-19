"""
Prometheus 메트릭 익스포터 (다중 카메라 지원).

비전 엔진의 실시간 데이터를 Prometheus 메트릭으로 노출.
HTTP :9100/metrics 엔드포인트를 통해 Prometheus 가 scrape.

Sprint 2 변경:
  - update(camera_id, ...) 시그니처로 변경.
  - labels(camera_id) 결과를 캐시하여 매 프레임 호출 비용 절감.
  - 누적 합(total_in/out/pass) 도 camera_id 별로 분리.
"""

from prometheus_client import Counter, Gauge, start_http_server


def _congestion_level(people_current: int) -> int:
    if people_current <= 10:
        return 1
    elif people_current <= 25:
        return 2
    elif people_current <= 45:
        return 3
    return 4


class MetricsExporter:
    """
    카메라별로 동일한 metric 이름에 camera_id 라벨만 다르게 적재.

    사용:
        exp = MetricsExporter(port=9100)
        exp.update(camera_id="intersection_01",
                   people_current=12, people_in_delta=1, people_out_delta=0,
                   vehicle_current=4, vehicle_pass_delta=1)
        exp.set_fps("intersection_01", 9.5)
        in_, out_, pass_ = exp.totals("intersection_01")
    """

    def __init__(self, port: int = 9100):
        labels = ["camera_id"]

        self.people_current = Gauge(
            "crosswalk_people_current", "현재 프레임 보행자 수", labels)
        self.people_in_total = Counter(
            "crosswalk_people_in_total", "누적 보행자 IN", labels)
        self.people_out_total = Counter(
            "crosswalk_people_out_total", "누적 보행자 OUT", labels)
        self.vehicle_current = Gauge(
            "crosswalk_vehicle_current", "현재 프레임 차량 수", labels)
        self.vehicle_pass_total = Counter(
            "crosswalk_vehicle_pass_total", "누적 차량 통과", labels)
        self.congestion_level = Gauge(
            "crosswalk_congestion_level", "혼잡도 1~4", labels)
        self.fps = Gauge(
            "crosswalk_fps", "실시간 처리 FPS", labels)

        # 차량 방향 OD (Sprint 3.5). from/to 는 cameras.json 의 vehicle.lines.label.
        # 카메라마다 (from, to) 조합이 가변이므로 캐시 없이 매번 .labels() 호출.
        self.vehicle_flow_total = Counter(
            "crosswalk_vehicle_flow_total",
            "방향별 차량 통과 (Origin → Destination)",
            ["camera_id", "from", "to"])

        # camera_id 별 labeled-metric 캐시 (.labels() 호출 비용 절감)
        self._cache: dict[str, dict] = {}
        # camera_id → [total_in, total_out, total_pass] (터미널 표시용)
        self._totals: dict[str, list[int]] = {}

        start_http_server(port)
        print(f"[Metrics] Prometheus 엔드포인트 시작 → :{port}/metrics")

    def _get(self, camera_id: str) -> dict:
        c = self._cache.get(camera_id)
        if c is None:
            c = {
                "people_current":      self.people_current.labels(camera_id),
                "people_in_total":     self.people_in_total.labels(camera_id),
                "people_out_total":    self.people_out_total.labels(camera_id),
                "vehicle_current":     self.vehicle_current.labels(camera_id),
                "vehicle_pass_total":  self.vehicle_pass_total.labels(camera_id),
                "congestion_level":    self.congestion_level.labels(camera_id),
                "fps":                 self.fps.labels(camera_id),
            }
            self._cache[camera_id] = c
            self._totals[camera_id] = [0, 0, 0]
        return c

    def register(self, camera_id: str) -> None:
        """카메라를 사전 등록 (첫 update 전에 시리즈를 0으로 노출하려면 사용)."""
        m = self._get(camera_id)
        m["people_current"].set(0)
        m["vehicle_current"].set(0)
        m["congestion_level"].set(1)
        m["fps"].set(0)

    def update(self,
               camera_id: str,
               people_current: int,
               people_in_delta: int,
               people_out_delta: int,
               vehicle_current: int,
               vehicle_pass_delta: int,
               vehicle_flow_deltas: dict | None = None) -> None:
        m = self._get(camera_id)

        m["people_current"].set(people_current)
        m["vehicle_current"].set(vehicle_current)

        if people_in_delta > 0:
            m["people_in_total"].inc(people_in_delta)
        if people_out_delta > 0:
            m["people_out_total"].inc(people_out_delta)
        if vehicle_pass_delta > 0:
            m["vehicle_pass_total"].inc(vehicle_pass_delta)

        # OD 방향별 — (from, to) → count
        if vehicle_flow_deltas:
            for (src_label, dst_label), n in vehicle_flow_deltas.items():
                if n > 0:
                    self.vehicle_flow_total.labels(
                        camera_id, src_label, dst_label).inc(n)

        m["congestion_level"].set(_congestion_level(people_current))

        t = self._totals[camera_id]
        t[0] += people_in_delta
        t[1] += people_out_delta
        t[2] += vehicle_pass_delta

    def set_fps(self, camera_id: str, fps_val: float) -> None:
        self._get(camera_id)["fps"].set(round(fps_val, 1))

    def totals(self, camera_id: str) -> tuple[int, int, int]:
        self._get(camera_id)
        return tuple(self._totals[camera_id])  # type: ignore[return-value]
