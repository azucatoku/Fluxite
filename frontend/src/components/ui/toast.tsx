import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { CheckCircle2, AlertCircle, Info, X } from "lucide-react";

/**
 * 의존성 없는 경량 토스트. 저장/삭제 성공 같은 짧은 피드백용.
 * main.tsx 에서 <ToastProvider> 로 감싸고 useToast() 로 호출. (Claude Design 색)
 */
type Variant = "success" | "error" | "info";
type Toast = { id: number; message: string; variant: Variant };

type ToastApi = {
  show: (message: string, variant?: Variant) => void;
  success: (message: string) => void;
  error: (message: string) => void;
  info: (message: string) => void;
};

const ToastContext = createContext<ToastApi | null>(null);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const idRef = useRef(0);

  const remove = useCallback((id: number) => {
    setToasts((list) => list.filter((t) => t.id !== id));
  }, []);

  const show = useCallback(
    (message: string, variant: Variant = "success") => {
      const id = ++idRef.current;
      setToasts((list) => [...list, { id, message, variant }]);
      setTimeout(() => remove(id), 2500);
    },
    [remove],
  );

  const api = useMemo<ToastApi>(
    () => ({
      show,
      success: (m) => show(m, "success"),
      error: (m) => show(m, "error"),
      info: (m) => show(m, "info"),
    }),
    [show],
  );

  return (
    <ToastContext.Provider value={api}>
      {children}
      <div className="pointer-events-none fixed bottom-4 right-4 z-[100] flex flex-col gap-2">
        {toasts.map((t) => (
          <ToastItem key={t.id} toast={t} onClose={() => remove(t.id)} />
        ))}
      </div>
    </ToastContext.Provider>
  );
}

// 디자인 팔레트 — 성공=민트(accent), 실패=critical, 정보=secondary.
const VARIANT: Record<Variant, { icon: typeof CheckCircle2; color: string; border: string }> = {
  success: { icon: CheckCircle2, color: "var(--accent)", border: "rgba(47,230,160,.4)" },
  error: { icon: AlertCircle, color: "var(--critical)", border: "rgba(255,77,94,.45)" },
  info: { icon: Info, color: "var(--text-secondary)", border: "var(--border-strong)" },
};

function ToastItem({ toast, onClose }: { toast: Toast; onClose: () => void }) {
  const { icon: Icon, color, border } = VARIANT[toast.variant];
  return (
    <div
      role="status"
      className="pointer-events-auto flex items-center gap-2 rounded-md px-3 py-2 text-sm animate-in fade-in slide-in-from-bottom-2"
      style={{
        background: "var(--elevated)",
        border: `1px solid ${border}`,
        color: "var(--text)",
        boxShadow: "0 10px 30px rgba(0,0,0,.45)",
      }}
    >
      <Icon className="h-4 w-4 shrink-0" style={{ color }} />
      <span style={{ color: "var(--text)" }}>{toast.message}</span>
      <button onClick={onClose} className="ml-1 rounded p-0.5" style={{ color: "var(--text-muted)" }} aria-label="닫기">
        <X className="h-3.5 w-3.5" />
      </button>
    </div>
  );
}

export function useToast(): ToastApi {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error("useToast must be used within <ToastProvider>");
  return ctx;
}
