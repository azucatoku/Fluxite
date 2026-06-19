#!/usr/bin/env python
"""
출근 러시(기본 07~10시) 보행자 적재 점검 — **읽기 전용 SELECT만**.

traffic_snapshots(camera_id 단위, 1분 1행)에서 도쿄(intersection_01)/히로시마
(intersection_02)의 지정 윈도우를 훑어 ① people_avg=0 인 분, ② 결측(빠진) 분 을
찾아 카메라별 verdict(OK/PROBLEM)와 전체 VERDICT 를 낸다. 적재/스트림/카운팅
어디가 깨졌는지의 1차 신호 — 상세 원인 진단(로그/엣지헬스/exporter)은 호출자가 수행.

timestamp 는 archiver 가 datetime.now()(로컬 벽시계) 분 경계로 적재 → 윈도우도 로컬시각.

usage:
  python scripts/admin/rush_check.py                      # 오늘 07:00~10:00 (현재시각까지)
  python scripts/admin/rush_check.py --date 2026-06-10
  python scripts/admin/rush_check.py --start 18:00 --end 20:00   # 임의 윈도우(검증용)
"""
import argparse
import datetime as dt
import sys

from sqlalchemy import text

from backend.core.db import engine

# Windows cp949 콘솔에서 한글·em-dash(—) print 가 UnicodeEncodeError 로 죽지 않게 utf-8 재구성.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
except Exception:
    pass

CAMERAS = [
    ("intersection_01", "도쿄(신주쿠) directional"),
    ("intersection_02", "히로시마(혼도리) triple"),
]


def parse_hhmm(s: str):
    h, m = s.split(":")
    return int(h), int(m)


def _rng(a: dt.datetime, b: dt.datetime) -> str:
    return f"{a:%H:%M}" if a == b else f"{a:%H:%M}~{b:%H:%M}"


def fmt_ranges(times) -> str:
    """연속된 분을 'HH:MM~HH:MM' 범위로 압축."""
    if not times:
        return ""
    out = []
    start = prev = times[0]
    for t in times[1:]:
        if (t - prev) == dt.timedelta(minutes=1):
            prev = t
        else:
            out.append(_rng(start, prev))
            start = prev = t
    out.append(_rng(start, prev))
    return ", ".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=None, help="YYYY-MM-DD (기본=오늘)")
    ap.add_argument("--start", default="07:00")
    ap.add_argument("--end", default="10:00")
    ap.add_argument("--lag", type=int, default=3,
                    help="archiver 적재 지연 여유(분) — 윈도우 끝에서 이만큼 제외해 "
                         "아직 안 적재된 직전 분을 결측으로 오판하지 않게 함")
    args = ap.parse_args()

    now = dt.datetime.now()
    day = (dt.datetime.strptime(args.date, "%Y-%m-%d").date()
           if args.date else now.date())
    sh, sm = parse_hhmm(args.start)
    eh, em = parse_hhmm(args.end)
    start = dt.datetime.combine(day, dt.time(sh, sm))
    end_req = dt.datetime.combine(day, dt.time(eh, em))

    # 아직 안 지난(미완료) 분 + archiver 가 아직 못 따라잡은 직전 몇 분을 결측으로 오판하지
    # 않도록, (현재 분 - lag) 까지만 기대. exclusive end = 그 값과 요청 end 중 작은 값.
    tail_cut = now.replace(second=0, microsecond=0) - dt.timedelta(minutes=args.lag)
    end = min(end_req, tail_cut)
    if end <= start:
        print(f"[skip] 점검 윈도우가 아직 시작 전입니다 "
              f"(start={start:%Y-%m-%d %H:%M}, now={now:%Y-%m-%d %H:%M:%S})")
        print("VERDICT: SKIP")
        return 0

    expected = []
    t = start
    while t < end:
        expected.append(t)
        t += dt.timedelta(minutes=1)
    exp_set = set(expected)

    print(f"=== 출근 러시 점검 {day} {args.start}~{args.end} "
          f"(실측 end={end:%H:%M}, now={now:%H:%M:%S}) ===")
    print(f"    기대 분 수: {len(expected)} (평일=출근 러시, 0구간은 강한 이상 신호)\n")

    overall_problem = False
    with engine.connect() as conn:
        for cam_id, label in CAMERAS:
            rows = conn.execute(text(
                "SELECT timestamp, people_avg, people_max, fps_avg, "
                "       people_in_delta, people_out_delta "
                "FROM traffic_snapshots "
                "WHERE camera_id = :c AND timestamp >= :s AND timestamp < :e "
                "ORDER BY timestamp"
            ), {"c": cam_id, "s": start, "e": end}).fetchall()

            present = {r[0].replace(second=0, microsecond=0): r for r in rows}
            missing = sorted(exp_set - set(present.keys()))
            zeros = sorted(ts for ts, r in present.items() if (r[1] or 0) == 0)
            n = len(rows)
            avg_people = sum((r[1] or 0) for r in rows) / n if n else 0.0
            avg_fps = sum((r[3] or 0) for r in rows) / n if n else 0.0
            tot_in = sum((r[4] or 0) for r in rows)
            tot_out = sum((r[5] or 0) for r in rows)
            latest = max(present.keys()) if present else None
            latest_s = f"{latest:%H:%M}" if latest else "n/a"

            problem = (n == 0) or bool(missing) or bool(zeros)
            overall_problem = overall_problem or problem
            verdict = "PROBLEM" if problem else "OK"

            print(f"[{verdict}] {label} ({cam_id})")
            print(f"    행수={n}/{len(expected)}  people_avg평균={avg_people:.1f}  "
                  f"fps평균={avg_fps:.2f}  in합={tot_in} out합={tot_out}  latest={latest_s}")
            if n == 0:
                print("    ⚠ 윈도우 내 행 0 — 적재 완전 중단 의심")
            if missing:
                print(f"    ⚠ 결측 분 {len(missing)}개: {fmt_ranges(missing)}")
            if zeros:
                print(f"    ⚠ people_avg=0 분 {len(zeros)}개: {fmt_ranges(zeros)}")
            print()

    print("VERDICT:", "PROBLEM" if overall_problem else "OK — 러시 정상")
    return 2 if overall_problem else 0


if __name__ == "__main__":
    raise SystemExit(main())
