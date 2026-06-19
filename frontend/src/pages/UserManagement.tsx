import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2, Save, Trash2 } from "lucide-react";
import { v2 } from "@/api/v2";
import { PageHead, FxBadge } from "@/components/layout/primitives";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/components/ui/toast";
import { ROLES, ROLE_LABEL } from "@/lib/roles";
import { initials } from "@/lib/utils";
import type { ManagedUser, Role } from "@/types";

/** master 전용 — 사용자 역할·사이트 배정 관리. (Claude Design) */
export default function UserManagement() {
  const { user: me } = useAuth();
  const qc = useQueryClient();
  const usersQ = useQuery({ queryKey: ["users"], queryFn: v2.listUsers });
  const sitesQ = useQuery({ queryKey: ["sites"], queryFn: v2.sites });
  const allSites = sitesQ.data ?? [];

  return (
    <>
      <PageHead
        eyebrow="Admin · Users"
        title="사용자 관리"
        sub="역할(마스터/관리자/뷰어)과 뷰어의 접근 사이트를 배정합니다."
        aside=".env 고정 이메일의 역할은 재로그인 시 .env 값으로 복원"
      />

      <div className="card" style={{ background: "var(--bg)", marginBottom: 14 }}>
        <div style={{ fontWeight: 500, marginBottom: 6, fontSize: 13 }}>역할 안내</div>
        <ul className="metaline" style={{ lineHeight: 1.9, listStyle: "none", padding: 0, margin: 0 }}>
          <li>· <b className="sec">마스터</b> — 인원 관리(권한·사이트 배정) + 전 사이트 + 모든 설정</li>
          <li>· <b className="sec">관리자</b> — 카메라·사이트·모델 설정 + 전 사이트</li>
          <li>· <b className="sec">뷰어</b> — 배정된 사이트만 조회(읽기 전용)</li>
        </ul>
      </div>

      {usersQ.isLoading ? (
        <div className="metaline" style={{ padding: 12 }}><Loader2 size={18} className="animate-spin" /></div>
      ) : (
        <div className="col" style={{ gap: 14 }}>
          {(usersQ.data ?? []).map((u) => (
            <UserRow
              key={u.id}
              user={u}
              sites={allSites}
              selfId={me?.id ?? -1}
              onChanged={() => qc.invalidateQueries({ queryKey: ["users"] })}
            />
          ))}
          <div className="metaline" style={{ paddingLeft: 4 }}>새 사용자가 로그인하면 이 목록 아래에 행으로 추가됩니다.</div>
        </div>
      )}
    </>
  );
}

