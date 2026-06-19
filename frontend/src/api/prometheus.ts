import { promInstant, promRange } from "./client";
import type { LiveCameraMetrics } from "@/types";

// 카메라별 라이브 메트릭 — 현재값 4종 + 24h 누적 증가량 2종.
// MetricsExporter (backend/metrics/exporter.py) 가 노출하는 시리즈와 1:1.
export async function fetchLiveMetricsByCamera(): Promise<Record<string, LiveCameraMetrics>> {
  // Gauge / Counter 인스턴트값 — 그대로 set
  const instantQueries = {
    people_current: "crosswalk_people_current",
    vehicle_current: "crosswalk_vehicle_current",
    congestion_level: "crosswalk_congestion_level",
    fps: "crosswalk_fps",
  };
  // Counter 의 24h 증가량 — sum by (camera_id) 로 라벨 정리
  const rangeQueries = {
    people_in_24h: "sum by (camera_id) (increase(crosswalk_people_in_total[24h]))",
    people_out_24h: "sum by (camera_id) (increase(crosswalk_people_out_total[24h]))",
  };

  const empty = (): LiveCameraMetrics => ({
    people_current: 0,
    vehicle_current: 0,
    congestion_level: 1,
    fps: 0,
    people_in_24h: 0,
    people_out_24h: 0,
  });

  const out: Record<string, LiveCameraMetrics> = {};
  const assign = async (key: string, q: string) => {
    // 쿼리별로 실패를 격리한다 — 무거운 24h increase 쿼리 하나가 죽어도
    // Promise.all 전체가 reject 돼 라이브 4종이 0 으로 가려지지 않게.
    try {
      const results = await promInstant(q);
      for (const r of results) {
        const camId = r.metric.camera_id;
        if (!camId) continue;
        if (!out[camId]) out[camId] = empty();
        const v = Number(r.value[1]);
        (out[camId] as unknown as Record<string, number>)[key] = Number.isFinite(v) ? v : 0;
      }
    } catch {
      /* 해당 메트릭은 기본값(0) 유지, 나머지는 정상 표시 */
    }
  };

  await Promise.all([
    ...Object.entries(instantQueries).map(([k, q]) => assign(k, q)),
    ...Object.entries(rangeQueries).map(([k, q]) => assign(k, q)),
  ]);

  return out;
}

// 카메라 1대의 최근 N분 시계열 (5초 step 권장) — 드릴다운에 사용.
export async function fetchCameraSeries(
  cameraId: string,
  minutes = 30,
): Promise<{
  people: { t: number; v: number }[];
  vehicle: { t: number; v: number }[];
}> {
  const end = Math.floor(Date.now() / 1000);
  const start = end - minutes * 60;
  const step = "15s";

  const filter = `{camera_id="${cameraId}"}`;

  const [peopleSeries, vehSeries] = await Promise.all([
    promRange(`crosswalk_people_current${filter}`, start, end, step),
    promRange(`crosswalk_vehicle_current${filter}`, start, end, step),
  ]);

  const toPoints = (series: { values: [number, string][] }[]) =>
    series[0]?.values.map(([t, v]) => {
      // Prometheus 가 stale/결측 샘플을 "NaN" 문자열로 직렬화 → 0 으로 정규화
      // (fetchLiveMetricsByCamera 의 가드와 일관).
      const n = Number(v);
      return { t: t * 1000, v: Number.isFinite(n) ? n : 0 };
    }) ?? [];

  return {
    people: toPoints(peopleSeries),
    vehicle: toPoints(vehSeries),
  };
}

// 카메라 1대의 최근 N분 사람 유입/유출 시계열 (분당 증가량) — 드릴다운 하단 그래프.
// crosswalk_people_in_total / out_total 카운터의 1분 increase 를 step 마다 평가.
export async function fetchCameraInOutSeries(
  cameraId: string,
  minutes = 30,
): Promise<{ in: { t: number; v: number }[]; out: { t: number; v: number }[] }> {
  const end = Math.floor(Date.now() / 1000);
  const start = end - minutes * 60;
  const step = "60s";
  const filter = `{camera_id="${cameraId}"}`;

  const [inSeries, outSeries] = await Promise.all([
    promRange(`increase(crosswalk_people_in_total${filter}[1m])`, start, end, step),
    promRange(`increase(crosswalk_people_out_total${filter}[1m])`, start, end, step),
  ]);

  const toPoints = (series: { values: [number, string][] }[]) =>
    series[0]?.values.map(([t, v]) => {
      const n = Number(v);
      return { t: t * 1000, v: Number.isFinite(n) && n > 0 ? n : 0 };
    }) ?? [];

  return { in: toPoints(inSeries), out: toPoints(outSeries) };
}
