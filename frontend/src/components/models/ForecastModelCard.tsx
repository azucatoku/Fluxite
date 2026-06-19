import { useEffect, useMemo, useState } from "react";
import { Loader2, Play, RotateCcw, Save } from "lucide-react";
import type { ForecastModelConfig } from "@/types";
import { ParamSlider, FxBadge } from "@/components/layout/primitives";
import { timeAgo } from "./format";

/** Prophet 예측 — 하이퍼파라미터 + 수동 재학습. (Claude Design) */
export function ForecastModelCard({
  config,
  description,
  lastRun,
  onSave,
  saving,
  onRetrain,
  retraining,
  canEdit = true,
}: {
  config: ForecastModelConfig;
  description?: string;
  lastRun: string | null;
  onSave: (c: ForecastModelConfig) => void;
  saving: boolean;
  onRetrain: () => void;
  retraining: boolean;
  canEdit?: boolean;
}) {
  const [draft, setDraft] = useState<ForecastModelConfig>(config);
  useEffect(() => setDraft(config), [config]);
  const dirty = useMemo(() => JSON.stringify(draft) !== JSON.stringify(config), [draft, config]);

  return (
    <div className="card" style={{ display: "flex", flexDirection: "column" }}>
      <div className="spread" style={{ marginBottom: 4 }}>
        <div className="card-title">Prophet 예측</div>
        <FxBadge kind="ok">활성</FxBadge>
      </div>
      <p className="metaline" style={{ marginBottom: 18, lineHeight: 1.6 }}>
        {description || "Bayesian 추세+계절 분해. 결측·이상치에 강건, 해석 용이."}
      </p>

      <ParamSlider label="예측 지평 (horizon)" suffix=" h" hint="향후 몇 시간을 예측할지" min={1} max={72} step={1} value={draft.horizon_hours} onChange={(v) => setDraft({ ...draft, horizon_hours: Math.round(v) })} />
      <ParamSlider label="학습 윈도우" suffix=" 일" hint="과거 며칠 데이터로 학습 (1주일+ 권장)" min={1} max={90} step={1} value={draft.training_window_days} onChange={(v) => setDraft({ ...draft, training_window_days: Math.round(v) })} />
      <ParamSlider label="changepoint_prior_scale" hint="trend 유연성 — 작을수록 부드러움. <2일 데이터면 작게가 안전(가짜 추세 방지)" min={0.001} max={1} step={0.001} value={draft.changepoint_prior_scale} onChange={(v) => setDraft({ ...draft, changepoint_prior_scale: v })} />
      <ParamSlider label="최소 학습 포인트" hint="이보다 적으면 예측 생략 (5분 step 기준 50점 ≈ 4시간)" min={10} max={1000} step={10} value={draft.min_points} onChange={(v) => setDraft({ ...draft, min_points: Math.round(v) })} />

      <div className="metaline" style={{ margin: "4px 0 8px" }}>계절성</div>
      <div className="row" style={{ gap: 8 }}>
        <button className={`btn sm ${draft.daily_seasonality ? "primary" : "ghost"}`} onClick={() => setDraft({ ...draft, daily_seasonality: !draft.daily_seasonality })}>
          일별 {draft.daily_seasonality ? "ON" : "OFF"}
        </button>
        <button className={`btn sm ${draft.weekly_seasonality ? "primary" : "ghost"}`} onClick={() => setDraft({ ...draft, weekly_seasonality: !draft.weekly_seasonality })}>
          주별 {draft.weekly_seasonality ? "ON" : "OFF"}
        </button>
      </div>
      <div className="slider-hint" style={{ marginTop: 8 }}>주별 계절성은 2주+ 데이터가 있어야 학습됨 (그 전엔 Prophet 이 자동 비활성).</div>

      <div style={{ flex: 1, minHeight: 16 }} />

      <p className="metaline" style={{ margin: "0 0 12px" }}>
        마지막 학습 {timeAgo(lastRun)} · 저장은 <b className="sec">다음 학습부터</b> 반영.
      </p>
      <div className="spread" style={{ flexWrap: "wrap", gap: 10 }}>
        <div className="row">
          <button className="btn primary" onClick={() => onSave(draft)} disabled={!dirty || saving || !canEdit}>
            {saving ? <Loader2 size={15} className="animate-spin" /> : <Save size={15} />} 저장
          </button>
          <button className="btn ghost" onClick={() => setDraft(config)} disabled={!dirty || saving}>
            <RotateCcw size={15} /> 원래대로
          </button>
        </div>
        <button className="btn" onClick={onRetrain} disabled={retraining || !canEdit}>
          {retraining ? <Loader2 size={15} className="animate-spin" /> : <Play size={15} />} 지금 재학습 (전체)
        </button>
      </div>
    </div>
  );
}
