import { useState } from "react";
import { Users, Car } from "lucide-react";
import { CameraFeed } from "./CameraFeed";
import { FxBadge, congestionKind } from "@/components/layout/primitives";
import { congestionLabel } from "./congestion";
import { CameraDetailDialog } from "./CameraDetailDialog";
import type { CameraBrief, LiveCameraMetrics } from "@/types";

type Props = {
  camera: CameraBrief;
  live?: LiveCameraMetrics;
};

/** 카메라 카드 — 뷰포트(실 스냅샷) + 이름/혼잡도 + 보행자·차량·fps + 유입/유출 24h 밴드. */
export function CameraCard({ camera, live }: Props) {
  const [open, setOpen] = useState(false);
  const congestion = congestionLabel(live?.congestion_level ?? 1);
  // 엣지 source URL 이 /stream 인 MJPEG. 카드 미리보기는 /snapshot.jpg + 5초 polling.
  const snapshotUrl = camera.source.replace(/\/stream$/, "/snapshot.jpg");

  return (
    <>
      <div className="card pad0" style={{ overflow: "hidden", cursor: "pointer" }} onClick={() => setOpen(true)}>
        <CameraFeed camId={camera.id} src={snapshotUrl} fps={live?.fps} />
        <div style={{ padding: 14 }}>
          <div className="spread" style={{ marginBottom: 10 }}>
            <div style={{ fontWeight: 500, fontSize: 14 }}>{camera.name || camera.id}</div>
            <FxBadge kind={congestionKind(congestion.text)}>{congestion.text}</FxBadge>
          </div>
          <div className="row" style={{ justifyContent: "space-between", marginBottom: 10 }}>
            <span className="num sec" style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13 }}>
              <Users size={14} />보행자 <b style={{ color: "var(--text)" }}>{Math.round(live?.people_current ?? 0)}</b>
            </span>
            <span className="num sec" style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13 }}>
              <Car size={14} />차량 <b style={{ color: "var(--text)" }}>{Math.round(live?.vehicle_current ?? 0)}</b>
            </span>
            <span className="metaline">fps {live?.fps?.toFixed(1) ?? "—"}</span>
          </div>
          <div className="flowband">
            <div className="fb in">
              <span className="k">유입 24h</span>
              <span className="v">↓ {Math.round(live?.people_in_24h ?? 0).toLocaleString()}</span>
            </div>
            <div className="fb out">
              <span className="k">유출 24h</span>
              <span className="v">↑ {Math.round(live?.people_out_24h ?? 0).toLocaleString()}</span>
            </div>
          </div>
        </div>
      </div>
      <CameraDetailDialog open={open} onOpenChange={setOpen} camera={camera} live={live} />
    </>
  );
}
