import { useCallback, useEffect, useRef, useState } from "react";
import { CheckCircle2, AlertTriangle, X } from "lucide-react";

type ToastKind = "success" | "error";

interface ToastState {
  id: number;
  kind: ToastKind;
  message: string;
}

/** Small fixed notification used instead of browser alert() pop-ups. */
export function useToast() {
  const [toast, setToast] = useState<ToastState | null>(null);
  const timer = useRef<number | null>(null);

  const dismiss = useCallback(() => {
    if (timer.current) window.clearTimeout(timer.current);
    setToast(null);
  }, []);

  const showToast = useCallback((message: string, kind: ToastKind = "success") => {
    if (timer.current) window.clearTimeout(timer.current);
    setToast({ id: Date.now(), kind, message });
    timer.current = window.setTimeout(() => setToast(null), 5000);
  }, []);

  useEffect(() => {
    return () => {
      if (timer.current) window.clearTimeout(timer.current);
    };
  }, []);

  const toastNode = toast ? (
    <div className={`toast ${toast.kind}`} role="status" aria-live="polite" key={toast.id}>
      {toast.kind === "error" ? <AlertTriangle size={16} /> : <CheckCircle2 size={16} />}
      <span>{toast.message}</span>
      <button className="toast-close" onClick={dismiss} aria-label="Dismiss notification">
        <X size={14} />
      </button>
    </div>
  ) : null;

  return { showToast, toastNode };
}
