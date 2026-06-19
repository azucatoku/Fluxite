import { NavLink, useMatch, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  LayoutDashboard, BarChart3, Camera, Cpu, Building2, Users, Database, Box,
  type LucideIcon,
} from "lucide-react";
import { v2 } from "@/api/v2";
import { cn } from "@/lib/utils";
import { useAuth } from "@/context/AuthContext";

/**
 * 사이드바 — 부지 안: 부지 선택기 + [대시보드·분석·카메라·모델].
 * 부지 밖: 모니터링(부지 목록) / 관리(사용자·DB·모델, master). 브랜드는 상단 리본으로 이동.
 * 활성 항목엔 detection 코너 틱(CSS .nav-item.active::before/after). 푸터 = 파이프라인 라이브.
 */
export function Sidebar() {
  const navigate = useNavigate();
  const { isMaster } = useAuth();
  const match = useMatch("/sites/:siteId/*");
  const siteId = match?.params.siteId;
  const subPath = match?.params["*"] ?? "";
  const { data: sites } = useQuery({ queryKey: ["sites"], queryFn: v2.sites });
  // 헤더 health 칩과 동일 쿼리(키 같아 dedup) — 파이프라인 LIVE 표시를 실제 상태에 연결.
  const { isError: healthErr } = useQuery({ queryKey: ["health"], queryFn: v2.health, refetchInterval: 15_000 });

  return (
    <aside className="sidebar">
      {siteId ? (
        <>
          <div className="side-section" style={{ borderBottom: "1px solid var(--border)" }}>
            <div className="side-label">부지</div>
            <select
              className="site-select"
              value={siteId}
              onChange={(e) => navigate(`/sites/${e.target.value}${subPath ? `/${subPath}` : ""}`)}
            >
              {sites?.map((s) => (
                <option key={s.site_id} value={s.site_id}>{s.site_name}</option>
              ))}
            </select>
          </div>
          <nav className="nav">
            <NavItem to={`/sites/${siteId}`} end icon={LayoutDashboard} label="대시보드" />
            <NavItem to={`/sites/${siteId}/analytics`} icon={BarChart3} label="분석 EDA" />
            <NavItem to={`/sites/${siteId}/cameras`} icon={Camera} label="카메라" />
            <NavItem to={`/sites/${siteId}/models`} icon={Cpu} label="모델" />
          </nav>
        </>
      ) : (
        <nav className="nav">
          <div className="nav-divider" style={{ paddingTop: 4 }}>모니터링</div>
          <NavItem to="/sites" end icon={Building2} label="부지 목록" />
          {isMaster && (
            <>
              <div className="nav-divider">관리</div>
              <NavItem to="/users" icon={Users} label="사용자 관리" />
              <NavItem to="/db" icon={Database} label="DB 관리" />
              <NavItem to="/models-admin" icon={Box} label="모델 관리" />
            </>
          )}
        </nav>
      )}

      <div className="side-foot">
        <div className={`live ${healthErr ? "" : "on"}`}><i />{healthErr ? "PIPELINE · 끊김" : "PIPELINE · LIVE"}</div>
        <span>v4 · p6</span>
      </div>
    </aside>
  );
}

function NavItem({
  to, end, icon: Icon, label,
}: {
  to: string;
  end?: boolean;
  icon: LucideIcon;
  label: string;
}) {
  return (
    <NavLink to={to} end={end} className={({ isActive }) => cn("nav-item", isActive && "active")}>
      <Icon size={17} />
      <span style={{ flex: 1 }}>{label}</span>
    </NavLink>
  );
}
