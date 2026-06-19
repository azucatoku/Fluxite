import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { v2 } from "@/api/v2";
import type { MLConfig } from "@/types";
import { OperationalStatusCard } from "@/components/models/OperationalStatusCard";
import { ForecastModelCard } from "@/components/models/ForecastModelCard";
import { AnomalyModelCard } from "@/components/models/AnomalyModelCard";
import { ModelComparisonCard } from "@/components/models/ModelComparisonCard";
import { DataAvailabilityCard } from "@/components/models/DataAvailabilityCard";
import { ForecastCard } from "@/components/analytics/ForecastCard";
import { PageHead } from "@/components/layout/primitives";
import { useSite } from "@/context/SiteContext";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/components/ui/toast";

/** [05] 모델 운영 — 백테스트 비교 · 데이터 가용성 · 운영 상태 · Prophet/이상감지 설정 · 예측 곡선. (Claude Design) */
export default function Models() {
  const qc = useQueryClient();
  const site = useSite();
  const { isAdmin } = useAuth();
  const toast = useToast();

  const configQ = useQuery({ queryKey: ["ml-config"], queryFn: v2.mlConfig });
  const statusQ = useQuery({ queryKey: ["ml-status"], queryFn: v2.mlStatus, refetchInterval: 30_000 });
  const modelsQ = useQuery({ queryKey: ["ml-models"], queryFn: v2.mlModels });

  const siteCameras = site.cameras;
  const [selectedCam, setSelectedCam] = useState<string>("");
  const camId =
    selectedCam && siteCameras.some((c) => c.id === selectedCam) ? selectedCam : siteCameras[0]?.id || "";

  const saveMut = useMutation({
    mutationFn: (cfg: MLConfig) => v2.updateMlConfig(cfg),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["ml-config"] });
      toast.success("저장되었습니다");
    },
  });

  const [retrainPending, setRetrainPending] = useState(false);
  const retrainMut = useMutation({
    mutationFn: () => v2.runForecast(),
    onSuccess: () => {
      toast.info("재학습을 시작했습니다 (약 25초)");
      setRetrainPending(true);
      setTimeout(() => {
        qc.invalidateQueries({ queryKey: ["forecast-prophet"] });
        qc.invalidateQueries({ queryKey: ["ml-status"] });
        setRetrainPending(false);
      }, 25_000);
    },
  });

  const cfg = configQ.data;
  const fcInfo = modelsQ.data?.find((m) => m.kind === "forecast");
  const anInfo = modelsQ.data?.find((m) => m.kind === "anomaly");

  return (
    <>
      <PageHead
        eyebrow="05 · Models"
        title="모델 운영"
        sub="예측·이상감지 모델의 상태·하이퍼파라미터·수동 재학습 + 백테스트 비교(MAPE/RMSE). 모델은 사이트 단위 — 데이터가 쌓일수록 비교가 정밀해집니다."
      />

      {/* 모델 비교(백테스트) + 카메라별 데이터 가용성 */}
      <div className="grid" style={{ gridTemplateColumns: "1.5fr 1fr", gap: 16, marginBottom: 16, alignItems: "stretch" }}>
        <ModelComparisonCard siteId={site.site_id} cameras={site.cameras} />
        <DataAvailabilityCard siteId={site.site_id} />
      </div>

      {/* 운영 상태 (전폭) */}
      <div style={{ marginBottom: 16 }}>
        <OperationalStatusCard status={statusQ.data} />
      </div>

      {saveMut.isError && (
        <div className="warnbox" style={{ marginBottom: 16 }}>
          <h3>설정 저장 실패</h3>
          <p className="metaline" style={{ wordBreak: "break-all" }}>{(saveMut.error as Error).message}</p>
        </div>
      )}

      {/* 하이퍼파라미터 (예측 · 이상감지) */}
      <div className="grid g2" style={{ marginBottom: 16, alignItems: "stretch" }}>
        {cfg ? (
          <ForecastModelCard
            config={cfg.forecast}
            description={fcInfo?.description}
            lastRun={statusQ.data?.forecast_last_run ?? null}
            onSave={(forecast) => saveMut.mutate({ ...cfg, forecast })}
            saving={saveMut.isPending}
            onRetrain={() => retrainMut.mutate()}
            retraining={retrainMut.isPending || retrainPending}
            canEdit={isAdmin}
          />
        ) : (
          <div className="card" style={{ height: 380, opacity: 0.5 }} />
        )}
        {cfg ? (
          <AnomalyModelCard
            config={cfg.anomaly}
            description={anInfo?.description}
            recentCount={statusQ.data?.anomaly_count ?? 0}
            siteId={site.site_id}
            onSave={(anomaly) => saveMut.mutate({ ...cfg, anomaly })}
            saving={saveMut.isPending}
            canEdit={isAdmin}
          />
        ) : (
          <div className="card" style={{ height: 380, opacity: 0.5 }} />
        )}
      </div>

      {/* Prophet 예측 곡선 (전폭) */}
      <div className="row" style={{ gap: 10, marginBottom: 12 }}>
        <span className="metaline">예측 곡선 카메라</span>
        <select
          className="site-select"
          style={{ width: 200 }}
          value={camId}
          onChange={(e) => setSelectedCam(e.target.value)}
        >
          {siteCameras.map((c) => (
            <option key={c.id} value={c.id}>{c.name || c.id}</option>
          ))}
        </select>
      </div>
      {camId ? (
        <ForecastCard scope={{ kind: "camera", cameraId: camId }} />
      ) : (
        <div className="card" style={{ color: "var(--text-muted)" }}>
          <p className="metaline">이 부지에 카메라가 없습니다.</p>
        </div>
      )}
    </>
  );
}
