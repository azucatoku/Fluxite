import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Check, Database, Loader2, Trash2 } from "lucide-react";
import { v2 } from "@/api/v2";
import { PageHead, FxBadge } from "@/components/layout/primitives";
import { useToast } from "@/components/ui/toast";
import { timeAgo } from "@/components/models/format";

/** DB 관리 (master 전용) — 적재 현황 + 정형 삭제. 임의 SQL 없음. (Claude Design) */
export default function DbAdmin() {
  const qc = useQueryClient();
  const toast = useToast();
  const statusQ = useQuery({ queryKey: ["db-status"], queryFn: v2.dbStatus, refetchInterval: 30_000 });
  const st = statusQ.data;

  const refetch = () => qc.invalidateQueries({ queryKey: ["db-status"] });
  const errToast = (e: unknown) => toast.error((e as Error).message.split("\n")[0]);

  const [removeCam, setRemoveCam] = useState("");
  const [removeConfirm, setRemoveConfirm] = useState("");
  const [before, setBefore] = useState("");
  const [olderConfirm, setOlderConfirm] = useState("");
  const [resetConfirm, setResetConfirm] = useState("");
  const [resetWeather, setResetWeather] = useState(false);
  const [resetBacktests, setResetBacktests] = useState(false);

  const removeMut = useMutation({
    mutationFn: ({ id, confirm }: { id: string; confirm: string }) => v2.dbRemoveCamera(id, confirm),
    onSuccess: (r) => {
      toast.success(`카메라 삭제됨 (${r.rows_deleted}행${r.config_removed ? " + 설정" : ""})`);
      if (!r.prometheus) toast.error("Prometheus 시리즈 삭제 실패 — 수동 확인 필요");
      setRemoveCam("");
      setRemoveConfirm("");
      refetch();
    },
    onError: errToast,
  });
  const olderMut = useMutation({
    mutationFn: () => v2.dbDeleteOlder({ before, scope: "all", confirm: olderConfirm }),
    onSuccess: (r) => {
      toast.success(`${r.rows_deleted}행 삭제됨`);
      setOlderConfirm("");
      refetch();
    },
    onError: errToast,
  });
  const resetMut = useMutation({
    mutationFn: () => v2.dbResetAll({ confirm: resetConfirm, include_weather: resetWeather, include_backtests: resetBacktests }),
    onSuccess: (r) => {
      toast.success(`초기화 완료 (${r.truncated.length}개 테이블)`);
      setResetConfirm("");
      refetch();
    },
    onError: errToast,
  });

  const activeCams = st?.sites.flatMap((s) => s.cameras) ?? [];

  return (
    <>
      <PageHead
        eyebrow="Admin · Database"
        title="DB 관리"
        sub={<>부지·카메라별 적재 현황과 정리 작업. <b className="sec">적재가 도는 중</b>이라 삭제해도 새 데이터는 계속 쌓입니다. 모든 삭제는 되돌릴 수 없습니다.</>}
      />

      {st && (
        <div className="row" style={{ gap: 10, marginBottom: 18, flexWrap: "wrap" }}>
          <FxBadge kind={st.prometheus_ok ? "ok" : "crit"}>
            {st.prometheus_ok ? <Check size={13} /> : <AlertTriangle size={13} />} Prometheus {st.prometheus_ok ? "정상" : "응답 없음"}
          </FxBadge>
          <span className="pill-tab">날씨 {st.weather_count.toLocaleString()}행</span>
          <span className="pill-tab">백테스트 {st.backtests_count.toLocaleString()}행</span>
        </div>
      )}

      {statusQ.isError ? (
        <div className="warnbox" style={{ marginBottom: 16 }}>
          <h3>현황 로드 실패</h3>
          <p className="metaline">현황을 불러오지 못했습니다.</p>
          <button className="btn ghost sm" style={{ marginTop: 10 }} onClick={() => refetch()}>다시 시도</button>
        </div>
      ) : statusQ.isLoading ? (
        <div className="metaline" style={{ padding: 20, display: "flex", gap: 8, alignItems: "center" }}>
          <Loader2 size={18} className="animate-spin" /> 불러오는 중…
        </div>
      ) : (
        <div className="grid g2" style={{ marginBottom: 16 }}>
          {st?.sites.map((s) => (
            <div key={s.site_id} className="card">
              <div className="card-title" style={{ fontSize: 15, marginBottom: 14 }}>
                <Database size={15} style={{ color: "var(--text-muted)" }} /> {s.site_name}{" "}
                <code className="metaline" style={{ fontWeight: 400 }}>{s.site_id}</code>
              </div>
              <table className="tbl">
                <thead>
                  <tr><th>카메라</th><th className="r">스냅샷</th><th className="r">OD</th><th className="r">이상</th><th className="r">예측</th><th className="r">최신</th></tr>
                </thead>
                <tbody>
                  {s.cameras.map((c) => (
                    <tr key={c.camera_id}>
                      <td>{c.name}</td>
                      <td className="r num">{c.snapshots.toLocaleString()}</td>
                      <td className="r num">{c.flows.toLocaleString()}</td>
                      <td className="r num" style={{ color: c.anomalies > 0 ? "var(--caution)" : "var(--text)" }}>{c.anomalies.toLocaleString()}</td>
                      <td className="r num">{c.predictions.toLocaleString()}</td>
                      <td className="r metaline">{timeAgo(c.latest_ts)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ))}
        </div>
      )}

      {st && st.orphans.length > 0 && (
        <div className="warnbox" style={{ marginBottom: 16, borderColor: "rgba(245,165,36,.4)", background: "rgba(245,165,36,.06)" }}>
          <h3 style={{ color: "var(--caution)" }}><AlertTriangle size={16} /> 고아 데이터 ({st.orphans.length})</h3>
          <p className="metaline" style={{ marginBottom: 12 }}>설정(cameras.json)에 없는데 데이터가 남은 카메라. 정리하면 데이터·Prometheus 시리즈를 제거합니다.</p>
          <div className="col" style={{ gap: 8 }}>
            {st.orphans.map((o) => (
              <div key={o.camera_id} className="spread" style={{ background: "var(--bg)", border: "1px solid var(--border)", borderRadius: "var(--r-md)", padding: "10px 12px", flexWrap: "wrap", gap: 8 }}>
                <span className="num">{o.camera_id}</span>
                <span className="metaline">스냅샷 {o.snapshots} · OD {o.flows} · 이상 {o.anomalies} · 예측 {o.predictions}</span>
                <button className="btn ghost sm" disabled={removeMut.isPending} onClick={() => { if (window.confirm(`고아 데이터 '${o.camera_id}' 를 삭제할까요?`)) removeMut.mutate({ id: o.camera_id, confirm: o.camera_id }); }}>
                  <Trash2 size={13} /> 정리
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="grid g2" style={{ marginBottom: 16 }}>
        <div className="card">
          <div className="card-title" style={{ fontSize: 15, marginBottom: 8 }}>카메라 완전 삭제</div>
          <p className="metaline" style={{ marginBottom: 14 }}>설정 + 데이터 + Prometheus 를 한 번에 제거(활성 카메라). 마지막 카메라는 불가.</p>
          <select className="site-select" value={removeCam} onChange={(e) => { setRemoveCam(e.target.value); setRemoveConfirm(""); }}>
            <option value="">카메라 선택</option>
            {activeCams.map((c) => <option key={c.camera_id} value={c.camera_id}>{c.name} ({c.camera_id})</option>)}
          </select>
          {removeCam && (
            <div className="row" style={{ gap: 10, marginTop: 12, flexWrap: "wrap" }}>
              <input className="input mono" value={removeConfirm} onChange={(e) => setRemoveConfirm(e.target.value)} placeholder={`확인: ${removeCam}`} style={{ maxWidth: 220 }} />
              <button className="btn danger sm" disabled={removeConfirm !== removeCam || removeMut.isPending} onClick={() => removeMut.mutate({ id: removeCam, confirm: removeConfirm })}>
                <Trash2 size={13} /> 삭제
              </button>
            </div>
          )}
        </div>

        <div className="card">
          <div className="card-title" style={{ fontSize: 15, marginBottom: 8 }}>기간 이전 삭제 (전체)</div>
          <p className="metaline" style={{ marginBottom: 14 }}>지정 시각 이전의 모든 카메라 적재 행을 삭제(PG). Prometheus 는 별도(전체 초기화 사용).</p>
          <input className="input mono" type="datetime-local" value={before} onChange={(e) => setBefore(e.target.value)} style={{ maxWidth: 240 }} />
          <div className="row" style={{ gap: 10, marginTop: 12, flexWrap: "wrap" }}>
            <span className="metaline">확인: <code style={{ color: "var(--critical)" }}>DELETE</code></span>
            <input className="input mono" value={olderConfirm} onChange={(e) => setOlderConfirm(e.target.value)} placeholder="DELETE" style={{ width: 130 }} />
            <button className="btn danger sm" disabled={!before || olderConfirm !== "DELETE" || olderMut.isPending} onClick={() => olderMut.mutate()}>삭제</button>
          </div>
        </div>
      </div>

      <div className="warnbox">
        <h3><AlertTriangle size={16} /> 전체 초기화</h3>
        <p className="metaline" style={{ marginBottom: 16, lineHeight: 1.6 }}>
          모든 적재 테이블(스냅샷·OD·이상·예측)과 Prometheus crosswalk_* 를 비웁니다. 사용자 데이터는 영향 없음 · <b style={{ color: "var(--critical)" }}>되돌릴 수 없습니다.</b>
        </p>
        <div className="row" style={{ gap: 18, marginBottom: 16, flexWrap: "wrap" }}>
          <label className="row" style={{ gap: 7, cursor: "pointer" }}>
            <input type="checkbox" checked={resetWeather} onChange={(e) => setResetWeather(e.target.checked)} style={{ accentColor: "var(--critical)", width: 15, height: 15 }} />
            <span style={{ fontSize: 13 }}>날씨도 초기화</span>
          </label>
          <label className="row" style={{ gap: 7, cursor: "pointer" }}>
            <input type="checkbox" checked={resetBacktests} onChange={(e) => setResetBacktests(e.target.checked)} style={{ accentColor: "var(--critical)", width: 15, height: 15 }} />
            <span style={{ fontSize: 13 }}>백테스트도 초기화</span>
          </label>
        </div>
        <div className="row" style={{ gap: 10, flexWrap: "wrap" }}>
          <span className="metaline">확인: <code style={{ color: "var(--critical)" }}>RESET</code></span>
          <input className="input mono" value={resetConfirm} onChange={(e) => setResetConfirm(e.target.value)} placeholder="RESET" style={{ width: 140 }} />
          <button className="btn danger" disabled={resetConfirm !== "RESET" || resetMut.isPending} onClick={() => resetMut.mutate()}>
            {resetMut.isPending ? <Loader2 size={15} className="animate-spin" /> : <Trash2 size={15} />} 전체 초기화
          </button>
        </div>
      </div>
    </>
  );
}
