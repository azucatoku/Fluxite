import { useEffect, useState, type ReactNode } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, XCircle, Loader2, Trash2, Save, Network } from "lucide-react";
import { v2 } from "@/api/v2";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/components/ui/toast";
import type { CameraDetail, TestConnectionResult } from "@/types";

type Props = {
  camera: CameraDetail;
  totalCameras: number;
};

/** 카메라 정보 탭 — 메타 편집 + 저장/엣지 테스트/삭제. (Claude Design) */
export function CameraInfoTab({ camera, totalCameras }: Props) {
  const qc = useQueryClient();
  const { isAdmin } = useAuth();
  const toast = useToast();
  const [draft, setDraft] = useState({
    site_id: camera.site_id,
    site_name: camera.site_name,
    name: camera.name,
    source: camera.source,
    stream_origin: camera.stream_origin,
  });

  useEffect(() => {
    setDraft({
      site_id: camera.site_id,
      site_name: camera.site_name,
      name: camera.name,
      source: camera.source,
      stream_origin: camera.stream_origin,
    });
  }, [camera.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const update = useMutation({
    mutationFn: () => v2.updateCamera(camera.id, draft),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["cameras-full"] });
      toast.success("저장되었습니다");
    },
  });
  const del = useMutation({
    mutationFn: () => v2.deleteCamera(camera.id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["cameras-full"] });
      toast.success("삭제되었습니다");
    },
  });
  const test = useMutation<TestConnectionResult>({ mutationFn: () => v2.testConnection(camera.id) });

  const set = (k: keyof typeof draft) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setDraft({ ...draft, [k]: e.target.value });

  const dirty =
    draft.site_id !== camera.site_id ||
    draft.site_name !== camera.site_name ||
    draft.name !== camera.name ||
    draft.source !== camera.source ||
    draft.stream_origin !== camera.stream_origin;

  return (
    <div>
      <div className="grid g2">
        <div className="field"><label>camera id (불변)</label><input className="input mono" value={camera.id} disabled /></div>
        <div className="field"><label>표시 이름</label><input className="input" value={draft.name} onChange={set("name")} placeholder={camera.id} /></div>
        <div className="field"><label>site_id</label><input className="input mono" value={draft.site_id} onChange={set("site_id")} /></div>
        <div className="field"><label>부지 이름</label><input className="input" value={draft.site_name} onChange={set("site_name")} /></div>
      </div>
      <div className="field" style={{ marginTop: 16 }}>
        <label>엣지 source URL</label>
        <input className="input mono" value={draft.source} onChange={set("source")} placeholder="http://localhost:8001/stream" />
      </div>
      <div className="field" style={{ marginTop: 16 }}>
        <label>stream_origin (원본 URL — 참고용)</label>
        <input className="input mono" value={draft.stream_origin} onChange={set("stream_origin")} placeholder="https://www.youtube.com/watch?v=..." />
      </div>

      <div className="spread" style={{ marginTop: 22 }}>
        <div className="row">
          <button className="btn primary" onClick={() => update.mutate()} disabled={!dirty || update.isPending || !isAdmin}>
            {update.isPending ? <Loader2 size={15} className="animate-spin" /> : <Save size={15} />} 저장
          </button>
          <button className="btn" onClick={() => test.mutate()} disabled={test.isPending}>
            {test.isPending ? <Loader2 size={15} className="animate-spin" /> : <Network size={15} />} 엣지 연결 테스트
          </button>
        </div>
        <button
          className="btn danger"
          onClick={() => {
            if (totalCameras <= 1) {
              alert("마지막 카메라는 삭제할 수 없습니다.");
              return;
            }
            if (confirm(`'${camera.id}' 카메라를 삭제하시겠습니까?`)) del.mutate();
          }}
          disabled={del.isPending || totalCameras <= 1 || !isAdmin}
        >
          <Trash2 size={15} /> 삭제
        </button>
      </div>

      {update.isError && (
        <div className="warnbox" style={{ marginTop: 14 }}>
          <h3>저장 실패</h3>
          <p className="metaline" style={{ wordBreak: "break-all" }}>{String((update.error as Error).message)}</p>
        </div>
      )}
      {test.data && <TestResult result={test.data} />}

      <div className="divider" />
      <p className="metaline">
        <code>cameras.json</code> 은 저장 시 Pydantic 재검증 후 atomic rename — 적용은 <b className="sec">비전 런너 재시작</b> 후.
      </p>
    </div>
  );
}

function TestResult({ result }: { result: TestConnectionResult }) {
  const ok = result.ok;
  return (
    <div
      style={{
        marginTop: 14,
        border: `1px solid ${ok ? "rgba(77,171,247,.3)" : "rgba(255,77,94,.35)"}`,
        background: ok ? "var(--ok-bg)" : "var(--critical-bg)",
        borderRadius: "var(--r-md)",
        padding: "12px 14px",
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13, fontWeight: 500, color: ok ? "var(--ok)" : "var(--critical)" }}>
        {ok ? <CheckCircle2 size={15} /> : <XCircle size={15} />}
        {ok ? `엣지 연결 OK (${result.elapsed_ms} ms)` : "엣지 연결 실패"}
      </div>
      <div className="metaline" style={{ marginTop: 6, wordBreak: "break-all" }}>{result.url}</div>
      {ok && result.info ? (
        <pre
          className="num"
          style={{ marginTop: 8, background: "var(--bg)", border: "1px solid var(--border)", borderRadius: "var(--r-sm)", padding: 8, fontSize: 10, maxHeight: 160, overflow: "auto" }}
        >
          {JSON.stringify(result.info, null, 2) as ReactNode}
        </pre>
      ) : !ok ? (
        <div className="metaline" style={{ marginTop: 4 }}>{result.error}</div>
      ) : null}
    </div>
  );
}
