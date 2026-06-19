import { Info } from "lucide-react";

type Props = {
  title: string;
  hint?: string;
  progress?: { current: number; required: number; label: string };
};

/** "데이터 누적 중" 안내 — 명확한 문구 + 누적 진행도. (Claude Design 다크) */
export function EmptyState({ title, hint, progress }: Props) {
  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        gap: 8,
        minHeight: 160,
        padding: 24,
        textAlign: "center",
      }}
    >
      <Info size={20} style={{ color: "var(--text-muted)" }} />
      <div style={{ fontSize: 13.5, fontWeight: 500, color: "var(--text-secondary)" }}>{title}</div>
      {hint && <div className="metaline" style={{ maxWidth: 340, lineHeight: 1.6 }}>{hint}</div>}
      {progress && (
        <div style={{ marginTop: 8, width: "100%", maxWidth: 220 }}>
          <div className="metaline" style={{ display: "flex", justifyContent: "space-between", marginBottom: 5 }}>
            <span>{progress.label}</span>
            <span>{progress.current} / {progress.required}</span>
          </div>
          <div style={{ height: 6, borderRadius: 99, background: "var(--surface)", border: "1px solid var(--border)", overflow: "hidden" }}>
            <div style={{ height: "100%", background: "var(--accent)", width: `${Math.min(100, (progress.current / progress.required) * 100)}%` }} />
          </div>
        </div>
      )}
    </div>
  );
}
