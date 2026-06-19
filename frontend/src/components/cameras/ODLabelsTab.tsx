import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { v2 } from "@/api/v2";
import type { CameraDetail } from "@/types";

type Props = { camera: CameraDetail };

/** OD 라벨 탭 — 차량 선 + 가능한 OD 페어 × 최근 1주 누적. (Claude Design) */
export function ODLabelsTab({ camera }: Props) {
  const od = useQuery({
    queryKey: ["od-camera", camera.id],
    queryFn: () => v2.odMatrix({ kind: "camera", cameraId: camera.id }, 168), // 최근 1주일
  });

  const possiblePairs = useMemo(() => {
    const labels = camera.vehicle_lines.map((l) => l.label);
    const pairs: { from: string; to: string }[] = [];
    for (const a of labels) for (const b of labels) if (a !== b) pairs.push({ from: a, to: b });
    return pairs;
  }, [camera.vehicle_lines]);

  const counts = new Map<string, number>();
  for (const cell of od.data ?? []) counts.set(`${cell.from_label}→${cell.to_label}`, cell.count);

  return (
    <div>
      <p className="metaline" style={{ marginBottom: 16 }}>
        차량 OD = 차량이 들어간 선 → 나온 선. 라벨은 LineEditor에서 설정하며, 아래는 가능한 모든 OD 페어와 최근 1주 누적치입니다.
      </p>

      <div className="card" style={{ marginBottom: 16 }}>
        <div className="card-title" style={{ fontSize: 14, marginBottom: 14 }}>
          차량 선 ({camera.vehicle_lines.length}개)
        </div>
        {camera.vehicle_lines.length === 0 ? (
          <div className="metaline">차량 선이 없습니다. LineEditor 탭에서 추가하세요.</div>
        ) : (
          <div className="row" style={{ gap: 8 }}>
            {camera.vehicle_lines.map((ln) => (
              <span key={ln.label} className="pill-tab" style={{ color: "var(--vehicle)", borderColor: "rgba(245,165,36,.3)" }}>
                {ln.label}
              </span>
            ))}
          </div>
        )}
      </div>

      <div className="card">
        <div className="card-title" style={{ fontSize: 14, marginBottom: 14 }}>OD 매트릭스 (최근 1주일)</div>
        {possiblePairs.length === 0 ? (
          <div className="metaline">차량 선이 2개 이상이어야 OD 가 발생합니다.</div>
        ) : (
          <div className="grid g4" style={{ gap: 10 }}>
            {possiblePairs.map(({ from, to }) => {
              const key = `${from}→${to}`;
              const count = counts.get(key) ?? 0;
              return (
                <div
                  key={key}
                  className="spread"
                  style={{ background: "var(--bg)", border: "1px solid var(--border)", borderRadius: "var(--r-md)", padding: "11px 13px" }}
                >
                  <span className="num sec">{key}</span>
                  <span className="num" style={{ fontWeight: 600, color: count > 0 ? "var(--text)" : "var(--text-muted)" }}>
                    {count}
                  </span>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
