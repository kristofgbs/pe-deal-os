import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import {
  Activity,
  ArrowRight,
  ArrowUpRight,
  FileText,
  Landmark,
  Loader2,
  Lock,
  Search,
  ShieldCheck,
  Sparkles,
  Workflow,
  X,
} from "lucide-react";
import { kboClientIssue, navigate, publicApi, PublicApiError, spaClick } from "./publicApi";
import { makeT } from "./i18n";
import type { Lang, PreviewResponse, PublicConfig } from "./publicTypes";
import { PageShell } from "./SiteChrome";
import PreviewPanel from "./PreviewPanel";
import ReportCheckoutModal from "./ReportCheckoutModal";
import { RadarForm } from "./RadarForm";
import AccessCards from "./components/AccessCards";
import DossierSample from "./components/DossierSample";

interface Props {
  lang: Lang;
  setLang: (lang: Lang) => void;
}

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

  useEffect(() => {
    publicApi
      .config()
      .then(setConfig)
      .catch(() => setConfigError(true));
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

  const openReportModal = (ent?: string) => {
    setReportModal({ open: true, number: ent || preview?.company.enterprise_number || number || "" });
  };

  const overviewCards = [
    { href: "/werkwijze", icon: <Workflow size={18} />, n: "01", title: t("home.overview.c1.title"), text: t("home.overview.c1.text"), cta: t("home.overview.cta1") },
    { href: "/waarom-gratis", icon: <Sparkles size={18} />, n: "02", title: t("home.overview.c2.title"), text: t("home.overview.c2.text"), cta: t("home.overview.cta2") },
    { href: "/toegang", icon: <FileText size={18} />, n: "03", title: t("home.overview.c3.title"), text: t("home.overview.c3.text"), cta: t("home.overview.cta3") },
    { href: "/radar", icon: <Activity size={18} />, n: "04", title: t("home.overview.c4.title"), text: t("home.overview.c4.text"), cta: t("home.overview.cta4") },
  ];

  return (
    <PageShell lang={lang} setLang={setLang} t={t} config={config}>
      {/* ---------------------------------------------------------------- hero */}
      <section className="hero" id="search">
        <div className="site-container">
          <div className="home-hero-grid">
            <div className="home-hero-copy">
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

            <div className="home-hero-aside">
              <DossierSample t={t} />
            </div>
          </div>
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
          />
        </div>
      )}

      {/* -------------------------------------------------------------- overview */}
      <section className="section">
        <div className="site-container">
          <div className="section-head">
            <div className="overline"><span className="rule" /> {t("home.overview.eyebrow")}</div>
            <h2 className="serif section-title">{t("home.overview.title")}</h2>
            <p className="section-sub">{t("home.overview.lead")}</p>
          </div>
          <div className="overview-grid">
            {overviewCards.map((c) => (
              <a key={c.href} className="overview-card" href={c.href} onClick={spaClick(c.href)}>
                <div className="overview-card-top">
                  <span className="overview-card-icon">{c.icon}</span>
                  <span className="overview-card-num">{c.n}</span>
                </div>
                <h3>{c.title}</h3>
                <p>{c.text}</p>
                <span className="overview-card-link">{c.cta} <ArrowRight size={14} /></span>
              </a>
            ))}
          </div>
        </div>
      </section>

      {/* ----------------------------------------------------------- how it works */}
      <section className="section section-tinted">
        <div className="site-container">
          <div className="section-head section-head-row">
            <div>
              <div className="overline"><span className="rule" /> {t("how.eyebrow")}</div>
              <h2 className="serif section-title">{t("how.title")}</h2>
            </div>
            <a className="text-link" href="/werkwijze" onClick={spaClick("/werkwijze")}>
              {t("home.how.link")} <ArrowRight size={14} />
            </a>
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

      {/* -------------------------------------------------------------- access */}
      <section className="section">
        <div className="site-container">
          <div className="section-head section-head-row">
            <div>
              <div className="overline"><span className="rule" /> {t("pricing.eyebrow")}</div>
              <h2 className="serif section-title">{t("pricing.title")}</h2>
              <p className="section-sub">{t("pricing.subtitle")}</p>
            </div>
            <a className="text-link" href="/toegang" onClick={spaClick("/toegang")}>
              {t("home.access.link")} <ArrowRight size={14} />
            </a>
          </div>

          <AccessCards t={t} onOpenReport={() => openReportModal()} onOpenRadar={() => setRadarOpen(true)} />

          <div className="access-foot">
            <p>{t("pricing.customNote")}</p>
            <a
              className="access-foot-link"
              href="/toegang#maatwerk"
              onClick={(e) => {
                e.preventDefault();
                navigate("/toegang#maatwerk");
              }}
            >
              {t("pricing.customCta")} <ArrowRight size={15} />
            </a>
          </div>
        </div>
      </section>

      {/* -------------------------------------------------------------- why strip */}
      <section className="section home-maker">
        <div className="site-container home-maker-grid">
          <figure className="home-maker-photo">
            <img
              src="/kristof-gombosuren-sm.jpg"
              alt="Kristof Gombosuren"
              width={320}
              height={400}
            />
          </figure>
          <div className="home-maker-copy">
            <div className="overline"><span className="rule" /> {t("why.eyebrow")}</div>
            <h2>{t("home.why.cardTitle")}</h2>
            <p>{t("home.why.cardText")}</p>
            <p className="home-maker-stack">{t("home.why.stack")}</p>
            <div className="home-maker-actions">
              <a
                className="home-maker-linkedin"
                href="https://www.linkedin.com/in/kristofgb/"
                target="_blank"
                rel="noopener noreferrer"
              >
                Kristof Gombosuren · LinkedIn <ArrowUpRight size={15} />
              </a>
              <a className="text-link" href="/waarom-gratis" onClick={spaClick("/waarom-gratis")}>
                {t("home.why.link")} <ArrowRight size={14} />
              </a>
            </div>
          </div>
        </div>
      </section>

      {/* -------------------------------------------------------------- final cta */}
      <section className="section site-cta">
        <div className="site-container site-cta-inner">
          <div>
            <div className="overline"><span className="rule" /> {t("home.cta.eyebrow")}</div>
            <h2 className="serif section-title">{t("home.cta.title")}</h2>
            <p className="section-sub">{t("home.cta.text")}</p>
          </div>
          <div className="site-cta-actions">
            <button type="button" className="btn btn-primary btn-lg" onClick={() => openReportModal()}>
              <FileText size={15} /> {t("home.cta.report")}
            </button>
            <a className="btn btn-ghost btn-lg" href="/radar" onClick={spaClick("/radar")}>
              {t("home.cta.radar")} <ArrowRight size={15} />
            </a>
          </div>
        </div>
      </section>

      {/* -------------------------------------------------------------- modals */}
      <ReportCheckoutModal
        open={reportModal.open}
        initialNumber={reportModal.number}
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
              <RadarForm config={config} lang={lang} t={t} />
            </div>
          </div>
        </div>
      )}
    </PageShell>
  );
}
