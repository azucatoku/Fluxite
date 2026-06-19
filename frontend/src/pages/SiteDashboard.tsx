import { useQuery } from "@tanstack/react-query";
import { fetchLiveMetricsByCamera } from "@/api/prometheus";
import { v2 } from "@/api/v2";
import { useSite } from "@/context/SiteContext";
import { SiteOverview } from "@/components/dashboard/SiteOverview";
import { CameraCard } from "@/components/dashboard/CameraCard";
import { WeatherBadge } from "@/components/dashboard/WeatherBadge";
import { PageHead } from "@/components/layout/primitives";

/**
 * [02] 사이트 대시보드 — 부지 종합(SiteOverview) + 카메라 카드 격자(클릭 → 상세).
 * 현재 사이트(useSite)만 스코프. (Claude Design)
 */
export default function SiteDashboard() {
  const site = useSite();

  const live = useQuery({
    queryKey: ["live-metrics"],
    queryFn: fetchLiveMetricsByCamera,
    refetchInterval: 5_000,
  });
  const liveByCamera = live.data ?? {};

  const weatherQ = useQuery({
    queryKey: ["weather", site.site_id],
    queryFn: () => v2.weather(site.site_id, 2),
    refetchInterval: 600_000,
    enabled: !!site.location,
  });
  const currentWeather = weatherQ.data?.[0] ?? null;

  return (
    <>
      <PageHead
        eyebrow="02 · Dashboard"
        title={site.site_name}
        sub="부지 종합 + 카메라 카드. 카드 클릭으로 상세 영상·시계열·OD."
        aside={
          <>
            {currentWeather && <WeatherBadge weather={currentWeather} />}
            <div style={{ marginTop: 8 }}>site_id: {site.site_id} · 카메라 {site.cameras.length}대</div>
          </>
        }
      />

      <div className="col" style={{ gap: 16 }}>
        <SiteOverview site={site} liveByCamera={liveByCamera} weather={currentWeather} />

        <div>
          <div
            className="metaline"
            style={{ marginBottom: 10, letterSpacing: ".14em", textTransform: "uppercase" }}
          >
            Cameras · {site.cameras.length}
          </div>
          {site.cameras.length === 0 ? (
            <div className="card" style={{ textAlign: "center", color: "var(--text-muted)", padding: 36 }}>
              이 부지에 카메라가 없습니다. "카메라" 메뉴에서 추가하세요.
            </div>
          ) : (
            <div
              className="grid"
              style={{
                gridTemplateColumns: "repeat(auto-fill,minmax(300px,1fr))",
                maxWidth: site.cameras.length === 1 ? 340 : undefined,
              }}
            >
              {site.cameras.map((cam) => (
                <CameraCard key={cam.id} camera={cam} live={liveByCamera[cam.id]} />
              ))}
            </div>
          )}
        </div>
      </div>
    </>
  );
}
