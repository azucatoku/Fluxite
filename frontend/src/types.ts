// FastAPI v2 응답 타입 — backend/api/routers/* 와 1:1 대응.

// Phase 3 인증 / 3.5 RBAC
export type Role = "master" | "admin" | "viewer";

export interface AuthUser {
  id: number;
  email: string;
  name?: string | null;
  picture?: string | null;
  role: Role;
}

// 사용자 관리(master 전용)
export interface ManagedUser {
  id: number;
  email: string;
  name?: string | null;
  picture?: string | null;
  role: Role;
  email_alerts: boolean;
  requested_role?: Role | null;
  assigned_site_ids: string[];
  last_login_at?: string | null;
  created_at?: string | null;
}

export interface UserUpdate {
  role?: Role;
  site_ids?: string[];
  email_alerts?: boolean;
}

// 내 계정 (self-service)
export interface AccountProfile {
  id: number;
  email: string;
  name?: string | null;
  picture?: string | null;
  role: Role;
  email_alerts: boolean;
  requested_role?: Role | null;
  assigned_site_ids: string[];
  created_at?: string | null;
  last_login_at?: string | null;
}

// DB 관리 (master 전용)
export interface CameraDbStat {
  camera_id: string;
  name: string;
  snapshots: number;
  flows: number;
  anomalies: number;
  predictions: number;
  latest_ts?: string | null;
}
export interface SiteDbStat {
  site_id: string;
  site_name: string;
  cameras: CameraDbStat[];
}
export interface OrphanStat {
  camera_id: string;
  snapshots: number;
  flows: number;
  anomalies: number;
  predictions: number;
}
export interface DbStatus {
  sites: SiteDbStat[];
  orphans: OrphanStat[];
  weather_count: number;
  backtests_count: number;
  prometheus_ok: boolean;
}

// 모델 관리 (master 전용)
export interface ModelFile {
  name: string;
  size_mb: number;
  modified: string;
}
export interface CameraModelUse {
  camera_id: string;
  name: string;
  site_id: string;
  person_name: string;
  vehicle_name: string;
  person_imgsz: number;
  vehicle_imgsz: number;
}
export interface ModelsInfo {
  files: ModelFile[];
  cameras: CameraModelUse[];
}

export interface CameraBrief {
  id: string;
  name: string;
  site_id: string;
  site_name: string;
  source: string;
  stream_origin: string;
}

export interface SiteLocationPayload {
  latitude: number;
  longitude: number;
  label: string;
  timezone: string;
}

export interface SitePayload {
  site_id: string;
  site_name: string;
  location?: SiteLocationPayload | null;
  cameras: CameraBrief[];
  camera_count: number;
}

// v4 Phase 1 — Site CRUD payloads (site_id 는 생성 전용·불변).
export interface SiteCreate {
  site_id: string;
  site_name?: string;
  location?: SiteLocationPayload | null;
}

export interface SiteUpdate {
  site_name?: string;
  location?: SiteLocationPayload | null;
}

// 날씨 (weather_snapshots) — site 위치별 적재.
export interface WeatherPayload {
  timestamp: string;
  site_id: string;
  temperature?: number | null;
  precipitation?: number | null;
  rain?: number | null;
  snowfall?: number | null;
  weather_code?: number | null;
  humidity?: number | null;
  wind_speed?: number | null;
  cloud_cover?: number | null;
}

export interface WeatherSiteInfo {
  site_id: string;
  site_name: string;
  latitude: number;
  longitude: number;
  label: string;
}

export interface LinePayload {
  label: string;
  points: number[][];
}

export interface ClassParams {
  conf: number;
  iou: number;
  min_box: number;
  aspect_min: number;
  aspect_max: number;
}

export interface ModelParams {
  person_name: string;
  person_imgsz: number;
  vehicle_name: string;
  vehicle_imgsz: number;
}

export type PersonCountMode = "triple" | "tripwire" | "directional";

export interface CameraDetail extends CameraBrief {
  person_lines: LinePayload[];
  vehicle_lines: LinePayload[];
  person_params: ClassParams;
  vehicle_params: ClassParams;
  model_params: ModelParams;
  person_count_mode: PersonCountMode;
}

export interface SnapshotPayload {
  timestamp: string;
  camera_id: string;
  people_avg: number;
  people_max: number;
  vehicles_avg: number;
  vehicles_max: number;
  people_in_delta: number;
  people_out_delta: number;
  vehicle_pass_delta: number;
  congestion_avg: number;
  fps_avg: number;
}

