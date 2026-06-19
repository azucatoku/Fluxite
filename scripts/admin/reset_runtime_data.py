"""
운영 테이블 4개 초기화 — 새 운영 사이클 시작 전에 사용.

대상:
  traffic_snapshots / vehicle_flows / anomaly_logs / ml_predictions

목적:
  이전 운영의 잔존 데이터가 새 운영의 분석에 섞이는 것을 막는다.
  - Z-score baseline (1h 윈도우) 이 옛 + 새 평균 섞이지 않게
  - Prophet 학습 시 연속되지 않은 시계열 회피
  - hour_of_day / day_of_week 평균 (daily/weekly pattern) 흐려지지 않게

*_v1 백업 테이블은 건드리지 않음 (옛 스키마 보존).

사용:
  python -m scripts.admin.reset_runtime_data           # 확인 후 진행
  python -m scripts.admin.reset_runtime_data --yes     # 확인 없이 진행
"""
from __future__ import annotations

import argparse
import sys

from sqlalchemy import text

from backend.core.db import engine

TABLES = ["traffic_snapshots", "vehicle_flows", "anomaly_logs", "ml_predictions"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--yes", "-y", action="store_true", help="확인 없이 진행")
    args = parser.parse_args()

    sys.stdout.reconfigure(encoding="utf-8")

    print("[reset_runtime_data] 현재 행 수")
    with engine.connect() as conn:
        for t in TABLES:
            n = conn.execute(text(f"SELECT COUNT(*) FROM {t}")).scalar()
            print(f"  {t:22s} : {n}행")

    if not args.yes:
        ans = input("\n위 4개 테이블 모두 TRUNCATE 합니다. 진행할까요? [y/N]: ").strip().lower()
        if ans != "y":
            print("취소.")
            return 1

    with engine.begin() as conn:
        # PostgreSQL: 한 번에 여러 테이블 TRUNCATE + identity 리셋
        conn.execute(text(f"TRUNCATE {', '.join(TABLES)} RESTART IDENTITY"))

    print("\nDONE — 운영 4개 테이블 초기화 완료. *_v1 백업 테이블은 보존됨.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
