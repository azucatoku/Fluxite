import { useQuery } from "@tanstack/react-query";
import { AlertTriangle } from "lucide-react";
import { v2 } from "@/api/v2";
import type { AnalyticsScope } from "@/types";
import { EmptyState } from "./EmptyState";
import { fmtTime } from "@/components/models/format";

type Props = { scope: AnalyticsScope; limit?: number };

/** Z-score 이상 감지 로그 — anomaly_logs 최신 N행. (Claude Design) */
export function AnomalyLogCard({ scope, limit = 15 }: Props) {
  const q = useQuery({
    queryKey: ["anomalies", scope, limit],
    queryFn: () => v2.anomalies(scope, limit),
    refetchInterval: 60_000,
  });

  const rows = q.data ?? [];

  return (
    <div className="card pad0">
      <div className="card-head" style={{ padding: "18px 18px 0", marginBottom: 14 }}>
        <div className="card-title">
          <AlertTriangle size={16} style={{ color: "var(--critical)" }} /> 이상 감지 로그
        </div>
        <span className="metaline">최근 {limit}건</span>
      </div>

      {rows.length === 0 ? (
        <div style={{ padding: "0 18px 18px" }}>
          <EmptyState
            title="이상 이력 없음"
            hint="Z-score 가 |z| ≥ 2.0 인 1분 윈도우만 적재됩니다. 1시간 이상 누적되어야 baseline 이 의미를 가집니다."
          />
        </div>
      ) : (
        <div style={{ maxHeight: 380, overflowY: "auto", padding: "0 0 14px" }}>
          <table className="tbl sticky">
            <thead>
              <tr>
                <th>시각</th>
                <th>카메라</th>
                <th>메트릭</th>
                <th className="r">z</th>
                <th className="r">현재</th>
                <th className="r">평균</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={i}>
                  <td className="num sec">{fmtTime(r.timestamp)}</td>
                  <td className="num">{r.camera_id}</td>
                  <td>
                    <span className="pill-tab">{r.metric.replace("crosswalk_", "")}</span>
                  </td>
                  <td
                    className="r num"
                    style={{ color: Math.abs(r.score) >= 3 ? "var(--critical)" : "var(--text)", fontWeight: 600 }}
                  >
                    {r.score.toFixed(2)}
                  </td>
                  <td className="r num">{r.current_value.toFixed(1)}</td>
                  <td className="r num sec">{r.baseline_mean.toFixed(1)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

