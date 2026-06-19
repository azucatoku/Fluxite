import { AlertTriangle, Database, TrendingUp } from "lucide-react";
import type { MLStatus } from "@/types";
import { timeAgo } from "./format";
import { Metric } from "@/components/layout/primitives";

/** 운영 상태 — archiver/forecast/anomaly 마지막 활동 + 누적 건수. (Claude Design) */
export function OperationalStatusCard({ status }: { status?: MLStatus }) {
  const rows = [
    {
      icon: <Database size={16} style={{ color: "var(--inflow)" }} />,
      label: "적재 (archiver)",
      time: status?.archiver_last_ingest ?? null,
      count: status?.snapshot_count ?? 0,
      unit: "분 스냅샷",
    },
    {
      icon: <TrendingUp size={16} style={{ color: "var(--ok)" }} />,
      label: "예측 (Prophet)",
      time: status?.forecast_last_run ?? null,
      count: status?.prediction_count ?? 0,
      unit: "예측 행",
    },
    {
      icon: <AlertTriangle size={16} style={{ color: "var(--caution)" }} />,
      label: "이상감지 (z-score)",
      time: status?.anomaly_last_event ?? null,
      count: status?.anomaly_count ?? 0,
      unit: "이벤트",
    },
  ];

  return (
    <div className="card">
      <div className="card-title" style={{ marginBottom: 6 }}>운영 상태</div>
      <p className="metaline" style={{ marginBottom: 16, lineHeight: 1.7 }}>
        분석 파이프라인이 살아있는지 — 적재·예측·이상감지가 마지막으로 동작한 시각과 누적량. (가동 시간이 쌓이면 채워집니다.)
      </p>
      <div className="grid g3">
        {rows.map((r) => (
          <Metric
            key={r.label}
            icon={r.icon}
            label={r.label}
            value={<span style={{ fontSize: 22 }}>{timeAgo(r.time)}</span>}
            sub={`${r.count.toLocaleString()} ${r.unit}`}
          />
        ))}
      </div>
      <p className="metaline" style={{ marginTop: 14 }}>
        <code>archiver</code> 매분, <code>anomaly</code> 매시, <code>forecast</code> 매일 03시(또는 수동) 실행. 30초마다 갱신.
      </p>
    </div>
  );
}
