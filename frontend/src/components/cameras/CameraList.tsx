import { Camera, Plus } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import type { CameraDetail } from "@/types";

type Props = {
  cameras: CameraDetail[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  onAdd: () => void;
  siteName: string;
  siteId: string;
};

/**
 * 카메라 목록 — 카드 안 nav-item 리스트. 카드 높이는 우측 에디터 카드에 맞춰 늘어나고
 * (적으면 빈 공간), 많아지면 목록 영역만 스크롤. 목록 스크롤 영역을 position:absolute 로
 * 띄워 행 높이를 끌어올리지 않게 함(높이는 에디터가 결정). (Claude Design)
 */
export function CameraList({ cameras, selectedId, onSelect, onAdd, siteName, siteId }: Props) {
  const { isAdmin } = useAuth();

  return (
    <div className="card pad0" style={{ display: "flex", flexDirection: "column", height: "100%" }}>
      <div className="spread" style={{ padding: "14px 14px 10px" }}>
        <span className="card-title" style={{ fontSize: 14 }}>카메라 ({cameras.length})</span>
        {isAdmin && (
          <button className="btn primary sm" onClick={onAdd}>
            <Plus size={14} /> 추가
          </button>
        )}
      </div>

      <div style={{ padding: "0 12px 12px", display: "flex", flexDirection: "column", minHeight: 0, flex: 1 }}>
        <div className="metaline" style={{ padding: "8px 4px", display: "flex", alignItems: "center", gap: 6 }}>
          {siteName}
          <span className="pill-tab">{siteId}</span>
        </div>

        {/* 좌우배치(좁은 목록카드): 절대배치로 에디터 높이에 갇혀 스크롤 / 세로스택(넓은 목록카드): 자연 높이 전체표시 */}
        <div className="cam-relbox">
          <div className="cam-scroll">
            {cameras.length === 0 ? (
              <div className="metaline" style={{ padding: "12px 4px" }}>카메라 없음</div>
            ) : (
              cameras.map((c) => (
                <div
                  key={c.id}
                  role="button"
                  tabIndex={0}
                  className={`nav-item${selectedId === c.id ? " active" : ""}`}
                  onClick={() => onSelect(c.id)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      onSelect(c.id);
                    }
                  }}
                  style={{ marginBottom: 4 }}
                >
                  <Camera size={16} />
                  <span style={{ flex: 1, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    {c.name || c.id}
                  </span>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="metaline" style={{ padding: "10px 4px 0", borderTop: "1px solid var(--border)" }}>
          추가 시 아래에 나열 · 목록만 스크롤
        </div>
      </div>
    </div>
  );
}
