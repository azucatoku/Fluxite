import { useEffect, useState } from "react";
import { AnalyticsHeader } from "@/components/analytics/AnalyticsHeader";
import { DailyPatternCard } from "@/components/analytics/DailyPatternCard";
import { InOutPatternCard } from "@/components/analytics/InOutPatternCard";
import { WeeklyPatternHeatmap } from "@/components/analytics/WeeklyPatternHeatmap";
import { ODHeatmapCard } from "@/components/analytics/ODHeatmapCard";
import { CameraLinePreview } from "@/components/analytics/CameraLinePreview";
import { ForecastCard } from "@/components/analytics/ForecastCard";
import { AnomalyLogCard } from "@/components/analytics/AnomalyLogCard";
import { useSite } from "@/context/SiteContext";
import { PageHead } from "@/components/layout/primitives";
import type { AnalyticsScope } from "@/types";

/** [03] 분석 EDA — 시간대/요일/OD 패턴 · 예측 · 이상 감지. (Claude Design) */
export default function Analytics() {
  const site = useSite();
  const [scope, setScope] = useState<AnalyticsScope | null>(null);

  useEffect(() => {
    setScope({ kind: "site", siteId: site.site_id });
  }, [site.site_id]);

  return (
    <>
      <PageHead
        eyebrow="03 · Analytics EDA"
        title="분석 EDA"
        sub="시간대·요일·OD 패턴, Prophet 예측, 이상 감지. 부지 통합 / 카메라 단위 시야 전환."
        aside={scope?.kind === "camera" ? "단일 카메라" : "부지 합산"}
      />

      <AnalyticsHeader scope={scope} onScopeChange={setScope} lockedSiteId={site.site_id} />

      {scope == null ? (
        <div className="card" style={{ textAlign: "center", color: "var(--text-muted)", padding: 28 }}>
          카메라 설정을 불러오는 중…
        </div>
      ) : (
        <div className="grid g2">
          <DailyPatternCard scope={scope} />
          <InOutPatternCard scope={scope} />
          <WeeklyPatternHeatmap scope={scope} />
          <ForecastCard scope={scope} />
          <CameraLinePreview cameras={site.cameras} />
          <ODHeatmapCard scope={scope} />
          <div style={{ gridColumn: "1 / -1" }}>
            <AnomalyLogCard scope={scope} />
          </div>
        </div>
      )}
    </>
  );
}
