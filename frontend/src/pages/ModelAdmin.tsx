import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Box, Loader2, Trash2, Upload } from "lucide-react";
import { v2 } from "@/api/v2";
import { PageHead, FxBadge } from "@/components/layout/primitives";
import { useToast } from "@/components/ui/toast";

/** 모델 관리 (master 전용) — YOLO 가중치 목록·업로드·카메라 할당. 런너 재시작 후 적용. (Claude Design) */
export default function ModelAdmin() {
  const qc = useQueryClient();
  const toast = useToast();
  const fileRef = useRef<HTMLInputElement>(null);
  const infoQ = useQuery({ queryKey: ["model-files"], queryFn: v2.listModelFiles });
  const info = infoQ.data;

  const refetch = () => qc.invalidateQueries({ queryKey: ["model-files"] });
  const errToast = (e: unknown) => toast.error((e as Error).message.split("\n")[0]);

  const [scope, setScope] = useState<"all" | "site" | "camera">("all");
  const [siteId, setSiteId] = useState("");
  const [cameraId, setCameraId] = useState("");
  const [personName, setPersonName] = useState("");
  const [vehicleName, setVehicleName] = useState("");

  const uploadMut = useMutation({
    mutationFn: (file: File) => v2.uploadModel(file),
    onSuccess: (r) => {
      toast.success(`업로드됨: ${r.name} (${r.size_mb}MB)`);
      refetch();
    },
    onError: errToast,
  });
  const deleteMut = useMutation({
    mutationFn: (name: string) => v2.deleteModelFile(name),
    onSuccess: () => {
      toast.success("삭제되었습니다");
      refetch();
    },
    onError: errToast,
  });
  const assignMut = useMutation({
    mutationFn: () => {
      const cams = info?.cameras ?? [];
      const ids =
        scope === "all"
          ? cams.map((c) => c.camera_id)
          : scope === "site"
            ? cams.filter((c) => c.site_id === siteId).map((c) => c.camera_id)
            : [cameraId];
      return v2.assignModel({ camera_ids: ids, person_name: personName || undefined, vehicle_name: vehicleName || undefined });
    },
    onSuccess: (r) => {
      toast.success(`${r.assigned.length}개 카메라에 적용됨 (런너 재시작 후 반영)`);
      refetch();
    },
    onError: errToast,
  });

  const files = info?.files ?? [];
  const cameras = info?.cameras ?? [];
  const usedNames = new Set(cameras.flatMap((c) => [c.person_name, c.vehicle_name]));
  const siteIds = Array.from(new Set(cameras.map((c) => c.site_id)));
  const assignCount =
    scope === "all" ? cameras.length : scope === "site" ? cameras.filter((c) => c.site_id === siteId).length : cameraId ? 1 : 0;

  const head = (
    <PageHead
      eyebrow="Admin · Models"
      title="모델 관리"
      sub="YOLO 가중치(.pt)를 업로드하고 카메라에 할당합니다. 적용은 비전 런너 재시작 후 · 신뢰할 수 있는 가중치만 업로드하세요(모델 파일은 코드 실행 위험)."
    />
  );

  if (infoQ.isError) {
    return (
      <>
        {head}
        <div className="warnbox">
          <h3>모델 정보 로드 실패</h3>
          <p className="metaline">모델 정보를 불러오지 못했습니다.</p>
          <button className="btn ghost sm" style={{ marginTop: 10 }} onClick={() => refetch()}>다시 시도</button>
        </div>
      </>
    );
  }
  if (infoQ.isLoading) {
    return (
      <>
        {head}
        <div className="metaline" style={{ padding: 20, display: "flex", gap: 8, alignItems: "center" }}>
          <Loader2 size={18} className="animate-spin" /> 불러오는 중…
        </div>
      </>
    );
  }

  return (
    <>
      {head}

      <div className="grid g2" style={{ marginBottom: 16, alignItems: "stretch" }}>
        {/* 가용 모델 */}
        <div className="card" style={{ display: "flex", flexDirection: "column" }}>
          <div className="card-head">
            <div className="card-title">가용 모델 (models/)</div>
            <input ref={fileRef} type="file" accept=".pt" style={{ display: "none" }} onChange={(e) => { const f = e.target.files?.[0]; if (f) uploadMut.mutate(f); e.target.value = ""; }} />
            <button className="btn primary" disabled={uploadMut.isPending} onClick={() => fileRef.current?.click()}>
              {uploadMut.isPending ? <Loader2 size={15} className="animate-spin" /> : <Upload size={15} />} 업로드 (.pt)
            </button>
          </div>
          <div className="col" style={{ gap: 10, flex: 1 }}>
            {files.length === 0 ? (
              <div className="metaline">모델 파일이 없습니다.</div>
            ) : (
              files.map((f) => {
                const inUse = usedNames.has(f.name);
                return (
                  <div key={f.name} className="spread" style={{ background: "var(--bg)", border: "1px solid var(--border)", borderRadius: "var(--r-md)", padding: "13px 15px" }}>
                    <div className="row" style={{ gap: 10, minWidth: 0 }}>
                      <Box size={16} style={{ color: "var(--text-muted)", flex: "none" }} />
                      <span className="num" style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{f.name}</span>
                      {inUse && <FxBadge kind="ok">사용 중</FxBadge>}
                    </div>
                    <div className="row" style={{ gap: 14, flex: "none" }}>
                      <span className="metaline">{f.size_mb}MB</span>
                      <button
                        className="icon-btn"
                        style={{ width: 28, height: 28 }}
                        disabled={inUse || deleteMut.isPending}
                        title={inUse ? "사용 중인 모델은 삭제 불가" : "삭제"}
                        onClick={() => { if (window.confirm(`'${f.name}' 삭제?`)) deleteMut.mutate(f.name); }}
                      >
                        <Trash2 size={14} />
                      </button>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>

        {/* 모델 할당 */}
        <div className="card" style={{ display: "flex", flexDirection: "column" }}>
          <div className="card-title" style={{ marginBottom: 18 }}>모델 할당</div>
          <div className="col" style={{ gap: 14 }}>
            <div className="row" style={{ gap: 14 }}>
              <span className="metaline" style={{ width: 50 }}>대상</span>
              <select className="site-select" style={{ flex: 1 }} value={scope} onChange={(e) => { setScope(e.target.value as typeof scope); setSiteId(""); setCameraId(""); }}>
                <option value="all">전체 카메라</option>
                <option value="site">특정 부지</option>
                <option value="camera">특정 카메라</option>
              </select>
            </div>
            {scope === "site" && (
              <div className="row" style={{ gap: 14 }}>
                <span className="metaline" style={{ width: 50 }}>부지</span>
                <select className="site-select" style={{ flex: 1 }} value={siteId} onChange={(e) => setSiteId(e.target.value)}>
                  <option value="">부지 선택</option>
                  {siteIds.map((s) => <option key={s} value={s}>{s}</option>)}
                </select>
              </div>
            )}
            {scope === "camera" && (
              <div className="row" style={{ gap: 14 }}>
                <span className="metaline" style={{ width: 50 }}>카메라</span>
                <select className="site-select" style={{ flex: 1 }} value={cameraId} onChange={(e) => setCameraId(e.target.value)}>
                  <option value="">카메라 선택</option>
                  {cameras.map((c) => <option key={c.camera_id} value={c.camera_id}>{c.name} ({c.camera_id})</option>)}
                </select>
              </div>
            )}
            <div className="row" style={{ gap: 14 }}>
              <span className="metaline" style={{ width: 50 }}>보행자</span>
              <ModelSelect value={personName} onChange={setPersonName} options={files.map((f) => f.name)} />
            </div>
            <div className="row" style={{ gap: 14 }}>
              <span className="metaline" style={{ width: 50 }}>차량</span>
              <ModelSelect value={vehicleName} onChange={setVehicleName} options={files.map((f) => f.name)} />
            </div>
          </div>
          <div style={{ flex: 1, minHeight: 14 }} />
          <div className="row" style={{ marginTop: 18, gap: 12, flexWrap: "wrap" }}>
            <button className="btn primary" disabled={assignCount === 0 || (!personName && !vehicleName) || assignMut.isPending} onClick={() => assignMut.mutate()}>
              {assignMut.isPending ? <Loader2 size={15} className="animate-spin" /> : null} {assignCount}개 카메라에 적용
            </button>
            <span className="metaline">변경하지 않을 항목은 비워 두세요.</span>
          </div>
        </div>
      </div>

      {/* 카메라별 현재 모델 */}
      <div className="card">
        <div className="card-title" style={{ marginBottom: 14 }}>카메라별 현재 모델</div>
        <table className="tbl">
          <thead>
            <tr><th>카메라</th><th>부지</th><th>보행자 모델</th><th>차량 모델</th></tr>
          </thead>
          <tbody>
            {cameras.map((c) => (
              <tr key={c.camera_id}>
                <td>{c.name}</td>
                <td className="num sec">{c.site_id}</td>
                <td className="num">{c.person_name}</td>
                <td className="num">{c.vehicle_name}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

function ModelSelect({ value, onChange, options }: { value: string; onChange: (v: string) => void; options: string[] }) {
  return (
    <select className="site-select" style={{ flex: 1, fontFamily: "var(--font-mono)" }} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">변경 안 함</option>
      {options.map((o) => <option key={o} value={o}>{o}</option>)}
    </select>
  );
}
