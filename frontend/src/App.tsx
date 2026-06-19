import { Navigate, Route, Routes } from "react-router-dom";
import { Loader2 } from "lucide-react";
import { AppLayout } from "@/components/layout/AppLayout";
import { SiteLayout } from "@/components/layout/SiteLayout";
import { useAuth } from "@/context/AuthContext";
import Login from "@/pages/Login";
import SitePicker from "@/pages/SitePicker";
import SiteDashboard from "@/pages/SiteDashboard";
import Cameras from "@/pages/Cameras";
import Analytics from "@/pages/Analytics";
import Models from "@/pages/Models";
import UserManagement from "@/pages/UserManagement";
import DbAdmin from "@/pages/DbAdmin";
import ModelAdmin from "@/pages/ModelAdmin";

export default function App() {
  const { user, loading, isMaster } = useAuth();

  if (loading) {
    return (
      <div className="flex h-screen items-center justify-center bg-background">
        <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
      </div>
    );
  }
  if (!user) return <Login />;

  return (
    <Routes>
      <Route element={<AppLayout />}>
        {/* [0] 진입: 사이트 선택 */}
        <Route path="sites" element={<SitePicker />} />

        {/* 사용자 관리 (master 전용) */}
        <Route
          path="users"
          element={isMaster ? <UserManagement /> : <Navigate to="/sites" replace />}
        />
        {/* DB 관리 / 모델 관리 (master 전용) */}
        <Route path="db" element={isMaster ? <DbAdmin /> : <Navigate to="/sites" replace />} />
        <Route
          path="models-admin"
          element={isMaster ? <ModelAdmin /> : <Navigate to="/sites" replace />}
        />

        {/* [1] 사이트 컨텍스트: SiteLayout 이 :siteId 해석 + SiteProvider + Outlet */}
        <Route path="sites/:siteId" element={<SiteLayout />}>
          <Route index element={<SiteDashboard />} />
          <Route path="cameras" element={<Cameras />} />
          <Route path="analytics" element={<Analytics />} />
          <Route path="models" element={<Models />} />
        </Route>

        {/* 리다이렉트 */}
        <Route index element={<Navigate to="/sites" replace />} />
        <Route path="*" element={<Navigate to="/sites" replace />} />
      </Route>
    </Routes>
  );
}
