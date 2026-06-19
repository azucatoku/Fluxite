"""
Prometheus → PostgreSQL ETL (Sprint 4 재설계).

매분 1회 호출되어, 지난 1분 윈도우의 메트릭을 down-sample 해서 enriched row
1개를 traffic_snapshots 에 적재한다. 동시에 차량 OD 매트리스 (vehicle_flows)
도 같은 윈도우로 increase 적재.

호출자:
  - src/analytics/scheduler.py 가 cron-like 매분 호출
  - 또는 사용자가 수동으로 --once (1분치) / --backfill N (최근 N분치)

설계:
  - "빨간불 직전 피크" find_peaks 적재 폐기 (Prometheus 와 의미 중복 + 신호 주기
    카메라마다 다른 문제로 누락·다중 검출 발생)
  - 1분 평균 + max + min + delta + 시간 context (day_of_week, hour, is_rush_hour
    등) 로 ML features 가 충분한 RDB row 적재
  - 멱등성: (camera_id, timestamp) UniqueConstraint, 충돌 시 skip
"""
from __future__ import annotations

import os
import sys
import argparse
import datetime as dt
import time
from dataclasses import dataclass

import requests

# Windows cp949 콘솔 안전망
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace",  # type: ignore[attr-defined]
                            line_buffering=True)
    except Exception:
        pass

# 프로젝트 루트
_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if _root not in sys.path:
    sys.path.insert(0, _root)

from sqlalchemy.exc import IntegrityError

from backend.core.config import load_config
from backend.core.db import SessionLocal
from backend.core.models import TrafficSnapshot, VehicleFlow

PROMETHEUS_URL = os.getenv("PROMETHEUS_URL", "http://localhost:9090")


# ── Prometheus 헬퍼 ───────────────────────────────────────────────────────
def _prom_query(query: str, at: dt.datetime | None = None) -> list[dict]:
    """instant query — at 시점 (또는 현재) 결과."""
    params = {"query": query}
    if at is not None:
        params["time"] = at.timestamp()
    try:
        r = requests.get(f"{PROMETHEUS_URL}/api/v1/query", params=params, timeout=8)
        r.raise_for_status()
        data = r.json()
        if data["status"] != "success":
            return []
        return data["data"]["result"]
    except Exception as e:
        print(f"[archiver] Prometheus 쿼리 실패: {e}")
        return []


def _scalar(query: str, at: dt.datetime | None = None, default: float = 0.0) -> float:
    result = _prom_query(query, at=at)
    if not result:
        return default
    try:
        return float(result[0]["value"][1])
    except (KeyError, IndexError, ValueError):
        return default


# ── 시간 context 계산 ─────────────────────────────────────────────────────
def _time_context(ts: dt.datetime) -> dict:
    dow = ts.weekday()  # 0=Mon ... 6=Sun
    hour = ts.hour
    return {
        "day_of_week": dow,
        "hour_of_day": hour,
        "is_rush_hour": 1 if (7 <= hour <= 9 or 17 <= hour <= 19) else 0,
        "is_weekend": 1 if dow >= 5 else 0,
    }


# ── 한 윈도우 적재 ────────────────────────────────────────────────────────
@dataclass
class MinuteWindow:
    camera_id: str
    end_at: dt.datetime  # 윈도우 종료 시각 (= 분 단위 정각으로 truncate)

    def snapshot_row(self) -> TrafficSnapshot | None:
        cid = self.camera_id
        at = self.end_at
        lbl = f'{{camera_id="{cid}"}}'

        # fps + counter delta 를 먼저 조회해 '활동 없는 분' 을 빠르게 판별한다.
        # (idle 카메라는 아래 6개 gauge 통계 쿼리를 건너뛴다 — 1440분 backfill 시 절약)
        fps_avg = _scalar(f"avg_over_time(crosswalk_fps{lbl}[1m])", at)
        in_delta = int(round(_scalar(f"increase(crosswalk_people_in_total{lbl}[1m])", at)))
        out_delta = int(round(_scalar(f"increase(crosswalk_people_out_total{lbl}[1m])", at)))
        pass_delta = int(round(_scalar(f"increase(crosswalk_vehicle_pass_total{lbl}[1m])", at)))

        # fps 가 0 이고 어떤 카운터 증가도 없으면 그 분엔 카메라가 안 돈 것 — 전부-0 행을
        # 만들지 않는다 (daily/weekly 평균 오염 방지). fps 가 일시적으로 0 으로 잡혀도
        # (스크랩 갭/익스포터 재시작 경계) 카운터가 증가했다면 실데이터이므로 아래에서 적재.
        if fps_avg == 0 and in_delta == 0 and out_delta == 0 and pass_delta == 0:
            return None

        # Gauge 통계 — 지난 1분 윈도우의 avg/max/min
        people_avg = _scalar(f"avg_over_time(crosswalk_people_current{lbl}[1m])", at)
        people_max = _scalar(f"max_over_time(crosswalk_people_current{lbl}[1m])", at)
        people_min = _scalar(f"min_over_time(crosswalk_people_current{lbl}[1m])", at)
        veh_avg = _scalar(f"avg_over_time(crosswalk_vehicle_current{lbl}[1m])", at)
        veh_max = _scalar(f"max_over_time(crosswalk_vehicle_current{lbl}[1m])", at)
        veh_min = _scalar(f"min_over_time(crosswalk_vehicle_current{lbl}[1m])", at)
        congestion_avg = _scalar(f"avg_over_time(crosswalk_congestion_level{lbl}[1m])", at, default=1.0)

        ctx = _time_context(at)
        return TrafficSnapshot(
            timestamp=at,
            camera_id=cid,
            people_avg=round(people_avg, 2),
            people_max=int(round(people_max)),
            people_min=int(round(people_min)),
            vehicles_avg=round(veh_avg, 2),
            vehicles_max=int(round(veh_max)),
            vehicles_min=int(round(veh_min)),
            people_in_delta=in_delta,
            people_out_delta=out_delta,
            vehicle_pass_delta=pass_delta,
            congestion_avg=round(congestion_avg, 2),
            fps_avg=round(fps_avg, 2),
            **ctx,
        )

    def flow_rows(self) -> list[VehicleFlow]:
        cid = self.camera_id
        at = self.end_at
        q = (f'sum by (from, to) '
             f'(increase(crosswalk_vehicle_flow_total{{camera_id="{cid}"}}[1m]))')
        rows: list[VehicleFlow] = []
        for r in _prom_query(q, at=at):
            metric = r.get("metric", {})
            f_label = metric.get("from")
            t_label = metric.get("to")
            try:
                count = int(round(float(r["value"][1])))
            except (KeyError, IndexError, ValueError):
                continue
            if not f_label or not t_label or count <= 0:
                continue
            rows.append(VehicleFlow(
                timestamp=at,
                camera_id=cid,
                from_label=f_label,
                to_label=t_label,
                count=count,
            ))
        return rows


