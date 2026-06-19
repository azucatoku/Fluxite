import { apiClient } from "./client";
import type {
  AccountProfile,
  AnalyticsScope,
  AnomalyPayload,
  AuthUser,
  DbStatus,
  ModelsInfo,
  ManagedUser,
  Role,
  UserUpdate,
  BacktestResult,
  CameraAvailability,
  CameraCreate,
  CameraDetail,
  CameraUpdate,
  ClassParams,
  ForecastRunResult,
  ModelParams,
  HourlyBucket,
  HourlyInOut,
  MLConfig,
  MLStatus,
  ModelInfo,
  ODCell,
  PredictionPayload,
  SiteCreate,
  SitePayload,
  SiteUpdate,
  SnapshotPayload,
  TestConnectionResult,
  WeatherPayload,
  WeatherSiteInfo,
  WeeklyCell,
} from "@/types";

function scopeParams(scope: AnalyticsScope): URLSearchParams {
  const p = new URLSearchParams();
  if (scope.kind === "camera") p.set("camera_id", scope.cameraId);
  else p.set("site_id", scope.siteId);
  return p;
}

export const v2 = {
  health: () => apiClient.get<{ status: string; db_engine: string }>("/health"),

  // Phase 3 인증
  authMe: () => apiClient.get<AuthUser>("/auth/me"),
  authGoogle: (credential: string) => apiClient.post<AuthUser>("/auth/google", { credential }),
  authLogout: () => apiClient.post<{ status: string }>("/auth/logout"),

  // 내 계정 (self-service)
  getAccount: () => apiClient.get<AccountProfile>("/auth/account"),
  requestRole: (role: Role | null) =>
    apiClient.post<AccountProfile>("/auth/account/request-role", { requested_role: role }),
  deleteAccount: () => apiClient.del<void>("/auth/account"),

  // 사용자 관리 (master 전용)
  listUsers: () => apiClient.get<ManagedUser[]>("/users"),
  updateUser: (id: number, body: UserUpdate) => apiClient.put<ManagedUser>(`/users/${id}`, body),
  deleteUser: (id: number) => apiClient.del<void>(`/users/${id}`),

  // DB 관리 (master 전용)
  dbStatus: () => apiClient.get<DbStatus>("/admin/db/status"),
  dbRemoveCamera: (camera_id: string, confirm: string) =>
    apiClient.post<{ rows_deleted: number; config_removed: boolean; prometheus: boolean }>(
      "/admin/db/remove-camera",
      { camera_id, confirm },
    ),
  dbDeleteOlder: (body: {
    before: string;
    scope: "all" | "site" | "camera";
    site_id?: string;
    camera_id?: string;
    confirm: string;
  }) => apiClient.post<{ rows_deleted: number }>("/admin/db/delete-older", body),
  dbResetAll: (body: { confirm: string; include_weather: boolean; include_backtests: boolean }) =>
    apiClient.post<{ truncated: string[] }>("/admin/db/reset-all", body),

  // 모델 관리 (master 전용)
  listModelFiles: () => apiClient.get<ModelsInfo>("/admin/models"),
  assignModel: (body: {
    camera_ids: string[];
    person_name?: string;
    vehicle_name?: string;
    person_imgsz?: number;
    vehicle_imgsz?: number;
  }) => apiClient.post<{ assigned: string[] }>("/admin/models/assign", body),
  deleteModelFile: (name: string) => apiClient.del<void>(`/admin/models/${name}`),
  // 업로드 — 원시 바디(octet-stream), name 은 쿼리. multipart 불필요.
  uploadModel: (file: File): Promise<{ name: string; size_mb: number }> =>
    fetch(`/api/v2/admin/models/upload?name=${encodeURIComponent(file.name)}`, {
      method: "POST",
      headers: { "Content-Type": "application/octet-stream" },
      body: file,
      credentials: "include",
    }).then(async (r) => {
      if (!r.ok) throw new Error(`upload ${r.status}: ${await r.text().catch(() => "")}`);
      return r.json();
    }),

  sites: () => apiClient.get<SitePayload[]>("/sites"),
  site: (id: string) => apiClient.get<SitePayload>(`/sites/${id}`),
  createSite: (body: SiteCreate) => apiClient.post<SitePayload>("/sites", body),
  updateSite: (id: string, body: SiteUpdate) => apiClient.put<SitePayload>(`/sites/${id}`, body),
  deleteSite: (id: string) => apiClient.del<void>(`/sites/${id}`),

  weatherSites: () => apiClient.get<WeatherSiteInfo[]>("/weather/sites"),
  weather: (siteId?: string, hours = 24) => {
    const p = new URLSearchParams();
    if (siteId) p.set("site_id", siteId);
    p.set("hours", String(hours));
    return apiClient.get<WeatherPayload[]>(`/weather?${p}`);
  },

  cameras: () => apiClient.get<CameraDetail[]>("/cameras"),
  camera: (id: string) => apiClient.get<CameraDetail>(`/cameras/${id}`),
  createCamera: (body: CameraCreate) => apiClient.post<CameraDetail>("/cameras", body),
  updateCamera: (id: string, body: CameraUpdate) =>
    apiClient.put<CameraDetail>(`/cameras/${id}`, body),
  deleteCamera: (id: string) => apiClient.del<void>(`/cameras/${id}`),
  testConnection: (id: string) =>
    apiClient.post<TestConnectionResult>(`/cameras/${id}/test-connection`),

  snapshots: (cameraId?: string, limit = 50, hours?: number) => {
    const params = new URLSearchParams();
    if (cameraId) params.set("camera_id", cameraId);
    params.set("limit", String(limit));
    if (hours != null) params.set("hours", String(hours)); // 시간창 필터 (행 수 대신)
    return apiClient.get<SnapshotPayload[]>(`/analytics/snapshots?${params}`);
  },

  dailyPattern: (scope: AnalyticsScope, days = 7) => {
    const params = scopeParams(scope);
    params.set("days", String(days));
    return apiClient.get<HourlyBucket[]>(`/analytics/daily-pattern?${params}`);
  },

  hourlyInOut: (scope: AnalyticsScope, days = 7) => {
    const params = scopeParams(scope);
    params.set("days", String(days));
    return apiClient.get<HourlyInOut[]>(`/analytics/hourly-in-out?${params}`);
  },

  weeklyPattern: (scope: AnalyticsScope, weeks = 4) => {
    const params = scopeParams(scope);
    params.set("weeks", String(weeks));
    return apiClient.get<WeeklyCell[]>(`/analytics/weekly-pattern?${params}`);
  },

  odMatrix: (scope: AnalyticsScope, hours = 24) => {
    const params = scopeParams(scope);
    params.set("hours", String(hours));
    return apiClient.get<ODCell[]>(`/analytics/od-matrix?${params}`);
  },

  anomalies: (scope: AnalyticsScope | undefined, limit = 20) => {
    const params = scope ? scopeParams(scope) : new URLSearchParams();
    params.set("limit", String(limit));
    return apiClient.get<AnomalyPayload[]>(`/ml/anomalies?${params}`);
  },

  predictions: (scope: AnalyticsScope, metric?: string, model?: string) => {
    const params = scopeParams(scope);
    if (metric) params.set("metric", metric);
    if (model) params.set("model", model);
    return apiClient.get<PredictionPayload[]>(`/ml/predictions?${params}`);
  },

  // Phase 2 — 모델 비교 (백테스트 bakeoff) + 데이터 가용성
  mlBacktest: (scope: AnalyticsScope, metric = "crosswalk_people_current") => {
    const p = scopeParams(scope);
    p.set("metric", metric);
    return apiClient.get<BacktestResult>(`/ml/backtest?${p}`);
  },
  mlBacktestRun: (scope: AnalyticsScope, metric = "crosswalk_people_current") => {
    const p = scopeParams(scope);
    p.set("metric", metric);
    return apiClient.post<{ status: string; detail: string }>(`/ml/backtest/run?${p}`);
  },
  mlDataAvailability: (scope: AnalyticsScope) =>
    apiClient.get<CameraAvailability[]>(`/ml/data-availability?${scopeParams(scope)}`),

  // 트래킹 프리뷰 — 오버라이드 파라미터로 검출 결과 그린 JPEG(blob) 반환.
  previewDetection: (
    id: string,
    body: {
      person_params?: Partial<ClassParams>;
      vehicle_params?: Partial<ClassParams>;
      model_params?: Partial<ModelParams>;
    },
  ): Promise<Blob> =>
    fetch(`/api/v2/cameras/${id}/preview`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      credentials: "include", // 인증 쿠키(admin gated)
    }).then((r) => {
      if (!r.ok) throw new Error(`preview ${r.status}`);
      return r.blob();
    }),

  // Sprint 8 — Models (모델 운영)
  mlModels: () => apiClient.get<ModelInfo[]>("/ml/models"),
  mlConfig: () => apiClient.get<MLConfig>("/ml/config"),
  updateMlConfig: (cfg: MLConfig) => apiClient.put<MLConfig>("/ml/config", cfg),
  mlStatus: () => apiClient.get<MLStatus>("/ml/status"),
  runForecast: (scope?: AnalyticsScope) => {
    const qs = scope ? `?${scopeParams(scope)}` : "";
    return apiClient.post<ForecastRunResult>(`/ml/forecast/run${qs}`);
  },
};
