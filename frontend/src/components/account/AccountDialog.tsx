import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2, ShieldAlert, UserX, X } from "lucide-react";
import { v2 } from "@/api/v2";
import { FxBadge, Modal } from "@/components/layout/primitives";
import { initials } from "@/lib/utils";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/components/ui/toast";
import { ROLE_LABEL, ROLE_LEVEL } from "@/lib/roles";
import type { Role } from "@/types";

type Props = { open: boolean; onOpenChange: (open: boolean) => void };

/** 내 계정 — 헤더에서 여는 모달(.scrim/.dialog 블러). 프로필·권한 + 상승 요청 + 탈퇴. (Claude Design) */
export function AccountDialog({ open, onOpenChange }: Props) {
  const qc = useQueryClient();
  const toast = useToast();
  const { logout } = useAuth();
  const accountQ = useQuery({ queryKey: ["account"], queryFn: v2.getAccount, enabled: open });
  const me = accountQ.data;

  const [target, setTarget] = useState<Role | "">("");
  const [confirmText, setConfirmText] = useState("");

  const close = () => {
    setConfirmText("");
    setTarget("");
    onOpenChange(false);
  };

  const reqMut = useMutation({
    mutationFn: (role: Role | null) => v2.requestRole(role),
    onSuccess: (_, role) => {
      qc.invalidateQueries({ queryKey: ["account"] });
      setTarget("");
      toast.success(role ? "권한 상승을 요청했습니다" : "요청을 취소했습니다");
    },
    onError: (e) => toast.error((e as Error).message.split("\n")[0]),
  });

  const delMut = useMutation({
    mutationFn: () => v2.deleteAccount(),
    onSuccess: async () => {
      toast.success("탈퇴되었습니다");
      onOpenChange(false);
      await logout();
    },
    onError: (e) => toast.error((e as Error).message.split("\n")[0]),
  });

  const higherRoles = me
    ? (["admin", "master"] as Role[]).filter((r) => ROLE_LEVEL[r] > ROLE_LEVEL[me.role])
    : [];

  if (!open) return null;

  const rows: [string, string][] = me
    ? [
        ["권한", ROLE_LABEL[me.role]],
        ["가입", fmt(me.created_at)],
        ["최근 로그인", fmt(me.last_login_at)],
        ["이메일 경고", me.email_alerts ? "수신" : "꺼짐"],
        ...(me.role === "viewer"
          ? ([["접근 부지", me.assigned_site_ids.length ? me.assigned_site_ids.join(", ") : "배정 대기"]] as [string, string][])
          : []),
      ]
    : [];

  return (
    <Modal open={open} onClose={close} maxWidth={640}>
      <div className="dialog-head">
          <div>
            <div style={{ fontSize: 17, fontWeight: 500 }}>내 계정</div>
            <div className="metaline" style={{ marginTop: 6 }}>프로필 정보는 Google 계정에서 관리됩니다.</div>
          </div>
          <button className="icon-btn" onClick={close} aria-label="닫기"><X size={16} /></button>
        </div>

        <div className="dialog-body col" style={{ gap: 12 }}>
          {accountQ.isLoading || !me ? (
            <div className="metaline" style={{ height: 180, display: "grid", placeItems: "center" }}>
              <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}><Loader2 size={18} className="animate-spin" /> 불러오는 중…</span>
            </div>
          ) : (
            <>
              {/* 프로필 + 정보 */}
              <div className="card" style={{ background: "var(--bg)", padding: 16 }}>
                <div className="spread" style={{ marginBottom: 4 }}>
                  <div className="row" style={{ gap: 12, minWidth: 0 }}>
                    {me.picture ? (
                      <img src={me.picture} alt="" referrerPolicy="no-referrer" style={{ width: 38, height: 38, borderRadius: 99 }} />
                    ) : (
                      <span className="avatar" style={{ width: 38, height: 38, fontSize: 14 }}>{initials(me.name, me.email)}</span>
                    )}
                    <div style={{ minWidth: 0 }}>
                      <div style={{ fontWeight: 500, fontSize: 15, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{me.name || me.email}</div>
                      <div className="metaline" style={{ marginTop: 2, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{me.email}</div>
                    </div>
                  </div>
                  <span className="role-tag" style={{ flex: "none" }}>{ROLE_LABEL[me.role]}</span>
                </div>
                <div className="divider" style={{ margin: "12px 0 2px" }} />
                {rows.map(([k, v], i) => (
                  <div key={i} className="spread" style={{ padding: "8px 0", borderTop: i ? "1px solid var(--border)" : "none" }}>
                    <span className="sec" style={{ fontSize: 13 }}>{k}</span>
                    <span className={`num ${k === "권한" ? "" : "sec"}`} style={k === "권한" ? { fontWeight: 600 } : { fontSize: 13 }}>{v}</span>
                  </div>
                ))}
              </div>

              {/* 권한 상승 요청 */}
              <div className="card" style={{ background: "var(--bg)", padding: "13px 16px" }}>
                {me.requested_role ? (
                  <div className="spread" style={{ flexWrap: "wrap", gap: 10 }}>
                    <span style={{ fontSize: 13.5 }}>
                      <FxBadge kind="caution">{ROLE_LABEL[me.requested_role]}</FxBadge> 요청 접수 — 마스터 승인 대기.
                    </span>
                    <button className="btn ghost sm" disabled={reqMut.isPending} onClick={() => reqMut.mutate(null)}>요청 취소</button>
                  </div>
                ) : higherRoles.length === 0 ? (
                  <div className="spread">
                    <span style={{ fontSize: 13.5, fontWeight: 500 }}>권한 상승 요청</span>
                    <span className="metaline">이미 최고 권한(마스터)입니다.</span>
                  </div>
                ) : (
                  <div className="col" style={{ gap: 10 }}>
                    <span style={{ fontSize: 13.5, fontWeight: 500 }}>권한 상승 요청</span>
                    <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
                      <select className="site-select" style={{ width: 180 }} value={target} onChange={(e) => setTarget(e.target.value as Role)}>
                        <option value="">요청할 권한 선택</option>
                        {higherRoles.map((r) => <option key={r} value={r}>{ROLE_LABEL[r]}</option>)}
                      </select>
                      <button className="btn primary sm" disabled={!target || reqMut.isPending} onClick={() => target && reqMut.mutate(target)}>
                        {reqMut.isPending ? <Loader2 size={14} className="animate-spin" /> : null} 요청
                      </button>
                    </div>
                    <span className="metaline">마스터가 사용자 관리에서 승인하면 권한이 올라갑니다.</span>
                  </div>
                )}
              </div>

              {/* 탈퇴 */}
              <div className="warnbox" style={{ background: "var(--bg)" }}>
                <h3><ShieldAlert size={16} /> 계정 탈퇴</h3>
                <p className="metaline" style={{ marginBottom: 12, lineHeight: 1.6 }}>
                  탈퇴 시 계정과 사이트 배정이 삭제되며 되돌릴 수 없습니다. 재로그인하면 권한 없는 신규 계정이 됩니다.
                </p>
                <div className="row" style={{ gap: 10, flexWrap: "wrap" }}>
                  <input className="input" placeholder='확인하려면 "탈퇴" 입력' value={confirmText} onChange={(e) => setConfirmText(e.target.value)} style={{ flex: 1, maxWidth: 220 }} />
                  <button className="btn danger" disabled={confirmText !== "탈퇴" || delMut.isPending} onClick={() => delMut.mutate()}>
                    {delMut.isPending ? <Loader2 size={15} className="animate-spin" /> : <UserX size={15} />} 탈퇴
                  </button>
                </div>
              </div>
            </>
          )}
        </div>
    </Modal>
  );
}


function fmt(s?: string | null): string {
  if (!s) return "—";
  return new Date(s).toLocaleString("ko-KR");
}
