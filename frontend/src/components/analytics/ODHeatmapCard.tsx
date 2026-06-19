import { Fragment, useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { v2 } from "@/api/v2";
import type { AnalyticsScope } from "@/types";
import { EmptyState } from "./EmptyState";

type Props = { scope: AnalyticsScope; hours?: number };

/** 차량 OD 매트릭스 — origin(세로) × destination(가로), 앰버 intensity. (Claude Design) */
export function ODHeatmapCard({ scope, hours = 24 }: Props) {
  const q = useQuery({
    queryKey: ["od-matrix-eda", scope, hours],
    queryFn: () => v2.odMatrix(scope, hours),
    refetchInterval: 60_000,
  });

  const { labels, matrix, total, max } = useMemo(() => {
    const setL = new Set<string>();
    for (const c of q.data ?? []) {
      setL.add(c.from_label);
      setL.add(c.to_label);
    }
    const labels = Array.from(setL).sort();
    const matrix: Record<string, Record<string, number>> = {};
    let total = 0;
    let max = 0;
    for (const f of labels) matrix[f] = Object.fromEntries(labels.map((t) => [t, 0]));
    for (const c of q.data ?? []) {
      matrix[c.from_label][c.to_label] = c.count;
      total += c.count;
      if (c.count > max) max = c.count;
    }
    return { labels, matrix, total, max };
  }, [q.data]);

  return (
    <div className="card" style={{ display: "flex", flexDirection: "column" }}>
      <div className="card-head">
        <div className="card-title">차량 OD — 최근 {hours}h</div>
        <span className="metaline">총 {total.toLocaleString()}대</span>
      </div>

      {labels.length === 0 ? (
        <div style={{ minHeight: 180, display: "grid", placeItems: "center" }}>
          <EmptyState
            title="차량 OD 데이터 없음"
            hint="vehicle_flows 가 비어있습니다. 사거리(2선 이상) 영상이 필요합니다 — 횡단보도 1선만 있으면 OD 가 발생하지 않습니다."
          />
        </div>
      ) : (
        <>
          <div style={{ flex: 1, minHeight: 160, display: "grid", alignContent: "center", gridTemplateColumns: `28px repeat(${labels.length}, minmax(0,1fr))`, gridTemplateRows: `auto repeat(${labels.length}, minmax(40px, 72px))`, gap: 4 }}>
            <div />
            {labels.map((t) => (
              <div key={`th-${t}`} className="num sec" style={{ textAlign: "center", fontSize: 12, fontWeight: 600 }}>{t}</div>
            ))}
            {labels.map((f) => (
              <Fragment key={`row-${f}`}>
                <div className="num sec" style={{ display: "flex", alignItems: "center", fontSize: 12, fontWeight: 600 }}>{f}</div>
                {labels.map((t) => {
                  const v = matrix[f][t];
                  const diag = f === t;
                  const a = v === 0 ? 0 : 0.12 + Math.pow(v / max, 0.6) * 0.88;
                  const bg = diag || v === 0 ? "var(--bg)" : `rgba(245,165,36,${a * 0.5})`;
                  // bg 알파가 a*0.5(최대 0.5, 어두운 --bg 위 반투명 앰버)라 항상 어두운편 → 라이트 텍스트가 전 구간 대비 양호.
                  const color = diag ? "var(--text-muted)" : "var(--text)";
                  return (
                    <div
                      key={`${f}-${t}`}
                      title={`${f} → ${t}: ${v}대`}
                      className="num"
                      style={{
                        minHeight: 0,
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "center",
                        borderRadius: "var(--r-sm)",
                        border: "1px solid var(--border)",
                        background: bg,
                        color,
                        fontSize: 13,
                        fontWeight: diag ? 400 : 600,
                      }}
                    >
                      {diag ? "—" : v}
                    </div>
                  );
                })}
              </Fragment>
            ))}
          </div>
          <div className="metaline" style={{ marginTop: 10 }}>세로 = origin · 가로 = destination</div>
        </>
      )}
    </div>
  );
}
