import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Eye, EyeOff, RefreshCw, Camera as CameraIcon } from "lucide-react";
import { v2 } from "@/api/v2";
import { Brackets } from "@/components/layout/primitives";
import type { CameraBrief, LinePayload } from "@/types";
import { LINE } from "@/components/cameras/lineColors";

const PERSON_LINE = LINE.person;
const VEHICLE_LINE = LINE.vehicle;
const LABEL_TEXT = LINE.labelText;

type Props = { cameras: CameraBrief[] };

/**
 * 카메라 선 미리보기 — 정지 스냅샷(또는 라이브 MJPEG) 위에 person/vehicle 선+라벨 오버레이.
 * OD 라벨(a→b 등)을 실제 카메라 선과 대응시켜 이해 보조. YOLO 추론 없음. (Claude Design)
 */
export function CameraLinePreview({ cameras }: Props) {
  const [selectedId, setSelectedId] = useState<string>("");
  const camId = selectedId && cameras.some((c) => c.id === selectedId) ? selectedId : cameras[0]?.id ?? "";

  const camQ = useQuery({ queryKey: ["camera", camId], queryFn: () => v2.camera(camId), enabled: !!camId });
  const camera = camQ.data;

  const [live, setLive] = useState(false);
  const [snapKey, setSnapKey] = useState(() => Date.now());
  const [errored, setErrored] = useState(false);
  const imgRef = useRef<HTMLImageElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);

  const src = useMemo(() => {
    if (!camera) return "";
    if (live) return camera.source;
    const snap = camera.source.replace(/\/stream$/, "/snapshot.jpg");
    return `${snap}?t=${snapKey}`;
  }, [camera, live, snapKey]);

  const draw = useCallback(() => {
    const img = imgRef.current;
    const canvas = canvasRef.current;
    if (!img || !canvas || !camera || !img.naturalWidth) return;
    const w = img.clientWidth;
    const h = img.clientHeight;
    if (!w || !h) return;
    canvas.width = w;
    canvas.height = h;
    const sx = w / img.naturalWidth;
    const sy = h / img.naturalHeight;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.clearRect(0, 0, w, h);
    ctx.lineWidth = 3;
    ctx.font = "600 12px 'IBM Plex Mono', monospace";
    ctx.textBaseline = "middle";
    ctx.textAlign = "center";

    const drawLines = (lines: LinePayload[], color: string) => {
      for (const ln of lines) {
        const a = ln.points[0];
        const b = ln.points[1];
        if (!a || !b) continue;
        const x1 = a[0] * sx;
        const y1 = a[1] * sy;
        const x2 = b[0] * sx;
        const y2 = b[1] * sy;
        ctx.strokeStyle = color;
        ctx.beginPath();
        ctx.moveTo(x1, y1);
        ctx.lineTo(x2, y2);
        ctx.stroke();
        const mx = (x1 + x2) / 2;
        const my = (y1 + y2) / 2;
        const tw = ctx.measureText(ln.label).width + 10;
        ctx.fillStyle = color;
        ctx.fillRect(mx - tw / 2, my - 9, tw, 18);
        ctx.fillStyle = LABEL_TEXT;
        ctx.fillText(ln.label, mx, my);
      }
    };
    drawLines(camera.person_lines, PERSON_LINE);
    drawLines(camera.vehicle_lines, VEHICLE_LINE);
  }, [camera]);

  useEffect(() => {
    const img = imgRef.current;
    if (!img) return;
    const ro = new ResizeObserver(() => draw());
    ro.observe(img);
    return () => ro.disconnect();
  }, [draw]);

  useEffect(() => {
    setErrored(false);
  }, [camId, src]);

  return (
    <div className="card">
      <div className="card-head">
        <div className="card-title">카메라 선 미리보기</div>
        <div className="row" style={{ gap: 8 }}>
          {cameras.length > 1 && (
            <select className="site-select" style={{ width: 150, height: 28 }} value={camId} onChange={(e) => setSelectedId(e.target.value)}>
              {cameras.map((c) => (
                <option key={c.id} value={c.id}>{c.name || c.id}</option>
              ))}
            </select>
          )}
          {!live && (
            <button className="icon-btn" style={{ width: 28, height: 28 }} onClick={() => setSnapKey(Date.now())} title="다시 찍기">
              <RefreshCw size={14} />
            </button>
          )}
          <button className={`btn sm ${live ? "primary" : "ghost"}`} onClick={() => setLive((v) => !v)}>
            {live ? <EyeOff size={14} /> : <Eye size={14} />} {live ? "정지" : "라이브"}
          </button>
        </div>
      </div>

      {!camId ? (
        <div className="metaline" style={{ height: 220, display: "grid", placeItems: "center" }}>
          이 부지에 카메라가 없습니다.
        </div>
      ) : (
        <div className="viewport bracketed" style={{ position: "relative", overflow: "hidden", width: "100%" }}>
          <Brackets />
          {errored ? (
            <div className="metaline" style={{ height: 220, display: "grid", placeItems: "center" }}>
              엣지 송출 대기 중 — 스트리머가 켜져 있는지 확인하세요.
            </div>
          ) : (
            <>
              {src && (
                <img
                  ref={imgRef}
                  key={live ? "live" : "snap"}
                  src={src}
                  alt="camera"
                  style={{ display: "block", width: "100%" }}
                  onLoad={draw}
                  onError={() => setErrored(true)}
                />
              )}
              <canvas ref={canvasRef} style={{ position: "absolute", inset: 0, width: "100%", height: "100%", pointerEvents: "none" }} />
            </>
          )}
        </div>
      )}

      <div className="metaline" style={{ marginTop: 10, display: "flex", alignItems: "center", gap: 6 }}>
        <CameraIcon size={13} /> 선 위 라벨이 OD(a→b 등)의 출발·도착 지점입니다. 라이브로 움직임을 확인할 수 있습니다.
      </div>
    </div>
  );
}
