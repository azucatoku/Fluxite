"""
분석 트랙 스케줄러 — 독립 워커.

매분: archiver 가 직전 1분 윈도우를 traffic_snapshots / vehicle_flows 에 적재
1시간마다: zscore.check_all_cameras(persist=True) — 이상이면 AnomalyLog
1일 1회 (03:00): Prophet 예측 1회 학습 → ml_predictions 캐시 (구현 예정)

사용:
  python -m backend.analytics.scheduler              # 무제한 실행
  python -m backend.analytics.scheduler --once       # 1회 사이클 (테스트용)
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import sys
import time
import traceback

# 프로젝트 루트
_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _root not in sys.path:
    sys.path.insert(0, _root)

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace",  # type: ignore[attr-defined]
                            line_buffering=True)
    except Exception:
        pass

from backend.analytics.etl.archiver import run_all_cameras
from backend.analytics.anomaly.registry import check_all as check_all_anomalies


def _next_minute(now: dt.datetime) -> dt.datetime:
    return (now.replace(second=0, microsecond=0) + dt.timedelta(minutes=1))


def _archive_minute(minute_end: dt.datetime) -> None:
    """지정한 분(정각)을 적재. (camera_id, timestamp) 멱등이라 재호출 안전."""
    try:
        run_all_cameras(end_at=minute_end)
    except Exception as e:
        print(f"[scheduler] archiver 실패 @ {minute_end:%H:%M}: {e}")
        traceback.print_exc()


def run_etl_minute(now: dt.datetime) -> None:
    """직전 1분 윈도우 적재 (단일 분 — run_once / 수동용)."""
    _archive_minute(now.replace(second=0, microsecond=0))


def run_anomaly_hourly() -> None:
    try:
        check_all_anomalies(persist=True)   # 레지스트리 경유 (등록된 감지기 전체)
    except Exception as e:
        print(f"[scheduler] anomaly 실패: {e}")
        traceback.print_exc()


def run_forecast_daily(camera_ids: list[str] | None = None) -> None:
    """Prophet 1회 학습 + 결과 캐시. camera_ids 지정 시 그 카메라만 (None=전체).
    Sprint 8: Models 페이지의 수동 '지금 재학습'(POST /ml/forecast/run)도 이 함수를 재사용."""
    try:
        from backend.analytics.forecast.prophet_predictor import ProphetAdapter
        from backend.core.db import SessionLocal
        from backend.core.models import MLPrediction
        from backend.core.config import load_config
        import json

        adapter = ProphetAdapter()
        db = SessionLocal()
        try:
            for cam in load_config().cameras:
                if camera_ids is not None and cam.id not in camera_ids:
                    continue
                for metric in ("crosswalk_people_current", "crosswalk_vehicle_current"):
                    # hours_ahead 미지정 → ProphetAdapter 가 ml.json 의 horizon_hours 사용
                    result = adapter.fit_predict(cam.id, metric=metric)
                    if result is None:
                        continue
                    db.add(MLPrediction(
                        run_at=dt.datetime.now(),
                        camera_id=cam.id,
                        model_name=result.model_name,
                        metric=metric,
                        horizon_hours=result.horizon_hours,
                        forecast_json=json.dumps([
                            {"ds": p.timestamp, "value": p.value,
                             "lower": p.lower, "upper": p.upper}
                            for p in result.forecast
                        ]),
                    ))
            db.commit()
            print("[scheduler] forecast 1일 캐시 적재 완료")
        finally:
            db.close()
    except Exception as e:
        print(f"[scheduler] forecast 실패: {e}")
        traceback.print_exc()


def run_weather() -> None:
    """위치(location)가 지정된 site 의 현재 날씨를 weather_snapshots 에 적재 (매 10분).
    날씨 실패가 적재 루프를 막지 않도록 예외 격리."""
    try:
        from backend.analytics.weather.recorder import record_current
        n = record_current()
        if n:
            print(f"[scheduler] 날씨 {n}건 적재")
    except Exception as e:
        print(f"[scheduler] weather 실패: {e}")
        traceback.print_exc()


def run_weekly_backtest() -> None:
    """주간 자동 모델 비교 — 전 카메라×가용모델 백테스트 → model_backtests 누적(추세 추적).
    온디맨드(POST /ml/backtest/run)와 같은 run_and_store 사용. 예외 격리(적재 루프 보호)."""
    try:
        from backend.analytics.forecast.evaluator import run_and_store
        from backend.core.config import load_config
        cams = [c.id for c in load_config().cameras]
        total = 0
        for metric in ("crosswalk_people_current", "crosswalk_vehicle_current"):
            total += run_and_store(cams, metric=metric)
        print(f"[scheduler] 주간 백테스트 {total}행 적재")
    except Exception as e:
        print(f"[scheduler] 주간 백테스트 실패: {e}")
        traceback.print_exc()


def run_once(now: dt.datetime | None = None) -> None:
    if now is None:
        now = dt.datetime.now()
    print(f"[scheduler] 1회 실행 @ {now.isoformat()}")
    run_etl_minute(now)
    run_anomaly_hourly()
    # forecast 는 비용 크므로 --once 에서는 호출 안 함 (수동 호출 필요)


def main_loop() -> None:
    # forecast 재학습 주기(시간). 24 를 나누는 값만 사용(1·2·3·4·6·8·12).
    # 매일 1회(03:00)면 horizon(6h)이 09시 이후 통째로 과거가 되어 "지금" 오른쪽에
    # 예측이 안 보였음 → 주기 학습으로 항상 미래 (6 - 주기)h 가 남게 함.
    FORECAST_EVERY_HOURS = 2
    print(f"[scheduler] 시작 — 매분 ETL(catch-up) + 매시 anomaly + 매10분 날씨 + 매{FORECAST_EVERY_HOURS}시간 forecast "
          "+ 매주 일요일 04:00 백테스트")
    last_hour_anomaly = -1
    # 프로세스 로컬 가드 (재시작 시 -1 로 리셋 → 재시작 직후 1회 즉시 학습).
    # 중복 1행은 get_predictions 가 최신 run_at 만 쓰므로 무해.
    last_forecast_bucket: tuple[int, int] | int = -1
    last_week_backtest: tuple[int, int] | None = None  # (ISO year, ISO week) — 주 1회 가드
    last_weather: dt.datetime | None = None  # 마지막 날씨 적재 10분 블록
    last_minute: dt.datetime | None = None   # 마지막으로 적재한 분 정각
    while True:
        now = dt.datetime.now()
        # 다음 분 정각까지 대기
        next_at = _next_minute(now)
        sleep_sec = max(1, (next_at - now).total_seconds())
        try:
            time.sleep(sleep_sec)
        except KeyboardInterrupt:
            print("\n[scheduler] 종료")
            return

        now = dt.datetime.now()
        cur = now.replace(second=0, microsecond=0)

        # 1) 매분 ETL — 한 사이클(Prometheus 쿼리 다수)이 1분 넘게 걸려 분 경계를
        #    놓쳐도 누락 없이, 마지막 적재 분 다음부터 현재 분까지 모두 채운다(catch-up).
        #    멱등((camera_id, timestamp))이라 중복 호출은 자동 skip — 기존 드리프트로
        #    분이 통째 누락되던 문제 해결.
        if last_minute is None:
            targets = [cur]
        else:
            start = last_minute + dt.timedelta(minutes=1)
            floor = cur - dt.timedelta(minutes=10)   # 너무 밀렸으면 최근 10분만(쿼리 폭주 방지)
            if start < floor:
                start = floor
            targets = []
            m = start
            while m <= cur:
                targets.append(m)
                m += dt.timedelta(minutes=1)
        for m in targets:
            _archive_minute(m)
        last_minute = cur

        # 2) 매시 anomaly (시각이 바뀐 첫 분에)
        if now.hour != last_hour_anomaly:
            last_hour_anomaly = now.hour
            run_anomaly_hourly()

        # 3) N시간마다 forecast — 롤링 향후 6h (FORECAST_EVERY_HOURS 참고).
        #    (day, hour//N) 버킷이 바뀌면 재학습 → 일 경계도 안전.
        fc_bucket = (now.day, now.hour // FORECAST_EVERY_HOURS)
        if fc_bucket != last_forecast_bucket:
            last_forecast_bucket = fc_bucket
            run_forecast_daily()

        # 3b) 매주 일요일 04:00 백테스트 (주 1회 — ISO (year, week) 가드)
        iso = now.isocalendar()
        wk = (iso[0], iso[1])
        if now.weekday() == 6 and now.hour == 4 and wk != last_week_backtest:
            last_week_backtest = wk
            run_weekly_backtest()

        # 4) 매 10분 날씨 적재 (Open-Meteo — location 지정 site 만, 멱등)
        wblock = now.replace(minute=(now.minute // 10) * 10, second=0, microsecond=0)
        if last_weather != wblock:
            last_weather = wblock
            run_weather()


if __name__ == "__main__":
    parser = argparse.ArgumentParser("Analytics scheduler")
    parser.add_argument("--once", action="store_true",
                        help="1회 사이클만 실행 후 종료 (테스트용)")
    parser.add_argument("--forecast-now", action="store_true",
                        help="Prophet 1회 즉시 학습 + 캐시 (수동 trigger)")
    args = parser.parse_args()

    if args.forecast_now:
        run_forecast_daily()
    elif args.once:
        run_once()
    else:
        main_loop()
