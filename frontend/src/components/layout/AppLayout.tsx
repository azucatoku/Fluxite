import { Outlet } from "react-router-dom";
import { Sidebar } from "./Sidebar";
import { Header } from "./Header";

/**
 * 앱 셸 — 상단 통합 리본(Topbar) + [사이드바 | 메인]. (Claude Design 다크 택티컬)
 * .app(세로) → .topbar(전폭 60px) → .app-body(사이드바 236px + .main > .canvas 스크롤).
 * 페이지는 .canvas 안에 본문만 렌더한다(여기서 scan-bg 격자·스크롤·패딩 담당).
 */
export function AppLayout() {
  return (
    <div className="app">
      <Header />
      <div className="app-body">
        <Sidebar />
        <main className="main">
          <div className="canvas scan-bg">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
