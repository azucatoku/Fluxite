import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { v2 } from "@/api/v2";
import { CHART, axisTick, gridProps, tooltipStyle } from "./chartTheme";
import { fmtTime } from "@/components/models/format";
import type { AnalyticsScope, SnapshotPayload } from "@/types";
import { EmptyState } from "./EmptyState";

type Props = { scope: AnalyticsScope };

const METRICS = [
  { key: "people_avg", label: "보행자", forecastMetric: "crosswalk_people_current" },
  { key: "vehicles_avg", label: "차량", forecastMetric: "crosswalk_vehicle_current" },
] as const;

type MetricKey = (typeof METRICS)[number]["key"];

/** Prophet 예측 — 과거 24h actual(회색 실선) + 향후 6h forecast(점선) + 신뢰구간 밴드. (Claude Design) */
export function ForecastCard({ scope }: Props) {
  const [metricKey, setMetricKey] = useState<MetricKey>("people_avg");
  const metricCfg = METRICS.find((m) => m.key === metricKey)!;

  const sitesQ = useQuery({ queryKey: ["sites"], queryFn: v2.sites });

  const actualQ = useQuery({
    queryKey: ["forecast-actual", scope, sitesQ.data?.length ?? 0],
    enabled: scope.kind === "camera" || !!sitesQ.data,
    queryFn: async () => {
      if (scope.kind === "camera") return v2.snapshots(scope.cameraId, 2000, 24);
      const site = sitesQ.data?.find((s) => s.site_id === scope.siteId);
      if (!site) return [];
      const all = await Promise.all(site.cameras.map((c) => v2.snapshots(c.id, 2000, 24)));
      return mergeSnapshotsByTimestamp(all);
    },
    refetchInterval: 60_000,
  });

  const forecastQ = useQuery({
    queryKey: ["forecast-prophet", scope, metricCfg.forecastMetric],
    queryFn: () => v2.predictions(scope, metricCfg.forecastMetric, "prophet"),
    refetchInterval: 5 * 60_000,
  });

  const { merged, nowTs, hasForecast, mape } = useMemo(() => {
    const cutoff = Date.now() - 24 * 3600 * 1000;
    const actual = (actualQ.data ?? [])
      .filter((r) => new Date(r.timestamp).getTime() >= cutoff)
      .sort((a, b) => new Date(a.timestamp).getTime() - new Date(b.timestamp).getTime());

    const lastActualTs = actual.length > 0 ? new Date(actual[actual.length - 1].timestamp).getTime() : Date.now();

    const f = forecastQ.data?.[0];
    const fpoints = f?.forecast ?? [];

    type Row = { ts: number; actual?: number; forecast?: number; band?: [number, number] };
    const byTs: Record<number, Row> = {};

    for (const r of actual) {
      const ts = new Date(r.timestamp).getTime();
      byTs[ts] = { ...byTs[ts], ts, actual: r[metricKey] as number };
    }
    for (const p of fpoints) {
      const ts = new Date(p.ds).getTime();
      const row = (byTs[ts] = { ...byTs[ts], ts, forecast: p.value });
      if (p.lower != null && p.upper != null) row.band = [p.lower, p.upper];
    }

    const merged = Object.values(byTs)
      .sort((a, b) => a.ts - b.ts)
      .map((r) => ({ ts: r.ts, actual: r.actual, forecast: r.forecast, band: r.band ?? null }));

    return { merged, nowTs: lastActualTs, hasForecast: fpoints.length > 0, mape: f?.mape };
  }, [actualQ.data, forecastQ.data, metricKey]);

  const forecastColor = metricKey === "people_avg" ? CHART.ped : CHART.veh;
  const empty = !forecastQ.isLoading && !hasForecast;

  return (
    <div className="card" style={{ display: "flex", flexDirection: "column" }}>
      <div className="card-head">
        <div className="card-title">예측 곡선 — Prophet (향후 6h)</div>
        <div className="row" style={{ gap: 10 }}>
          {mape != null && <span className="metaline">MAPE {mape.toFixed(1)}%</span>}
          <div className="seg">
            {METRICS.map((m) => (
              <button key={m.key} className={metricKey === m.key ? "on" : ""} onClick={() => setMetricKey(m.key)}>{m.label}</button>
            ))}
          </div>
        </div>
      </div>

      {empty ? (
        <div style={{ height: 260, display: "grid", placeItems: "center" }}>
          <EmptyState
            title="Prophet 학습 데이터 누적 중"
            hint="과거 24h 실측 + 향후 6h 예측. 최소 50 포인트가 모이면 표시 — scheduler 가 매일 03시 학습 + 매분 ETL."
          />
        </div>
      ) : (
        <>
          <div style={{ height: 260 }}>
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={merged} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                <CartesianGrid {...gridProps} />
                <XAxis
                  dataKey="ts"
                  type="number"
                  domain={["dataMin", "dataMax"]}
                  scale="time"
                  axisLine={false}
                  tickLine={false}
                  tick={axisTick}
                  minTickGap={48}
                  tickFormatter={(t) => `${new Date(t).getHours()}시`}
                />
                <YAxis axisLine={false} tickLine={false} tick={axisTick} width={34} />
                <Tooltip
                  {...tooltipStyle}
                  labelFormatter={(t) => fmtTime(t as number)}
                  formatter={(v: number | number[], name: string) => {
                    if (v == null) return ["-", name];
                    if (Array.isArray(v)) return [`${v[0].toFixed(1)} ~ ${v[1].toFixed(1)}`, name];
                    return [v.toFixed(1), name];
                  }}
                />
                <Area type="monotone" dataKey="band" name="신뢰구간" stroke="none" fill={forecastColor} fillOpacity={0.2} isAnimationActive={false} connectNulls={false} />
                <Line type="monotone" dataKey="actual" name="과거 actual" stroke={CHART.actual} strokeWidth={1.6} dot={false} connectNulls={false} isAnimationActive={false} />
                <Line type="monotone" dataKey="forecast" name="forecast" stroke={forecastColor} strokeWidth={2} strokeDasharray="5 3" dot={false} connectNulls={false} isAnimationActive={false} />
                <ReferenceLine x={nowTs} stroke={CHART.gridStrong} strokeDasharray="3 3" label={{ value: "지금", fontSize: 10, fill: CHART.axis, position: "top" }} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
          <div className="row" style={{ justifyContent: "center", gap: 18, marginTop: 8, flexWrap: "wrap" }}>
            <span className="metaline" style={{ color: CHART.actual }}>— 과거 actual</span>
            <span className="metaline" style={{ color: forecastColor }}>┄ forecast</span>
            <span className="metaline">▨ 신뢰구간</span>
          </div>
        </>
      )}
    </div>
  );
}

