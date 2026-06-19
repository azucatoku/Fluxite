import { useQuery } from "@tanstack/react-query";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { v2 } from "@/api/v2";
import { CHART, axisTick, gridProps, tooltipStyle, FxLegend } from "./chartTheme";
import type { AnalyticsScope } from "@/types";
import { EmptyState } from "./EmptyState";

type Props = { scope: AnalyticsScope; days?: number };

/** 시간대(0~23) 별 사람 유입/유출 분당 평균 — 유입(mint)·유출(purple). 빈 시간대(samples 0)는 null(끊김). (Claude Design) */
export function InOutPatternCard({ scope, days = 7 }: Props) {
  const q = useQuery({
    queryKey: ["hourly-in-out", scope, days],
    queryFn: () => v2.hourlyInOut(scope, days),
    refetchInterval: 60_000,
  });

  const filled = Array.from({ length: 24 }, (_, hour) => {
    const row = q.data?.find((r) => r.hour_of_day === hour);
    // 합계→분당 평균(sum/samples): 시간대별로 기여한 날 수가 달라서 생기는 왜곡 제거.
    // 값이 아예 없는 시간대(row 없음)는 0이 아니라 null → 선을 끊어 "반영 안 함".
    return {
      hour,
      in: row ? row.people_in_sum / row.samples : null,
      out: row ? row.people_out_sum / row.samples : null,
      samples: row?.samples ?? 0,
    };
  });
  const totalSamples = filled.reduce((s, r) => s + r.samples, 0);

  return (
    <div className="card">
      <div className="card-head">
        <div className="card-title">시간대 유입/유출 — 최근 {days}일</div>
        <span className="metaline">샘플 {totalSamples.toLocaleString()}건</span>
      </div>

      {q.isLoading ? (
        <div style={{ height: 236, display: "grid", placeItems: "center" }}>
          <EmptyState title="불러오는 중…" hint="시간대별 유입/유출 데이터를 가져오는 중입니다." />
        </div>
      ) : q.isError ? (
        <div style={{ height: 236, display: "grid", placeItems: "center" }}>
          <EmptyState title="불러오지 못했습니다" hint="API 응답을 받지 못했습니다. 잠시 후 자동 재시도합니다." />
        </div>
      ) : totalSamples === 0 ? (
        <div style={{ height: 236, display: "grid", placeItems: "center" }}>
          <EmptyState
            title="유입/유출 데이터 누적 중"
            hint="시간대별 사람 유입·유출 분당 평균입니다. (scheduler 가 분당 적재.)"
          />
        </div>
      ) : (
        <>
          <div style={{ height: 236 }}>
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={filled} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                <CartesianGrid {...gridProps} />
                <XAxis dataKey="hour" axisLine={false} tickLine={false} tick={axisTick} tickFormatter={(h) => `${h}시`} interval={1} />
                <YAxis axisLine={false} tickLine={false} tick={axisTick} width={34} />
                <Tooltip {...tooltipStyle} formatter={(v) => (v == null ? "—" : (v as number).toFixed(1))} labelFormatter={(h) => `${h}시`} />
                <Line type="monotone" dataKey="in" name="유입" stroke={CHART.in} strokeWidth={2} dot={false} />
                <Line type="monotone" dataKey="out" name="유출" stroke={CHART.out} strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
          <FxLegend items={[["유입 (분당 평균)", CHART.in], ["유출 (분당 평균)", CHART.out]]} />
        </>
      )}
    </div>
  );
}
