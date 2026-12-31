import { useEffect, useState, type FormEvent } from "react";
import { ArrowRight, Loader2, X } from "lucide-react";
import { navigate, publicApi, PublicApiError } from "./publicApi";
import type { TFunc } from "./i18n";
import type { Lang } from "./publicTypes";

interface Props {
  open: boolean;
  initialNumber?: string;
  lang: Lang;
  t: TFunc;
  onClose: () => void;
}

export default function ReportCheckoutModal({ open, initialNumber, lang, t, onClose }: Props) {
  const [number, setNumber] = useState(initialNumber || "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (open) {
      setNumber(initialNumber || "");
      setError("");
      setBusy(false);
    }
  }, [open, initialNumber]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !busy) onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, busy, onClose]);

  if (!open) return null;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    if (!number.trim()) {
      setError(lang === "nl" ? "Vul een ondernemingsnummer in." : "Enter an enterprise number.");
      return;
    }
    setBusy(true);
    try {
      const res = await publicApi.createReport({ enterprise_number: number.trim(), lang });
      onClose();
      navigate(res.report_url);
    } catch (err) {
      setError(err instanceof PublicApiError ? err.message : lang === "nl" ? "Er ging iets mis. Probeer opnieuw." : "Something went wrong. Please try again.");
      setBusy(false);
    }
  };

  return (
    <div className="pm-overlay" role="dialog" aria-modal="true" aria-labelledby="report-modal-title">
      <div className="pm-backdrop" onClick={() => !busy && onClose()} />
      <div className="pm-modal">
        <button type="button" className="pm-close" onClick={onClose} aria-label={t("modal.close")} disabled={busy}>
          <X size={18} />
        </button>
        <form className="pm-body" onSubmit={submit} noValidate>
          <div className="pm-eyebrow">{t("modal.report.eyebrow")}</div>
          <h2 id="report-modal-title" className="serif">{t("modal.report.title")}</h2>
          <p className="pm-desc">{t("modal.report.desc")}</p>

          <label className="field">
            <span>{t("modal.report.number")}</span>
            <input
              type="text"
              inputMode="numeric"
              autoComplete="off"
              placeholder={t("modal.report.numberPh")}
              value={number}
              onChange={(e) => setNumber(e.target.value)}
              required
            />
          </label>

          {error && <div className="form-error" role="alert">{error}</div>}

          <button type="submit" className="btn btn-primary btn-block btn-lg" disabled={busy}>
            {busy ? <Loader2 size={16} className="spin" /> : <ArrowRight size={15} />}
            {busy ? t("modal.report.preparing") : t("modal.report.submit")}
          </button>
          <p className="pay-secure">{t("modal.report.secure")}</p>
        </form>
      </div>
    </div>
  );
}