// site mode actual — 카메라별 snapshots 를 timestamp 별로 합산(평균/합/최대 의미별).
function mergeSnapshotsByTimestamp(perCamera: SnapshotPayload[][]): SnapshotPayload[] {
  type Agg = SnapshotPayload & { _n: number };
  const byTs: Record<string, Agg> = {};
  for (const arr of perCamera) {
    for (const r of arr) {
      const key = r.timestamp;
      const prev = byTs[key];
      if (!prev) {
        byTs[key] = { ...r, camera_id: "site:aggregated", _n: 1 };
      } else {
        prev._n += 1;
        prev.people_avg += r.people_avg;
        prev.people_max = Math.max(prev.people_max, r.people_max);
        prev.vehicles_avg += r.vehicles_avg;
        prev.vehicles_max = Math.max(prev.vehicles_max, r.vehicles_max);
        prev.people_in_delta += r.people_in_delta;
        prev.people_out_delta += r.people_out_delta;
        prev.vehicle_pass_delta += r.vehicle_pass_delta;
        prev.congestion_avg += r.congestion_avg;
        prev.fps_avg += r.fps_avg;
      }
    }
  }
  return Object.values(byTs).map((r) => ({
    timestamp: r.timestamp,
    camera_id: r.camera_id,
    people_avg: r.people_avg,
    people_max: r.people_max,
    vehicles_avg: r.vehicles_avg,
    vehicles_max: r.vehicles_max,
    people_in_delta: r.people_in_delta,
    people_out_delta: r.people_out_delta,
    vehicle_pass_delta: r.vehicle_pass_delta,
    congestion_avg: r._n > 0 ? r.congestion_avg / r._n : 0,
    fps_avg: r._n > 0 ? r.fps_avg / r._n : 0,
  }));
}
