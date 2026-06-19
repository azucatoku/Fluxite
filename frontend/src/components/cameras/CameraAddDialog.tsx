import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Loader2, X } from "lucide-react";
import { v2 } from "@/api/v2";
import { useToast } from "@/components/ui/toast";
import { Modal } from "@/components/layout/primitives";

type Props = {
  open: boolean;
  onOpenChange: (v: boolean) => void;
  onCreated?: (id: string) => void;
  siteId?: string;
  siteName?: string;
};

const INITIAL_FORM = {
  id: "",
  site_id: "default",
  site_name: "",
  name: "",
  source: "http://localhost:8001/stream",
  stream_origin: "",
};

/** 카메라 추가 — 디자인 .scrim/.dialog.sm. (Claude Design) */
export function CameraAddDialog({ open, onOpenChange, onCreated, siteId, siteName }: Props) {
  const qc = useQueryClient();
  const toast = useToast();
  const [form, setForm] = useState(INITIAL_FORM);
  const sitePinned = !!siteId;

  const create = useMutation({
    mutationFn: () => v2.createCamera(form),
    onSuccess: (cam) => {
      qc.invalidateQueries({ queryKey: ["cameras-full"] });
      toast.success("추가되었습니다");
      onOpenChange(false);
      onCreated?.(cam.id);
    },
  });

  useEffect(() => {
    if (!open) {
      setForm(INITIAL_FORM);
      create.reset();
    } else if (sitePinned) {
      setForm((f) => ({ ...f, site_id: siteId!, site_name: siteName ?? siteId! }));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, siteId, siteName]);

  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setForm({ ...form, [k]: e.target.value });

  return (
    <Modal open={open} onClose={() => onOpenChange(false)} sm>
      <div className="dialog-head">
        <div>
          <div style={{ fontSize: 16, fontWeight: 500 }}>카메라 추가</div>
            <div className="metaline" style={{ marginTop: 6, maxWidth: "40ch", lineHeight: 1.5 }}>
              보행자 선 3개(near/mid/far)는 placeholder 로 자동 생성됩니다. 추가 후 선 그리기 탭에서 즉시 교체하세요.
            </div>
          </div>
          <button className="icon-btn" onClick={() => onOpenChange(false)} aria-label="닫기"><X size={16} /></button>
        </div>

        <div className="dialog-body col" style={{ gap: 16 }}>
          <div className="field"><label>camera id (영문/숫자/_, 변경 불가)</label><input className="input mono" value={form.id} onChange={set("id")} placeholder="intersection_02" autoFocus /></div>
          <div className="field"><label>표시 이름</label><input className="input" value={form.name} onChange={set("name")} placeholder="동쪽 진입로" /></div>
          {sitePinned ? (
            <input className="input" disabled value={`부지: ${siteName ?? siteId} (${siteId})`} />
          ) : (
            <div className="grid g2">
              <div className="field"><label>site_id</label><input className="input mono" value={form.site_id} onChange={set("site_id")} /></div>
              <div className="field"><label>부지 이름</label><input className="input" value={form.site_name} onChange={set("site_name")} placeholder={form.site_id} /></div>
            </div>
          )}
          <div className="field"><label>엣지 source URL (/stream)</label><input className="input mono" value={form.source} onChange={set("source")} /></div>
          <div className="field"><label>stream_origin (참고용 — YouTube/RTSP 원본 URL)</label><input className="input mono" value={form.stream_origin} onChange={set("stream_origin")} placeholder="https://..." /></div>

          {create.isError && (
            <div className="warnbox">
              <h3>추가 실패</h3>
              <p className="metaline" style={{ wordBreak: "break-all" }}>{(create.error as Error).message}</p>
            </div>
          )}

          <div className="row" style={{ justifyContent: "flex-end", gap: 8, marginTop: 4 }}>
            <button className="btn ghost" onClick={() => onOpenChange(false)}>취소</button>
            <button className="btn primary" disabled={!form.id || !form.source || create.isPending} onClick={() => create.mutate()}>
              {create.isPending && <Loader2 size={15} className="animate-spin" />} 추가
            </button>
          </div>
        </div>
    </Modal>
  );
}
