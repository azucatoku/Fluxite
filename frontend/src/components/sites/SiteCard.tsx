import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MapPin, Pencil, Trash2, Loader2 } from "lucide-react";
import { WeatherBadge } from "@/components/dashboard/WeatherBadge";
import { v2 } from "@/api/v2";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/components/ui/toast";
import type { LiveCameraMetrics, SitePayload } from "@/types";

interface Props {
  site: SitePayload;
  liveByCamera: Record<string, LiveCameraMetrics>;
  onEdit: (site: SitePayload) => void;
}

/** 부지 카드 — 클릭=진입, 우상단 편집/삭제(admin), 하단 3열 스탯(카메라/보행자/차량). */
export function SiteCard({ site, liveByCamera, onEdit }: Props) {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { isAdmin } = useAuth();
  const toast = useToast();
  const [delErr, setDelErr] = useState<string | null>(null);

  const agg = site.cameras.reduce(
    (acc, c) => {
      const m = liveByCamera[c.id];
      if (m) {
        acc.people += m.people_current ?? 0;
        acc.vehicles += m.vehicle_current ?? 0;
      }
      return acc;
    },
    { people: 0, vehicles: 0 },
  );

  const del = useMutation({
    mutationFn: () => v2.deleteSite(site.site_id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["sites"] });
      toast.success("삭제되었습니다");
    },
    onError: (e) => setDelErr((e as Error).message),
  });

  const weatherQ = useQuery({
    queryKey: ["weather", site.site_id],
    queryFn: () => v2.weather(site.site_id, 2),
    enabled: !!site.location,
    refetchInterval: 600_000,
  });
  const weather = weatherQ.data?.[0] ?? null;

  const go = () => navigate(`/sites/${site.site_id}`);

  return (
    <div
      className="card"
      role="button"
      tabIndex={0}
      style={{ cursor: "pointer" }}
      onClick={go}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") go();
      }}
    >
      <div className="spread" style={{ alignItems: "flex-start" }}>
        <div style={{ minWidth: 0 }}>
          <div className="card-title" style={{ fontSize: 16 }}>{site.site_name}</div>
          <div
            className="metaline"
            style={{ marginTop: 7, display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}
          >
            <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
              {site.location?.label ? (
                <>
                  <MapPin size={12} />
                  {site.location.label}
                </>
              ) : (
                "위치 미설정"
              )}
            </span>
            {weather && <WeatherBadge weather={weather} />}
          </div>
        </div>
        {isAdmin && (
          <div style={{ display: "flex", gap: 6 }} onClick={(e) => e.stopPropagation()}>
            <button className="icon-btn" style={{ width: 28, height: 28 }} title="편집" onClick={() => onEdit(site)}>
              <Pencil size={13} />
            </button>
            <button
              className="icon-btn"
              style={{ width: 28, height: 28 }}
              title="삭제"
              disabled={del.isPending}
              onClick={() => {
                setDelErr(null);
                if (window.confirm(`부지 '${site.site_name}' 를 삭제할까요?`)) del.mutate();
              }}
            >
              {del.isPending ? <Loader2 size={13} className="animate-spin" /> : <Trash2 size={13} />}
            </button>
          </div>
        )}
      </div>

      <div className="site-stats">
        <div className="stat">
          <span className="k">카메라</span>
          <span className="v">{site.camera_count}<small> 대</small></span>
        </div>
        <div className="stat">
          <span className="k">보행자</span>
          <span className="v">{agg.people}</span>
        </div>
        <div className="stat">
          <span className="k">차량</span>
          <span className="v">{agg.vehicles}</span>
        </div>
      </div>

      {delErr && (
        <p className="metaline" style={{ color: "var(--critical)", marginTop: 8 }}>{delErr}</p>
      )}
    </div>
  );
}
