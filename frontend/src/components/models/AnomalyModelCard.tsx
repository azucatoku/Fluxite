import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Loader2, RotateCcw, Save, AlertTriangle } from "lucide-react";
import { v2 } from "@/api/v2";
import type { AnomalyModelConfig } from "@/types";
import { ParamSlider, FxBadge } from "@/components/layout/primitives";
import { fmtTime } from "./format";

/** Z-score 이상감지 — 임계값/윈도우 + 최근 이상 이벤트 리스트(스크롤). (Claude Design) */
export function AnomalyModelCard({
  config,
  description,
  recentCount,
  siteId,
  onSave,
  saving,
  canEdit = true,
}: {
  config: AnomalyModelConfig;
  description?: string;
  recentCount: number;
  siteId: string;
  onSave: (c: AnomalyModelConfig) => void;
  saving: boolean;
  canEdit?: boolean;
}) {
  const [draft, setDraft] = useState<AnomalyModelConfig>(config);
  useEffect(() => setDraft(config), [config]);
  const dirty = useMemo(() => JSON.stringify(draft) !== JSON.stringify(config), [draft, config]);

  const eventsQ = useQuery({
    queryKey: ["anomalies", { kind: "site", siteId }, 20],
    queryFn: () => v2.anomalies({ kind: "site", siteId }, 20),
    refetchInterval: 60_000,
  });
  const events = eventsQ.data ?? [];

  return (
    <div className="card" style={{ display: "flex", flexDirection: "column" }}>
      <div className="spread" style={{ marginBottom: 4 }}>
        <div className="card-title">이상감지 (계절 · 시간대×요일)</div>
        <FxBadge kind="ok">활성</FxBadge>
      </div>
      <p className="metaline" style={{ marginBottom: 18, lineHeight: 1.6 }}>
        {description || "같은 시간대·요일유형의 과거 분포 대비 z-score. 데이터가 얕으면 1h 롤링으로 폴백."}
      </p>

      <ParamSlider label="z 임계값 (|z| ≥)" hint="낮을수록 민감 (이벤트 ↑). 2.0 ≈ 상위 5% 급변" min={0.5} max={5} step={0.1} value={draft.z_threshold} onChange={(v) => setDraft({ ...draft, z_threshold: v })} />
      <ParamSlider label="통계 윈도우" suffix=" h" hint="평균·표준편차를 계산할 과거 구간 (PromQL over_time)" min={1} max={24} step={1} value={draft.window_hours} onChange={(v) => setDraft({ ...draft, window_hours: Math.round(v) })} />

      <div className="divider" style={{ margin: "6px 0 12px" }} />
      <div className="spread" style={{ marginBottom: 4 }}>
        <span className="card-title" style={{ fontSize: 13.5 }}>
          <AlertTriangle size={14} style={{ color: "var(--critical)" }} /> 최근 이상 이벤트
        </span>
        <span className="metaline">누적 <b style={{ color: "var(--critical)" }}>{recentCount.toLocaleString()}건</b></span>
      </div>
      {/* 14개+ 면 이 영역만 스크롤 */}
      <div style={{ maxHeight: 240, minHeight: 0, overflowY: "auto", paddingRight: 2 }}>
        {events.length === 0 ? (
          <div className="metaline" style={{ padding: "8px 0" }}>최근 이상 이벤트 없음</div>
        ) : (
          events.map((r, i) => (
            <div
              key={i}
              style={{ display: "flex", alignItems: "center", gap: 8, padding: "8px 0", borderTop: i ? "1px solid var(--border)" : "none" }}
            >
              <span className="metaline" style={{ color: "var(--text-secondary)", flex: "none" }}>{fmtTime(r.timestamp)}</span>
              <span
                className="pill-tab"
                style={{ flex: "1 1 0", minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}
                title={`${r.camera_id} · ${r.metric}`}
              >
                {r.metric.replace(/^crosswalk_/, "")}
              </span>
              <span className="num" style={{ flex: "none", fontSize: 12.5, fontWeight: 600, color: Math.abs(r.score) >= 3 ? "var(--critical)" : "var(--text)" }}>
                z {r.score.toFixed(2)}
              </span>
            </div>
          ))
        )}
      </div>
      <div className="metaline" style={{ paddingTop: 8, borderTop: "1px solid var(--border)" }}>전체 로그는 분석 EDA → 이상 감지 로그</div>

      <div style={{ flex: 1, minHeight: 12 }} />

      <p className="metaline" style={{ margin: "0 0 12px" }}>
        저장은 <b className="sec">다음 감지부터</b> 반영 (scheduler 매시 실행).
      </p>
      <div className="row">
        <button className="btn primary" onClick={() => onSave(draft)} disabled={!dirty || saving || !canEdit}>
          {saving ? <Loader2 size={15} className="animate-spin" /> : <Save size={15} />} 저장
        </button>
        <button className="btn ghost" onClick={() => setDraft(config)} disabled={!dirty || saving}>
          <RotateCcw size={15} /> 원래대로
        </button>
      </div>
    </div>
  );
}

