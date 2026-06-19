import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, AlertCircle } from "lucide-react";
import { v2 } from "@/api/v2";

type Props = { siteId: string };

/** 카메라별 데이터 사용가능성 — 10분 그리드 포인트 vs (min_points + 검증구간). (Claude Design) */
export function DataAvailabilityCard({ siteId }: Props) {
  const q = useQuery({
    queryKey: ["ml-availability", siteId],
    queryFn: () => v2.mlDataAvailability({ kind: "site", siteId }),
    refetchInterval: 60_000,
  });

  const rows = q.data ?? [];

  return (
    <div className="card" style={{ display: "flex", flexDirection: "column" }}>
      <div className="spread" style={{ marginBottom: 14 }}>
        <div className="card-title">데이터 사용가능성</div>
        <span className="metaline">카메라 {rows.length}대</span>
      </div>

      <div style={{ flex: 1, minHeight: 120, overflowY: "auto", display: "flex", flexDirection: "column", gap: 10, paddingRight: 2 }}>
        {rows.length === 0 ? (
          <div className="metaline">카메라가 없습니다.</div>
        ) : (
          rows.map((r) => {
            const pct = Math.min(100, Math.round((r.points / Math.max(r.min_points, 1)) * 100));
            return (
              <div
                key={r.camera_id}
                style={{ flex: "none", background: "var(--bg)", border: "1px solid var(--border)", borderRadius: "var(--r-md)", padding: "12px 14px" }}
              >
                <div className="row" style={{ gap: 8, marginBottom: 9 }}>
                  {r.available ? (
                    <CheckCircle2 size={14} style={{ color: "var(--accent)" }} />
                  ) : (
                    <AlertCircle size={14} style={{ color: "var(--caution)" }} />
                  )}
                  <span style={{ fontWeight: 500, fontSize: 13.5 }}>{r.name}</span>
                  <span className="metaline" style={{ marginLeft: "auto" }}>
                    {r.points} / {r.min_points} pt{r.available ? " · 비교 가능" : " · 데이터 부족"}
                  </span>
                </div>
                <div style={{ height: 7, borderRadius: 99, background: "var(--surface)", overflow: "hidden", border: "1px solid var(--border)" }}>
                  <div style={{ width: `${pct}%`, height: "100%", background: r.available ? "var(--accent)" : "var(--caution)" }} />
                </div>
              </div>
            );
          })
        )}
      </div>

      <p className="metaline" style={{ margin: "14px 0 0", paddingTop: 12, borderTop: "1px solid var(--border)", lineHeight: 1.7 }}>
        기준 = 10분 그리드 포인트수가 (모델 최소학습 min_points + 검증구간)을 넘는지 — 충족된 카메라만 "지금 비교"의 막대·추천에 포함됩니다.
      </p>
    </div>
  );
}
