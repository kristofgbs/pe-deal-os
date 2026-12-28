import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import {
  ArrowRight,
  Check,
  CheckCircle2,
  FileText,
  Landmark,
  Loader2,
  Lock,
  Search,
  ShieldCheck,
  Sparkles,
  X,
} from "lucide-react";
import { kboClientIssue, publicApi, PublicApiError } from "./publicApi";
import { makeT } from "./i18n";
import type { Lang, PreviewResponse, PublicConfig } from "./publicTypes";
import { PageShell } from "./SiteChrome";
import PreviewPanel from "./PreviewPanel";
import ReportCheckoutModal from "./ReportCheckoutModal";
import { BillingPortalInline, RadarForm } from "./RadarForm";

interface Props {
  lang: Lang;
  setLang: (lang: Lang) => void;
}

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

export default function PublicSite({ lang, setLang }: Props) {
  const t = useMemo(() => makeT(lang), [lang]);
  const [config, setConfig] = useState<PublicConfig | null>(null);
  const [configError, setConfigError] = useState(false);

  const [number, setNumber] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [preview, setPreview] = useState<PreviewResponse | null>(null);
  const previewRef = useRef<HTMLDivElement | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);

  const [reportModal, setReportModal] = useState<{ open: boolean; number: string }>({ open: false, number: "" });
  const [radarOpen, setRadarOpen] = useState(false);
  const [showPortal, setShowPortal] = useState(false);

  const [inquiry, setInquiry] = useState({ name: "", firm: "", email: "", criteria: "" });
  const [inqBusy, setInqBusy] = useState(false);
  const [inqError, setInqError] = useState("");
  const [inqSuccess, setInqSuccess] = useState("");

  useEffect(() => {
    publicApi
      .config()
      .then(setConfig)
      .catch(() => setConfigError(true));
  }, []);

  // Deep link /radar opens the radar modal? /radar is its own page; keep query only.
  useEffect(() => {
    if (new URLSearchParams(window.location.search).has("canceled")) {
      setError(
        lang === "nl"
          ? "De betaling is geannuleerd. Je kan het opnieuw proberen wanneer je wil."
          : "The payment was cancelled. You can try again whenever you like.",
      );
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    document.body.style.overflow = radarOpen || reportModal.open ? "hidden" : "";
    return () => {
      document.body.style.overflow = "";
    };
  }, [radarOpen, reportModal.open]);

  useEffect(() => {
    if (!radarOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setRadarOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [radarOpen]);

  const runPreview = useCallback(
    async (raw: string) => {
      const value = raw.trim();
      setError("");
      if (!value) {
        setError(lang === "nl" ? "Vul een ondernemingsnummer in." : "Enter an enterprise number.");
        inputRef.current?.focus();
        return;
      }
      const issue = kboClientIssue(value);
      if (issue) {
        const issueText = {
          nl: {
            format: "Ongeldig ondernemingsnummer: gebruik 10 cijfers, bv. 0403.170.701 of BE 0403.170.701.",
            prefix: "Ongeldig ondernemingsnummer: een Belgisch KBO/BCE-nummer begint met 0 of 1.",
            check: "Ongeldig ondernemingsnummer: het controlecijfer (mod 97) klopt niet. Controleer het nummer.",
          },
          en: {
            format: "Invalid enterprise number: enter 10 digits, e.g. 0403.170.701 or BE 0403.170.701.",
            prefix: "Invalid enterprise number: a Belgian KBO/BCE number starts with 0 or 1.",
            check: "Invalid enterprise number: the mod-97 check digit does not match. Please check the number.",
          },
        } as const;
        setPreview(null);
        setError(issueText[lang][issue]);
        inputRef.current?.focus();
        return;
      }
      setLoading(true);
      try {
        const data = await publicApi.preview(value, lang);
        setPreview(data);
        window.setTimeout(() => previewRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 60);
      } catch (err) {
        setPreview(null);
        setError(err instanceof PublicApiError ? err.message : lang === "nl" ? "Er ging iets mis." : "Something went wrong.");
      } finally {
        setLoading(false);
      }
    },
    [lang],
  );

  const submitPreview = (e: FormEvent) => {
    e.preventDefault();
    runPreview(number);
  };

  const resetPreview = () => {
    setPreview(null);
    setNumber("");
    setError("");
    window.scrollTo({ top: 0, behavior: "smooth" });
    window.setTimeout(() => inputRef.current?.focus(), 200);
  };

  const checkoutUnavailable = config?.checkout_mode === "unavailable";

  const openReportModal = (ent?: string) => {
    if (checkoutUnavailable) return;
    setReportModal({ open: true, number: ent || preview?.company.enterprise_number || number || "" });
  };

  const submitInquiry = async (e: FormEvent) => {
    e.preventDefault();
    setInqError("");
    if (inquiry.name.trim().length < 2) {
      setInqError(lang === "nl" ? "Vul je naam in." : "Enter your name.");
      return;
    }
    if (!EMAIL_RE.test(inquiry.email.trim())) {
      setInqError(lang === "nl" ? "Vul een geldig e-mailadres in." : "Enter a valid email address.");
      return;
    }
    if (inquiry.criteria.trim().length < 10) {
      setInqError(lang === "nl" ? "Beschrijf je criteria in minstens 10 tekens." : "Describe your criteria in at least 10 characters.");
      return;
    }
    setInqBusy(true);
    try {
      const res = await publicApi.inquiry({
        name: inquiry.name.trim(),
        firm: inquiry.firm.trim() || undefined,
        email: inquiry.email.trim(),
        criteria_text: inquiry.criteria.trim(),
        lang,
      });
      setInqSuccess(res.message);
    } catch (err) {
      setInqError(err instanceof PublicApiError ? err.message : lang === "nl" ? "Er ging iets mis." : "Something went wrong.");
    } finally {
      setInqBusy(false);
    }
  };

  const priceReport = config?.pricing.report_eur ?? 29;
  const priceRadar = config?.pricing.radar_weekly_eur ?? 49;
  const priceCustom = config?.pricing.radar_custom_eur ?? 299;
  const currency = config?.pricing.currency === "EUR" || !config ? "€" : `${config.pricing.currency} `;
  const unavailable = checkoutUnavailable;

  return (
    <PageShell lang={lang} setLang={setLang} t={t} config={config}>
      {/* ---------------------------------------------------------------- hero */}
      <section className="hero">
        <div className="site-container hero-inner">
          <div className="overline hero-overline">
            <span className="rule-dot" /> {t("hero.eyebrow")}
          </div>
          <h1 className="serif hero-title">{t("hero.title")}</h1>
          <p className="hero-lead">{t("hero.lead")}</p>

          <form className="search-form" onSubmit={submitPreview} noValidate>
            <label htmlFor="kbo-input" className="sr-only">{t("hero.inputLabel")}</label>
            <div className="search-box">
              <Search size={18} className="search-icon" aria-hidden="true" />
              <input
                id="kbo-input"
                ref={inputRef}
                type="text"
                inputMode="numeric"
                autoComplete="off"
                spellCheck={false}
                placeholder={t("hero.placeholder")}
                value={number}
                onChange={(e) => setNumber(e.target.value)}
                aria-describedby="kbo-hint"
              />
              <button type="submit" className="btn btn-primary btn-lg search-submit" disabled={loading}>
                {loading ? <Loader2 size={16} className="spin" /> : <ArrowRight size={16} />}
                {loading ? t("hero.loading") : t("hero.cta")}
              </button>
            </div>
            <div id="kbo-hint" className="search-hint">
              {t("hero.inputLabel")} · bv. 0403.170.701 of BE 0403.170.701
            </div>
          </form>

          {error && !preview && (
            <div className="inline-error" role="alert">
              {error}
            </div>
          )}
          {configError && (
            <div className="inline-error" role="alert">
              {lang === "nl"
                ? "De server is even niet bereikbaar. Probeer het zo opnieuw."
                : "The server is temporarily unreachable. Please try again shortly."}
            </div>
          )}

          {config && config.sample_companies.length > 0 && (
            <div className="sample-row">
              <span className="sample-label">{t("hero.samples")}</span>
              {config.sample_companies.slice(0, 4).map((s) => (
                <button
                  key={s.enterprise_number}
                  type="button"
                  className="sample-chip"
                  onClick={() => {
                    setNumber(s.formatted_number);
                    runPreview(s.enterprise_number);
                  }}
                >
                  <strong>{s.name}</strong>
                  <span>{s.formatted_number}</span>
                </button>
              ))}
              <span className="sample-note">{t("hero.samplesNote")}</span>
            </div>
          )}
        </div>

        <div className="site-container">
          <div className="trust-strip" aria-label={lang === "nl" ? "Kernkenmerken" : "Key features"}>
            <div className="trust-item"><Landmark size={15} /><span>{t("hero.trust1")}</span></div>
            <div className="trust-item"><ShieldCheck size={15} /><span>{t("hero.trust2")}</span></div>
            <div className="trust-item"><Sparkles size={15} /><span>{t("hero.trust3")}</span></div>
            <div className="trust-item"><Lock size={15} /><span>{t("hero.trust4")}</span></div>
          </div>
        </div>
      </section>

      {/* ------------------------------------------------------------- preview */}
      {preview && (
        <div ref={previewRef}>
          {error && (
            <div className="site-container">
              <div className="inline-error" role="alert">{error}</div>
            </div>
          )}
          <PreviewPanel
            data={preview}
            lang={lang}
            t={t}
            onUnlock={() => openReportModal(preview.company.enterprise_number)}
            onReset={resetPreview}
            unavailable={unavailable}
          />
        </div>
      )}

      {/* ----------------------------------------------------------- how it works */}
      <section className="section" id="hoe">
        <div className="site-container">
          <div className="section-head">
            <div className="overline"><span className="rule" /> {t("how.eyebrow")}</div>
            <h2 className="serif section-title">{t("how.title")}</h2>
          </div>
          <div className="steps-grid">
            {[
              { n: "01", title: t("how.step1Title"), text: t("how.step1Text") },
              { n: "02", title: t("how.step2Title"), text: t("how.step2Text") },
              { n: "03", title: t("how.step3Title"), text: t("how.step3Text") },
            ].map((s) => (
              <div className="step-card" key={s.n}>
                <span className="step-num serif">{s.n}</span>
                <h3 className="serif">{s.title}</h3>
                <p>{s.text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* -------------------------------------------------------------- pricing */}
      <section className="section section-tinted" id="prijzen">
        <div className="site-container">
          <div className="section-head section-head-center">
            <div className="overline"><span className="rule" /> {t("pricing.eyebrow")}</div>
            <h2 className="serif section-title">{t("pricing.title")}</h2>
            <p className="section-sub">{t("pricing.subtitle")}</p>
          </div>

          <div className="pricing-grid">
            {/* card 1 */}
            <article className="price-card">
              <div className="price-head">
                <span className="price-icon"><FileText size={18} /></span>
                <h3 className="serif">{t("pricing.card1.name")}</h3>
                <p className="price-desc">{t("pricing.card1.desc")}</p>
              </div>
              <div className="price-amount">
                <span className="price-currency">{currency}</span>
                <span className="price-value serif">{priceReport}</span>
                <span className="price-period">{t("pricing.oneOff")} · {t("modal.report.vat")}</span>
              </div>
              <ul className="price-features">
                {[1, 2, 3, 4, 5, 6].map((i) => (
                  <li key={i}><Check size={15} /> {t(`pricing.card1.f${i}`)}</li>
                ))}
              </ul>
              <button
                type="button"
                className="btn btn-ghost btn-block btn-lg"
                onClick={() => openReportModal()}
                disabled={unavailable}
              >
                {unavailable ? t("pricing.unavailableCta") : t("pricing.card1.cta")} <ArrowRight size={15} />
              </button>
            </article>

            {/* card 2 - featured */}
            <article className="price-card price-card-featured">
              <span className="price-badge">{t("pricing.card2.badge")}</span>
              <div className="price-head">
                <span className="price-icon"><Sparkles size={18} /></span>
                <h3 className="serif">{t("pricing.card2.name")}</h3>
                <p className="price-desc">{t("pricing.card2.desc")}</p>
              </div>
              <div className="price-amount">
                <span className="price-currency">{currency}</span>
                <span className="price-value serif">{priceRadar}</span>
                <span className="price-period">{t("pricing.perMonth")} · {t("modal.report.vat")}</span>
              </div>
              <ul className="price-features">
                {[1, 2, 3, 4, 5, 6].map((i) => (
                  <li key={i}><Check size={15} /> {t(`pricing.card2.f${i}`)}</li>
                ))}
              </ul>
              <button
                type="button"
                className="btn btn-brass btn-block btn-lg"
                onClick={() => setRadarOpen(true)}
                disabled={unavailable}
              >
                {unavailable ? t("pricing.unavailableCta") : t("pricing.card2.cta")} <ArrowRight size={15} />
              </button>
            </article>

            {/* card 3 */}
            <article className="price-card">
              <div className="price-head">
                <span className="price-icon"><Landmark size={18} /></span>
                <h3 className="serif">{t("pricing.card3.name")}</h3>
                <p className="price-desc">{t("pricing.card3.desc")}</p>
              </div>
              <div className="price-amount">
                <span className="price-currency">{currency}</span>
                <span className="price-value serif">{priceCustom}</span>
                <span className="price-period">{t("pricing.perMonth")} · {t("modal.report.vat")}</span>
              </div>
              <ul className="price-features">
                {[1, 2, 3, 4].map((i) => (
                  <li key={i}><Check size={15} /> {t(`pricing.card3.f${i}`)}</li>
                ))}
              </ul>
              <a
                className="btn btn-ghost btn-block btn-lg"
                href="#maatwerk"
                onClick={(e) => {
                  e.preventDefault();
                  document.getElementById("maatwerk")?.scrollIntoView({ behavior: "smooth", block: "start" });
                }}
              >
                {t("pricing.card3.cta")} <ArrowRight size={15} />
              </a>
            </article>
          </div>

          {unavailable && <p className="pricing-unavailable-note" role="status">{t("pricing.unavailableNote")}</p>}

          <div className="portal-toggle-row">
            <button type="button" className="text-link" onClick={() => setShowPortal((v) => !v)}>
              {t("pricing.portal")} {showPortal ? "−" : "+"}
            </button>
          </div>
          {showPortal && (
            <div className="portal-panel">
              <div>
                <h4 className="serif">{t("portal.title")}</h4>
                <p>{t("portal.desc")}</p>
              </div>
              <BillingPortalInline lang={lang} t={t} />
            </div>
          )}
        </div>
      </section>

      {/* -------------------------------------------------------------- custom */}
      <section className="section" id="maatwerk">
        <div className="site-container custom-grid">
          <div className="custom-copy">
            <div className="overline"><span className="rule" /> {t("custom.eyebrow")}</div>
            <h2 className="serif section-title">{t("custom.title")}</h2>
            <p className="section-sub">{t("custom.desc")}</p>
            <ul className="custom-points">
              {[1, 2, 3, 4].map((i) => (
                <li key={i}><Check size={15} /> {t(`pricing.card3.f${i}`)}</li>
              ))}
            </ul>
            <p className="custom-note">{t("custom.note")}</p>
          </div>

          <div className="custom-form-card">
            {inqSuccess ? (
              <div className="form-success" role="status">
                <CheckCircle2 size={28} />
                <h3 className="serif">{lang === "nl" ? "Aanvraag ontvangen" : "Request received"}</h3>
                <p>{inqSuccess}</p>
              </div>
            ) : (
              <form onSubmit={submitInquiry} noValidate>
                <div className="form-row">
                  <label className="field">
                    <span>{t("custom.name")}</span>
                    <input
                      type="text"
                      autoComplete="name"
                      placeholder={t("custom.namePh")}
                      value={inquiry.name}
                      onChange={(e) => setInquiry({ ...inquiry, name: e.target.value })}
                      maxLength={120}
                      required
                    />
                  </label>
                  <label className="field">
                    <span>{t("custom.firm")}</span>
                    <input
                      type="text"
                      autoComplete="organization"
                      placeholder={t("custom.firmPh")}
                      value={inquiry.firm}
                      onChange={(e) => setInquiry({ ...inquiry, firm: e.target.value })}
                      maxLength={160}
                    />
                  </label>
                </div>
                <label className="field">
                  <span>{t("custom.email")}</span>
                  <input
                    type="email"
                    autoComplete="email"
                    placeholder={t("custom.emailPh")}
                    value={inquiry.email}
                    onChange={(e) => setInquiry({ ...inquiry, email: e.target.value })}
                    maxLength={254}
                    required
                  />
                </label>
                <label className="field">
                  <span>{t("custom.criteria")}</span>
                  <textarea
                    rows={5}
                    placeholder={t("custom.criteriaPh")}
                    value={inquiry.criteria}
                    onChange={(e) => setInquiry({ ...inquiry, criteria: e.target.value })}
                    maxLength={2000}
                    required
                  />
                </label>
                {inqError && <div className="form-error" role="alert">{inqError}</div>}
                <button type="submit" className="btn btn-primary btn-lg btn-block" disabled={inqBusy}>
                  {inqBusy ? <Loader2 size={16} className="spin" /> : null}
                  {inqBusy ? t("custom.sending") : t("custom.cta")}
                </button>
              </form>
            )}
          </div>
        </div>
      </section>

      {/* -------------------------------------------------------------- modals */}
      <ReportCheckoutModal
        open={reportModal.open}
        initialNumber={reportModal.number}
        config={config || ({ pricing: { report_eur: 29, radar_weekly_eur: 49, radar_custom_eur: 299, currency: "EUR", vat_note: "" } } as PublicConfig)}
        lang={lang}
        t={t}
        onClose={() => setReportModal({ open: false, number: "" })}
      />

      {radarOpen && config && (
        <div className="pm-overlay" role="dialog" aria-modal="true" aria-labelledby="radar-modal-title">
          <div className="pm-backdrop" onClick={() => setRadarOpen(false)} />
          <div className="pm-modal pm-modal-wide">
            <button
              type="button"
              className="pm-close"
              onClick={() => setRadarOpen(false)}
              aria-label={t("modal.close")}
            >
              <X size={18} />
            </button>
            <div className="pm-body">
              <div className="pm-eyebrow">{t("modal.radar.eyebrow")}</div>
              <h2 id="radar-modal-title" className="serif">{t("modal.radar.title")}</h2>
              <p className="pm-desc">{t("modal.radar.desc")}</p>
              <RadarForm config={config} lang={lang} t={t} onDone={() => setRadarOpen(false)} />
            </div>
          </div>
        </div>
      )}
    </PageShell>
  );
}
