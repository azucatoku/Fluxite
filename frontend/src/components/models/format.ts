// 운영 상태 카드용 상대 시각 포맷. 타임스탬프는 KST-naive ISO (모든 writer 통일),
// 브라우저(KST)에서 new Date 가 local 로 해석 → 그대로 빼면 경과.
export function timeAgo(iso: string | null | undefined): string {
  if (!iso) return "—";
  const t = new Date(iso).getTime();
  if (!Number.isFinite(t)) return "—";
  const diff = Date.now() - t;
  if (diff < 0) return "방금";
  const m = Math.floor(diff / 60000);
  if (m < 1) return "방금";
  if (m < 60) return `${m}분 전`;
  const h = Math.floor(m / 60);
  if (h < 24) return `${h}시간 전`;
  return `${Math.floor(h / 24)}일 전`;
}

/** MM/DD HH:mm (KST) — 이상 이벤트·예측 툴팁 등 짧은 절대 시각 표기. */
export function fmtTime(iso: string | number | null | undefined): string {
  if (iso == null) return "—";
  return new Date(iso).toLocaleString("ko-KR", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}