function UserRow({
  user,
  sites,
  selfId,
  onChanged,
}: {
  user: ManagedUser;
  sites: { site_id: string; site_name: string }[];
  selfId: number;
  onChanged: () => void;
}) {
  const toast = useToast();
  const [role, setRole] = useState<Role>(user.role);
  const [siteIds, setSiteIds] = useState<string[]>(user.assigned_site_ids);
  const [emailAlerts, setEmailAlerts] = useState<boolean>(user.email_alerts);

  useEffect(() => {
    setRole(user.role);
    setSiteIds(user.assigned_site_ids);
    setEmailAlerts(user.email_alerts);
  }, [user.id, user.role, user.email_alerts, JSON.stringify(user.assigned_site_ids)]); // eslint-disable-line react-hooks/exhaustive-deps

  const save = useMutation({
    mutationFn: () => v2.updateUser(user.id, { role, site_ids: siteIds, email_alerts: emailAlerts }),
    onSuccess: () => {
      toast.success("저장되었습니다");
      onChanged();
    },
    onError: (e) => toast.error((e as Error).message.split("\n")[0]),
  });
  const del = useMutation({
    mutationFn: () => v2.deleteUser(user.id),
    onSuccess: () => {
      toast.success("삭제되었습니다");
      onChanged();
    },
    onError: (e) => toast.error((e as Error).message.split("\n")[0]),
  });

  const dirty =
    role !== user.role ||
    emailAlerts !== user.email_alerts ||
    JSON.stringify([...siteIds].sort()) !== JSON.stringify([...user.assigned_site_ids].sort());
  const isSelf = user.id === selfId;
  const sitesDisabled = role !== "viewer";
  const pending = user.role === "viewer" && user.assigned_site_ids.length === 0;

  const toggle = (sid: string) =>
    setSiteIds((prev) => (prev.includes(sid) ? prev.filter((s) => s !== sid) : [...prev, sid]));

  return (
    <div className="card" style={dirty ? { borderColor: "var(--caution)" } : undefined}>
      <div className="user-row">
        {/* 아바타 + 이름 + email */}
        <div className="row" style={{ gap: 12, alignItems: "center", minWidth: 0 }}>
          {user.picture ? (
            <img src={user.picture} alt="" referrerPolicy="no-referrer" style={{ width: 38, height: 38, borderRadius: 99, flex: "none" }} />
          ) : (
            <span className="avatar" style={{ width: 38, height: 38, fontSize: 14, flex: "none" }}>{initials(user.name, user.email)}</span>
          )}
          <div style={{ minWidth: 0 }}>
            <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
              <span style={{ fontWeight: 500, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{user.name || user.email}</span>
              {isSelf && <span className="pill-tab">나</span>}
              {user.requested_role && <FxBadge kind="caution">요청 {ROLE_LABEL[user.requested_role]}</FxBadge>}
              {pending && <FxBadge kind="crit">배정 필요</FxBadge>}
            </div>
            <div className="metaline" style={{ marginTop: 3, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{user.email}</div>
          </div>
        </div>

        {/* 역할 + 이메일 경고 */}
        <div className="col" style={{ gap: 8 }}>
          <span className="metaline">역할{isSelf && " · 본인은 변경 불가"}</span>
          <select className="site-select" value={role} disabled={isSelf} onChange={(e) => setRole(e.target.value as Role)} style={{ maxWidth: 180 }}>
            {ROLES.map((r) => <option key={r} value={r}>{ROLE_LABEL[r]}</option>)}
          </select>
          <label style={{ display: "flex", gap: 8, alignItems: "center", cursor: "pointer", fontSize: 13 }}>
            <input type="checkbox" checked={emailAlerts} onChange={(e) => setEmailAlerts(e.target.checked)} style={{ accentColor: "var(--accent)", width: 15, height: 15 }} />
            이상감지 이메일 수신
          </label>
        </div>

        {/* 접근 사이트 */}
        <div className="col" style={{ gap: 8 }}>
          <span className="metaline">접근 사이트{sitesDisabled && " · 마스터·관리자는 전 사이트"}</span>
          {sites.length === 0 && <span className="metaline">사이트 없음</span>}
          {sites.map((s) => (
            <label key={s.site_id} style={{ display: "flex", gap: 8, alignItems: "center", fontSize: 13, opacity: sitesDisabled ? 0.5 : 1, cursor: sitesDisabled ? "default" : "pointer" }}>
              <input type="checkbox" checked={!sitesDisabled && siteIds.includes(s.site_id)} disabled={sitesDisabled} onChange={() => toggle(s.site_id)} style={{ width: 14, height: 14 }} />
              {s.site_name}
            </label>
          ))}
        </div>

        {/* 저장 + 삭제 */}
        <div className="col" style={{ gap: 8, justifySelf: "end", alignItems: "flex-end" }}>
          <button className="btn primary" disabled={!dirty || save.isPending} onClick={() => save.mutate()}>
            {save.isPending ? <Loader2 size={15} className="animate-spin" /> : <Save size={15} />} 저장
          </button>
          {!isSelf && (
            <button
              className="btn danger sm"
              disabled={del.isPending}
              onClick={() => {
                if (confirm(`${user.email} 계정을 강제 탈퇴시킬까요? 되돌릴 수 없습니다.`)) del.mutate();
              }}
            >
              <Trash2 size={14} /> 강제 탈퇴
            </button>
          )}
        </div>
      </div>

      {(save.isError || del.isError) && (
        <p className="metaline" style={{ color: "var(--critical)", marginTop: 10, wordBreak: "break-all" }}>
          {((save.error || del.error) as Error)?.message}
        </p>
      )}
    </div>
  );
}

