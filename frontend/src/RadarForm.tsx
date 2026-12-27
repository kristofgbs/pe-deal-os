import { useState, type FormEvent } from "react";
import { CheckCircle2, Loader2 } from "lucide-react";
import { publicApi, PublicApiError } from "./publicApi";
import type { TFunc } from "./i18n";
import type { CheckoutRadarResponse, Lang, PublicConfig } from "./publicTypes";

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

function toNumberOrNull(value: string): number | null {
  if (!value.trim()) return null;
  const n = Number(value.replace(",", "."));
  return Number.isFinite(n) && n >= 0 ? n : null;
}

interface Props {
  config: PublicConfig;
  lang: Lang;
  t: TFunc;
  onDone?: () => void;
}

export function RadarForm({ config, lang, t, onDone }: Props) {
  const [email, setEmail] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [sectors, setSectors] = useState<string[]>([]);
  const [region, setRegion] = useState("all");
  const [minEquity, setMinEquity] = useState("");
  const [minNetIncome, setMinNetIncome] = useState("");
  const [minYears, setMinYears] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [pending, setPending] = useState<CheckoutRadarResponse | null>(null);
  const [paying, setPaying] = useState(false);
  const [success, setSuccess] = useState<{ mock: boolean } | null>(null);

  const price = config.pricing.radar_weekly_eur;

  const toggleSector = (id: string) => {
    setSectors((cur) => (cur.includes(id) ? cur.filter((s) => s !== id) : [...cur, id]));
  };

  const reset = () => {
    setPending(null);
    setSuccess(null);
    setError("");
    setPaying(false);
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    if (!EMAIL_RE.test(email.trim())) {
      setError(lang === "nl" ? "Vul een geldig e-mailadres in." : "Enter a valid email address.");
      return;
    }
    if (sectors.length === 0) {
      setError(lang === "nl" ? "Kies minstens één sector." : "Pick at least one sector.");
      return;
    }
    setBusy(true);
    try {
      const res = await publicApi.checkoutRadar({
        email: email.trim(),
        company_name: companyName.trim() || undefined,
        lang,
        sector_nace_codes: sectors,
        region,
        min_equity_eur: toNumberOrNull(minEquity),
        min_net_income_eur: toNumberOrNull(minNetIncome),
        min_years_active: toNumberOrNull(minYears),
      });
      if (res.mode === "stripe" && res.checkout_url) {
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
    setPaying(true);
    try {
      const res = await publicApi.mockPayRadar(pending.subscription_id);
      setSuccess({ mock: res.mode === "mock" });
      setPending(null);
    } catch (err) {
      setError(err instanceof PublicApiError ? err.message : "Betaling mislukt.");
    } finally {
      setPaying(false);
    }
  };

  if (success) {
    return (
      <div className="radar-success" role="status">
        <CheckCircle2 size={30} className="radar-success-icon" />
        <h3 className="serif">{t("modal.radar.successTitle")}</h3>
        <p>{t("modal.radar.successText")}</p>
        {success.mock && <p className="radar-mock-note">{t("modal.radar.mockSuccess")}</p>}
        <div className="radar-success-actions">
          <button type="button" className="btn btn-ghost" onClick={reset}>
            {t("modal.radar.again")}
          </button>
          {onDone && (
            <button type="button" className="btn btn-primary" onClick={onDone}>
              {t("modal.close")}
            </button>
          )}
        </div>
      </div>
    );
  }

  if (pending) {
    return (
      <div className="radar-mockpay">
        <div className="pay-summary">
          <span>{t("modal.radar.eyebrow")}</span>
          <strong>€{price} {t("pricing.perMonth")}</strong>
        </div>
        <p className="pay-note">{t("modal.radar.mockNote")}</p>
        {error && <div className="form-error" role="alert">{error}</div>}
        <button type="button" className="btn btn-primary btn-block" disabled={paying} onClick={payMock}>
          {paying ? <Loader2 size={16} className="spin" /> : null}
          {t("modal.radar.mockPay")}
        </button>
        <button type="button" className="btn btn-ghost btn-block" onClick={() => setPending(null)} disabled={paying}>
          {t("modal.back")}
        </button>
      </div>
    );
  }

  return (
    <form className="radar-form" onSubmit={submit} noValidate>
      <div className="form-row">
        <label className="field">
          <span>{t("modal.radar.email")}</span>
          <input
            type="email"
            autoComplete="email"
            placeholder={t("modal.radar.emailPh")}
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
          />
        </label>
        <label className="field">
          <span>{t("modal.radar.company")}</span>
          <input
            type="text"
            autoComplete="organization"
            placeholder={t("modal.radar.companyPh")}
            value={companyName}
            onChange={(e) => setCompanyName(e.target.value)}
            maxLength={200}
          />
        </label>
      </div>

      <fieldset className="field sectors-field">
        <legend>{t("modal.radar.sectors")}</legend>
        <div className="sector-grid">
          {config.presets.map((p) => {
            const active = sectors.includes(p.id);
            return (
              <button
                type="button"
                key={p.id}
                className={`sector-chip ${active ? "active" : ""}`}
                aria-pressed={active}
                onClick={() => toggleSector(p.id)}
              >
                {lang === "nl" ? p.label_nl : p.label_en}
              </button>
            );
          })}
        </div>
        <span className="field-hint">{t("modal.radar.sectorsHint")}</span>
      </fieldset>

      <div className="form-row form-row-2">
        <label className="field">
          <span>{t("modal.radar.region")}</span>
          <select value={region} onChange={(e) => setRegion(e.target.value)}>
            {config.regions.map((r) => (
              <option key={r.id} value={r.id}>
                {lang === "nl" ? r.label_nl : r.label_en}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          <span>{t("modal.radar.minYears")} <em>({t("modal.radar.optional")})</em></span>
          <input
            type="number"
            min={0}
            max={200}
            inputMode="numeric"
            placeholder="5"
            value={minYears}
            onChange={(e) => setMinYears(e.target.value)}
          />
        </label>
      </div>
      <div className="form-row">
        <label className="field">
          <span>{t("modal.radar.minEquity")} <em>({t("modal.radar.optional")})</em></span>
          <input
            type="number"
            min={0}
            inputMode="numeric"
            placeholder="500000"
            value={minEquity}
            onChange={(e) => setMinEquity(e.target.value)}
          />
        </label>
        <label className="field">
          <span>{t("modal.radar.minNetIncome")} <em>({t("modal.radar.optional")})</em></span>
          <input
            type="number"
            min={0}
            inputMode="numeric"
            placeholder="100000"
            value={minNetIncome}
            onChange={(e) => setMinNetIncome(e.target.value)}
          />
        </label>
      </div>

      {error && <div className="form-error" role="alert">{error}</div>}

      <button type="submit" className="btn btn-primary btn-block btn-lg" disabled={busy}>
        {busy ? <Loader2 size={16} className="spin" /> : null}
        {busy ? t("modal.report.paying") : t("modal.radar.pay", { amount: price })}
      </button>
      <p className="pay-secure">{t("modal.radar.secure")}</p>
    </form>
  );
}

export function BillingPortalInline({ lang, t }: { lang: Lang; t: TFunc }) {
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [sent, setSent] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    if (!EMAIL_RE.test(email.trim())) {
      setError(lang === "nl" ? "Vul een geldig e-mailadres in." : "Enter a valid email address.");
      return;
    }
    setBusy(true);
    try {
      await publicApi.billingPortal(email.trim(), lang);
      setSent(true);
    } catch (err) {
      setError(err instanceof PublicApiError ? err.message : "Er ging iets mis.");
    } finally {
      setBusy(false);
    }
  };

  if (sent) {
    return (
      <div className="portal-sent" role="status">
        <CheckCircle2 size={20} />
        <p>{t("portal.sent")}</p>
      </div>
    );
  }

  return (
    <form className="portal-form" onSubmit={submit} noValidate>
      <label className="field">
        <span>{t("modal.radar.email")}</span>
        <input
          type="email"
          placeholder={t("modal.radar.emailPh")}
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
      </label>
      {error && <div className="form-error" role="alert">{error}</div>}
      <button type="submit" className="btn btn-ghost" disabled={busy}>
        {busy ? <Loader2 size={15} className="spin" /> : null}
        {t("portal.cta")}
      </button>
    </form>
  );
}
