"""Throwaway: 적재된 데이터 빠른 확인."""
from backend.core.db import engine
from sqlalchemy import text

with engine.connect() as conn:
    print("=== row counts ===")
    rows = conn.execute(text(
        "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename"
    )).fetchall()
    for (t,) in rows:
        n = conn.execute(text(f"SELECT COUNT(*) FROM {t}")).scalar()
        print(f"  {t}: {n} rows")

    print("\n=== traffic_snapshots latest ===")
    cols = ["timestamp", "camera_id", "people_avg", "people_max", "vehicles_avg",
            "vehicle_pass_delta", "day_of_week", "hour_of_day", "is_rush_hour", "fps_avg"]
    rows = conn.execute(text(
        f"SELECT {', '.join(cols)} FROM traffic_snapshots ORDER BY timestamp DESC LIMIT 5"
    )).fetchall()
    for r in rows:
        print("  " + " | ".join(f"{c}={v}" for c, v in zip(cols, r)))

    print("\n=== vehicle_flows latest ===")
    rows = conn.execute(text(
        "SELECT timestamp, camera_id, from_label, to_label, count "
        "FROM vehicle_flows ORDER BY timestamp DESC LIMIT 5"
    )).fetchall()
    for r in rows:
        print(f"  {r}")
    if not rows:
        print("  (empty)")
