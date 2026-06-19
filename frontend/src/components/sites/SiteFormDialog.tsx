import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Loader2, X } from "lucide-react";
import { LocationPicker } from "./LocationPicker";
import { v2 } from "@/api/v2";
import { useToast } from "@/components/ui/toast";
import { Modal } from "@/components/layout/primitives";
import type { SiteLocationPayload, SitePayload } from "@/types";

type Props = {
  open: boolean;
  onOpenChange: (v: boolean) => void;
  mode: "create" | "edit";
  site?: SitePayload | null;
  onSaved?: (siteId: string) => void;
};

/** 부지 생성/편집 — 디자인 .scrim/.dialog + 위치 검색·지도(LocationPicker). (Claude Design) */
export function SiteFormDialog({ open, onOpenChange, mode, site, onSaved }: Props) {
  const qc = useQueryClient();
  const toast = useToast();
  const [siteId, setSiteId] = useState("");
  const [siteName, setSiteName] = useState("");
  const [location, setLocation] = useState<SiteLocationPayload | null>(null);

  useEffect(() => {
    if (!open) return;
    if (mode === "edit" && site) {
      setSiteId(site.site_id);
      setSiteName(site.site_name);
      setLocation(site.location ?? null);
    } else {
      setSiteId("");
      setSiteName("");
      setLocation(null);
    }
    save.reset();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, mode, site]);

  const save = useMutation({
    mutationFn: () => {
      if (mode === "create") {
        return v2.createSite({ site_id: siteId, site_name: siteName, location });
      }
      return v2.updateSite(siteId, { site_name: siteName, location });
    },
    onSuccess: (saved) => {
      qc.invalidateQueries({ queryKey: ["sites"] });
      toast.success(mode === "create" ? "추가되었습니다" : "저장되었습니다");
      onOpenChange(false);
      onSaved?.(saved.site_id);
    },
  });

  const canSave = mode === "edit" ? !!siteName.trim() : !!siteId.trim();

  return (
    <Modal open={open} onClose={() => onOpenChange(false)} maxWidth={560}>
      <div className="dialog-head">
          <div>
            <div style={{ fontSize: 16, fontWeight: 500 }}>{mode === "create" ? "새 부지 추가" : "부지 편집"}</div>
            <div className="metaline" style={{ marginTop: 6, maxWidth: "46ch", lineHeight: 1.5 }}>
              {mode === "create"
                ? "부지 id(불변)와 이름, 위치를 지정하세요. 위치는 날씨 적재와 정밀 좌표에 쓰입니다."
                : "이름·위치를 수정합니다. 부지 id는 변경할 수 없습니다(카메라·데이터가 참조)."}
            </div>
          </div>
          <button className="icon-btn" onClick={() => onOpenChange(false)} aria-label="닫기"><X size={16} /></button>
        </div>

        <div className="dialog-body col" style={{ gap: 16 }}>
          <div className="grid g2">
            <div className="field">
              <label>부지 id {mode === "edit" && "(변경 불가)"}</label>
              <input className="input mono" value={siteId} onChange={(e) => setSiteId(e.target.value)} placeholder="site_gangnam" disabled={mode === "edit"} />
            </div>
            <div className="field">
              <label>부지 이름</label>
              <input className="input" value={siteName} onChange={(e) => setSiteName(e.target.value)} placeholder={siteId || "강남 교차로"} />
            </div>
          </div>

          <div className="field">
            <label>위치 (검색 또는 지도 클릭)</label>
            <LocationPicker value={location} onChange={setLocation} />
          </div>

          {save.isError && (
            <div className="warnbox">
              <h3>{mode === "create" ? "추가" : "저장"} 실패</h3>
              <p className="metaline" style={{ wordBreak: "break-all" }}>{(save.error as Error).message}</p>
            </div>
          )}

          <div className="row" style={{ justifyContent: "flex-end", gap: 8, marginTop: 4 }}>
            <button className="btn ghost" onClick={() => onOpenChange(false)}>취소</button>
            <button className="btn primary" disabled={!canSave || save.isPending} onClick={() => save.mutate()}>
              {save.isPending && <Loader2 size={15} className="animate-spin" />} {mode === "create" ? "추가" : "저장"}
            </button>
          </div>
        </div>
    </Modal>
  );
}