# ── 메인 진입점 ───────────────────────────────────────────────────────────
def run_window(camera_id: str, end_at: dt.datetime, *, dry_run: bool = False) -> tuple[int, int]:
    """
    한 1분 윈도우를 적재. (snapshots_inserted, flows_inserted) 반환.
    end_at 은 분 정각으로 truncate (초/마이크로초 제거).
    """
    end_at = end_at.replace(second=0, microsecond=0)
    w = MinuteWindow(camera_id=camera_id, end_at=end_at)

    snap = w.snapshot_row()
    if snap is None:
        print(f"[archiver] {camera_id} @ {end_at.isoformat()} — 활동 없음(또는 시리즈 없음), 스킵")
        return 0, 0

    flows = w.flow_rows()  # snap 이 있을 때만 OD 쿼리 (idle 카메라는 이 HTTP 호출도 생략)

    if dry_run:
        print(f"[archiver:dry] {camera_id} @ {end_at.isoformat()} "
              f"people_avg={snap.people_avg} max={snap.people_max} | "
              f"veh_avg={snap.vehicles_avg} pass={snap.vehicle_pass_delta} | "
              f"in={snap.people_in_delta} out={snap.people_out_delta} | "
              f"flows={len(flows)}")
        for f in flows:
            print(f"    flow {f.from_label} → {f.to_label}: {f.count}")
        return 0, 0

    db = SessionLocal()
    snap_n, flow_n = 0, 0
    try:
        # snapshot + flows 를 한 트랜잭션으로 — 부분 실패로 snapshot 없는 orphan flow 가
        # 생기지 않게. 재실행(backfill)으로 (camera_id, timestamp) 가 이미 있으면 윈도우
        # 통째로 멱등 skip (그 분은 이미 적재됨). 그 외 오류는 묻지 말고 드러낸다.
        db.add(snap)
        if flows:
            db.add_all(flows)
        try:
            db.commit()
            snap_n, flow_n = 1, len(flows)
        except IntegrityError:
            db.rollback()  # 이미 적재된 윈도우 → 통째로 skip
        except Exception as e:
            db.rollback()
            print(f"[archiver] {camera_id} @ {end_at:%H:%M} insert 실패 ({type(e).__name__}): {e}")
    finally:
        db.close()

    print(f"[archiver] {camera_id} @ {end_at.strftime('%H:%M')} "
          f"adding={snap_n} flows={flow_n}")
    return snap_n, flow_n


def run_all_cameras(end_at: dt.datetime | None = None, *,
                    dry_run: bool = False) -> dict[str, tuple[int, int]]:
    """cameras.json 의 모든 카메라에 대해 한 윈도우 적재."""
    if end_at is None:
        end_at = dt.datetime.now()
    cfg = load_config()
    results = {}
    for cam in cfg.cameras:
        results[cam.id] = run_window(cam.id, end_at, dry_run=dry_run)
    return results


def run_backfill(minutes: int, *, dry_run: bool = False) -> None:
    """최근 N 분 backfill. 분 단위 정각으로 매분 한 행씩."""
    now = dt.datetime.now().replace(second=0, microsecond=0)
    cfg = load_config()
    total_snap = 0
    total_flow = 0
    for i in range(minutes, 0, -1):
        end = now - dt.timedelta(minutes=i)
        for cam in cfg.cameras:
            s, f = run_window(cam.id, end, dry_run=dry_run)
            total_snap += s
            total_flow += f
    print(f"[archiver] backfill 완료 — snapshots={total_snap} flows={total_flow}")


# ── CLI ──────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    parser = argparse.ArgumentParser("Prometheus → PG ETL (1분 윈도우)")
    parser.add_argument("--camera-id", default=None,
                        help="특정 카메라만 (기본: cameras.json 의 모든 카메라)")
    parser.add_argument("--dry-run", action="store_true",
                        help="DB INSERT 없이 출력만")
    parser.add_argument("--backfill", type=int, default=0,
                        help="최근 N분 분 단위로 backfill (예: --backfill 30)")
    args = parser.parse_args()

    if args.backfill > 0:
        run_backfill(args.backfill, dry_run=args.dry_run)
    else:
        end = dt.datetime.now()
        if args.camera_id:
            run_window(args.camera_id, end, dry_run=args.dry_run)
        else:
            run_all_cameras(end_at=end, dry_run=args.dry_run)
