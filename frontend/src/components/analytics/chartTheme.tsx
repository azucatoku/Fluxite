/**
 * Claude Design 차트 팔레트 + Recharts 다크 테마 헬퍼.
 * (fluxite.css 디자인 토큰의 hex 미러 — Recharts 는 CSS 변수를 직접 못 읽음)
 */
export const CHART = {
  ped: "#4DABF7", // --ok (보행자 수)
  veh: "#F5A524", // --vehicle (차량)
  in: "#2FE6A0", // --inflow (유입)
  out: "#9D7BFF", // --outflow (유출)
  forecast: "#4DABF7", // --ok (예측)
  actual: "#8B97A8", // --text-secondary (과거 actual)
  band: "#4DABF7", // 신뢰구간
  rec: "#F5A524", // --caution (추천 막대)
  bar: "#4DABF7", // 일반 막대
  grid: "#232B39", // --border
  gridStrong: "#303A4B", // --border-strong
  axis: "#59626F", // --text-muted
  surface: "#11161F",
  elevated: "#19202C",
  text: "#E6EBF2",
};

const MONO = '"IBM Plex Mono", monospace';

export const axisTick = { fontSize: 10, fontFamily: MONO, fill: CHART.axis } as const;
export const gridProps = { stroke: CHART.grid, vertical: false } as const;
export const tooltipStyle = {
  contentStyle: {
    background: CHART.elevated,
    border: `1px solid ${CHART.gridStrong}`,
    borderRadius: 5,
    fontFamily: MONO,
    fontSize: 11.5,
    color: CHART.text,
  },
  itemStyle: { padding: "1px 0" },
  labelStyle: { color: CHART.text, fontSize: 12, marginBottom: 4 },
  cursor: { stroke: CHART.gridStrong, strokeWidth: 1 },
} as const;

/** 차트 하단 레전드 — 색 점 + 모노 라벨(가운데, 좁아지면 wrap). */
export function FxLegend({ items }: { items: [label: string, color: string][] }) {
  return (
    <div className="row" style={{ justifyContent: "center", gap: 20, marginTop: 8, flexWrap: "wrap" }}>
      {items.map(([label, color], i) => (
        <span key={i} className="metaline" style={{ color, display: "flex", alignItems: "center", gap: 6 }}>
          <span style={{ width: 9, height: 9, borderRadius: 99, background: color, display: "inline-block" }} />
          {label}
        </span>
      ))}
    </div>
  );
}
