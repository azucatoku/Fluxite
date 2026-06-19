import { useQuery } from "@tanstack/react-query";
import { X, LogIn, LogOut } from "lucide-react";
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid } from "recharts";
import { fetchCameraInOutSeries } from "@/api/prometheus";
import { v2 } from "@/api/v2";
import { congestionLabel } from "./congestion";
import { WeatherBadge } from "./WeatherBadge";
import { FxBadge, congestionKind, Brackets, Modal } from "@/components/layout/primitives";
import { CHART, axisTick, gridProps, tooltipStyle, FxLegend } from "@/components/analytics/chartTheme";
import type { CameraBrief, LiveCameraMetrics } from "@/types";

type Props = {
  open: boolean;
  onOpenChange: (v: boolean) => void;
  camera: CameraBrief;
  live?: LiveCameraMetrics;
};

/** 카메라 상세 — 디자인 .scrim/.dialog(다크·90vh 스크롤). 라이브 피드 + 메트릭 + OD + 30분 유입/유출. */
export function CameraDetailDialog({ open, onOpenChange, camera, live }: Props) {
  const congestion = congestionLabel(live?.congestion_level ?? 1);

  const flow = useQuery({
    queryKey: ["flow", camera.id, open],
    enabled: open,
    queryFn: () => fetchCameraInOutSeries(camera.id, 30),
    refetchInterval: 15_000,
  });

  const od = useQuery({
    queryKey: ["od-detail", camera.id, open],
    enabled: open,
    queryFn: () => v2.odMatrix({ kind: "camera", cameraId: camera.id }, 24),
    refetchInterval: 60_000,
  });

  const weatherQ = useQuery({
    queryKey: ["weather", camera.site_id],
    queryFn: () => v2.weather(camera.site_id, 2), // 대시보드와 동일 키+queryFn → TanStack dedup(캐시 덮어쓰기 방지)
    enabled: open && !!camera.site_id,
    refetchInterval: 600_000,
  });

  const flowData = (() => {
    const map = new Map<number, { t: number; in: number; out: number }>();
    for (const p of flow.data?.in ?? []) map.set(p.t, { t: p.t, in: p.v, out: 0 });
    for (const p of flow.data?.out ?? []) {
      const row = map.get(p.t);
      if (row) row.out = p.v;
      else map.set(p.t, { t: p.t, in: 0, out: p.v });
    }
    return Array.from(map.values())
      .sort((a, b) => a.t - b.t)
      .map((r) => ({
        ...r,
        label: new Date(r.t).toLocaleTimeString("ko-KR", { hour: "2-digit", minute: "2-digit" }),
      }));
  })();

  return (
    <Modal open={open} onClose={() => onOpenChange(false)}>
      <div className="dialog-head">
          <div>
            <div className="row" style={{ gap: 10 }}>
              <span style={{ fontSize: 17, fontWeight: 500 }}>{camera.name || camera.id}</span>
              <FxBadge kind={congestionKind(congestion.text)}>{congestion.text}</FxBadge>
            </div>
            <div className="metaline" style={{ marginTop: 6 }}>{camera.id} · site_id {camera.site_id}</div>
          </div>
          <button className="icon-btn" onClick={() => onOpenChange(false)} aria-label="닫기">
            <X size={16} />
          </button>
        </div>

        <div className="dialog-body">
          <div className="detail-split">
            {/* 좌: 라이브 피드 + 날씨/스트림(영상 아래 여백 채움) */}
            <div className="col" style={{ gap: 12 }}>
              <div className="viewport bracketed" style={{ position: "relative", aspectRatio: "16/9", width: "100%", overflow: "hidden" }}>
                <Brackets />
                <span className="vp-label">{camera.id} · LIVE</span>
                <img src={camera.source} alt="live" style={{ position: "absolute", inset: 0, width: "100%", height: "100%", objectFit: "cover" }} />
              </div>
              <div className="grid" style={{ gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                <div className="metric" style={{ padding: "12px 13px" }}>
                  <div className="ml" style={{ fontSize: 11.5 }}>날씨</div>
                  <div style={{ marginTop: 8 }}>
                    {weatherQ.data?.[0] ? (
                      <WeatherBadge weather={weatherQ.data[0]} />
                    ) : (
                      <span className="metaline">위치 미설정 / 데이터 없음</span>
                    )}
                  </div>
                </div>
                <div className="metric" style={{ padding: "12px 13px", minWidth: 0 }}>
                  <div className="ml" style={{ fontSize: 11.5 }}>엣지 스트림</div>
                  <div className="metaline num" style={{ marginTop: 8, wordBreak: "break-all", lineHeight: 1.5 }}>{camera.source}</div>
                </div>
              </div>
            </div>

            {/* 우: 메트릭 */}
            <div className="col" style={{ gap: 12 }}>
              <div className="grid" style={{ gridTemplateColumns: "repeat(3,1fr)", gap: 10 }}>
                {([["보행자", String(Math.round(live?.people_current ?? 0))], ["차량", String(Math.round(live?.vehicle_current ?? 0))], ["FPS", (live?.fps ?? 0).toFixed(1)]] as const).map(([l, v], i) => (
                  <div key={i} className="metric" style={{ padding: "12px 13px" }}>
                    <div className="ml" style={{ marginBottom: 6, fontSize: 11.5 }}>{l}</div>
                    <div className="mv" style={{ fontSize: 24 }}>{v}</div>
                  </div>
                ))}
              </div>

              <div className="grid" style={{ gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                <div className="metric" style={{ padding: "12px 13px" }}>
                  <div className="ml" style={{ fontSize: 11.5, color: "var(--inflow)" }}><LogIn size={14} />유입 24h</div>
                  <div className="mv" style={{ fontSize: 22 }}>{Math.round(live?.people_in_24h ?? 0).toLocaleString()}</div>
                </div>
                <div className="metric" style={{ padding: "12px 13px" }}>
                  <div className="ml" style={{ fontSize: 11.5, color: "var(--outflow)" }}><LogOut size={14} />유출 24h</div>
                  <div className="mv" style={{ fontSize: 22 }}>{Math.round(live?.people_out_24h ?? 0).toLocaleString()}</div>
                </div>
              </div>

              <div>
                <div className="metaline" style={{ marginBottom: 8 }}>차량 OD (최근 24h)</div>
                {(od.data ?? []).length === 0 ? (
                  <div className="metaline">데이터 누적 중…</div>
                ) : (
                  <div className="grid" style={{ gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                    {(od.data ?? []).map((cell, i) => (
                      <div
                        key={i}
                        className="spread num"
                        style={{ background: "var(--bg)", border: "1px solid var(--border)", borderRadius: "var(--r-sm)", padding: "8px 11px", fontSize: 13 }}
                      >
                        <span className="sec">{cell.from_label} <span className="muted">→</span> {cell.to_label}</span>
                        <span style={{ fontWeight: 600 }}>{cell.count}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>

          <div className="divider" />
          <div className="card-title" style={{ fontSize: 14, marginBottom: 14 }}>최근 30분 사람 유입/유출 (분당)</div>
          <div style={{ height: 200 }}>
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={flowData} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                <CartesianGrid {...gridProps} />
                <XAxis dataKey="label" axisLine={false} tickLine={false} tick={axisTick} minTickGap={40} />
                <YAxis axisLine={false} tickLine={false} tick={axisTick} width={34} allowDecimals={false} />
                <Tooltip {...tooltipStyle} />
                <Line type="monotone" dataKey="in" name="유입" stroke={CHART.in} strokeWidth={2} dot={false} />
                <Line type="monotone" dataKey="out" name="유출" stroke={CHART.out} strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
          <FxLegend items={[["유입", CHART.in], ["유출", CHART.out]]} />
        </div>
    </Modal>
  );
}
