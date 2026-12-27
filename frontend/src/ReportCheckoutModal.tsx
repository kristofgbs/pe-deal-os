import { useEffect, useState, type FormEvent } from "react";
import { Lock, Loader2, X } from "lucide-react";
import { navigate, publicApi, PublicApiError } from "./publicApi";
import type { TFunc } from "./i18n";
import type { CheckoutReportResponse, Lang, PublicConfig } from "./publicTypes";

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

interface Props {
  open: boolean;
  initialNumber?: string;
  config: PublicConfig;
  lang: Lang;
  t: TFunc;
  onClose: () => void;
}

export default function ReportCheckoutModal({ open, initialNumber, config, lang, t, onClose }: Props) {
  const [number, setNumber] = useState(initialNumber || "");
  const [email, setEmail] = useState("");
  const [waiver, setWaiver] = useState(false);
  const [busy, setBusy] = useState(false);
  const [redirecting, setRedirecting] = useState(false);
  const [error, setError] = useState("");
  const [pending, setPending] = useState<CheckoutReportResponse | null>(null);

  useEffect(() => {
    if (open) {
      setNumber(initialNumber || "");
      setWaiver(false);
      setError("");
      setPending(null);
      setBusy(false);
      setRedirecting(false);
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

  const price = config.pricing.report_eur;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    if (!number.trim()) {
      setError(lang === "nl" ? "Vul een ondernemingsnummer in." : "Enter an enterprise number.");
      return;
    }
    if (!EMAIL_RE.test(email.trim())) {
      setError(lang === "nl" ? "Vul een geldig e-mailadres in." : "Enter a valid email address.");
      return;
    }
    if (!waiver) {
      setError(
        lang === "nl"
          ? "Bevestig dat je onmiddellijke levering vraagt en afstand doet van het herroepingsrecht."
          : "Confirm that you request instant delivery and waive the right of withdrawal.",
      );
      return;
    }
    setBusy(true);
    try {
      const res = await publicApi.checkoutReport({
        enterprise_number: number.trim(),
        email: email.trim(),
        lang,
        instant_delivery_waiver: true,
      });
      if (res.mode === "stripe" && res.checkout_url) {
        setRedirecting(true);
        window.location.href = res.checkout_url;
        return;
      }
      setPending(res);
    } catch (err) {
      setError(err instanceof PublicApiError ? err.message : "Er ging iets mis. Probeer opnieuw.");
    } finally {
      setBusy(false);
    }
  };

  const payMock = async () => {
    if (!pending) return;
    setError("");
    setBusy(true);
    try {
      const res = await publicApi.mockPayReport(pending.order_id);
      navigate(res.report_url || pending.report_url);
    } catch (err) {
      setError(err instanceof PublicApiError ? err.message : "Betaling mislukt. Probeer opnieuw.");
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

        {pending ? (
          <div className="pm-body">
            <div className="pm-eyebrow">{t("modal.report.eyebrow")}</div>
            <h2 id="report-modal-title" className="serif">{t("modal.report.title")}</h2>
            <div className="pay-summary">
              <span>{t("modal.report.total")}</span>
              <strong>€{price} <small>{t("modal.report.vat")}</small></strong>
            </div>
            <p className="pay-note">{t("modal.report.mockNote")}</p>
            {error && <div className="form-error" role="alert">{error}</div>}
            <button type="button" className="btn btn-primary btn-block btn-lg" onClick={payMock} disabled={busy}>
              {busy ? <Loader2 size={16} className="spin" /> : <Lock size={15} />}
              {busy ? t("modal.report.preparing") : t("modal.report.mockPay")}
            </button>
            <button type="button" className="btn btn-ghost btn-block" onClick={() => setPending(null)} disabled={busy}>
              {t("portal.back")}
            </button>
          </div>
        ) : (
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
            <label className="field">
              <span>{t("modal.report.email")}</span>
              <input
                type="email"
                autoComplete="email"
                placeholder={t("modal.report.emailPh")}
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
            </label>

            <label className="waiver-box">
              <input type="checkbox" checked={waiver} onChange={(e) => setWaiver(e.target.checked)} required />
              <span>{t("modal.report.waiver")}</span>
            </label>

            <div className="pay-summary">
              <span>{t("modal.report.total")}</span>
              <strong>€{price} <small>{t("modal.report.vat")}</small></strong>
            </div>

            {error && <div className="form-error" role="alert">{error}</div>}

            <button type="submit" className="btn btn-primary btn-block btn-lg" disabled={busy || redirecting}>
              {busy || redirecting ? <Loader2 size={16} className="spin" /> : <Lock size={15} />}
              {redirecting
                ? t("modal.report.paying")
                : busy
                  ? t("modal.report.paying")
                  : t("modal.report.pay", { amount: price })}
            </button>
            <p className="pay-secure">{t("modal.report.secure")}</p>
          </form>
        )}
      </div>
    </div>
  );
}
