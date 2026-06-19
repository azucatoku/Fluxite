"""
RDB 스키마 (Sprint 4 재설계).

설계 원칙: RDB 는 enriched row 적재 (단순 down-sample 이 아님).
  - TSDB(Prometheus) = 15초 raw, 90d retention, 실시간 슬라이싱
  - RDB(PostgreSQL) = 1분 단위 + 풍부한 컬럼 + JOIN + ML features + 이벤트

테이블:
  traffic_snapshots — 1분 1행, 시계열 통계 + 시간 context features
  vehicle_flows     — 1분 1행 (camera, from→to 페어마다 별행) OD 매트리스
  anomaly_logs      — 이벤트 단위 (Z-score 등)
  ml_predictions    — 예측 결과 캐시 (Prophet 등)
"""

from datetime import datetime
from sqlalchemy import (Column, Integer, BigInteger, String, Float, DateTime,
                        UniqueConstraint, Index, Text)

from backend.core.db import Base


class TrafficSnapshot(Base):
    """
    1분 단위 enriched 스냅샷. archiver 가 Prometheus 의 15초 raw 를
    1분 윈도우로 down-sample 하면서 통계량과 시간 context 컬럼을 함께 적재.
    """
    __tablename__ = "traffic_snapshots"
    __table_args__ = (
        UniqueConstraint("camera_id", "timestamp", name="uq_snapshot_cam_ts"),
        Index("ix_snapshot_cam_ts", "camera_id", "timestamp"),
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, nullable=False, index=True)
    camera_id = Column(String(64), nullable=False, index=True)

    # 시계열 통계 (1분 윈도우)
    people_avg = Column(Float, nullable=False, default=0)
    people_max = Column(Integer, nullable=False, default=0)
    people_min = Column(Integer, nullable=False, default=0)
    vehicles_avg = Column(Float, nullable=False, default=0)
    vehicles_max = Column(Integer, nullable=False, default=0)
    vehicles_min = Column(Integer, nullable=False, default=0)

    # 1분 내 누적 (Counter increase)
    people_in_delta = Column(Integer, nullable=False, default=0)
    people_out_delta = Column(Integer, nullable=False, default=0)
    vehicle_pass_delta = Column(Integer, nullable=False, default=0)

    # 혼잡도 (1분 평균)
    congestion_avg = Column(Float, nullable=False, default=1.0)

    # 시간 context (ML features — 학습 시 별도 변환 없이 사용 가능)
    day_of_week = Column(Integer, nullable=False)        # 0=Mon ... 6=Sun
    hour_of_day = Column(Integer, nullable=False)        # 0~23
    is_rush_hour = Column(Integer, nullable=False, default=0)  # 0/1 (07-09, 17-19)
    is_weekend = Column(Integer, nullable=False, default=0)    # 0/1

    # 처리 fps (시스템 헬스 지표)
    fps_avg = Column(Float, nullable=False, default=0)


class VehicleFlow(Base):
    """
    1분 단위 차량 OD (Origin → Destination) 카운트.
    Prometheus 의 crosswalk_vehicle_flow_total{from, to} Counter 를 1분
    increase 로 down-sample 해서 적재.

    (camera_id, timestamp, from_label, to_label) 가 PK.
    한 분에 OD 가 0 인 페어는 행을 만들지 않음 (희소).
    """
    __tablename__ = "vehicle_flows"
    __table_args__ = (
        UniqueConstraint("camera_id", "timestamp", "from_label", "to_label",
                         name="uq_flow_cam_ts_pair"),
        Index("ix_flow_cam_ts", "camera_id", "timestamp"),
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, nullable=False, index=True)
    camera_id = Column(String(64), nullable=False, index=True)
    from_label = Column(String(32), nullable=False)
    to_label = Column(String(32), nullable=False)
    count = Column(Integer, nullable=False, default=0)


class AnomalyLog(Base):
    """
    이벤트 단위 이상 감지 로그. Z-score / Autoencoder 등이 감지할 때마다 1행.
    """
    __tablename__ = "anomaly_logs"
    __table_args__ = (
        Index("ix_anomaly_cam_ts", "camera_id", "timestamp"),
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, nullable=False, default=datetime.now, index=True)  # KST-naive (모든 writer 와 통일)
    camera_id = Column(String(64), nullable=False, index=True)

    anomaly_type = Column(String(32), nullable=False)  # 'zscore', 'autoencoder', ...
    metric = Column(String(64), nullable=False)         # 'crosswalk_people_current' 등
    score = Column(Float, nullable=False)               # z 값 또는 reconstruction error
    current_value = Column(Float, nullable=False)
    baseline_mean = Column(Float, nullable=False)
    baseline_stddev = Column(Float, nullable=False)
    description = Column(Text, nullable=False)


