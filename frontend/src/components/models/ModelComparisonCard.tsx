import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2, Play, Check } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { v2 } from "@/api/v2";
import { CHART, axisTick, gridProps, tooltipStyle } from "@/components/analytics/chartTheme";
import { FxBadge } from "@/components/layout/primitives";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/components/ui/toast";
import type { AnalyticsScope, CameraBrief } from "@/types";

const METRICS = [
  { key: "crosswalk_people_current", label: "보행자" },
  { key: "crosswalk_vehicle_current", label: "차량" },
] as const;

const SITE_OPT = "__site__";

type Props = { siteId: string; cameras: CameraBrief[] };

/** 사이트 단위 모델 비교(백테스트 bakeoff) — RMSE 막대(추천=앰버) + 표 + 추천 모델. (Claude Design) */
export function ModelComparisonCard({ siteId, cameras }: Props) {
  const qc = useQueryClient();
  const { isAdmin } = useAuth();
  const toast = useToast();
  const [metric, setMetric] = useState<string>(METRICS[0].key);
  const [camSel, setCamSel] = useState<string>(SITE_OPT);

  const scope: AnalyticsScope = camSel === SITE_OPT ? { kind: "site", siteId } : { kind: "camera", cameraId: camSel };

  const q = useQuery({ queryKey: ["ml-backtest", scope, metric], queryFn: () => v2.mlBacktest(scope, metric) });

  const [pending, setPending] = useState(false);
  const timerRef = useRef<ReturnType<typeof setTimeout>>();
  const run = useMutation({
    mutationFn: () => v2.mlBacktestRun(scope, metric),
    onSuccess: () => {
      toast.info("비교를 시작했습니다 (수십 초)");
      setPending(true);
      if (timerRef.current) clearTimeout(timerRef.current);
      timerRef.current = setTimeout(() => {
        qc.invalidateQueries({ queryKey: ["ml-backtest", scope, metric] });
        setPending(false);
      }, 30_000);
    },
  });
  useEffect(() => () => {
    if (timerRef.current) clearTimeout(timerRef.current);
  }, []);

  const result = q.data;
  const scores = result?.scores ?? [];
  const hasResult = !!result?.run_at && scores.length > 0;

  const chartData = scores.map((s) => ({
    label: s.label,
    mape: s.mape,
    rmse: s.rmse,
    recommended: s.model_name === result?.recommended,
  }));

  return (
    <div className="card">
      <div className="card-head">
        <div className="card-title">모델 비교 (백테스트)</div>
        <button className="btn primary sm" disabled={run.isPending || pending || !isAdmin} onClick={() => run.mutate()}>
          {run.isPending || pending ? <Loader2 size={14} className="animate-spin" /> : <Play size={14} />} 지금 비교
        </button>
      </div>

      <div className="row" style={{ gap: 12, marginBottom: 14, flexWrap: "wrap" }}>
        <div className="seg">
          {METRICS.map((m) => (
            <button key={m.key} className={metric === m.key ? "on" : ""} onClick={() => setMetric(m.key)}>{m.label}</button>
          ))}
        </div>
        <select className="site-select" style={{ width: 170 }} value={camSel} onChange={(e) => setCamSel(e.target.value)}>
          <option value={SITE_OPT}>부지 전체 (평균)</option>
          {cameras.map((c) => (
            <option key={c.id} value={c.id}>{c.name || c.id}</option>
          ))}
        </select>
      </div>

      {pending ? (
        <div className="metaline" style={{ height: 200, display: "grid", placeItems: "center", gap: 8 }}>
          <Loader2 size={20} className="animate-spin" />
          백테스트 학습 중… (Prophet/SARIMA 수십 초)
        </div>
      ) : !hasResult ? (
        <div style={{ height: 200, display: "grid", placeItems: "center", textAlign: "center", padding: "0 16px" }}>
          <div>
            <p className="sec" style={{ marginBottom: 6 }}>아직 비교 결과가 없습니다.</p>
            <p className="metaline" style={{ lineHeight: 1.6 }}>
              여러 예측 모델(Prophet·SARIMA·이동평균·계절 단순)을 같은 데이터로 백테스트해 가장 정확한 모델을 고릅니다. "지금 비교"를 누르세요.
            </p>
          </div>
        </div>
      ) : (
        <>
          {result?.recommended && (
            <div className="row" style={{ gap: 8, marginBottom: 14, flexWrap: "wrap" }}>
              <span className="metaline" style={{ display: "flex", alignItems: "center", gap: 6 }}>
                <Check size={14} style={{ color: "var(--caution)" }} /> 추천 모델:
              </span>
              <FxBadge kind="caution">{scores.find((s) => s.model_name === result.recommended)?.label ?? result.recommended}</FxBadge>
              <span className="metaline">(RMSE 최소)</span>
            </div>
          )}
          <div style={{ height: 200 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                <CartesianGrid {...gridProps} />
                <XAxis dataKey="label" axisLine={false} tickLine={false} tick={axisTick} interval={0} />
                <YAxis axisLine={false} tickLine={false} tick={axisTick} width={34} />
                <Tooltip {...tooltipStyle} formatter={(v: number) => (v == null ? "—" : v.toFixed(2))} />
                <Bar dataKey="rmse" name="RMSE" radius={[3, 3, 0, 0]}>
                  {chartData.map((d, i) => (
                    <Cell key={i} fill={d.recommended ? CHART.rec : CHART.bar} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <table className="tbl" style={{ marginTop: 14 }}>
            <thead>
              <tr>
                <th>모델</th>
                <th className="r">MAPE(%)</th>
                <th className="r">RMSE</th>
              </tr>
            </thead>
            <tbody>
              {scores.map((s) => {
                const best = s.model_name === result?.recommended;
                return (
                  <tr key={s.model_name}>
                    <td>
                      {s.label}
                      {best && (
                        <span style={{ marginLeft: 6, fontSize: 9, fontWeight: 700, color: "var(--caution)", letterSpacing: ".08em" }}>BEST</span>
                      )}
                    </td>
                    <td className="r num" style={{ color: best ? "var(--caution)" : "var(--text)", fontWeight: best ? 600 : 400 }}>
                      {s.mape == null ? "—" : s.mape.toFixed(1)}
                    </td>
                    <td className="r num sec">{s.rmse == null ? "—" : s.rmse.toFixed(2)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p className="metaline" style={{ marginTop: 14, lineHeight: 1.7 }}>
            막대=RMSE(낮을수록 정확, 추천 기준) · MAPE는 통행량이 0에 가까울 때 불안정해 참고용 · 복잡한 모델이 단순 베이스라인을 이길 때 의미.
            {result?.run_at && <> · 최근 비교 {new Date(result.run_at).toLocaleString("ko-KR")} · 카메라 {result.cameras}대</>}
          </p>
        </>
      )}
    </div>
  );
}
