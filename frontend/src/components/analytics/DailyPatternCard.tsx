import { useQuery } from "@tanstack/react-query";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { v2 } from "@/api/v2";
import { CHART, axisTick, gridProps, tooltipStyle, FxLegend } from "./chartTheme";
import type { AnalyticsScope } from "@/types";
import { EmptyState } from "./EmptyState";

type Props = { scope: AnalyticsScope; days?: number };

/** 시간대(0~23) 별 평균 — 보행자(blue)·차량(amber). 빈 시간대(samples 0)는 null(끊김). (Claude Design) */
export function DailyPatternCard({ scope, days = 7 }: Props) {
  const q = useQuery({
    queryKey: ["daily-pattern", scope, days],
    queryFn: () => v2.dailyPattern(scope, days),
    refetchInterval: 60_000,
  });

  const filled = Array.from({ length: 24 }, (_, hour) => {
    const row = q.data?.find((r) => r.hour_of_day === hour);
    // 값이 아예 없는 시간대(row 없음)는 0이 아니라 null → 선을 끊어 0으로 꺼지는 왜곡 방지.
    return {
      hour,
      people: row ? row.people_avg : null,
      vehicles: row ? row.vehicles_avg : null,
      samples: row?.samples ?? 0,
    };
  });
  const totalSamples = filled.reduce((s, r) => s + r.samples, 0);

  return (
    <div className="card">
      <div className="card-head">
        <div className="card-title">시간대 패턴 — 최근 {days}일</div>
        <span className="metaline">샘플 {totalSamples.toLocaleString()}건</span>
      </div>

      {totalSamples === 0 ? (
        <div style={{ height: 236, display: "grid", placeItems: "center" }}>
          <EmptyState
            title="시간대 패턴 데이터 누적 중"
            hint="scheduler 가 분당 1행 적재합니다. 1시간 이상 운영하면 패턴이 보입니다."
          />
        </div>
      ) : (
        <>
          <div style={{ height: 236 }}>
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={filled} margin={{ top: 8, right: 2, left: -12, bottom: 0 }}>
                <CartesianGrid {...gridProps} />
                <XAxis dataKey="hour" axisLine={false} tickLine={false} tick={axisTick} tickFormatter={(h) => `${h}시`} interval={1} />
                {/* 이중 y축 — 좌=보행자, 우=차량(각자 스케일이라 차량 변동도 보임) */}
                <YAxis yAxisId="ped" axisLine={false} tickLine={false} tick={{ ...axisTick, fill: CHART.ped }} width={34} />
                <YAxis yAxisId="veh" orientation="right" axisLine={false} tickLine={false} tick={{ ...axisTick, fill: CHART.veh }} width={34} />
                <Tooltip {...tooltipStyle} formatter={(v) => (v == null ? "—" : (v as number).toFixed(1))} labelFormatter={(h) => `${h}시`} />
                <Line yAxisId="ped" type="monotone" dataKey="people" name="보행자 평균" stroke={CHART.ped} strokeWidth={2} dot={false} />
                <Line yAxisId="veh" type="monotone" dataKey="vehicles" name="차량 평균" stroke={CHART.veh} strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
          <FxLegend items={[["보행자 평균 (좌축)", CHART.ped], ["차량 평균 (우축)", CHART.veh]]} />
        </>
      )}
    </div>
  );
}