class MLPrediction(Base):
    """
    예측 결과 캐시. 매분 재계산하면 비용 크므로 model 1회 학습 + 결과 직렬화.

    forecast_json:
      [
        {"ds": "2026-05-27T18:00:00", "value": 35.2, "lower": 30.1, "upper": 41.3},
        ...
      ]
    """
    __tablename__ = "ml_predictions"
    __table_args__ = (
        Index("ix_pred_cam_run", "camera_id", "run_at"),
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    run_at = Column(DateTime, nullable=False, default=datetime.now, index=True)  # KST-naive (모든 writer 와 통일)
    camera_id = Column(String(64), nullable=False, index=True)
    model_name = Column(String(32), nullable=False)     # 'prophet', 'sarima', 'baseline'
    metric = Column(String(64), nullable=False)         # 'crosswalk_people_current' 등
    horizon_hours = Column(Integer, nullable=False)     # 향후 N시간
    forecast_json = Column(Text, nullable=False)        # JSON 배열 (위 형식)
    mape = Column(Float, nullable=True)                 # 평가 지표 (back-test 시)
    rmse = Column(Float, nullable=True)


class WeatherSnapshot(Base):
    """
    site(위치) 단위 날씨 스냅샷. Open-Meteo 에서 ~10분 간격(라이브) 또는 과거 소급 적재.
    traffic_snapshots 와 (site_id, timestamp) 근접 JOIN 으로 날씨를 이상감지/예측
    feature 로 사용 (요일·시간뿐 아니라 비/기온이 교통량에 큰 영향).

    timestamp 는 KST-naive — 교차로 현지(JST=UTC+9)와 KST 가 동일 오프셋이라 다른
    writer 들과 같은 좌표계로 정렬된다.
    """
    __tablename__ = "weather_snapshots"
    __table_args__ = (
        UniqueConstraint("site_id", "timestamp", name="uq_weather_site_ts"),
        Index("ix_weather_site_ts", "site_id", "timestamp"),
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, nullable=False, index=True)
    site_id = Column(String(64), nullable=False, index=True)

    temperature = Column(Float, nullable=True)     # °C (temperature_2m)
    precipitation = Column(Float, nullable=True)   # mm (총 강수 = 비+눈 수상당량)
    rain = Column(Float, nullable=True)            # mm (비만)
    snowfall = Column(Float, nullable=True)        # cm (눈만)
    weather_code = Column(Integer, nullable=True)  # WMO code (0=맑음, 61=비, 71=눈, 95=뇌우 ...)
    humidity = Column(Float, nullable=True)        # % (relative_humidity_2m)
    wind_speed = Column(Float, nullable=True)      # km/h (wind_speed_10m)
    cloud_cover = Column(Float, nullable=True)     # % (cloud_cover)
    source = Column(String(32), nullable=False, default="open-meteo")


class ModelBacktest(Base):
    """
    예측 모델 비교(bakeoff) 백테스트 결과 1행 = 한 (run, 카메라, metric, 모델) 의 점수.

    동일 train/test split 으로 여러 ForecastAdapter 를 평가한 결과(MAPE/RMSE)를 적재.
    온디맨드("지금 비교") + 주간 자동(scheduler) 둘 다 같은 테이블에 쌓아 추세 추적.
    같은 run_at 을 공유하는 행들이 한 번의 비교(여러 모델). UI 는 (camera/site, metric)
    의 가장 최근 run_at 그룹을 모델별로 보여준다. KST-naive timestamp (다른 writer 와 통일).
    """
    __tablename__ = "model_backtests"
    __table_args__ = (
        Index("ix_backtest_cam_metric_run", "camera_id", "metric", "run_at"),
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    run_at = Column(DateTime, nullable=False, default=datetime.now, index=True)
    site_id = Column(String(64), nullable=False, index=True)
    camera_id = Column(String(64), nullable=False, index=True)
    metric = Column(String(64), nullable=False)        # 'crosswalk_people_current' 등
    model_name = Column(String(32), nullable=False)    # 'prophet'/'sarima'/'seasonal_naive'/'moving_average'
    horizon_hours = Column(Integer, nullable=False)
    mape = Column(Float, nullable=True)                # 평균 절대 백분율 오차 (%) — 낮을수록 정확
    rmse = Column(Float, nullable=True)                # 평균 제곱근 오차 — 낮을수록 정확
    train_points = Column(Integer, nullable=False)
    test_points = Column(Integer, nullable=False)
    fit_seconds = Column(Float, nullable=True)
