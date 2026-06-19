import { useEffect, useRef, type ReactNode } from "react";
import { createPortal } from "react-dom";

/**
 * Claude Design 공유 프리미티브 — 페이지 헤더 / 코너 브래킷 / 혼잡도 매핑 / 배지.
 * (디자인 시스템 CSS 클래스는 src/styles/fluxite.css)
 */

/** 페이지 헤더 — eyebrow(모노 라벨) + 제목 + 설명 + 우측 aside. */
export function PageHead({
  eyebrow,
  title,
  sub,
  aside,
}: {
  eyebrow?: string;
  title: string;
  sub?: ReactNode;
  aside?: ReactNode;
}) {
  return (
    <div className="page-head">
      <div>
        {eyebrow && <p className="eyebrow">{eyebrow}</p>}
        <h1 className="page-title">{title}</h1>
        {sub && <p className="page-sub">{sub}</p>}
      </div>
      {aside && <div className="page-aside">{aside}</div>}
    </div>
  );
}

/** detection 코너 브래킷 4개 — 카메라 뷰포트·경고 시그니처. */
export function Brackets() {
  return (
    <>
      <span className="bracket tl" />
      <span className="bracket tr" />
      <span className="bracket bl" />
      <span className="bracket br" />
    </>
  );
}

/** 혼잡도 라벨 → 디자인 badge kind. "매우 혼잡"·"혼잡"=crit(빨강) / 보통=caution(앰버) / 한산=ok. */
export function congestionKind(label: string): "crit" | "caution" | "ok" {
  if (label.includes("혼잡")) return "crit"; // "혼잡" · "매우 혼잡" 둘 다
  if (label === "보통") return "caution";
  return "ok"; // 한산
}

/** 작은 곡률 사각 배지. kind = in/out/normal/ok/caution/crit/veh. */
export function FxBadge({ kind, children }: { kind: string; children: ReactNode }) {
  return <span className={`badge b-${kind}`}>{children}</span>;
}

/** KPI 메트릭 — ml(아이콘+라벨) · mv(큰 모노 숫자) · ms(보조 라인). */
export function Metric({
  icon,
  label,
  value,
  sub,
}: {
  icon?: ReactNode;
  label: ReactNode;
  value: ReactNode;
  sub?: ReactNode;
}) {
  return (
    <div className="metric">
      <div className="ml">{icon}{label}</div>
      <div className="mv">
        {typeof value === "number" ? Math.round(value).toLocaleString() : value}
      </div>
      {sub && <div className="ms">{sub}</div>}
    </div>
  );
}

/** 슬라이더 행 — 라벨 + 모노 값칩 + range + 힌트. (detector/모델 하이퍼파라미터) */
export function ParamSlider({
  label,
  hint,
  min,
  max,
  step,
  value,
  onChange,
  suffix,
}: {
  label: string;
  hint?: string;
  min: number;
  max: number;
  step: number;
  value: number;
  onChange: (v: number) => void;
  suffix?: string;
}) {
  return (
    <div className="slider-row">
      <div className="slider-top">
        <span className="k">{label}</span>
        <span className="slider-val">
          {value}
          {suffix ?? ""}
        </span>
      </div>
      <input
        className="rng"
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(parseFloat(e.target.value))}
      />
      {hint && <div className="slider-hint">{hint}</div>}
    </div>
  );
}

/**
 * 모달 셸 — body 포털(.canvas의 container-type:inline-size 안에서 position:fixed 스크림이
 * 캔버스 기준으로 깨지는 것 회피) + 스크림 바깥클릭 닫기(마우스다운이 스크림에서 시작했을 때만 —
 * 다이얼로그 안에서 시작한 드래그-선택이 스크림에서 끝나도 안 닫힘) + Escape + body 스크롤 잠금.
 */
export function Modal({
  open,
  onClose,
  children,
  sm,
  maxWidth,
}: {
  open: boolean;
  onClose: () => void;
  children: ReactNode;
  sm?: boolean;
  maxWidth?: number;
}) {
  const downOnScrim = useRef(false);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = prevOverflow;
    };
  }, [open, onClose]);

  if (!open) return null;

  return createPortal(
    <div
      className="scrim"
      onMouseDown={(e) => {
        downOnScrim.current = e.target === e.currentTarget;
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget && downOnScrim.current) onClose();
      }}
    >
      <div
        className={`dialog${sm ? " sm" : ""}`}
        style={maxWidth ? { maxWidth } : undefined}
        onClick={(e) => e.stopPropagation()}
      >
        {children}
      </div>
    </div>,
    document.body,
  );
}
