import { Navigate, Outlet, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { v2 } from "@/api/v2";
import { SiteProvider } from "@/context/SiteContext";

/**
 * /sites/:siteId 레이아웃 라우트. URL 의 :siteId 를 ["sites"] 쿼리에서 해석해
 * SiteProvider 로 자식 페이지에 공급한다. 못 찾으면(삭제/오타) 사이트 선택으로 되돌린다.
 */
export function SiteLayout() {
  const { siteId } = useParams<{ siteId: string }>();
  const { data: sites, isLoading } = useQuery({ queryKey: ["sites"], queryFn: v2.sites });

  if (isLoading) {
    return (
      <div className="col" style={{ gap: 16 }}>
        <div style={{ height: 30, width: 220, borderRadius: "var(--r-md)", background: "var(--surface)", opacity: 0.6 }} />
        <div className="card" style={{ height: 200, opacity: 0.5 }} />
      </div>
    );
  }

  const site = sites?.find((s) => s.site_id === siteId);
  if (!site) return <Navigate to="/sites" replace />;

  return (
    <SiteProvider value={site}>
      <Outlet />
    </SiteProvider>
  );
}
