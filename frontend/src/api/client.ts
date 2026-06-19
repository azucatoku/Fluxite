// FastAPI v2 = vite proxy /api → http://localhost:8000
// Prometheus = vite proxy /prom → http://localhost:9090

async function http<T>(path: string, init?: RequestInit): Promise<T> {
  // Phase 3: HttpOnly 인증 쿠키 송수신 (모든 요청). 동일출처(vite 프록시/배포) 라 안전.
  const res = await fetch(path, { ...init, credentials: "include" });
  if (res.status === 204) return undefined as T;
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`HTTP ${res.status} ${res.statusText} — ${path}\n${text}`);
  }
  return res.json() as Promise<T>;
}

function jsonBody(method: string, body: unknown): RequestInit {
  return {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
}

export const apiClient = {
  get: <T>(path: string) => http<T>(`/api/v2${path}`),
  post: <T>(path: string, body?: unknown) =>
    http<T>(`/api/v2${path}`, body === undefined ? { method: "POST" } : jsonBody("POST", body)),
  put: <T>(path: string, body: unknown) => http<T>(`/api/v2${path}`, jsonBody("PUT", body)),
  del: <T>(path: string) => http<T>(`/api/v2${path}`, { method: "DELETE" }),
};

// Prometheus instant query — returns flat number[] per camera (or undefined).
export async function promInstant(query: string): Promise<{
  metric: Record<string, string>;
  value: [number, string];
}[]> {
  const url = `/prom/api/v1/query?query=${encodeURIComponent(query)}`;
  const res = await fetch(url);
  if (!res.ok) throw new Error(`Prometheus ${res.status}: ${url}`);
  const json = await res.json();
  if (json.status !== "success") throw new Error(`Prometheus error: ${JSON.stringify(json)}`);
  return json.data.result as Array<{ metric: Record<string, string>; value: [number, string] }>;
}

// Prometheus range query — for sparkline / time series.
export async function promRange(
  query: string,
  start: number,
  end: number,
  step: string,
): Promise<{ metric: Record<string, string>; values: [number, string][] }[]> {
  const url = `/prom/api/v1/query_range?query=${encodeURIComponent(query)}&start=${start}&end=${end}&step=${step}`;
  const res = await fetch(url);
  if (!res.ok) throw new Error(`Prometheus ${res.status}: ${url}`);
  const json = await res.json();
  if (json.status !== "success") throw new Error(`Prometheus error: ${JSON.stringify(json)}`);
  return json.data.result as Array<{
    metric: Record<string, string>;
    values: [number, string][];
  }>;
}
