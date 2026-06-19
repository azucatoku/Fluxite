import { Fragment, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { v2 } from "@/api/v2";
import { CHART } from "./chartTheme";
import type { AnalyticsScope } from "@/types";
import { EmptyState } from "./EmptyState";

type Props = { scope: AnalyticsScope; weeks?: number };

const DAY_LABELS = ["월", "화", "수", "목", "금", "토", "일"];

/** 7×24 heatmap — 보행자(blue)/차량(amber) 토글. 셀 opacity = pow(v/max,.75). (Claude Design) */
export function WeeklyPatternHeatmap({ scope, weeks = 4 }: Props) {
  const [metric, setMetric] = useState<"people" | "vehicles">("people");
  const q = useQuery({
    queryKey: ["weekly-pattern", scope, weeks],
    queryFn: () => v2.weeklyPattern(scope, weeks),
    refetchInterval: 60_000,
  });

  const { grid, max, totalSamples } = useMemo(() => {
    const cells = Array.from({ length: 7 }, () => Array.from({ length: 24 }, () => ({ value: 0, samples: 0 })));
    let max = 0;
    let totalSamples = 0;
    for (const r of q.data ?? []) {
      const v = metric === "people" ? r.people_avg : r.vehicles_avg;
      if (r.day_of_week >= 0 && r.day_of_week < 7 && r.hour_of_day >= 0 && r.hour_of_day < 24) {
        cells[r.day_of_week][r.hour_of_day] = { value: v, samples: r.samples };
        if (v > max) max = v;
        totalSamples += r.samples;
      }
    }
    return { grid: cells, max, totalSamples };
  }, [q.data, metric]);

  const hue = metric === "people" ? CHART.ped : CHART.veh;
  const metricLabel = metric === "people" ? "보행자" : "차량";

  return (
    <div className="card" style={{ display: "flex", flexDirection: "column" }}>
      <div className="card-head">
        <div className="card-title">요일 × 시간 heatmap — 최근 {weeks}주</div>
        <div className="seg">
          <button className={metric === "people" ? "on" : ""} onClick={() => setMetric("people")}>보행자</button>
          <button className={metric === "vehicles" ? "on" : ""} onClick={() => setMetric("vehicles")}>차량</button>
        </div>
      </div>

      {totalSamples === 0 ? (
        <div style={{ minHeight: 180, display: "grid", placeItems: "center" }}>
          <EmptyState title="요일×시간 패턴 데이터 누적 중" hint="요일 × 시간대 (168 셀) 채우려면 최소 1주일치 운영 필요." />
        </div>
      ) : (
        <>
          <div style={{ flex: 1, minHeight: 150, display: "grid", gridTemplateColumns: "24px repeat(24, minmax(0,1fr))", gridTemplateRows: "auto repeat(7, 1fr)", gap: 3 }}>
            <div />
            {Array.from({ length: 24 }).map((_, h) => (
              <div key={h} className="metaline" style={{ textAlign: "center", fontSize: 9 }}>{h % 3 === 0 ? h : ""}</div>
            ))}
            {DAY_LABELS.map((day, d) => (
              <Fragment key={d}>
                <div className="metaline" style={{ display: "flex", alignItems: "center", fontSize: 11 }}>{day}</div>
                {grid[d].map((c, h) => {
                  const a = max > 0 ? Math.pow(c.value / max, 0.75) : 0;
                  const empty = c.samples === 0;
                  return (
                    <div
                      key={h}
                      title={empty ? `${day} ${h}시 — 데이터 없음` : `${day} ${h}시 — ${metricLabel} ${c.value.toFixed(1)} (샘플 ${c.samples})`}
                      style={{ minHeight: 0, borderRadius: 2, background: empty ? "var(--elevated)" : hue, opacity: empty ? 1 : 0.18 + a * 0.82 }}
                    />
                  );
                })}
              </Fragment>
            ))}
          </div>
          <div className="row" style={{ justifyContent: "flex-end", gap: 8, marginTop: 14 }}>
            <span className="metaline">낮음</span>
            <div style={{ width: 120, height: 7, borderRadius: 99, background: `linear-gradient(90deg, var(--elevated), ${hue})` }} />
            <span className="metaline">높음 ({max.toFixed(1)})</span>
          </div>
        </>
      )}
    </div>
  );
}
