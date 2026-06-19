import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { LogOut, ChevronDown } from "lucide-react";
import { v2 } from "@/api/v2";
import { AccountDialog } from "@/components/account/AccountDialog";
import { useAuth } from "@/context/AuthContext";
import { ROLE_LABEL } from "@/lib/roles";
import { initials } from "@/lib/utils";

/**
 * 상단 통합 리본 — 좌측 Fluxite 브랜드(클릭=홈) + 우측 파이프라인 상태·내 계정(모달)·로그아웃.
 * 브랜드존은 사이드바 폭(236px)과 정렬되어 아래 사이드바와 한 줄로 이어진다.
 */
export function Header() {
  const navigate = useNavigate();
  const { user, logout } = useAuth();
  const { data, isError } = useQuery({
    queryKey: ["health"],
    queryFn: v2.health,
    refetchInterval: 15_000,
  });
  const [accountOpen, setAccountOpen] = useState(false);

  const dbText = isError ? "API 연결 실패" : data ? `${data.db_engine} · ${data.status}` : "checking…";

  return (
    <>
      <header className="topbar">
        <button className="brandzone" onClick={() => navigate("/sites")} title="홈 · 부지 목록">
          <span className="mark"><i /></span>
          <div className="brand-name">Fluxite</div>
        </button>
        <div className="spacer" />

        <span className="chip-mono" title="파이프라인 상태">
          <i className={isError ? "dot crit" : "dot"} />
          {dbText}
        </span>

        {user && (
          <>
            <span className="vline" />
            <button className="user-pill" onClick={() => setAccountOpen(true)} title="내 계정">
              {user.picture ? (
                <span className="avatar" style={{ padding: 0 }}>
                  <img
                    src={user.picture}
                    alt=""
                    referrerPolicy="no-referrer"
                    style={{ width: "100%", height: "100%", objectFit: "cover" }}
                  />
                </span>
              ) : (
                <span className="avatar">{initials(user.name, user.email)}</span>
              )}
              <span>{user.email}</span>
              <span className="role-tag">{ROLE_LABEL[user.role] ?? user.role}</span>
              <ChevronDown size={13} style={{ color: "var(--text-muted)" }} />
            </button>
            <button className="icon-btn" title="로그아웃" onClick={() => logout()}>
              <LogOut size={15} />
            </button>
          </>
        )}
      </header>

      <AccountDialog open={accountOpen} onOpenChange={setAccountOpen} />
    </>
  );
}
