// Open-Meteo Geocoding — 키 불필요·CORS 허용·읽기전용. 지명 → 좌표/timezone.
// 백엔드 프록시 없이 브라우저에서 직접 호출(외부 origin 의존; CSP 차단 시 프록시로 폴백).

export interface GeocodeResult {
  name: string;
  latitude: number;
  longitude: number;
  timezone: string;
  country: string;
  admin1: string; // 시/도 등
  label: string; // "신주쿠, 도쿄, 일본" 형태로 합성
}

interface RawGeocode {
  name: string;
  latitude: number;
  longitude: number;
  timezone?: string;
  country?: string;
  admin1?: string;
}

export async function geocodeSearch(name: string, count = 6): Promise<GeocodeResult[]> {
  const q = name.trim();
  if (!q) return [];
  const url =
    `https://geocoding-api.open-meteo.com/v1/search` +
    `?name=${encodeURIComponent(q)}&count=${count}&language=ko&format=json`;
  const res = await fetch(url);
  if (!res.ok) throw new Error(`geocoding ${res.status}`);
  const json = (await res.json()) as { results?: RawGeocode[] };
  return (json.results ?? []).map((r) => ({
    name: r.name,
    latitude: r.latitude,
    longitude: r.longitude,
    timezone: r.timezone ?? "Asia/Seoul",
    country: r.country ?? "",
    admin1: r.admin1 ?? "",
    label: [r.name, r.admin1, r.country].filter(Boolean).join(", "),
  }));
}
