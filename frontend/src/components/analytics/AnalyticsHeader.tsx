import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { v2 } from "@/api/v2";
import type { AnalyticsScope, SitePayload } from "@/types";

type Props = {
  scope: AnalyticsScope | null;
  onScopeChange: (s: AnalyticsScope) => void;
  lockedSiteId?: string;
};

/** 분석 시야 — 부지 통합/카메라 단위 토글 + site→camera 계층 선택. (Claude Design) */
export function AnalyticsHeader({ scope, onScopeChange, lockedSiteId }: Props) {
  const sitesQ = useQuery({ queryKey: ["sites"], queryFn: v2.sites, refetchInterval: 60_000 });
  const allSites = sitesQ.data ?? [];
  const sites = lockedSiteId ? allSites.filter((s) => s.site_id === lockedSiteId) : allSites;

  const currentSiteId = lockedSiteId
    ? lockedSiteId
    : scope
      ? scope.kind === "site"
        ? scope.siteId
        : siteIdOf(allSites, scope.cameraId)
      : undefined;
  const currentCameraId = scope?.kind === "camera" ? scope.cameraId : undefined;

  useEffect(() => {
    if (!scope) {
      const sid = lockedSiteId ?? allSites[0]?.site_id;
      if (sid) onScopeChange({ kind: "site", siteId: sid });
    }
  }, [scope, allSites, lockedSiteId, onScopeChange]);

  const currentSite = allSites.find((s) => s.site_id === currentSiteId);
  const cameras = currentSite?.cameras ?? [];

  return (
    <div className="card" style={{ marginBottom: 16, display: "flex", alignItems: "center", gap: 16, flexWrap: "wrap" }}>
      <div className="seg">
        <button
          className={scope?.kind !== "camera" ? "on" : ""}
          onClick={() => {
            const sid = currentSiteId ?? sites[0]?.site_id;
            if (sid) onScopeChange({ kind: "site", siteId: sid });
          }}
        >
          부지 통합
        </button>
        <button
          className={scope?.kind === "camera" ? "on" : ""}
          onClick={() => {
            const cid = currentCameraId ?? currentSite?.cameras[0]?.id ?? sites[0]?.cameras[0]?.id;
            if (cid) onScopeChange({ kind: "camera", cameraId: cid });
          }}
        >
          카메라 단위
        </button>
      </div>

      {lockedSiteId ? (
        <span className="metaline">부지 <b className="sec">{currentSite?.site_name ?? lockedSiteId}</b></span>
      ) : (
        <div className="row" style={{ gap: 8 }}>
          <span className="metaline">부지</span>
          <select
            className="site-select"
            style={{ width: 200 }}
            value={currentSiteId ?? ""}
            onChange={(e) => {
              const siteId = e.target.value;
              if (scope?.kind === "camera") {
                const firstCam = sites.find((s) => s.site_id === siteId)?.cameras[0]?.id;
                if (firstCam) onScopeChange({ kind: "camera", cameraId: firstCam });
              } else {
                onScopeChange({ kind: "site", siteId });
              }
            }}
          >
            {sites.length === 0 && <option value="">(부지 없음)</option>}
            {sites.map((s) => (
              <option key={s.site_id} value={s.site_id}>{s.site_name} · {s.cameras.length}대</option>
            ))}
          </select>
        </div>
      )}

      <div className="row" style={{ gap: 8 }}>
        <span className="metaline">카메라</span>
        <select
          className="site-select"
          style={{ width: 180, opacity: scope?.kind === "camera" ? 1 : 0.5 }}
          value={currentCameraId ?? cameras[0]?.id ?? ""}
          disabled={scope?.kind !== "camera"}
          onChange={(e) => onScopeChange({ kind: "camera", cameraId: e.target.value })}
        >
          {cameras.length === 0 && <option value="">(카메라 없음)</option>}
          {cameras.map((c) => (
            <option key={c.id} value={c.id}>{c.name || c.id}</option>
          ))}
        </select>
      </div>

      <span className="metaline" style={{ marginLeft: "auto" }}>
        {scope?.kind === "site" ? `부지 합산 (${cameras.length}대 카메라)` : "단일 카메라"}
      </span>
    </div>
  );
}

function siteIdOf(sites: SitePayload[], cameraId: string): string | undefined {
  for (const s of sites) {
    if (s.cameras.some((c) => c.id === cameraId)) return s.site_id;
  }
  return undefined;
}
