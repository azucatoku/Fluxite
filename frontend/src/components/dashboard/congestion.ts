// 혼잡도 1~4 → 라벨 + 배지 variant. backend/metrics/exporter.py 의 구간:
//   ≤10 → 1 (한산),  ≤25 → 2 (보통), ≤45 → 3 (혼잡), >45 → 4 (매우 혼잡)
export function congestionLabel(level: number) {
  if (level >= 4) return { text: "매우 혼잡", variant: "destructive" as const };
  if (level >= 3) return { text: "혼잡", variant: "destructive" as const };
  if (level >= 2) return { text: "보통", variant: "secondary" as const };
  return { text: "한산", variant: "outline" as const };
}