export interface HourlyBucket {
  hour_of_day: number;
  people_avg: number;
  vehicles_avg: number;
  samples: number;
}

export interface HourlyInOut {
  hour_of_day: number;
  people_in_sum: number;
  people_out_sum: number;
  samples: number;
}

export interface WeeklyCell {
  day_of_week: number; // 0=Mon ~ 6=Sun (DB 적재 그대로)
  hour_of_day: number;
  people_avg: number;
  vehicles_avg: number;
  samples: number;
}

export interface ODCell {
  from_label: string;
  to_label: string;
  count: number;
}

// Sprint 7 — analytics/ml endpoint 스코프. 카메라 단위 또는 부지 통합 (XOR).
export type AnalyticsScope =
  | { kind: "camera"; cameraId: string }
  | { kind: "site"; siteId: string };

export interface AnomalyPayload {
  timestamp: string;
  camera_id: string;
  anomaly_type: string;
  metric: string;
  score: number;
  current_value: number;
  baseline_mean: number;
  baseline_stddev: number;
  description: string;
}

export interface PredictionPoint {
  ds: string;
  value: number;
  lower?: number | null;
  upper?: number | null;
}

export interface PredictionPayload {
  run_at: string;
  camera_id: string;
  model_name: string;
  metric: string;
  horizon_hours: number;
  forecast: PredictionPoint[];
  mape?: number | null;
  rmse?: number | null;
}

// 실시간 — Prometheus instant query 결과.
// *_24h 는 increase() 윈도우 = 최근 24시간 누적 증가량.
export interface LiveCameraMetrics {
  people_current: number;
  vehicle_current: number;
  congestion_level: number; // 1~4
  fps: number;
  people_in_24h: number;    // 최근 24h 유입 (안쪽으로, 먼→가까운 횡단)
  people_out_24h: number;   // 최근 24h 유출 (바깥쪽으로, 가까운→먼 횡단)
}

// Sprint 6 — CRUD payloads.
export interface CameraCreate {
  id: string;
  site_id: string;
  site_name?: string;
  name?: string;
  source: string;
  stream_origin?: string;
}

export interface CameraUpdate {
  site_id?: string;
  site_name?: string;
  name?: string;
  source?: string;
  stream_origin?: string;
  person_lines?: LinePayload[];
  vehicle_lines?: LinePayload[];
  person_params?: Partial<ClassParams>;
  vehicle_params?: Partial<ClassParams>;
  model_params?: Partial<ModelParams>;
  person_count_mode?: PersonCountMode;
}

export interface TestConnectionResult {
  ok: boolean;
  url: string;
  status_code?: number | null;
  elapsed_ms?: number | null;
  info?: Record<string, unknown> | null;
  error?: string | null;
}

// Sprint 8 — Models 페이지 (모델 운영). backend/core/ml_config.py 와 1:1.
export interface ForecastModelConfig {
  model: string;
  horizon_hours: number;
  training_window_days: number;
  min_points: number;
  changepoint_prior_scale: number;
  daily_seasonality: boolean;
  weekly_seasonality: boolean;
}

export interface AnomalyModelConfig {
  model: string;
  z_threshold: number;
  window_hours: number;
}

export interface MLConfig {
  forecast: ForecastModelConfig;
  anomaly: AnomalyModelConfig;
}

export interface ModelInfo {
  kind: "forecast" | "anomaly";
  name: string;
  label: string;
  status: string;
  description: string;
  config: Record<string, unknown>;
}

export interface MLStatus {
  archiver_last_ingest: string | null;
  forecast_last_run: string | null;
  anomaly_last_event: string | null;
  snapshot_count: number;
  prediction_count: number;
  anomaly_count: number;
}

export interface ForecastRunResult {
  status: string;
  detail: string;
}

// Phase 2 — 모델 비교 (백테스트 bakeoff)
export interface BacktestScore {
  model_name: string;
  label: string;
  mape: number | null; // % (낮을수록 정확)
  rmse: number | null;
  train_points: number;
  test_points: number;
  fit_seconds: number | null;
}

export interface BacktestResult {
  run_at: string | null; // null = 아직 백테스트 없음
  metric: string;
  horizon_hours: number | null;
  cameras: number;
  scores: BacktestScore[];
  recommended: string | null; // model_name
}

export interface CameraAvailability {
  camera_id: string;
  name: string;
  points: number;
  min_points: number;
  available: boolean;
}
