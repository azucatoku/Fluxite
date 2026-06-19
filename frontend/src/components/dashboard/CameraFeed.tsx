import { useEffect, useRef, useState } from "react";
import { Brackets } from "@/components/layout/primitives";

/**
 * 카메라 뷰포트 — detection 코너 브래킷 + 실제 엣지 스냅샷(5초 폴링) + 라벨/fps 오버레이.
 * (디자인의 줄무늬 placeholder 자리에 실 스냅샷을 채움. .viewport 줄무늬는 로딩/오류 시 노출.)
 */
export function CameraFeed({
  camId,
  src,
  fps,
  aspect = "16/9",
}: {
  camId: string;
  src: string;
  fps?: number | null;
  aspect?: string;
}) {
  return (
    <div className="viewport bracketed" style={{ aspectRatio: aspect, width: "100%" }}>
      <Brackets />
      <Snapshot src={src} />
      <span className="vp-label">{camId} · LIVE</span>
      <span className="vp-fps">fps {fps != null ? fps.toFixed(1) : "—"}</span>
    </div>
  );
}

function Snapshot({ src }: { src: string }) {
  const [tick, setTick] = useState(() => Date.now());
  const [errored, setErrored] = useState(false);
  const fnRef = useRef(() => setTick(Date.now()));
  fnRef.current = () => setTick(Date.now());

  useEffect(() => {
    const id = setInterval(() => fnRef.current(), 5_000);
    return () => clearInterval(id);
  }, []);

  if (errored) {
    return (
      <div
        style={{
          position: "absolute",
          inset: 0,
          display: "grid",
          placeItems: "center",
          fontSize: 11,
          color: "var(--text-muted)",
          fontFamily: "var(--font-mono)",
        }}
      >
        엣지 송출 대기 중
      </div>
    );
  }
  return (
    <img
      src={`${src}?t=${tick}`}
      alt=""
      onError={() => setErrored(true)}
      onLoad={() => setErrored(false)}
      style={{ position: "absolute", inset: 0, width: "100%", height: "100%", objectFit: "cover" }}
    />
  );
}
