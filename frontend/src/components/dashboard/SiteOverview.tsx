import { useQuery } from "@tanstack/react-query";
import { Users, Car, Network, LogIn, LogOut } from "lucide-react";
import { v2 } from "@/api/v2";
import { WeatherBadge } from "./WeatherBadge";
import { Metric } from "@/components/layout/primitives";
import type { SitePayload, LiveCameraMetrics, WeatherPayload } from "@/types";

type Props = {
  site: SitePayload;
  liveByCamera: Record<string, LiveCameraMetrics>;
  weather?: WeatherPayload | null;
};

/** 부지 종합 KPI 밴드 — 현재 보행자(+유입/유출 24h) · 현재 차량 · 차량 OD 상위 3. */
export function SiteOverview({ site, liveByCamera, weather }: Props) {
  const odQueries = useQuery({
    queryKey: ["od", site.site_id],
    queryFn: () => v2.odMatrix({ kind: "site", siteId: site.site_id }, 24),
    refetchInterval: 60_000,
  });

  const sumOf = (key: keyof LiveCameraMetrics) =>
    site.cameras.reduce((sum, c) => sum + (liveByCamera[c.id]?.[key] ?? 0), 0);
  const totalPeople = sumOf("people_current");
  const totalVehicles = sumOf("vehicle_current");
  const totalIn24h = sumOf("people_in_24h");
  const totalOut24h = sumOf("people_out_24h");
  const topOD = (odQueries.data ?? []).slice().sort((a, b) => b.count - a.count).slice(0, 3);

  return (
    <div className="card overview">
      <div className="card-head" style={{ marginBottom: 12 }}>
        <div className="card-title" style={{ fontSize: 16 }}>{site.site_name}</div>
        <div className="row">
          {weather && <WeatherBadge weather={weather} />}
          <span className="metaline">
            site_id <code style={{ color: "var(--text-secondary)" }}>{site.site_id}</code> · 카메라 {site.cameras.length}대
          </span>
        </div>
      </div>

      <div className="g3-band">
        <Metric
          icon={<Users size={16} />}
          label="현재 보행자 (합계)"
          value={totalPeople}
          sub={
            <>
              <span className="up" style={{ display: "flex", alignItems: "center", gap: 3 }}>
                <LogIn size={12} />유입 {Math.round(totalIn24h).toLocaleString()}
              </span>
              <span className="down" style={{ display: "flex", alignItems: "center", gap: 3 }}>
                <LogOut size={12} />유출 {Math.round(totalOut24h).toLocaleString()}
              </span>
              <span>· 24h</span>
            </>
          }
        />
        <Metric icon={<Car size={16} />} label="현재 차량 (합계)" value={totalVehicles} />
        <div className="metric">
          <div className="ml"><Network size={16} />차량 OD (최근 24h, 상위 3)</div>
          <div className="col" style={{ gap: 7, marginTop: 4 }}>
            {topOD.length === 0 ? (
              <div className="metaline">데이터 누적 중…</div>
            ) : (
              topOD.map((od, i) => (
                <div key={i} className="spread num" style={{ fontSize: 14 }}>
                  <span className="sec">
                    {od.from_label} <span className="muted">→</span> {od.to_label}
                  </span>
                  <span style={{ fontWeight: 600 }}>{od.count}</span>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
