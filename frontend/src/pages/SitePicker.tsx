import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { v2 } from "@/api/v2";
import { fetchLiveMetricsByCamera } from "@/api/prometheus";
import { SiteCard } from "@/components/sites/SiteCard";
import { SiteFormDialog } from "@/components/sites/SiteFormDialog";
import { PageHead } from "@/components/layout/primitives";
import { useAuth } from "@/context/AuthContext";
import type { SitePayload } from "@/types";

/**
 * [01] 부지 선택 — 부지 카드 격자(3열 스탯) + 새 부지 생성/편집(검색+지도).
 * 카드 클릭 → 사이트 컨텍스트(/sites/:id) 진입. (Claude Design)
 */
export default function SitePicker() {
  const { isAdmin, user } = useAuth();
  const { data: sites, isLoading } = useQuery({ queryKey: ["sites"], queryFn: v2.sites });
  const live = useQuery({
    queryKey: ["live-metrics"],
    queryFn: fetchLiveMetricsByCamera,
    refetchInterval: 5_000,
  });

  const [dialogOpen, setDialogOpen] = useState(false);
  const [editTarget, setEditTarget] = useState<SitePayload | null>(null);
  const openCreate = () => {
    setEditTarget(null);
    setDialogOpen(true);
  };
  const openEdit = (site: SitePayload) => {
    setEditTarget(site);
    setDialogOpen(true);
  };

  return (
    <>
      <PageHead
        eyebrow="01 · Sites"
        title="부지 선택"
        sub="관리할 부지(Site)를 선택하세요. 각 부지 안에서 카메라·분석·모델을 다룹니다."
        aside={
          isAdmin ? (
            <button className="btn primary" onClick={openCreate}>
              <Plus size={15} /> 새 부지
            </button>
          ) : undefined
        }
      />

      {isLoading ? (
        <div className="grid g2" style={{ maxWidth: 860 }}>
          {[0, 1].map((i) => (
            <div key={i} className="card" style={{ height: 150, opacity: 0.5 }} />
          ))}
        </div>
      ) : sites && sites.length > 0 ? (
        <div className="grid g2" style={{ maxWidth: 860 }}>
          {sites.map((site) => (
            <SiteCard key={site.site_id} site={site} liveByCamera={live.data ?? {}} onEdit={openEdit} />
          ))}
        </div>
      ) : isAdmin ? (
        <div className="card" style={{ maxWidth: 860, textAlign: "center", color: "var(--text-muted)", padding: 36 }}>
          아직 부지가 없습니다. "새 부지" 로 첫 부지를 만들어 보세요.
        </div>
      ) : (
        <div className="card" style={{ maxWidth: 860, textAlign: "center", padding: 36 }}>
          <p style={{ color: "var(--text)", fontWeight: 500, margin: 0 }}>접근 가능한 부지가 없습니다.</p>
          <p className="sec" style={{ marginTop: 6 }}>
            마스터가 사이트를 배정하면 여기에 표시됩니다. 관리자에게 아래 계정으로 배정을 요청하세요.
          </p>
          {user && <p className="metaline" style={{ marginTop: 10 }}>현재 로그인: {user.email}</p>}
        </div>
      )}

      <SiteFormDialog
        open={dialogOpen}
        onOpenChange={setDialogOpen}
        mode={editTarget ? "edit" : "create"}
        site={editTarget}
      />
    </>
  );
}
