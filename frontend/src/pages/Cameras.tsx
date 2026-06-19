import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { v2 } from "@/api/v2";
import { CameraList } from "@/components/cameras/CameraList";
import { CameraInfoTab } from "@/components/cameras/CameraInfoTab";
import { LineEditorTab } from "@/components/cameras/LineEditorTab";
import { DetectorTab } from "@/components/cameras/DetectorTab";
import { ODLabelsTab } from "@/components/cameras/ODLabelsTab";
import { CameraAddDialog } from "@/components/cameras/CameraAddDialog";
import { PageHead } from "@/components/layout/primitives";
import { useSite } from "@/context/SiteContext";

const TABS = [
  ["info", "정보"],
  ["lines", "선 그리기"],
  ["detector", "detector"],
  ["od", "OD 라벨"],
] as const;
type TabKey = (typeof TABS)[number][0];

/** [04] 카메라 — 마스터-디테일(목록 + 탭 에디터). (Claude Design) */
export default function Cameras() {
  const site = useSite();
  const { data, isLoading, isError } = useQuery({ queryKey: ["cameras-full"], queryFn: v2.cameras });

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [addOpen, setAddOpen] = useState(false);
  const [tab, setTab] = useState<TabKey>("info");

  const allCameras = data ?? [];
  const cameras = useMemo(
    () => allCameras.filter((c) => c.site_id === site.site_id),
    [allCameras, site.site_id],
  );

  useEffect(() => {
    if (cameras.length === 0) {
      setSelectedId(null);
      return;
    }
    if (!selectedId || !cameras.some((c) => c.id === selectedId)) {
      setSelectedId(cameras[0].id);
    }
  }, [cameras, selectedId]);

  // 카메라 전환 시 정보 탭으로 (LineEditor 등 재마운트)
  useEffect(() => {
    setTab("info");
  }, [selectedId]);

  const selected = cameras.find((c) => c.id === selectedId) ?? null;

  return (
    // .cam-page: 캔버스 높이 고정 — 탭 전환에도 카드 높이 일정, 긴 내용은 에디터 카드 안에서 스크롤.
    <div className="cam-page">
      <PageHead
        eyebrow="04 · Cameras"
        title="카메라"
        sub="엣지 등록 + 영상 위 선 그리기 (Fabric.js 캔버스)."
        aside={<span className="pill-tab">{cameras.length}대</span>}
      />

      {isLoading ? (
        <div className="card" style={{ height: 400, opacity: 0.5 }} />
      ) : isError ? (
        <div className="warnbox">
          <h3>백엔드 접근 불가</h3>
          <p className="sec">FastAPI(<code>/api/v2/cameras</code>)에 접근할 수 없습니다.</p>
        </div>
      ) : (
        <div className="split-260" style={{ alignItems: "stretch" }}>
          <CameraList
            cameras={cameras}
            selectedId={selectedId}
            onSelect={(id) => { setSelectedId(id); setTab("info"); }}
            onAdd={() => setAddOpen(true)}
            siteName={site.site_name}
            siteId={site.site_id}
          />
          <div className="card cam-editor">
            {selected ? (
              <>
                <div className="tabs" style={{ marginBottom: 22 }}>
                  {TABS.map(([k, l]) => (
                    <button key={k} className={`tab${tab === k ? " active" : ""}`} onClick={() => setTab(k)}>
                      {l}
                    </button>
                  ))}
                </div>
                <div className="cam-editor-body">
                  {tab === "info" && <CameraInfoTab key={selected.id} camera={selected} totalCameras={allCameras.length} />}
                  {tab === "lines" && <LineEditorTab key={selected.id} camera={selected} />}
                  {tab === "detector" && <DetectorTab key={selected.id} camera={selected} />}
                  {tab === "od" && <ODLabelsTab key={selected.id} camera={selected} />}
                </div>
              </>
            ) : (
              <div className="sec" style={{ fontSize: 13 }}>왼쪽에서 카메라를 선택하세요.</div>
            )}
          </div>
        </div>
      )}

      <CameraAddDialog
        open={addOpen}
        onOpenChange={setAddOpen}
        onCreated={(id) => setSelectedId(id)}
        siteId={site.site_id}
        siteName={site.site_name}
      />
    </div>
  );
}
